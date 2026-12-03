# -*- coding: utf-8 -*-
"""
노트북(한국 가정/유선 랜 IP)용 상시 보조 워커:
1. IS_CLOUD=false 모드로 cloud_feeder.scrape_and_push_once() 주기 실행 (한국 IP 직접 크롤링 + 실시간 종료 감지)
2. 3사이클마다 GCP 최신 딜 중 이미지가 누락/저화질(small_)인 딜을 한국 IP로 OG 이미지 업그레이드 후 ingest-batch 전송
3. 외부 포트 오픈(ngrok 등) 없이 outbound HTTPS(34.59.208.14.sslip.io)로만 안전하게 통신
"""

import asyncio
import logging
from logging.handlers import RotatingFileHandler
import os
import sys
import time
import urllib.parse
from typing import List, Optional

import httpx
from dotenv import load_dotenv

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
_BACKEND_DIR = os.path.dirname(_SCRIPT_DIR)
_PROJECT_ROOT = os.path.dirname(_BACKEND_DIR)
for _p in (_PROJECT_ROOT, _BACKEND_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

for _env_name in (
    os.path.join(_PROJECT_ROOT, ".env.laptop"),
    os.path.join(_BACKEND_DIR, ".env.laptop"),
    os.path.join(_PROJECT_ROOT, ".env"),
    os.path.join(_BACKEND_DIR, ".env"),
):
    if os.path.exists(_env_name):
        load_dotenv(_env_name, override=False)

# 한국 가정 IP 직접 접속 모드 강제
os.environ["IS_CLOUD"] = "false"
os.environ.setdefault("CLOUD_API_URL", "https://34.59.208.14.sslip.io/api/community/ingest-batch")
os.environ.setdefault("CLOUD_DEALS_API_URL", "https://34.59.208.14.sslip.io/api/community/hot-deals")

for _stream in (sys.stdout, sys.stderr):
    if _stream and hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

_LOG_FILE = (os.environ.get("LAPTOP_LOG_FILE") or "").strip() or os.path.join(
    _PROJECT_ROOT, "logs", "laptop_kr_worker.log"
)
os.makedirs(os.path.dirname(os.path.abspath(_LOG_FILE)), exist_ok=True)

_log_handlers: list[logging.Handler] = [
    RotatingFileHandler(_LOG_FILE, maxBytes=3 * 1024 * 1024, backupCount=2, encoding="utf-8")
]
if sys.stdout is not None:
    _log_handlers.append(logging.StreamHandler(sys.stdout))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [KR-Laptop-Worker] [%(levelname)s] %(message)s",
    handlers=_log_handlers,
)
logger = logging.getLogger("LaptopKrWorker")

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


from backend.scrapers.base_scraper import AsyncBaseScraper


class _LaptopOgScraper(AsyncBaseScraper):
    """노트북 한국 IP 환경에서 쇼핑몰 og:image만 추출하기 위한 경량 AsyncBaseScraper."""

    async def parse_list(self, html: str) -> List[dict]:
        return []

    async def get_detail(self, url: str) -> Optional[dict]:
        return None


_LOW_QUALITY_IMG_TOKENS = (
    "small_",
    "_70x50",
    "filesn/cache/thumb",
    "filesn/",
    "crop.webp",
    "thumb.php",
    "_thumb",
    "thumb/",
    "_120x90",
    "_150x150",
    "noimg",
    "no_image",
    "placeholder",
)


def _is_low_quality_or_missing_image(img_url: str | None) -> bool:
    u = (img_url or "").strip().lower()
    if not u:
        return True
    return any(tok in u for tok in _LOW_QUALITY_IMG_TOKENS)


def _resolve_community_name(site_name: str, post_url: str) -> str:
    """hot-deals 응답의 site_name/post_url에서 정확한 community_name 키를 복원."""
    url_low = (post_url or "").strip().lower()
    site_low = (site_name or "").strip().lower()

    if "fmkorea.com" in url_low or "에펨" in site_low or "펨코" in site_low:
        return "fmkorea"
    if "ruliweb.com" in url_low or "루리웹" in site_low:
        return "ruliweb"
    if "quasarzone.com" in url_low or "퀘이사" in site_low:
        return "quasarzone"
    if "clien.net" in url_low or "클리앙" in site_low:
        return "clien"
    if "bbasak.com" in url_low or "빠삭" in site_low:
        if "bo_table=bbasak2" in url_low or "해외" in site_low:
            return "bbasak_overseas"
        if "bo_table=bbasak3" in url_low or "육아" in site_low:
            return "bbasak_parenting"
        return "bbasak_domestic"
    if "dealbada.com" in url_low or "딜바다" in site_low:
        return "dealbada"
    if "eomisae.co.kr" in url_low or "어미새" in site_low:
        return "eomisae"
    if "coolenjoy.net" in url_low or "쿨엔조이" in site_low:
        return "coolenjoy"
    if "arca.live" in url_low or "아카" in site_low:
        return "arcalive"
    if "ppomppu.co.kr" in url_low or "뽐뿌" in site_low or "알리" in site_low:
        if "id=ppomppu8" in url_low or "알리" in site_low:
            return "ali_ppomppu"
        if "id=ppomppu4" in url_low or "해외뽐뿌" in site_low:
            return "ppomppu_overseas"
        return "ppomppu"
    return "ppomppu"


async def _upgrade_missing_images_kr_ip(max_deals: int = 12) -> int:
    """해외 GCP IP에서 차단된 쇼핑몰(스마트스토어/11번가/쿠팡 등) 고화질 OG 이미지를 한국 IP로 복구해 서버에 보강 푸시."""
    deals_api = os.environ["CLOUD_DEALS_API_URL"]
    ingest_api = os.environ["CLOUD_API_URL"]
    token = (os.environ.get("FEEDER_API_TOKEN") or "").strip()
    if not token:
        logger.warning("FEEDER_API_TOKEN 미설정: 이미지 보강 푸시를 건너뜁니다.")
        return 0

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(deals_api, params={"limit": 100})
            if resp.status_code != 200:
                return 0
            data = resp.json()
    except Exception as exc:
        logger.debug("최신 딜 조회 실패: %s", exc)
        return 0

    deals = data.get("deals") if isinstance(data, dict) else []
    if not isinstance(deals, list):
        return 0

    upgrades: list[dict] = []
    fm_detail_attempts = 0
    fm_rate_limited = False

    from backend.scrapers.fmkorea_scraper import FmkoreaScraper
    from backend.scripts.cloud_feeder import is_fmkorea_cooldown_active, record_fmkorea_430_cooldown

    if is_fmkorea_cooldown_active()[0]:
        fm_rate_limited = True

    async with _LaptopOgScraper("laptop_og", max_concurrent_requests=3) as scraper:
        for item in deals:
            if len(upgrades) >= max_deals:
                break
            if not isinstance(item, dict) or item.get("is_closed"):
                continue
            if not _is_low_quality_or_missing_image(item.get("image_url")):
                continue

            post_url = (item.get("post_url") or "").strip()
            ecom_url = (item.get("ecommerce_url") or "").strip()
            site_name = (item.get("site_name") or "뽐뿌").split(",")[0].strip()
            title = (item.get("title") or "").strip()
            if not post_url or not title:
                continue

            new_img = None
            recovered_ecom = ecom_url
            recovered_body = ""

            if ecom_url:
                try:
                    new_img = await scraper.fetch_og_image(ecom_url)
                except Exception:
                    new_img = None
            elif "fmkorea.com" in post_url.lower() and not fm_rate_limited and fm_detail_attempts < 2:
                fm_detail_attempts += 1
                try:
                    async with FmkoreaScraper(7) as fm_sc:
                        det = await fm_sc.get_detail(post_url, title)
                        if getattr(fm_sc, "_last_http_status", None) in (429, 430):
                            fm_rate_limited = True
                            record_fmkorea_430_cooldown(3600)
                        if isinstance(det, dict) and det:
                            cand_ecom = (det.get("ecommerce_link") or "").strip()
                            if cand_ecom:
                                recovered_ecom = cand_ecom
                            cand_img = (det.get("image_url") or "").strip()
                            if cand_img and not _is_low_quality_or_missing_image(cand_img):
                                new_img = cand_img
                            elif recovered_ecom:
                                new_img = await scraper.fetch_og_image(recovered_ecom)
                            recovered_body = (det.get("content_html") or "").strip()
                except Exception:
                    pass

            if new_img and not _is_low_quality_or_missing_image(new_img) and new_img != item.get("image_url"):
                community_name = _resolve_community_name(site_name, post_url)
                deal_payload = {
                    "title": title,
                    "price": int(item.get("price") or 0),
                    "currency": item.get("currency") or "KRW",
                    "url": post_url,
                    "ecommerce_link": recovered_ecom,
                    "image_url": new_img,
                    "is_closed": False,
                }
                if recovered_body:
                    deal_payload["content_html"] = recovered_body
                upgrades.append(
                    {
                        "community_name": community_name,
                        "display_name": site_name,
                        "base_url": f"https://{urllib.parse.urlparse(post_url).netloc}",
                        "deals": [deal_payload],
                    }
                )

    pushed = 0
    if upgrades:
        headers = {"X-Feeder-Token": token, "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=20.0) as client:
            for payload in upgrades:
                try:
                    r = await client.post(ingest_api, json=payload, headers=headers)
                    if r.status_code < 300:
                        pushed += 1
                except Exception as exc:
                    logger.debug("이미지 보강 전송 실패: %s", exc)
    if pushed:
        logger.info("🖼️ 한국 IP 고화질 이미지 복구 완료: %d건 서버 반영", pushed)
    return pushed


async def run_forever() -> None:
    from backend.scripts.cloud_feeder import scrape_and_push_once

    interval_sec = max(60, int(os.environ.get("LAPTOP_INTERVAL_SEC", "180") or "180"))
    cycle = 0
    logger.info(
        "🚀 노트북 한국 IP 워커 시작 (주기=%d초, 서버=%s)",
        interval_sec,
        os.environ["CLOUD_API_URL"],
    )

    while True:
        cycle += 1
        started = time.monotonic()
        try:
            await scrape_and_push_once()
        except Exception as exc:
            logger.warning("피더 사이클 오류(자동 재시도): %s", exc)

        if cycle % 3 == 1:
            try:
                await _upgrade_missing_images_kr_ip(max_deals=12)
            except Exception as exc:
                logger.warning("이미지 보강 사이클 오류: %s", exc)

        elapsed = time.monotonic() - started
        sleep_for = max(15.0, interval_sec - elapsed)
        logger.info("⏳ 사이클 #%d 완료 (%.1f초 소요). %.0f초 후 다음 실행...", cycle, elapsed, sleep_for)
        await asyncio.sleep(sleep_for)


if __name__ == "__main__":
    try:
        asyncio.run(run_forever())
    except KeyboardInterrupt:
        logger.info("🛑 노트북 한국 IP 워커를 종료합니다.")
