import asyncio
import logging
import os
import random
import re
import sys
import time
import urllib.parse
import httpx

_backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_project_root = os.path.dirname(_backend_dir)
for _p in (_project_root, _backend_dir):
    if _p not in sys.path:
        sys.path.insert(0, _p)
if "pytest" not in sys.modules and "PYTEST_CURRENT_TEST" not in os.environ:
    try:
        from dotenv import load_dotenv
        load_dotenv(os.path.join(_backend_dir, ".env"), override=False)
        load_dotenv(os.path.join(_project_root, ".env"), override=False)
    except Exception:
        pass

# 클라우드 실행 환경 감지 (GitHub Actions, Cloud Run, Docker 서버 등)
IS_CLOUD_ENV = bool(
    os.environ.get("GITHUB_ACTIONS") == "true"
    or os.environ.get("IS_CLOUD") == "true"
    or os.environ.get("RUN_IN_CLOUD") == "true"
)

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger("CloudFeeder")


def _rotate_cron_log_if_needed(log_path: str = None, max_bytes: int = 3 * 1024 * 1024, keep_lines: int = 1500):
    """
    🧹 크론 실행 누적으로 인해 로그 파일이 max_bytes(기본 3MB)를 초과할 경우,
    파일 끝에서 역방향으로 64KB 청크씩 읽어 마지막 keep_lines(기본 1500줄)만 남기고
    기존 Inode를 보존(In-place Truncate)하며 축소합니다.
    """
    if log_path is None:
        log_path = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "logs",
            "cloud_feeder_cron.log"
        )
    if not os.path.exists(log_path):
        return
    try:
        size = os.path.getsize(log_path)
        if size <= max_bytes:
            return

        chunk_size = 64 * 1024
        chunks = []
        lines_count = 0

        with open(log_path, "rb") as f:
            f.seek(0, os.SEEK_END)
            file_len = f.tell()
            cur_pos = file_len

            while cur_pos > 0:
                read_size = min(chunk_size, cur_pos)
                cur_pos -= read_size
                f.seek(cur_pos)
                chunk = f.read(read_size)
                chunks.append(chunk)
                lines_count += chunk.count(b"\n")
                if lines_count > keep_lines:
                    break

        if chunks:
            data = b"".join(reversed(chunks))
            split_lines = data.splitlines(keepends=True)
            kept_data = b"".join(split_lines[-keep_lines:])

            # In-place Truncate (기존 Inode 및 >> 쉘 리다이렉션 디스크립터 보존)
            with open(log_path, "r+b") as f:
                f.seek(0)
                f.write(kept_data)
                f.truncate()
            logger.info(f"🔄 로그 로테이션 완료: {log_path} ({size} bytes -> {len(kept_data)} bytes, 최근 {keep_lines}줄 보존)")
    except Exception as e:
        logger.warning(f"로그 파일 로테이션 실패: {e}")


CLOUD_API = os.environ.get("CLOUD_API_URL", "https://34.59.208.14.sslip.io/api/community/ingest-batch")
CLOUD_DEALS_API = os.environ.get("CLOUD_DEALS_API_URL", "https://34.59.208.14.sslip.io/api/community/hot-deals")
CLOUD_HEARTBEAT_API = os.environ.get(
    "CLOUD_HEARTBEAT_API_URL",
    CLOUD_API.replace("/ingest-batch", "/feeder-heartbeat"),
)


async def _send_feeder_heartbeat(
    http_client: httpx.AsyncClient,
    community_name: str,
    display_name: str,
    status: str,
    fetched_count: int = 0,
    inserted_count: int = 0,
    error_detail: str = "",
) -> None:
    try:
        feeder_token = os.getenv("FEEDER_API_TOKEN", "").strip()
        feeder_headers = {"X-Feeder-Token": feeder_token} if feeder_token else {}
        await http_client.post(
            CLOUD_HEARTBEAT_API,
            json={
                "community_name": community_name,
                "display_name": display_name,
                "status": status,
                "fetched_count": int(fetched_count or 0),
                "inserted_count": int(inserted_count or 0),
                "error_detail": (error_detail or "")[:200] or None,
            },
            headers=feeder_headers or None,
            timeout=5.0,
        )
    except Exception as hb_err:
        logger.debug(f"[{display_name}] feeder-heartbeat 전송 스킵: {hb_err}")

# 이미 상세 페이지를 파싱했거나 클라우드 DB에 존재하는 게시글 URL 캐시 (커뮤니티별 분리 + 로컬 파일 영구 캐시 연동)
_SEEN_DETAIL_CACHE: dict[tuple[str, str], dict] = {}
_CACHE_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "feeder_seen_cache.json")
_FMKOREA_COOLDOWN_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "fmkorea_430_cooldown.json")


def is_fmkorea_cooldown_active(now_ts: float | None = None) -> tuple[bool, int]:
    """에펨코리아 HTTP 429/430 쿨다운 활성 여부 및 남은 초 반환."""
    now = time.time() if now_ts is None else float(now_ts)
    if not os.path.exists(_FMKOREA_COOLDOWN_FILE):
        return (False, 0)
    try:
        import json
        with open(_FMKOREA_COOLDOWN_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        until_ts = float((data or {}).get("until_ts") or 0.0)
        if until_ts > now:
            return (True, int(until_ts - now))
    except Exception:
        pass
    return (False, 0)


FMKOREA_430_BACKOFF_STEPS = (5400, 10800, 21600)


def record_fmkorea_430_cooldown(
    cooldown_sec: int | None = None,
    now_ts: float | None = None,
) -> int:
    """에펨코리아 430 감지 시 우회 없이 연속 횟수 기반 지수 백오프(90분→3시간→6시간) 쿨다운 저장."""
    import json
    now = time.time() if now_ts is None else float(now_ts)
    prev_consecutive = 0
    if os.path.exists(_FMKOREA_COOLDOWN_FILE):
        try:
            with open(_FMKOREA_COOLDOWN_FILE, "r", encoding="utf-8") as f:
                prev_data = json.load(f) or {}
            prev_consecutive = max(0, int(prev_data.get("consecutive_430") or 0))
        except Exception:
            prev_consecutive = 0
    consecutive_430 = prev_consecutive + 1
    if cooldown_sec is None:
        idx = min(consecutive_430 - 1, len(FMKOREA_430_BACKOFF_STEPS) - 1)
        applied_sec = FMKOREA_430_BACKOFF_STEPS[idx]
    else:
        applied_sec = max(60, int(cooldown_sec))
    try:
        os.makedirs(os.path.dirname(_FMKOREA_COOLDOWN_FILE), exist_ok=True)
        with open(_FMKOREA_COOLDOWN_FILE, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "until_ts": now + float(applied_sec),
                    "recorded_at": now,
                    "cooldown_sec": applied_sec,
                    "consecutive_430": consecutive_430,
                },
                f,
            )
    except Exception as exc:
        logger.debug(f"[펨코] 430 쿨다운 저장 실패: {exc}")
    return applied_sec


def clear_fmkorea_430_cooldown() -> None:
    if os.path.exists(_FMKOREA_COOLDOWN_FILE):
        try:
            os.remove(_FMKOREA_COOLDOWN_FILE)
        except OSError:
            pass


_FMKOREA_POLL_STATE_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs", "fmkorea_poll_state.json")
FMKOREA_POLL_MIN_SEC = max(120, int(os.environ.get("FMKOREA_POLL_MIN_SEC", "1800") or "1800"))
FMKOREA_POLL_MAX_SEC = max(FMKOREA_POLL_MIN_SEC, int(os.environ.get("FMKOREA_POLL_MAX_SEC", "2400") or "2400"))
FMKOREA_DETAIL_MAX_PER_CYCLE = max(1, int(os.environ.get("FMKOREA_DETAIL_MAX_PER_CYCLE", "3") or "3"))


def is_fmkorea_poll_due(now_ts: float | None = None) -> tuple[bool, int]:
    """에펨코리아 30~40분(1800~2400초) 랜덤 폴링 주기 도래 여부 및 남은 대기 초 반환."""
    now = time.time() if now_ts is None else float(now_ts)
    if not os.path.exists(_FMKOREA_POLL_STATE_FILE):
        return (True, 0)
    try:
        import json
        with open(_FMKOREA_POLL_STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        next_allowed_ts = float((data or {}).get("next_allowed_ts") or 0.0)
        if next_allowed_ts > now:
            return (False, int(next_allowed_ts - now))
    except Exception:
        pass
    return (True, 0)


def schedule_next_fmkorea_poll(
    min_sec: int | None = None,
    max_sec: int | None = None,
    now_ts: float | None = None,
) -> int:
    """다음 에펨코리아 폴링 시각을 [min_sec, max_sec](기본 1200~1800초) 랜덤 간격으로 예약."""
    import json
    lo = max(120, FMKOREA_POLL_MIN_SEC if min_sec is None else int(min_sec))
    hi = max(lo, FMKOREA_POLL_MAX_SEC if max_sec is None else int(max_sec))
    delay = random.randint(lo, hi)
    now = time.time() if now_ts is None else float(now_ts)
    try:
        os.makedirs(os.path.dirname(_FMKOREA_POLL_STATE_FILE), exist_ok=True)
        with open(_FMKOREA_POLL_STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "next_allowed_ts": now + float(delay),
                    "scheduled_at": now,
                    "delay_sec": delay,
                },
                f,
            )
    except Exception as exc:
        logger.debug(f"[펨코] 다음 폴링 시각 저장 실패: {exc}")
    return delay

_LOW_QUALITY_IMG_TOKENS = (
    "filesn/cache/thumb",
    "filesn/",
    "_70x50",
    "_120x90",
    "_150x150",
    "crop.webp",
    "thumb.php",
    "_thumb",
    "thumb/",
    "small_",
    "noimg",
    "no_image",
    "placeholder",
)


def _is_low_quality_image_url(img_url: str | None) -> bool:
    u = (img_url or "").strip().lower()
    if not u:
        return True
    return any(tok in u for tok in _LOW_QUALITY_IMG_TOKENS)


def _extract_board_and_post_id(u: str) -> tuple[str, int]:
    if not u:
        return ("", 0)
    if "ppomppu.co.kr" in u:
        m_b = re.search(r"id=(ppomppu\d*)", u)
        m_n = re.search(r"no=(\d+)", u)
        if m_b and m_n:
            return (m_b.group(1), int(m_n.group(1)))
    elif "fmkorea.com/" in u:
        m_n = re.search(r"fmkorea\.com/(?:index\.php\?.*?document_srl=)?(\d{7,12})", u)
        if m_n:
            return ("fmkorea", int(m_n.group(1)))
    elif "quasarzone.com" in u:
        m_b = re.search(r"quasarzone\.com/bbs/([^/?#]+)/views/(\d+)", u)
        if m_b:
            return (f"quasarzone:{m_b.group(1)}", int(m_b.group(2)))
        m_n = re.search(r"/views/(\d+)", u)
        if m_n:
            return ("quasarzone", int(m_n.group(1)))
    elif "ruliweb.com" in u:
        m_n = re.search(r"/read/(\d+)", u)
        if m_n:
            return ("ruliweb", int(m_n.group(1)))
    elif "clien.net" in u:
        m_n = re.search(r"/jirum/(\d+)", u)
        if m_n:
            return ("clien", int(m_n.group(1)))
    elif "bbasak.com" in u:
        m_b = re.search(r"bo_table=(bbasak\d+)", u)
        m_n = re.search(r"wr_id=(\d+)", u)
        if m_b and m_n:
            return (m_b.group(1), int(m_n.group(1)))
    elif "dealbada.com" in u:
        m_b = re.search(r"bo_table=([^&#]+)", u)
        m_n = re.search(r"wr_id=(\d+)", u)
        if m_b and m_n:
            return (f"dealbada:{m_b.group(1)}", int(m_n.group(1)))
    elif "eomisae.co.kr" in u:
        m_b = re.search(r"eomisae\.co\.kr/(os|fs)/(\d+)", u)
        if m_b:
            return (f"eomisae:{m_b.group(1)}", int(m_b.group(2)))
    elif "coolenjoy.net" in u:
        m_n = re.search(r"/bbs/jirum/(\d+)", u)
        if m_n:
            return ("coolenjoy:jirum", int(m_n.group(1)))
    elif "arca.live" in u:
        m_n = re.search(r"/b/hotdeal/(\d+)", u)
        if m_n:
            return ("arcalive:hotdeal", int(m_n.group(1)))
    return ("", 0)


def _compute_safe_post_id_window(id_list: list[int]) -> tuple[int, int] | None:
    """상단 공지·공동구매·끌올 등 과거 ID 이상치를 배제하고 최신 밀집 구간의 (floor_id, ceil_id)를 산출합니다."""
    if len(id_list) < 18:
        return None
    sorted_ids = sorted(set(int(x) for x in id_list if int(x) > 0))
    if len(sorted_ids) < 18:
        return None

    mid_idx = len(sorted_ids) // 2
    upper_span = max(15, sorted_ids[-1] - sorted_ids[mid_idx])
    gap_threshold = max(25, int(upper_span * 1.5))

    cluster_start = 0
    for idx in range(mid_idx, 0, -1):
        if (sorted_ids[idx] - sorted_ids[idx - 1]) > gap_threshold:
            cluster_start = idx
            break

    cluster = sorted_ids[cluster_start:]
    if len(cluster) < 15:
        return None
    return (cluster[1], cluster[-1])


def _find_vanished_post_candidates(
    page_board_ids: dict[str, list[int]],
    seen_page_urls: set[str],
    seen_cache: dict[tuple[str, str], dict],
    cache_pf: str,
    is_cloud_env: bool = False,
    max_candidates: int = 8,
) -> list[tuple[str, dict, str, int]]:
    candidates: list[tuple[str, dict, str, int]] = []
    for b_key, id_list in page_board_ids.items():
        if b_key.startswith("quasarzone") and is_cloud_env:
            continue
        window = _compute_safe_post_id_window(id_list)
        if not window:
            continue
        floor_id, ceil_id = window
        for (c_pf, c_url), c_val in list(seen_cache.items()):
            if c_pf != cache_pf or c_val.get("is_closed") or not c_val.get("title"):
                continue
            cb_key, cp_id = _extract_board_and_post_id(c_url)
            if cb_key == b_key and (floor_id < cp_id < ceil_id) and c_url not in seen_page_urls:
                candidates.append((c_url, c_val, f"{floor_id}~{ceil_id}", cp_id))
    candidates.sort(key=lambda x: x[3], reverse=True)
    return candidates[:max_candidates]


def _load_local_seen_cache():
    import json, os
    from backend.core.url_utils import is_search_or_community_url
    if os.path.exists(_CACHE_FILE):
        try:
            with open(_CACHE_FILE, "r", encoding="utf-8") as f:
                raw = json.load(f)
            for k_str, val in raw.items():
                if "::" in k_str and isinstance(val, dict):
                    pf, u = k_str.split("::", 1)
                    if is_search_or_community_url(val.get("ecommerce_link", "")):
                        val["ecommerce_link"] = ""
                    raw_img = str(val.get("image_url") or "")
                    if any(tok in raw_img.lower() for tok in ("d2w999htn2iva3.cloudfront.net", "kakaocdn.net/argon")):
                        val["image_url"] = ""
                    _SEEN_DETAIL_CACHE[(pf, u)] = val
        except Exception:
            pass


def _save_local_seen_cache():
    import json, os, tempfile
    try:
        cache_dir = os.path.dirname(_CACHE_FILE)
        os.makedirs(cache_dir, exist_ok=True)
        serializable = {f"{pf}::{u}": v for (pf, u), v in list(_SEEN_DETAIL_CACHE.items())[-4000:]}
        fd, tmp_file = tempfile.mkstemp(dir=cache_dir, prefix="feeder_cache_", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(serializable, f, ensure_ascii=False)
        os.replace(tmp_file, _CACHE_FILE)
    except Exception as e:
        logger.warning(f"캐시 원자적 저장 실패: {e}")


async def _preload_existing_urls(http_client: httpx.AsyncClient):
    if _SEEN_DETAIL_CACHE:
        return
    _load_local_seen_cache()
    if (
        len(_SEEN_DETAIL_CACHE) >= 20
        and os.path.exists(_CACHE_FILE)
        and (time.time() - os.path.getmtime(_CACHE_FILE)) < 1800
    ):
        logger.info(
            f"📦 로컬 영구 캐시 {len(_SEEN_DETAIL_CACHE)}건 즉시 로드 완료 (원격 API 프리로드 30회 스킵)"
        )
        return
    try:
        from backend.core.url_utils import normalize_url, is_search_or_community_url
        platforms = ("펨코", "뽐뿌", "퀘이사존", "알리뽐뿌", "뽐뿌해외", "루리웹", "클리앙", "빠삭국내", "빠삭해외", "빠삭육아", "딜바다", "어미새", "쿨엔조이", "아카라이브")
        for pf in platforms:
            for off in (0,):
                res = await http_client.get(f"{CLOUD_DEALS_API}?limit=60&offset={off}&platform={pf}")
                if res.status_code == 200:
                    payload = res.json()
                    deals = payload if isinstance(payload, list) else payload.get("items", payload.get("deals", []))
                    if not deals:
                        break
                    for d in deals:
                        if not isinstance(d, dict):
                            continue
                        raw_u = d.get("post_url") or d.get("post_link") or d.get("source_url") or d.get("url")
                        if raw_u:
                            u = normalize_url(raw_u)
                            honey = int(d.get("honey_score") or 0)
                            is_hot = bool(d.get("is_super_hotdeal") or honey >= 100)
                            raw_ecom = d.get("ecommerce_url") or d.get("ecommerce_link") or ""
                            clean_ecom = "" if is_search_or_community_url(raw_ecom) else raw_ecom
                            _SEEN_DETAIL_CACHE[(pf, u)] = {
                                "title": d.get("title") or "",
                                "price": int(d.get("price") or 0),
                                "currency": d.get("currency") or "KRW",
                                "content_html": d.get("content_html") or "",
                                "ecommerce_link": clean_ecom,
                                "image_url": d.get("image_url") or "",
                                "shipping_fee": d.get("shipping_fee") or "",
                                "is_closed": bool(d.get("is_closed", False)),
                                "is_super_hotdeal": is_hot,
                                "like_count": int(d.get("like_count") or 0),
                                "view_count": int(d.get("view_count") or 0),
                                "comment_count": int(d.get("comment_count") or 0),
                                "created_at": d.get("created_at") or "",
                            }
                    if len(deals) < 100:
                        break
        logger.info(f"📦 기존 DB 게시글 {len(_SEEN_DETAIL_CACHE)}건 상세 캐시 로드 완료 (차등 업데이트 및 스킵 활성화)")
    except Exception as e:
        logger.warning(f"기존 DB URL 프리로드 생략: {e}")


async def _fetch_jsmon_and_hotgusa_enrichment(http_client: httpx.AsyncClient) -> dict[str, dict]:
    """
    🌐 [클라우드 Zero-403 자체 브릿지]
    1) https://t.me/s/jsmon (0.2s, 200 OK): 뽐뿌(id=ppomppu) 및 퀘이사존(qb_saleinfo)의
       제목/가격/배송비/쇼핑몰명/실제 쇼핑몰 직접 링크(ecommerce_link)/본문 텍스트 추출
    2) 뽐뿌 자체 공식 CDN(`cdn4.ppomppu.co.kr`) 썸네일 & 지마켓 고화질 CDN(`gdimg.gmarket.co.kr`) 결합
    """
    from bs4 import BeautifulSoup
    from backend.core.deal_normalizer import normalize_shipping_fee, parse_title_price_and_shipping
    from backend.core.url_utils import normalize_url

    enrichment_map: dict[str, dict] = {}
    ppomppu_thumb_candidates: dict[str, str] = {}

    # 1. t.me/s/jsmon 파싱 (최근 5페이지 = 100개 메시지)
    try:
        jsmon_urls = ["https://t.me/s/jsmon"]
        r0 = await http_client.get(jsmon_urls[0], headers={"User-Agent": "Mozilla/5.0"}, timeout=8.0)
        if r0.status_code == 200:
            befores = re.findall(r'href="/s/jsmon\?before=(\d+)"', r0.text)
            if befores:
                base_bf = int(befores[0])
                for step in (0, 20, 40, 60):
                    if base_bf - step > 0:
                        jsmon_urls.append(f"https://t.me/s/jsmon?before={base_bf - step}")

        for idx_u, j_url in enumerate(jsmon_urls):
            html_txt = r0.text if idx_u == 0 and r0.status_code == 200 else None
            if html_txt is None:
                rj = await http_client.get(j_url, headers={"User-Agent": "Mozilla/5.0"}, timeout=8.0)
                if rj.status_code == 200:
                    html_txt = rj.text
            if not html_txt:
                continue

            soup = BeautifulSoup(html_txt, "html.parser")
            for w in soup.select(".tgme_widget_message_wrap"):
                text_el = w.select_one(".tgme_widget_message_text")
                links = [
                    a.get("href", "").strip()
                    for a in w.select("a[href]")
                    if a.get("href") and a.get("href").startswith("http") and "t.me/" not in a.get("href") and "telegram.org" not in a.get("href")
                ]
                post_url = ""
                ecom_url = ""
                for lk in links:
                    if "ppomppu.co.kr" in lk or "quasarzone.com" in lk:
                        post_url = normalize_url(lk)
                    elif lk.startswith("http"):
                        ecom_url = lk

                if not post_url:
                    continue

                raw_lines = [
                    ln.strip()
                    for ln in (text_el.get_text("\n", strip=True) if text_el else w.get_text("\n", strip=True)).splitlines()
                    if ln.strip()
                ]
                first_line = raw_lines[0] if raw_lines else ""
                full_txt = " ".join(raw_lines)
                photo_el = w.select_one(".tgme_widget_message_photo_wrap")
                img_u = ""
                if photo_el and photo_el.get("style"):
                    m_img = re.search(r"background-image:url\('([^']+)'\)", photo_el["style"])
                    if m_img:
                        img_u = m_img.group(1)

                entry = enrichment_map.setdefault(post_url, {})
                if first_line and not entry.get("title"):
                    entry["title"] = first_line
                    extracted_p, extracted_curr, extracted_ship, _ = parse_title_price_and_shipping(first_line)
                    if extracted_p > 0:
                        entry["price"] = extracted_p
                        entry["currency"] = extracted_curr
                    ship_val = extracted_ship or normalize_shipping_fee("", title_hint=first_line)
                    if ship_val:
                        entry["shipping_fee"] = ship_val
                    m_shop = re.match(r"^\s*\[([^\]]{1,24})\]", first_line)
                    if m_shop:
                        entry["shop_name"] = m_shop.group(1).strip()
                    if any(k in first_line for k in ("종료", "품절", "마감")):
                        entry["is_closed"] = True

                time_el = w.select_one("time[datetime]")
                if time_el and time_el.get("datetime") and not entry.get("posted_at"):
                    entry["posted_at"] = time_el["datetime"].strip()

                if ecom_url and not entry.get("ecommerce_link"):
                    entry["ecommerce_link"] = ecom_url
                if ecom_url and "gmarket.co.kr" in ecom_url.lower() and not img_u and not entry.get("image_url"):
                    gm_match = re.search(r"(?:goodscode=|/vi/product/|/item/)([0-9]+)", ecom_url, re.IGNORECASE)
                    if gm_match:
                        img_u = f"https://gdimg.gmarket.co.kr/{gm_match.group(1)}/still/600"
                if img_u and not entry.get("image_url"):
                    entry["image_url"] = img_u
                if full_txt and not entry.get("content_html"):
                    entry["content_html"] = f"<p>{full_txt}</p>"

                if "ppomppu.co.kr" in post_url and "id=ppomppu&" in post_url and not entry.get("image_url"):
                    m_pno = re.search(r"[?&]no=(\d+)", post_url)
                    if m_pno:
                        ppomppu_thumb_candidates.setdefault(post_url, m_pno.group(1))
    except Exception as je:
        logger.warning(f"⚠️ [jsmon 브릿지] 보강 데이터 페칭 경고: {je}")

    # 2. 뽐뿌 자체 공식 CDN(`cdn4.ppomppu.co.kr`) 썸네일 직접 확인
    if ppomppu_thumb_candidates and hasattr(http_client, "head"):
        probe_sem = asyncio.Semaphore(8)

        async def _probe_ppomppu_thumb(target_post_url: str, target_pno: str) -> None:
            if enrichment_map.get(target_post_url, {}).get("image_url"):
                return
            async with probe_sem:
                pp_u = f"https://cdn4.ppomppu.co.kr/zboard/data/_thumb/ppomppu/{target_pno[-1]}/small_{target_pno}.jpg"
                try:
                    pp_res = await http_client.head(
                        pp_u,
                        headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.ppomppu.co.kr/"},
                        timeout=3.0,
                    )
                    c_len = int((pp_res.headers or {}).get("content-length") or 0)
                    if pp_res.status_code == 200 and c_len >= 500:
                        enrichment_map[target_post_url]["image_url"] = pp_u
                except Exception:
                    pass

        await asyncio.gather(
            *(_probe_ppomppu_thumb(pu, pn) for pu, pn in list(ppomppu_thumb_candidates.items())[:40]),
            return_exceptions=True,
        )

    return enrichment_map


async def scrape_and_push_once():
    _rotate_cron_log_if_needed()
    from datetime import datetime, timedelta, timezone
    from backend.core.url_utils import normalize_url
    from backend.scrapers.base_scraper import (
        SCRAPER_RELAY_URL,
        build_scraper_relay_headers,
        get_scraper_relay_urls,
        is_relay_blocked,
        record_relay_status,
    )
    from backend.scrapers.ppomppu_scraper import PpomppuScraper
    from backend.scrapers.ppomppu_overseas_scraper import PpomppuOverseasScraper
    from backend.scrapers.alippomppu_scraper import AlippomppuScraper
    from backend.scrapers.quasarzone_scraper import QuasarzoneScraper
    from backend.scrapers.fmkorea_scraper import FmkoreaScraper
    from backend.scrapers.ruliweb_scraper import RuliwebScraper
    from backend.scrapers.clien_scraper import ClienScraper
    from backend.scrapers.bbasak_domestic_scraper import BbasakDomesticScraper
    from backend.scrapers.bbasak_overseas_scraper import BbasakOverseasScraper
    from backend.scrapers.bbasak_parenting_scraper import BbasakParentingScraper
    from backend.scrapers.dealbada_scraper import DealbadaScraper
    from backend.scrapers.eomisae_scraper import EomisaeScraper
    from backend.scrapers.coolenjoy_scraper import CoolenjoyScraper
    from backend.scrapers.arcalive_scraper import ArcaliveScraper

    # KST 기준 오늘 00:00:00의 UTC ISO 문자열 계산
    kst = timezone(timedelta(hours=9))
    now_utc = datetime.now(timezone.utc)
    today_start_kst = datetime.now(kst).replace(hour=0, minute=0, second=0, microsecond=0)
    today_start_utc_iso = today_start_kst.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")

    targets = [
        ("fmkorea", "펨코", "https://www.fmkorea.com/hotdeal", FmkoreaScraper, 6, 1),
        ("ppomppu", "뽐뿌", "https://www.ppomppu.co.kr/zboard/zboard.php?id=ppomppu", PpomppuScraper, 1, 1 if IS_CLOUD_ENV else 14),
        ("quasarzone", "퀘이사존", "https://quasarzone.com/bbs/qb_saleinfo", QuasarzoneScraper, 5, 1 if IS_CLOUD_ENV else 3),
        ("ali_ppomppu", "알리뽐뿌", "https://www.ppomppu.co.kr/zboard/zboard.php?id=ppomppu8", AlippomppuScraper, 4, 1 if IS_CLOUD_ENV else 5),
        ("ppomppu_overseas", "뽐뿌해외", "https://www.ppomppu.co.kr/zboard/zboard.php?id=ppomppu4", PpomppuOverseasScraper, 10, 1 if IS_CLOUD_ENV else 2),
        ("ruliweb", "루리웹", "https://bbs.ruliweb.com/market/board/1020", RuliwebScraper, 2, 1 if IS_CLOUD_ENV else 2),
        ("clien", "클리앙", "https://www.clien.net/service/board/jirum", ClienScraper, 3, 1 if IS_CLOUD_ENV else 2),
        ("bbasak_domestic", "빠삭국내", "https://bbasak.com/bbs/board.php?bo_table=bbasak1", BbasakDomesticScraper, 7, 1 if IS_CLOUD_ENV else 2),
        ("bbasak_overseas", "빠삭해외", "https://bbasak.com/bbs/board.php?bo_table=bbasak2", BbasakOverseasScraper, 8, 1),
        ("bbasak_parenting", "빠삭육아", "https://bbasak.com/bbs/board.php?bo_table=bbasak3", BbasakParentingScraper, 9, 1),
        ("dealbada", "딜바다", "https://www.dealbada.com/bbs/board.php?bo_table=deal_domestic", DealbadaScraper, 11, 1 if IS_CLOUD_ENV else 2),
        ("eomisae", "어미새", "https://eomisae.co.kr/os", EomisaeScraper, 12, 1 if IS_CLOUD_ENV else 2),
        ("coolenjoy", "쿨엔조이", "https://coolenjoy.net/bbs/jirum", CoolenjoyScraper, 13, 1 if IS_CLOUD_ENV else 2),
        ("arcalive", "아카라이브", "https://arca.live/b/hotdeal", ArcaliveScraper, 14, 1 if IS_CLOUD_ENV else 2),
    ]

    community_sem = asyncio.Semaphore(4)

    async with httpx.AsyncClient(timeout=30.0 if IS_CLOUD_ENV else 60.0) as http_client:
        await _preload_existing_urls(http_client)
        enrichment_map = await _fetch_jsmon_and_hotgusa_enrichment(http_client)

        async def process_single_target(target):
            name, display_name, base_url, scraper_cls, concurrency, max_pages = target
            async with community_sem:
                if name == "fmkorea":
                    if IS_CLOUD_ENV:
                        logger.info(f"⏭️ [{display_name}] 클라우드(해외 IP) 환경에서는 펨코 수집 생략 (KR 워커 전담)")
                        return
                    fm_cd, fm_rem = is_fmkorea_cooldown_active()
                    if fm_cd:
                        logger.info(f"⏳ [{display_name}] HTTP 430 쿨다운 활성 중 ({fm_rem}초 남음) - 이번 사이클 건너뜀")
                        await _send_feeder_heartbeat(
                            http_client,
                            name,
                            display_name,
                            "BLOCKED",
                            fetched_count=0,
                            inserted_count=0,
                            error_detail=f"http_430_cooldown_{fm_rem}s",
                        )
                        return
                    fm_due, fm_wait = is_fmkorea_poll_due()
                    if not fm_due:
                        logger.info(f"⏳ [{display_name}] 랜덤 폴링 주기 대기 중 ({fm_wait}초 남음, 20~30분 분산) - 이번 사이클 건너뜀")
                        return
                    next_delay = schedule_next_fmkorea_poll()
                    logger.info(
                        f"🎲 [{display_name}] 다음 수집 예약: {next_delay}초 후 (30~40분 분산, 신규+이월 최대 {FMKOREA_DETAIL_MAX_PER_CYCLE}건 상세)"
                    )
                    if not os.environ.get("PYTEST_CURRENT_TEST"):
                        jitter_sec = random.uniform(5.0, 45.0)
                        logger.info(f"⏳ [{display_name}] 요청 시각 분산 지터 {jitter_sec:.1f}초 대기 후 목록 조회")
                        await asyncio.sleep(jitter_sec)
                try:
                    sc = scraper_cls(concurrency)
                    async with sc:
                        cache_pf = display_name
                        items = []
                        seen_page_urls = set()

                        # 1. 뽐뿌 계열 클라우드 모드 시 다중 릴레이 페일오버 기반 서울 리전 RSS 1-RTT 일괄 수집
                        if "ppomppu" in name and IS_CLOUD_ENV:
                            board_id = "ppomppu8" if name == "ali_ppomppu" else ("ppomppu4" if name == "ppomppu_overseas" else "ppomppu")
                            rss_target = f"https://www.ppomppu.co.kr/rss.php?id={board_id}"
                            relay_urls = get_scraper_relay_urls()
                            is_multi_relay = len(relay_urls) > 1
                            for relay_base in relay_urls:
                                scope_relay_arg = relay_base if is_multi_relay else None
                                rss_blocked, rss_reason = is_relay_blocked(rss_target, relay_url=scope_relay_arg)
                                if rss_blocked:
                                    logger.info(f"⛔ [{display_name}] 서울 릴레이 회로 차단({rss_reason})으로 클라우드 RSS 릴레이 생략 ({relay_base})")
                                    if rss_reason == "disabled_by_env":
                                        break
                                    continue
                                rss_relay_url = f"{relay_base}?url={urllib.parse.quote(rss_target, safe='')}"
                                try:
                                    rss_headers = build_scraper_relay_headers(rss_target)
                                    res = await http_client.get(rss_relay_url, headers=rss_headers or None, timeout=10.0)
                                    record_relay_status(rss_target, res.status_code, relay_url=scope_relay_arg)
                                    if res.status_code in (402, 429):
                                        logger.warning(f"⛔ [{display_name}] 클라우드 RSS 릴레이 HTTP {res.status_code} 감지 ({relay_base}) -> 60분 회로 차단 발동")
                                        continue
                                    if res.status_code in (401, 403, 503):
                                        logger.warning(f"⚠️ [{display_name}] 클라우드 RSS 릴레이 인증/설정 오류 (HTTP {res.status_code}, {relay_base})")
                                    if res.status_code == 200 and "<item>" in res.text:
                                        rss_items = await sc.parse_list(res.text)
                                        if rss_items:
                                            logger.info(f"⚡ [{display_name}] 클라우드 RSS 릴레이로 {len(rss_items)}건 초고속 1-RTT 수집 완료 (0.5s)")
                                            for pit in rss_items:
                                                norm_u = normalize_url(pit["url"])
                                                if norm_u not in seen_page_urls:
                                                    seen_page_urls.add(norm_u)
                                                    pit["url"] = norm_u
                                                    pit["_page_no"] = 1
                                                    items.append(pit)
                                            break
                                except Exception as rss_err:
                                    logger.warning(f"⚠️ [{display_name}] 클라우드 RSS 수집 실패 ({relay_base}: {rss_err}), 다음 경로 폴백")

                        # 1-b. 뽐뿌 계열 RSS 릴레이 실패 시 직접 RSS / 모바일 목록 1회 경량 폴백
                        if not items and "ppomppu" in name and IS_CLOUD_ENV:
                            board_id = "ppomppu8" if name == "ali_ppomppu" else ("ppomppu4" if name == "ppomppu_overseas" else "ppomppu")
                            for fb_u in (
                                f"https://www.ppomppu.co.kr/rss.php?id={board_id}",
                                f"https://m.ppomppu.co.kr/new/bbs_list.php?id={board_id}",
                            ):
                                try:
                                    fb_html = await sc.fetch_html(fb_u) if "m.ppomppu" in fb_u else None
                                    if fb_html is None:
                                        r_fb = await http_client.get(
                                            fb_u,
                                            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/124.0.0.0"},
                                            timeout=6.0,
                                        )
                                        if r_fb.status_code == 200:
                                            fb_html = r_fb.text
                                    if fb_html:
                                        fb_items = await sc.parse_list(fb_html)
                                        if fb_items:
                                            logger.info(f"⚡ [{display_name}] 직접/모바일 폴백으로 {len(fb_items)}건 수집 성공 ({fb_u})")
                                            for pit in fb_items:
                                                norm_u = normalize_url(pit["url"])
                                                if norm_u not in seen_page_urls:
                                                    seen_page_urls.add(norm_u)
                                                    pit["url"] = norm_u
                                                    pit["_page_no"] = 1
                                                    items.append(pit)
                                            break
                                except Exception as fb_err:
                                    logger.debug(f"[{display_name}] 직접/모바일 폴백 실패 ({fb_u}): {fb_err}")

                        # 2. 일반 목록 페이지네이션 수집 (RSS로 수집되지 않았거나 타 커뮤니티인 경우)
                        if not items:
                            for page_no in range(1, max_pages + 1):
                                if page_no == 1:
                                    page_url = sc.list_url
                                elif "clien" in name:
                                    sep = "&" if "?" in sc.list_url else "?"
                                    page_url = f"{sc.list_url}{sep}po={page_no - 1}"
                                else:
                                    sep = "&" if "?" in sc.list_url else "?"
                                    page_url = f"{sc.list_url}{sep}page={page_no}"

                                page_items = await sc.run(page_url)
                                if not page_items and name == "clien" and page_no == 1:
                                    # 클리앙 릴레이 간헐적 0건(빈 응답/부분 HTML) 시 curl_cffi 직접 1회 재시도
                                    try:
                                        from curl_cffi.requests import AsyncSession
                                        async with AsyncSession(impersonate="chrome124", timeout=8.0) as _cl_sess:
                                            _cl_resp = await _cl_sess.get(page_url, headers=sc._get_headers())
                                            if _cl_resp.status_code == 200 and len(_cl_resp.text) > 500:
                                                page_items = await sc.parse_list(_cl_resp.text)
                                                if page_items:
                                                    logger.info(f"🔄 [{display_name}] 0건 재시도로 {len(page_items)}건 직접 복구 완료")
                                    except Exception as _cl_err:
                                        logger.debug(f"[{display_name}] 0건 직접 재시도 실패: {_cl_err}")
                                if not page_items:
                                    if name == "fmkorea" and getattr(sc, "_last_http_status", None) in (429, 430):
                                        applied_cd = record_fmkorea_430_cooldown()
                                        logger.warning(
                                            f"⏳ [{display_name}] HTTP {sc._last_http_status} 감지 -> {applied_cd // 60}분 지수 백오프 쿨다운 등록 후 중단"
                                        )
                                    break
                                if name == "fmkorea":
                                    clear_fmkorea_430_cooldown()

                                unseen_today_on_page = 0
                                today_on_page = 0
                                for pit in page_items:
                                    norm_u = normalize_url(pit["url"])
                                    if norm_u in seen_page_urls:
                                        continue
                                    seen_page_urls.add(norm_u)
                                    pit["url"] = norm_u
                                    pit["_page_no"] = page_no
                                    items.append(pit)
                                    posted_iso = pit.get("posted_at") or ""
                                    is_today = (not posted_iso) or (posted_iso >= today_start_utc_iso)
                                    if is_today:
                                        today_on_page += 1
                                        if (cache_pf, norm_u) not in _SEEN_DETAIL_CACHE:
                                            unseen_today_on_page += 1

                                if page_no >= 1 and (unseen_today_on_page == 0 or today_on_page == 0):
                                    break

                            for extra_url in getattr(sc, "extra_list_urls", []) or []:
                                try:
                                    extra_items = await sc.run(extra_url)
                                except Exception as extra_err:
                                    logger.warning(f"⚠️ [{display_name}] 보조 게시판 수집 실패 ({extra_url}: {extra_err})")
                                    continue
                                for pit in extra_items or []:
                                    norm_u = normalize_url(pit["url"])
                                    if norm_u in seen_page_urls:
                                        continue
                                    seen_page_urls.add(norm_u)
                                    pit["url"] = norm_u
                                    pit["_page_no"] = 1
                                    items.append(pit)

                        # 2.4 뽐뿌(국내) 전 경로 403 차단 시 jsmon 브릿지로 무중단 대체 수집
                        if not items and name == "ppomppu" and enrichment_map:
                            for e_url, ext in enrichment_map.items():
                                if "ppomppu.co.kr" in e_url and "id=ppomppu&" in e_url and ext.get("title"):
                                    if e_url in seen_page_urls:
                                        continue
                                    seen_page_urls.add(e_url)
                                    items.append({
                                        "category": None,
                                        "title": ext["title"],
                                        "url": e_url,
                                        "price": int(ext.get("price") or 0),
                                        "currency": ext.get("currency") or "KRW",
                                        "shop_name": ext.get("shop_name") or "",
                                        "image_url": ext.get("image_url") or "",
                                        "ecommerce_link": ext.get("ecommerce_link") or "",
                                        "is_closed": bool(ext.get("is_closed", False)),
                                        "shipping_fee": ext.get("shipping_fee") or "",
                                        "is_super_hotdeal": bool(ext.get("is_super_hotdeal", False)),
                                        "posted_at": ext.get("posted_at") or "",
                                        "view_count": int(ext.get("view_count") or 0),
                                        "like_count": int(ext.get("like_count") or 0),
                                        "comment_count": int(ext.get("comment_count") or 0),
                                        "content_html": ext.get("content_html") or "",
                                        "_from_bridge": True,
                                        "_page_no": 1,
                                    })
                            if items:
                                logger.info(f"⚡ [{display_name}] 403 차단으로 jsmon 브릿지에서 {len(items)}건 무중단 대체 수집 완료")

                        # 2.5 외부 브릿지(jsmon) 보강 데이터 즉시 병합
                        for pit in items:
                            norm_u = normalize_url(pit["url"])
                            ext = enrichment_map.get(norm_u)
                            if ext:
                                if ext.get("ecommerce_link") and not pit.get("ecommerce_link"):
                                    pit["ecommerce_link"] = ext["ecommerce_link"]
                                if ext.get("image_url") and not pit.get("image_url"):
                                    pit["image_url"] = ext["image_url"]
                                if ext.get("shop_name") and not pit.get("shop_name"):
                                    pit["shop_name"] = ext["shop_name"]
                                if ext.get("content_html") and (not pit.get("content_html") or len(pit.get("content_html", "")) < 40):
                                    pit["content_html"] = ext["content_html"]
                                if ext.get("is_closed"):
                                    pit["is_closed"] = True
                                if ext.get("is_super_hotdeal"):
                                    pit["is_super_hotdeal"] = True
                                if int(ext.get("like_count") or 0) > int(pit.get("like_count") or 0):
                                    pit["like_count"] = int(ext["like_count"])
                                if int(ext.get("view_count") or 0) > int(pit.get("view_count") or 0):
                                    pit["view_count"] = int(ext["view_count"])
                                if int(ext.get("comment_count") or 0) > int(pit.get("comment_count") or 0):
                                    pit["comment_count"] = int(ext["comment_count"])

                        # 2.55 캐시된 기존 딜 중 브릿지(jsmon)에서 종료로 전환된 항목 즉시 마감 전파
                        for (c_pf, c_url), c_val in list(_SEEN_DETAIL_CACHE.items()):
                            if c_pf != cache_pf or c_val.get("is_closed") or not c_val.get("title"):
                                continue
                            ext_c = enrichment_map.get(c_url)
                            if ext_c and ext_c.get("is_closed") and c_url not in seen_page_urls:
                                seen_page_urls.add(c_url)
                                items.append({
                                    "title": c_val["title"],
                                    "url": c_url,
                                    "price": int(c_val.get("price") or 0),
                                    "currency": c_val.get("currency") or "KRW",
                                    "content_html": c_val.get("content_html") or "",
                                    "ecommerce_link": c_val.get("ecommerce_link") or "",
                                    "image_url": c_val.get("image_url") or "",
                                    "shipping_fee": c_val.get("shipping_fee") or "",
                                    "is_closed": True,
                                    "is_super_hotdeal": bool(c_val.get("is_super_hotdeal", False)),
                                    "like_count": int(c_val.get("like_count") or 0),
                                    "view_count": int(c_val.get("view_count") or 1500),
                                    "comment_count": int(c_val.get("comment_count") or 0),
                                    "_from_bridge": True,
                                    "_page_no": 1,
                                })

                        # 2.6 [게시글 삭제(Post Vanished) 감지 - 이상치 배제 ID 구간 + 원글 실물 검증 이중 가드]:
                        # 상단 공동구매/끌올글의 과거 ID 이상치를 제외한 최신 밀집 구간(floor_id~ceil_id)에서 빠진
                        # 후보에 대해, 반드시 원글 상세 조회로 실제 삭제(404/삭제 안내/종료)가 확인된 건만 마감 처리합니다.
                        page_board_ids: dict[str, list[int]] = {}
                        for p_u in seen_page_urls:
                            b_key, p_id = _extract_board_and_post_id(p_u)
                            if b_key and p_id > 0:
                                page_board_ids.setdefault(b_key, []).append(p_id)

                        vanished_candidates = _find_vanished_post_candidates(
                            page_board_ids,
                            seen_page_urls,
                            _SEEN_DETAIL_CACHE,
                            cache_pf,
                            is_cloud_env=IS_CLOUD_ENV,
                            max_candidates=8,
                        )
                        for c_url, c_val, id_range_str, cp_id in vanished_candidates:
                            if IS_CLOUD_ENV and is_relay_blocked(c_url)[0]:
                                continue
                            try:
                                det_check = await sc.get_detail(c_url, c_val.get("title", ""))
                            except Exception:
                                det_check = {}
                            last_status = getattr(sc, "_last_http_status", None)
                            if last_status in (429, 430):
                                logger.info(f"⏳ [{display_name}] 삭제 후보 검증 중 레이트리밋({last_status}) 감지 -> 나머지 후보 마감 보류")
                                break
                            confirmed_closed = (
                                (isinstance(det_check, dict) and bool(det_check.get("is_closed")))
                                or last_status == 404
                            )
                            if confirmed_closed:
                                logger.info(f"🗑️ [{display_name}] 범위({id_range_str}) 내 게시글 삭제/종료 실물 확인(ID={cp_id}) -> 자동 마감 처리: {c_val.get('title')} ({c_url})")
                                items.append({
                                    "title": c_val["title"],
                                    "url": c_url,
                                    "price": int(c_val.get("price") or 0),
                                    "currency": c_val.get("currency") or "KRW",
                                    "content_html": c_val.get("content_html") or "",
                                    "ecommerce_link": c_val.get("ecommerce_link") or "",
                                    "image_url": c_val.get("image_url") or "",
                                    "shipping_fee": c_val.get("shipping_fee") or "",
                                    "is_closed": True,
                                    "is_super_hotdeal": bool(c_val.get("is_super_hotdeal", False)),
                                    "like_count": int(c_val.get("like_count") or 0),
                                    "view_count": int(c_val.get("view_count") or 1500),
                                    "comment_count": int(c_val.get("comment_count") or 0),
                                    "_page_no": 1,
                                })
                            else:
                                logger.debug(f"🛡️ [{display_name}] 범위({id_range_str}) 내 미노출(ID={cp_id})이나 원글 생존/조회불가로 마감 보류: {c_url}")

                        enriched = []
                        skipped_count = 0
                        items_needing_detail = []

                        for item in items:
                            item_url = normalize_url(item["url"])
                            item["url"] = item_url
                            item_page_no = item.pop("_page_no", 1)
                            cache_key = (cache_pf, item_url)

                            if cache_key in _SEEN_DETAIL_CACHE:
                                cached_detail = _SEEN_DETAIL_CACHE[cache_key]
                                new_closed = bool(item.get("is_closed", False))
                                old_closed = bool(cached_detail.get("is_closed", False))
                                new_hot = bool(item.get("is_super_hotdeal", False))
                                old_hot = bool(cached_detail.get("is_super_hotdeal", False))
                                new_likes = int(item.get("like_count") or 0)
                                old_likes = int(cached_detail.get("like_count") or 0)
                                new_ecom = item.get("ecommerce_link") or ""
                                old_ecom = cached_detail.get("ecommerce_link") or ""

                                # 1) 마감 상태 변경(False->True), 2) 포텐/인기 핫딜 승격(False->True),
                                # 3) 추천수 유의미 증가(+3 이상 또는 8개 돌파), 4) 신규 쇼핑몰 직접 링크 확보 시에만
                                # 상세 페이지 재요청(0-RTT) 없이 캐시된 본문과 합쳐 서버로 차등 업데이트 전송!
                                from backend.core.url_utils import is_search_or_community_url

                                is_old_ecom_empty_or_search = (
                                    not old_ecom
                                    or is_search_or_community_url(old_ecom)
                                )
                                is_new_ecom_valid_direct = bool(new_ecom) and not is_search_or_community_url(new_ecom)

                                cached_img_str = str(cached_detail.get("image_url") or "").strip()
                                item_img_str = str(item.get("image_url") or "").strip()
                                is_missing_cached_img = not (cached_img_str or item_img_str)
                                is_upgraded_from_lowres_img = (
                                    _is_low_quality_image_url(cached_img_str)
                                    and bool(item_img_str)
                                    and not _is_low_quality_image_url(item_img_str)
                                )
                                cached_html_str = str(cached_detail.get("content_html") or "").strip()
                                cached_title_str = str(cached_detail.get("title") or "").strip()
                                is_truncated_ppomppu = (
                                    "ppomppu.co.kr" in item_url
                                    and (
                                        not cached_html_str
                                        or len(cached_html_str) < 150
                                        or cached_html_str.startswith("<p>...")
                                        or cached_html_str.endswith("...</p>")
                                        or cached_html_str.endswith("...")
                                        or "뽐뿌 - 사람이 좋아 함께하는 곳" in cached_html_str
                                    )
                                )
                                is_truncated_title_cache = (
                                    ("ruliweb.com" in item_url)
                                    and bool(re.search(r"(?:\.{2,}|…)\s*$", cached_title_str))
                                )
                                is_fmkorea_lowres_cache = False  # 에펨코리아는 목록 전용 수집으로 상세 재요청 비활성화
                                is_short_ruli_cool_cache = (
                                    ("ruliweb.com" in item_url or "coolenjoy.net" in item_url)
                                    and (
                                        len(cached_html_str) < 100
                                        or "출처: 쿨엔조이" in cached_html_str
                                        or (
                                            "coolenjoy.net" in item_url
                                            and not cached_img_str
                                            and is_old_ecom_empty_or_search
                                        )
                                    )
                                )
                                is_short_quasarzone_cache = (
                                    "quasarzone.com" in item_url
                                    and (
                                        len(cached_html_str) < 150
                                        or not cached_img_str
                                        or is_old_ecom_empty_or_search
                                    )
                                )
                                is_truncated_on_local = (
                                    (not IS_CLOUD_ENV)
                                    and name != "fmkorea"
                                    and (
                                        cached_title_str.endswith("...")
                                        or "<p>출처:" in cached_html_str
                                        or is_truncated_ppomppu
                                        or is_fmkorea_lowres_cache
                                        or is_short_ruli_cool_cache
                                        or is_short_quasarzone_cache
                                    )
                                )
                                retry_count = int(cached_detail.get("detail_retry_count") or 0)
                                last_attempt_ts = float(cached_detail.get("detail_last_attempt_ts") or 0.0)
                                max_retry_cap = 3 if "quasarzone.com" in item_url else 2
                                can_retry_truncated = (
                                    name != "fmkorea"
                                    and retry_count < max_retry_cap
                                    and (time.time() - last_attempt_ts) >= 1800
                                    and ((not IS_CLOUD_ENV) or (not is_relay_blocked(item_url)[0]))
                                )
                                if (is_truncated_ppomppu or is_truncated_on_local or is_truncated_title_cache) and can_retry_truncated:
                                    cached_detail["detail_retry_count"] = retry_count + 1
                                    cached_detail["detail_last_attempt_ts"] = int(time.time())
                                    item["_detail_retry_count"] = cached_detail["detail_retry_count"]
                                    item["_detail_last_attempt_ts"] = cached_detail["detail_last_attempt_ts"]
                                    items_needing_detail.append(item)
                                    continue

                                is_fmkorea_carryover_missing_ecom = (
                                    name == "fmkorea"
                                    and (not IS_CLOUD_ENV)
                                    and item_page_no == 1
                                    and (not new_closed)
                                    and (not old_closed)
                                    and is_old_ecom_empty_or_search
                                    and (not is_new_ecom_valid_direct)
                                    and retry_count < 1
                                )
                                if is_fmkorea_carryover_missing_ecom:
                                    cached_title_co = str(cached_detail.get("title") or "").strip()
                                    if cached_title_co and not str(item.get("title") or "").strip():
                                        item["title"] = cached_title_co
                                    if int(item.get("price") or 0) <= 0 and int(cached_detail.get("price") or 0) > 0:
                                        item["price"] = int(cached_detail["price"])
                                        if cached_detail.get("currency"):
                                            item["currency"] = cached_detail["currency"]
                                    if not item.get("shipping_fee") and cached_detail.get("shipping_fee"):
                                        item["shipping_fee"] = cached_detail["shipping_fee"]
                                    item["_is_fmkorea_carryover"] = True
                                    items_needing_detail.append(item)
                                    continue
                                status_changed = (
                                    (new_closed and not old_closed)
                                    or (new_hot and not old_hot)
                                    or (new_likes >= 8 and old_likes < 8)
                                    or (new_likes - old_likes >= 3)
                                    or (is_new_ecom_valid_direct and is_old_ecom_empty_or_search)
                                    or is_missing_cached_img
                                    or is_upgraded_from_lowres_img
                                )
                                if not status_changed:
                                    skipped_count += 1
                                    continue

                                cached_title = str(cached_detail.get("title") or "").strip()
                                cur_item_title = str(item.get("title") or "").strip()
                                title_restored_from_cache = False
                                if cached_title and (
                                    not cur_item_title
                                    or (
                                        bool(re.search(r"(?:\.{2,}|…)\s*$", cur_item_title))
                                        and (not re.search(r"(?:\.{2,}|…)\s*$", cached_title) or len(cached_title) > len(cur_item_title))
                                    )
                                ):
                                    item["title"] = cached_title
                                    title_restored_from_cache = True

                                cached_price = int(cached_detail.get("price") or 0)
                                if cached_price > 0 and (int(item.get("price") or 0) <= 0 or title_restored_from_cache):
                                    item["price"] = cached_price
                                    if cached_detail.get("currency"):
                                        item["currency"] = cached_detail["currency"]

                                for k in ("content_html", "shipping_fee", "options_data", "has_options"):
                                    v = cached_detail.get(k)
                                    if v and not item.get(k):
                                        item[k] = v
                                cached_img_val = cached_detail.get("image_url") or ""
                                if cached_img_val and (
                                    not item.get("image_url")
                                    or (_is_low_quality_image_url(item.get("image_url")) and not _is_low_quality_image_url(cached_img_val))
                                ):
                                    item["image_url"] = cached_img_val

                                if not item.get("image_url") or _is_low_quality_image_url(item.get("image_url")):
                                    try:
                                        img_fb = await sc.fetch_og_image(item.get("ecommerce_link", ""), item.get("title", ""))
                                        if img_fb and not _is_low_quality_image_url(img_fb):
                                            item["image_url"] = img_fb
                                            cached_detail["image_url"] = img_fb
                                    except Exception:
                                        pass

                                # 직링크 캐시 갱신 및 오염 방지 (검색 링크/커뮤니티 링크 역복사 차단)
                                if is_new_ecom_valid_direct:
                                    item["ecommerce_link"] = new_ecom
                                    cached_detail["ecommerce_link"] = new_ecom
                                elif not item.get("ecommerce_link") and not is_search_or_community_url(old_ecom):
                                    item["ecommerce_link"] = old_ecom
                                elif is_search_or_community_url(item.get("ecommerce_link", "")):
                                    item["ecommerce_link"] = ""

                                cached_detail["is_closed"] = new_closed
                                cached_detail["is_super_hotdeal"] = new_hot or old_hot or (new_likes >= 8)
                                cached_detail["like_count"] = max(new_likes, old_likes)
                                enriched.append(item)
                                continue

                            # 신규 게시글 상세 필요 여부 판별
                            # 외부 브릿지(Telegram/jsmon 등)에서 이미 완전한 본문과 이미지를 확보한 경우에만 상세 페칭 스킵
                            is_qz_complete = (
                                "quasarzone.com" in item_url
                                and bool(item.get("content_html"))
                                and (
                                    IS_CLOUD_ENV
                                    or (
                                        len(str(item.get("content_html") or "")) >= 150
                                        and bool(item.get("image_url"))
                                    )
                                )
                            )
                            is_bridge_item = (
                                bool(item.pop("_from_bridge", False))
                                or "bridge_id=" in item_url
                                or is_qz_complete
                                or ("fmkorea.com" in item_url and item.get("content_html"))
                            )
                            if is_bridge_item:
                                need_detail = False
                                if not item.get("image_url"):
                                    try:
                                        img_fb = await sc.fetch_og_image(item.get("ecommerce_link", ""), item.get("title", ""))
                                        if img_fb:
                                            item["image_url"] = img_fb
                                    except Exception:
                                        pass
                            else:
                                is_ppomppu = "ppomppu.co.kr" in item_url
                                content_txt = item.get("content_html") or ""
                                # 뽐뿌 계열(ppomppu, ali_ppomppu, ppomppu_overseas)은 클라우드 환경에서도
                                # Vercel 서울 릴레이(/api/scraper-relay)를 통해 온전한 상세 본문(150자 이상),
                                # 직링크(ecommerce_link), 옵션 데이터를 정상 수집해야 합니다.
                                # RSS 피드로 가져온 80~100자 요약문은 본문으로 인정하지 않고 get_detail()을 호출합니다.
                                has_full_content = bool(content_txt) and len(content_txt) >= 150
                                from backend.core.url_utils import is_search_or_community_url
                                has_direct_ecom = bool(item.get("ecommerce_link")) and not is_search_or_community_url(item.get("ecommerce_link", ""))

                                if is_ppomppu:
                                    need_detail = (item_page_no == 1) or (not has_full_content) or (not has_direct_ecom) or (not item.get("image_url"))
                                else:
                                    has_hd_img = bool(item.get("image_url")) and not _is_low_quality_image_url(item.get("image_url"))
                                    need_detail = (item_page_no == 1) or (not has_hd_img) or (not content_txt) or ("<p>출처:" in content_txt)
                                    if content_txt and ("<p>출처:" not in content_txt) and has_hd_img:
                                        need_detail = False

                            # 다중 상품/모음전 패턴 게시글 감지 (모음, 골라담기, 외 \d+, 공구, 총정리, \d+종 등)
                            # 모음전의 경우 본문 내부의 [상품이미지: URL] 및 번호별 옵션을 온전히 수집하기 위해 상세 페칭 강제 활성화
                            item_title = item.get("title", "") or ""
                            is_multi_title = bool(
                                re.search(r'(?:외\s*\d+|골라담기|모음|선택|공구|총정리|\d+\s*종|다양|특가\s*모음)', item_title)
                                or (re.search(r'/[^/]+(?:원|만|\$|달러)', item_title) and re.search(r'(?:원|만|\$|달러).*/', item_title))
                            )
                            if is_multi_title or item_title.strip().endswith("..."):
                                need_detail = True

                            if name == "fmkorea" or "fmkorea.com" in item_url:
                                # 클라우드(해외 IP)에서는 상세 0회, KR 워커에서는 미마감 & 직링크 미확보 신규 글만 소량 상세 조회
                                need_detail = (
                                    (not IS_CLOUD_ENV)
                                    and (not is_bridge_item)
                                    and (not bool(item.get("is_closed")))
                                    and (not has_direct_ecom)
                                )

                            if need_detail:
                                items_needing_detail.append(item)
                            else:
                                enriched.append(item)

                        # 3. 비동기 병렬 상세 페칭 (진짜 신규 최우선 + 펨코 6건 상한 및 이월 1회 보강)
                        if items_needing_detail:
                            items_needing_detail.sort(
                                key=lambda it: (
                                    1 if it.get("_is_fmkorea_carryover") else 0,
                                    0 if ("ppomppu.co.kr" in (it.get("url") or "") and not it.get("image_url")) else 1,
                                )
                            )
                            target_details = (
                                ([] if IS_CLOUD_ENV else items_needing_detail[:FMKOREA_DETAIL_MAX_PER_CYCLE])
                                if name == "fmkorea"
                                else (items_needing_detail[:15] if IS_CLOUD_ENV else items_needing_detail)
                            )
                            detail_sem = asyncio.Semaphore(1 if name == "fmkorea" else (3 if IS_CLOUD_ENV else 5))
                            fm_rate_limited = False

                            async def fetch_one_detail(it):
                                nonlocal fm_rate_limited
                                is_carryover = bool(it.pop("_is_fmkorea_carryover", False))
                                if fm_rate_limited and name == "fmkorea":
                                    return None if is_carryover else it
                                async with detail_sem:
                                    if fm_rate_limited and name == "fmkorea":
                                        return None if is_carryover else it
                                    if name == "fmkorea" and not os.environ.get("PYTEST_CURRENT_TEST"):
                                        await asyncio.sleep(random.uniform(10.0, 18.0))
                                    try:
                                        det = await sc.get_detail(it["url"], it.get("title", ""))
                                        if isinstance(det, dict) and (det.get("_skip_secret") or det.get("_skip_ad")):
                                            skip_reason = "비밀글" if det.get("_skip_secret") else "광고글"
                                            logger.info(
                                                f"⏭️ [{display_name}] 상세 {skip_reason} 감지 -> 업로드/캐시 제외: {it.get('title', '')} ({it['url']})"
                                            )
                                            return None
                                        fm_status = getattr(sc, "_last_http_status", None)
                                        if name == "fmkorea" and fm_status in (429, 430):
                                            fm_rate_limited = True
                                            applied_cd = record_fmkorea_430_cooldown()
                                            logger.warning(
                                                f"⏳ [{display_name}] 상세 조회 중 HTTP {fm_status} 감지 -> {applied_cd // 60}분 지수 백오프 쿨다운 등록 후 중단"
                                            )
                                            return None if is_carryover else it
                                        if name == "fmkorea":
                                            prev_c = _SEEN_DETAIL_CACHE.get((cache_pf, it["url"]), {})
                                            next_cnt = int(prev_c.get("detail_retry_count") or 0) + 1
                                            now_ts_fm = int(time.time())
                                            it["_detail_retry_count"] = next_cnt
                                            it["_detail_last_attempt_ts"] = now_ts_fm
                                            if prev_c:
                                                prev_c["detail_retry_count"] = next_cnt
                                                prev_c["detail_last_attempt_ts"] = now_ts_fm
                                        if det:
                                            for k, v in det.items():
                                                if k == "price" and (not v or v == 0) and it.get("price", 0) > 0:
                                                    continue
                                                if k == "currency" and (not det.get("price") or det.get("price") == 0) and it.get("currency"):
                                                    continue
                                                if k == "image_url" and _is_low_quality_image_url(v) and it.get("image_url") and not _is_low_quality_image_url(it.get("image_url")):
                                                    continue
                                                if v is not None and v != "":
                                                    it[k] = v
                                            # 멀티 옵션 추출 (본문 및 타이틀 기반 정밀 옵션 추출)
                                            try:
                                                from backend.services.aggregator_service import extract_structured_multi_options
                                                opts = extract_structured_multi_options(
                                                    raw_title=it.get("title", ""),
                                                    content_html=it.get("content_html", ""),
                                                    default_currency=it.get("currency") or "KRW",
                                                    default_url=it.get("ecommerce_link") or ""
                                                )
                                                if opts and len(opts) >= 2:
                                                    it["options_data"] = opts
                                                    it["has_options"] = True
                                            except Exception:
                                                pass
                                        if not it.get("image_url") or _is_low_quality_image_url(it.get("image_url")):
                                            try:
                                                img_fb = await sc.fetch_og_image(it.get("ecommerce_link", ""), it.get("title", ""))
                                                if img_fb and not _is_low_quality_image_url(img_fb):
                                                    it["image_url"] = img_fb
                                            except Exception:
                                                pass
                                        # 뽐뿌 상세 재시도 백오프/상한 메타 기록 (차회 크론 영구 폭주 방지)
                                        if "ppomppu.co.kr" in (it.get("url") or ""):
                                            cur_html = str(it.get("content_html") or "").strip()
                                            if len(cur_html) >= 150 and not cur_html.endswith("..."):
                                                it["_detail_retry_count"] = 0
                                                it["_detail_last_attempt_ts"] = 0
                                            elif "_detail_retry_count" not in it:
                                                prev_c = _SEEN_DETAIL_CACHE.get((cache_pf, it["url"]), {})
                                                next_cnt = int(prev_c.get("detail_retry_count") or 0) + 1
                                                now_ts = int(time.time())
                                                it["_detail_retry_count"] = next_cnt
                                                it["_detail_last_attempt_ts"] = now_ts
                                                if prev_c:
                                                    prev_c["detail_retry_count"] = next_cnt
                                                    prev_c["detail_last_attempt_ts"] = now_ts
                                    except Exception as de:
                                        logger.warning(f"[{display_name}] detail warning: {de}")
                                return it

                            detail_results = await asyncio.gather(*[fetch_one_detail(it) for it in target_details], return_exceptions=True)
                            for r in detail_results:
                                if isinstance(r, dict):
                                    enriched.append(r)
                            overflow_items = [
                                it for it in items_needing_detail[len(target_details):]
                                if not it.pop("_is_fmkorea_carryover", False)
                            ]
                            if overflow_items:
                                async def fill_overflow_image(it):
                                    if not it.get("image_url") or _is_low_quality_image_url(it.get("image_url")):
                                        async with detail_sem:
                                            try:
                                                img_fb = await sc.fetch_og_image(it.get("ecommerce_link", ""), it.get("title", ""))
                                                if img_fb and not _is_low_quality_image_url(img_fb):
                                                    it["image_url"] = img_fb
                                            except Exception:
                                                pass
                                    return it

                                overflow_results = await asyncio.gather(*[fill_overflow_image(it) for it in overflow_items], return_exceptions=True)
                                for r in overflow_results:
                                    if isinstance(r, dict):
                                        enriched.append(r)

                        # 4. 내용 및 메타데이터 정규화, 캐시 등록
                        final_enriched = []
                        transient_retry_meta = {}
                        for item in enriched:
                            item.pop("_is_fmkorea_carryover", None)
                            cache_key = (cache_pf, item["url"])
                            if "_detail_retry_count" in item or "_detail_last_attempt_ts" in item:
                                transient_retry_meta[cache_key] = (
                                    int(item.pop("_detail_retry_count", 0) or 0),
                                    int(item.pop("_detail_last_attempt_ts", 0) or 0),
                                )
                            if not item.get("content_html"):
                                shop_txt = item.get("shop_name") or display_name
                                ship_txt = item.get("shipping_fee") or ""
                                has_valid_preview_img = bool(item.get("image_url")) and not _is_low_quality_image_url(item.get("image_url"))
                                img_tag = f'<p><img src="{item["image_url"]}" alt="thumbnail" /></p>' if has_valid_preview_img else ""
                                item["content_html"] = f"{img_tag}<p><strong>{item.get('title', '')}</strong></p><p>출처: {shop_txt} {ship_txt}</p>"

                            item["title"] = item.get("title") or ""
                            item["view_count"] = max(int(item.get("view_count") or 0), 1500)
                            final_enriched.append(item)

                        if skipped_count > 0 and not final_enriched:
                            logger.info(f"⏭️ [{display_name}] 신규/상태변경 게시글 없음 (기존 캐시 {skipped_count}건 전체 스킵)")

                        # 5. 클라우드 서버 전송 (전송 성공 시에만 로컬 캐시에 기록하여 서버 재시작/일시 장애 시 유실 원천 차단)
                        if final_enriched:
                            chunk_size = 5
                            total_processed = 0
                            feeder_token = os.getenv("FEEDER_API_TOKEN", "").strip()
                            feeder_headers = {"X-Feeder-Token": feeder_token} if feeder_token else {}
                            for idx in range(0, len(final_enriched), chunk_size):
                                chunk = final_enriched[idx:idx + chunk_size]
                                for attempt in range(2):
                                    try:
                                        res = await http_client.post(
                                            CLOUD_API,
                                            json={
                                                "community_name": name,
                                                "display_name": display_name,
                                                "base_url": base_url,
                                                "deals": chunk,
                                            },
                                            headers=feeder_headers or None,
                                        )
                                        if res.status_code == 200:
                                            total_processed += res.json().get("processed", len(chunk))
                                            for ch_item in chunk:
                                                ch_key = (cache_pf, ch_item["url"])
                                                prev_meta = _SEEN_DETAIL_CACHE.get(ch_key, {})
                                                retry_meta = transient_retry_meta.get(ch_key)
                                                d_retry_cnt = (
                                                    retry_meta[0]
                                                    if retry_meta is not None
                                                    else int(prev_meta.get("detail_retry_count") or 0)
                                                )
                                                d_last_ts = (
                                                    retry_meta[1]
                                                    if retry_meta is not None
                                                    else int(prev_meta.get("detail_last_attempt_ts") or 0)
                                                )
                                                _SEEN_DETAIL_CACHE[ch_key] = {
                                                    "title": ch_item["title"],
                                                    "price": int(ch_item.get("price") or 0),
                                                    "currency": ch_item.get("currency") or "KRW",
                                                    "content_html": ch_item.get("content_html") or "",
                                                    "ecommerce_link": ch_item.get("ecommerce_link") or "",
                                                    "image_url": ch_item.get("image_url") or "",
                                                    "shipping_fee": ch_item.get("shipping_fee") or "",
                                                    "is_closed": bool(ch_item.get("is_closed", False)),
                                                    "is_super_hotdeal": bool(ch_item.get("is_super_hotdeal", False)),
                                                    "like_count": int(ch_item.get("like_count") or 0),
                                                    "view_count": int(ch_item.get("view_count") or 1500),
                                                    "comment_count": int(ch_item.get("comment_count") or 0),
                                                    "created_at": ch_item.get("posted_at") or now_utc.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                                    "options_data": ch_item.get("options_data"),
                                                    "has_options": bool(ch_item.get("has_options", False)),
                                                    "detail_retry_count": d_retry_cnt,
                                                    "detail_last_attempt_ts": d_last_ts,
                                                }
                                            break
                                    except Exception:
                                        pass
                                    await asyncio.sleep(0.5 if IS_CLOUD_ENV else 1.5)
                            logger.info(f"✅ [{display_name}] 클라우드 서버 전송 완료 (신규/상태갱신 {len(final_enriched)}건 중 {total_processed}건 반영)")
                        else:
                            await _send_feeder_heartbeat(
                                http_client,
                                name,
                                display_name,
                                "OK_EMPTY" if (items or skipped_count > 0) else "BLOCKED",
                                fetched_count=len(items),
                                inserted_count=0,
                            )
                except Exception as e:
                    logger.error(f"❌ [{display_name}] 수집/전송 오류: {e}")
                    await _send_feeder_heartbeat(
                        http_client,
                        name,
                        display_name,
                        "ERROR",
                        fetched_count=0,
                        inserted_count=0,
                        error_detail=str(e),
                    )

        # 10개 커뮤니티 타겟을 asyncio.Semaphore(4) 기반 asyncio.gather 병렬 수집
        await asyncio.gather(*[process_single_target(t) for t in targets], return_exceptions=True)
        _save_local_seen_cache()
        _rotate_cron_log_if_needed()


async def main():
    import time
    one_shot = "--one-shot" in sys.argv
    max_duration_sec = 0.0
    for idx, arg in enumerate(sys.argv):
        if arg == "--max-duration-minutes" and idx + 1 < len(sys.argv):
            try:
                max_duration_sec = float(sys.argv[idx + 1]) * 60.0
            except ValueError:
                pass
        elif arg.startswith("--max-duration-minutes="):
            try:
                max_duration_sec = float(arg.split("=", 1)[1]) * 60.0
            except ValueError:
                pass

    start_ts = time.monotonic()
    cycle_no = 0
    try:
        while True:
            cycle_no += 1
            await scrape_and_push_once()
            if one_shot:
                break
            if max_duration_sec > 0 and (time.monotonic() - start_ts) >= max_duration_sec:
                logger.info(f"⏰ 지정된 실행 시간({max_duration_sec / 60:.0f}분, 총 {cycle_no}회 사이클)이 완료되어 안전하게 자동 종료합니다.")
                break
            await asyncio.sleep(60)
    finally:
        _rotate_cron_log_if_needed()


if __name__ == "__main__":
    asyncio.run(main())
