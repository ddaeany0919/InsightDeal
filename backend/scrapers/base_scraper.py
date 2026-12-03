import asyncio
import hashlib
import hmac
import httpx
import json
import logging
import os
import random
import tempfile
import time
from abc import ABC, abstractmethod
from typing import List, Optional
from urllib.parse import urlparse

logger = logging.getLogger(__name__)

from curl_cffi.requests import AsyncSession

# 클라우드 실행 환경 감지 (GitHub Actions, Cloud Run, Docker 서버 등)
IS_CLOUD_ENV = bool(
    os.environ.get("GITHUB_ACTIONS") == "true"
    or os.environ.get("IS_CLOUD") == "true"
    or os.environ.get("RUN_IN_CLOUD") == "true"
)

DEFAULT_SCRAPER_RELAY_URL = "https://eolmande.pages.dev/api/scraper-relay"

SCRAPER_RELAY_URL = os.environ.get(
    "SCRAPER_RELAY_URL",
    DEFAULT_SCRAPER_RELAY_URL,
).strip() or DEFAULT_SCRAPER_RELAY_URL


def get_scraper_relay_urls() -> list[str]:
    """다중 릴레이 환경변수(SCRAPER_RELAY_URLS) 또는 단일 릴레이(SCRAPER_RELAY_URL) 목록 반환."""
    multi_raw = os.environ.get("SCRAPER_RELAY_URLS", "").strip()
    if multi_raw:
        urls = [u.strip().rstrip("/") for u in multi_raw.split(",") if u.strip()]
        if urls:
            return list(dict.fromkeys(urls))
    single = (
        os.environ.get("SCRAPER_RELAY_URL", SCRAPER_RELAY_URL).strip()
        or DEFAULT_SCRAPER_RELAY_URL
    ).rstrip("/")
    return [single]

# 에펨코리아 WebAssembly(fm5/fm6/lite_year) 보안 챌린지 통과 쿠키 전역 캐시
_FMKOREA_WASM_COOKIES: dict[str, str] = {}

# 릴레이 회로 차단기 메모리/디스크 상태 (cron --one-shot 프로세스 간 공유)
_RELAY_BREAKER_CACHE: Optional[dict] = None
_RELAY_BREAKER_CACHE_PATH: Optional[str] = None
_RELAY_BREAKER_CACHE_MTIME: float = -1.0
_LOGGED_BREAKER_KEYS: set[str] = set()


def _get_relay_breaker_file() -> str:
    env_path = os.environ.get("INSIGHTDEAL_RELAY_BREAKER_FILE", "").strip()
    if env_path:
        return env_path
    return os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "logs",
        "relay_circuit_breaker.json",
    )


def _default_breaker_state() -> dict:
    return {
        "global_paused_until": 0.0,
        "global_reason": "",
        "consecutive_503": 0,
        "host_scopes": {},
        "relay_states": {},
    }


def reset_relay_circuit_breaker() -> None:
    """테스트 및 수동 복구용: 메모리/디스크 릴레이 회로 차단 상태 초기화."""
    global _RELAY_BREAKER_CACHE, _RELAY_BREAKER_CACHE_PATH, _RELAY_BREAKER_CACHE_MTIME
    _RELAY_BREAKER_CACHE = None
    _RELAY_BREAKER_CACHE_PATH = None
    _RELAY_BREAKER_CACHE_MTIME = -1.0
    _LOGGED_BREAKER_KEYS.clear()
    breaker_file = _get_relay_breaker_file()
    if breaker_file and os.path.exists(breaker_file):
        try:
            os.remove(breaker_file)
        except OSError:
            pass


def _load_breaker_state() -> dict:
    global _RELAY_BREAKER_CACHE, _RELAY_BREAKER_CACHE_PATH, _RELAY_BREAKER_CACHE_MTIME
    breaker_file = _get_relay_breaker_file()
    try:
        mtime = os.path.getmtime(breaker_file) if os.path.exists(breaker_file) else -1.0
    except OSError:
        mtime = -1.0

    if (
        _RELAY_BREAKER_CACHE is not None
        and _RELAY_BREAKER_CACHE_PATH == breaker_file
        and _RELAY_BREAKER_CACHE_MTIME == mtime
    ):
        return _RELAY_BREAKER_CACHE

    state = _default_breaker_state()
    if mtime >= 0:
        try:
            with open(breaker_file, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                state["global_paused_until"] = float(raw.get("global_paused_until") or 0.0)
                state["global_reason"] = str(raw.get("global_reason") or "")
                state["consecutive_503"] = int(raw.get("consecutive_503") or 0)
                if isinstance(raw.get("host_scopes"), dict):
                    state["host_scopes"] = dict(raw["host_scopes"])
                if isinstance(raw.get("relay_states"), dict):
                    state["relay_states"] = dict(raw["relay_states"])
        except Exception:
            pass

    _RELAY_BREAKER_CACHE = state
    _RELAY_BREAKER_CACHE_PATH = breaker_file
    _RELAY_BREAKER_CACHE_MTIME = mtime
    return state


def _save_breaker_state(state: dict) -> None:
    global _RELAY_BREAKER_CACHE, _RELAY_BREAKER_CACHE_PATH, _RELAY_BREAKER_CACHE_MTIME
    breaker_file = _get_relay_breaker_file()
    try:
        parent = os.path.dirname(os.path.abspath(breaker_file))
        if parent:
            os.makedirs(parent, exist_ok=True)
        fd, tmp_file = tempfile.mkstemp(dir=parent or ".", prefix="relay_breaker_", suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False)
        os.replace(tmp_file, breaker_file)
        _RELAY_BREAKER_CACHE = state
        _RELAY_BREAKER_CACHE_PATH = breaker_file
        _RELAY_BREAKER_CACHE_MTIME = os.path.getmtime(breaker_file)
    except Exception as save_err:
        logger.debug(f"[릴레이 회로차단기] 상태 저장 실패: {save_err}")


def _classify_relay_scope(url: str) -> tuple[str, str]:
    parsed = urlparse(url or "")
    host = (parsed.netloc or "").lower()
    path = (parsed.path or "").lower()
    if "rss.php" in path:
        scope = "rss"
    elif "view.php" in path or "/board/" in path or "/service/board/" in path and "/jirum/" in path:
        scope = "detail"
    else:
        scope = "list"
    return host, scope


def _update_scope_breaker(bucket: dict, url: str, status_code: int, now: float) -> bool:
    """글로벌 또는 개별 릴레이 버킷의 402/429/503/403 회로 차단 상태 갱신."""
    host, scope = _classify_relay_scope(url)
    scope_key = f"{host}::{scope}"
    host_scopes = dict(bucket.get("host_scopes") or {})
    changed = False

    if status_code in (402, 429):
        bucket["paused_until"] = now + 3600.0
        if "global_paused_until" in bucket:
            bucket["global_paused_until"] = now + 3600.0
            bucket["global_reason"] = f"http_{status_code}"
        else:
            bucket["reason"] = f"http_{status_code}"
        bucket["consecutive_503"] = 0
        changed = True
    elif status_code == 503:
        cnt_503 = int(bucket.get("consecutive_503") or 0) + 1
        bucket["consecutive_503"] = cnt_503
        if cnt_503 >= 3:
            bucket["paused_until"] = now + 600.0
            if "global_paused_until" in bucket:
                bucket["global_paused_until"] = now + 600.0
                bucket["global_reason"] = "http_503"
            else:
                bucket["reason"] = "http_503"
        changed = True
    elif status_code == 403:
        cur = dict(host_scopes.get(scope_key) or {})
        cnt_403 = int(cur.get("consecutive_403") or 0) + 1
        cur["consecutive_403"] = cnt_403
        if scope in ("detail", "list") and cnt_403 >= 3:
            cur["cooldown_until"] = now + 1800.0
        host_scopes[scope_key] = cur
        bucket["host_scopes"] = host_scopes
        changed = True
    elif status_code == 200:
        if int(bucket.get("consecutive_503") or 0) != 0:
            bucket["consecutive_503"] = 0
            changed = True
        if float(bucket.get("global_paused_until") or 0.0) > 0.0:
            bucket["global_paused_until"] = 0.0
            bucket["global_reason"] = ""
            changed = True
        if float(bucket.get("paused_until") or 0.0) > 0.0:
            bucket["paused_until"] = 0.0
            bucket["reason"] = ""
            changed = True
        cur = host_scopes.get(scope_key)
        if isinstance(cur, dict) and (
            int(cur.get("consecutive_403") or 0) != 0 or float(cur.get("cooldown_until") or 0.0) > 0.0
        ):
            host_scopes[scope_key] = {"consecutive_403": 0, "cooldown_until": 0.0}
            bucket["host_scopes"] = host_scopes
            changed = True
    return changed


def is_relay_blocked(
    url: str, now_ts: Optional[float] = None, relay_url: Optional[str] = None
) -> tuple[bool, str]:
    """릴레이 회로 차단 여부 확인 (env 비활성화, 402/429/503 글로벌 또는 릴레이별 차단, 도메인::스코프 403 쿨다운)."""
    if os.environ.get("SCRAPER_RELAY_ENABLED", "true").strip().lower() in ("0", "false", "no", "off"):
        return True, "disabled_by_env"

    now = time.time() if now_ts is None else float(now_ts)
    state = _load_breaker_state()
    paused_until = float(state.get("global_paused_until") or 0.0)
    if paused_until > now:
        return True, str(state.get("global_reason") or "global_paused")

    host, scope = _classify_relay_scope(url)
    scope_key = f"{host}::{scope}"

    if relay_url:
        relay_key = relay_url.strip().rstrip("/")
        r_state = (state.get("relay_states") or {}).get(relay_key)
        if isinstance(r_state, dict):
            if float(r_state.get("paused_until") or 0.0) > now:
                return True, str(r_state.get("reason") or "relay_paused")
            r_entry = (r_state.get("host_scopes") or {}).get(scope_key)
            if isinstance(r_entry, dict) and float(r_entry.get("cooldown_until") or 0.0) > now:
                return True, "host_403_cooldown"
        return False, ""

    entry = state.get("host_scopes", {}).get(scope_key)
    if isinstance(entry, dict) and float(entry.get("cooldown_until") or 0.0) > now:
        return True, "host_403_cooldown"

    return False, ""


def record_relay_status(
    url: str, status_code: int, now_ts: Optional[float] = None, relay_url: Optional[str] = None
) -> None:
    """릴레이 HTTP 응답 상태에 따라 글로벌 또는 릴레이별 회로 차단 상태를 디스크에 기록."""
    now = time.time() if now_ts is None else float(now_ts)
    state = _load_breaker_state()

    if relay_url:
        relay_key = relay_url.strip().rstrip("/")
        relay_states = dict(state.get("relay_states") or {})
        r_bucket = dict(relay_states.get(relay_key) or {
            "paused_until": 0.0,
            "reason": "",
            "consecutive_503": 0,
            "host_scopes": {},
        })
        if _update_scope_breaker(r_bucket, url, status_code, now):
            relay_states[relay_key] = r_bucket
            state["relay_states"] = relay_states
            _save_breaker_state(state)
        return

    if _update_scope_breaker(state, url, status_code, now):
        _save_breaker_state(state)


def build_scraper_relay_headers(
    target_url: str,
    secret: Optional[str] = None,
    timestamp: Optional[int] = None,
) -> dict[str, str]:
    """Vercel /api/scraper-relay용 X-Feeder-Token(v1.<ts>.<hmac_sha256_hex>) HMAC 서명 헤더 생성."""
    resolved_secret = (
        secret
        if secret is not None
        else (os.getenv("FEEDER_API_TOKEN") or os.getenv("SCRAPER_RELAY_SECRET") or "")
    ).strip()
    if not resolved_secret or not target_url:
        return {}
    ts = int(time.time()) if timestamp is None else int(timestamp)
    msg = f"{ts}:{target_url}"
    sig = hmac.new(
        resolved_secret.encode("utf-8"),
        msg.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return {"X-Feeder-Token": f"v1.{ts}.{sig}"}

class AsyncBaseScraper(ABC):
    """
    🏗️ [비동기 v2.0] 통합 스크래퍼 기본 클래스
    - curl_cffi 기반 완벽한 브라우저(Chrome) 지문 위장 (TLS Fingerprint)
    - Semaphore 기반 IP 차단 방지 (동시성 제한)
    """

    def __init__(self, platform_name: str, max_concurrent_requests: int = 5):
        self.platform_name = platform_name
        self.semaphore = asyncio.Semaphore(max_concurrent_requests)
        self.client: Optional[AsyncSession] = None
        self.max_retries = 3
        self._last_http_status: Optional[int] = None

    async def __aenter__(self):
        # chrome124 위장을 통해 Cloudflare 430/403 우회 (펨코 Wasm 쿠키 캐시 자동 주입)
        init_cookies = _FMKOREA_WASM_COOKIES.copy() if _FMKOREA_WASM_COOKIES else None
        self.client = AsyncSession(impersonate='chrome124', timeout=20.0, cookies=init_cookies)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.client:
            await self.client.close()

    def _get_headers(self) -> dict:
        """User-Agent는 curl_cffi가 자동으로 처리하므로 기본 헤더만 추가"""
        return {
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
        }

    async def fetch_html(self, url: str, headers: Optional[dict] = None) -> Optional[str]:
        """비동기 네트워크 페칭 (동적 브라우저 지문 로테이션, 서울 릴레이 우회 및 재시도 적용)"""
        if not self.client:
            raise RuntimeError("Scraper must be used within 'async with' context")

        self._last_http_status = None
        tried_relay = False

        # 1. 클라우드 환경에서 빠삭(bbasak.com), 뽐뿌(ppomppu.co.kr), 클리앙(clien.net) 등 해외 IP 차단 사이트는 지문 로테이션을 건너뛰고 0초 만에 서울 릴레이 직행
        if IS_CLOUD_ENV and ("bbasak.com" in url or "ppomppu.co.kr" in url or "clien.net" in url):
            tried_relay = True
            relay_html = await self._fetch_via_seoul_relay(url)
            if relay_html:
                return relay_html

        # 2. 클라우드 환경에서는 불필요한 4회 지문 로테이션을 1회('chrome124')로 축소하고 타임아웃을 5.0초로 타이트하게 설정
        impersonates = ['chrome124'] if IS_CLOUD_ENV else ['chrome124', 'safari17_0', 'edge101', 'chrome120']
        req_headers = headers if headers is not None else self._get_headers()
        
        async with self.semaphore:
            for attempt, imp in enumerate(impersonates):
                try:
                    if not IS_CLOUD_ENV:
                        if "fmkorea" in url:
                            await asyncio.sleep(random.uniform(2.0, 3.2))
                        elif "quasarzone" in url:
                            await asyncio.sleep(random.uniform(0.35, 0.7))
                        else:
                            await asyncio.sleep(random.uniform(0.12, 0.3))
                    else:
                        if "fmkorea" in url:
                            await asyncio.sleep(random.uniform(0.5, 1.0))
                        else:
                            await asyncio.sleep(0.05)
                    
                    if attempt > 0:
                        logger.info(f"🔄 [{self.platform_name}] 지문 로테이션 재시도 ({imp}) - {url}")
                        await self.client.close()
                        self.client = AsyncSession(impersonate=imp, timeout=15.0)
                        
                        if 'chrome' not in imp:
                            req_headers = req_headers.copy()
                            req_headers.pop("Sec-Ch-Ua", None)
                            req_headers.pop("Sec-Ch-Ua-Mobile", None)
                            req_headers.pop("Sec-Ch-Ua-Platform", None)
                            
                    req_timeout = 5.0 if IS_CLOUD_ENV else (20.0 if attempt == 0 else 15.0)
                    response = await self.client.get(url, headers=req_headers, timeout=req_timeout)
                    self._last_http_status = response.status_code

                    if response.status_code == 404:
                        logger.warning(f"[{self.platform_name}] 삭제된 게시글 감지 (HTTP 404) - 재시도 중단: {url}")
                        return None

                    if response.status_code == 430:
                        if "fmkorea" in url:
                            logger.warning(
                                f"⏳ [{self.platform_name}] 에펨코리아 HTTP 430 보안/요청제한 응답 감지 -> 우회 없이 쿨다운 처리: {url}"
                            )
                            return None
                        if "quasarzone" in url:
                            pw_html = await self._solve_playwright_stealth(url)
                            if pw_html:
                                return pw_html
                        if not tried_relay:
                            logger.warning(f"[{self.platform_name}] 일시적 IP 쿨다운 감지 (HTTP 430) - 서울 릴레이 우회 시도: {url}")
                            tried_relay = True
                            relay_html = await self._fetch_via_seoul_relay(url)
                            if relay_html:
                                return relay_html
                        logger.info(f"⏳ [{self.platform_name}] 현재 IP 쿨다운(HTTP 430) 상태입니다. 기존 수집 데이터는 유지되며 다음 주기에 자동 재시도합니다.")
                        return None

                    if response.status_code == 403:
                        logger.warning(f"[{self.platform_name}] 안티봇 차단 감지 (HTTP 403) [시도 {attempt+1}/{len(impersonates)}] - {url}")
                        if "quasarzone" in url or "fmkorea" in url:
                            pw_html = await self._solve_playwright_stealth(url)
                            if pw_html:
                                return pw_html
                        if IS_CLOUD_ENV or attempt == len(impersonates) - 1:
                            if not tried_relay:
                                tried_relay = True
                                relay_html = await self._fetch_via_seoul_relay(url)
                                if relay_html:
                                    return relay_html
                            if IS_CLOUD_ENV:
                                return None
                            raise Exception(f"Anti-bot block detected after all retries: {response.status_code}")
                        await asyncio.sleep(1.5 * (attempt + 1))
                        continue
                        
                    response.raise_for_status()
                    return response.text
                except Exception as e:
                    if "quasarzone" in url:
                        logger.info(f"🛡️ [{self.platform_name}] 직접 요청 오류({e}) -> Playwright Stealth 우회 시도: {url}")
                        pw_html = await self._solve_playwright_stealth(url)
                        if pw_html:
                            return pw_html

                    if IS_CLOUD_ENV:
                        if not tried_relay:
                            logger.warning(f"⚠️ [{self.platform_name}] 클라우드 직접 요청 실패 ({e}) -> 즉시 서울 릴레이 폴백: {url}")
                            tried_relay = True
                            relay_html = await self._fetch_via_seoul_relay(url)
                            if relay_html:
                                return relay_html
                        return None

                    if attempt == len(impersonates) - 1:
                        if not tried_relay:
                            tried_relay = True
                            relay_html = await self._fetch_via_seoul_relay(url)
                            if relay_html:
                                return relay_html
                        raise e
                    logger.warning(f"⚠️ [{self.platform_name}] 요청 오류 (시도 {attempt+1}): {e}. 다음 지문으로 재시도합니다.")
                    await asyncio.sleep(1.5 * (attempt + 1))
            return None

    async def _solve_fmkorea_430_via_playwright(self, url: str) -> Optional[str]:
        """하위 호환용 래퍼: _solve_playwright_stealth로 위임"""
        return await self._solve_playwright_stealth(url)

    async def _solve_playwright_stealth(self, url: str) -> Optional[str]:
        """
        🛡️ Playwright Headless Chromium에 Stealth 플래그 및 init_script를 주입하여
        Cloudflare 403(퀘이사존) 및 Wasm 430(에펨코리아)을 우회하고 쿠키/HTML을 획득합니다.
        """
        if os.environ.get("SKIP_PLAYWRIGHT") == "true":
            logger.info(f"⚡ [{self.platform_name}] SKIP_PLAYWRIGHT 활성화 -> 무거운 브라우저 구동 생략 후 경량 브릿지/릴레이 폴백")
            return None
        try:
            logger.info(f"🛡️ [{self.platform_name}] Playwright Chromium Stealth 우회 가동: {url}")

            def _sync_stealth_fetch(target_url: str):
                import sys
                if sys.platform == "win32":
                    asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
                from playwright.sync_api import sync_playwright
                with sync_playwright() as p:
                    # X11 가상 디스플레이(xvfb) 또는 헤드리스 환경 최적화
                    is_linux_display = bool(os.environ.get("DISPLAY"))
                    use_headless = not is_linux_display

                    browser = p.chromium.launch(
                        headless=use_headless,
                        args=[
                            '--no-sandbox',
                            '--disable-setuid-sandbox',
                            '--disable-dev-shm-usage',
                            '--disable-blink-features=AutomationControlled',
                            '--disable-infobars',
                            '--window-size=1920,1080',
                        ]
                    )
                    context = browser.new_context(
                        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                        locale="ko-KR",
                        viewport={"width": 1920, "height": 1080},
                    )
                    page = context.new_page()
                    page.add_init_script("""
                        delete Object.getPrototypeOf(navigator).webdriver;
                        window.chrome = { runtime: {} };
                        Object.defineProperty(navigator, 'languages', { get: () => ['ko-KR', 'ko', 'en-US', 'en'] });
                        Object.defineProperty(navigator, 'plugins', { get: () => [1, 2, 3, 4, 5] });
                    """)

                    response = page.goto(target_url, wait_until="domcontentloaded", timeout=20000)
                    status_code = response.status if response else 0

                    if "quasarzone.com" in target_url:
                        try:
                            page.wait_for_selector(".v2-list-row, .market-info-type-list, .market-info-view-table, .view-content", timeout=4000)
                        except Exception:
                            try:
                                cf_el = page.query_selector(".cf-turnstile, iframe[src*='challenges.cloudflare.com']")
                                if cf_el:
                                    box = cf_el.bounding_box()
                                    if box:
                                        page.mouse.click(box["x"] + 28, box["y"] + 32)
                                page.wait_for_selector(".v2-list-row, .market-info-type-list, .market-info-view-table, .view-content", timeout=4000)
                            except Exception:
                                pass
                    elif "fmkorea.com" in target_url:
                        # 430 후 브라우저 내 Wasm/Turnstile 자동 실행 및 체크박스 클릭 시도
                        try:
                            page.wait_for_selector("li.li, table.bd_lst, .rd_body, article, .hotdeal_info", timeout=3500)
                        except Exception:
                            try:
                                cf_el = page.query_selector(".cf-turnstile, iframe[src*='challenges.cloudflare.com']")
                                if cf_el:
                                    box = cf_el.bounding_box()
                                    if box:
                                        page.mouse.click(box["x"] + 28, box["y"] + 32)
                                page.wait_for_timeout(2500)
                                page.evaluate("if (window.doPost) window.doPost()")
                                page.wait_for_selector("li.li, table.bd_lst, .rd_body, article, .hotdeal_info", timeout=3500)
                            except Exception:
                                pass
                    else:
                        page.wait_for_timeout(2000)

                    content_str = page.content()
                    cookie_list = context.cookies()
                    browser.close()
                    return content_str, cookie_list, status_code

            html, cookies, status = await asyncio.to_thread(_sync_stealth_fetch, url)

            if cookies:
                for c in cookies:
                    if c.get("name") and c.get("value"):
                        _FMKOREA_WASM_COOKIES[c["name"]] = c["value"]
                if self.client:
                    try:
                        await self.client.close()
                        self.client = AsyncSession(
                            impersonate="chrome124",
                            timeout=20.0,
                            cookies=_FMKOREA_WASM_COOKIES.copy(),
                        )
                        logger.info(f"✅ [{self.platform_name}] Stealth 보안 쿠키 {len(_FMKOREA_WASM_COOKIES)}종 획득 및 세션 동기화 완료!")
                    except Exception:
                        pass

            # Cloudflare 차단 안내문 시그니처 검사 (403/Turnstile 방어 페이지 오인 원천 차단)
            cf_blocked_signals = ["Attention Required! | Cloudflare", "Just a moment...", "cf-browser-verification", "Ray ID:", "Cloudflare Ray ID"]
            is_cf_blocked = html and any(sig in html for sig in cf_blocked_signals)

            if "quasarzone.com" in url:
                has_qz_items = html and any(sel in html for sel in [".v2-list-row", "v2-list-row", "market-info-type-list", "tr.default_list", "market-info-view-table", "view-content"])
                if not is_cf_blocked and has_qz_items:
                    logger.info(f"✅ [{self.platform_name}] 퀘이사존 Stealth 우회 성공! (HTML: {len(html):,} bytes, initial_status: {status})")
                    return html
                else:
                    logger.warning(f"⚠️ [{self.platform_name}] 퀘이사존 응답이 차단 페이지이거나 유효하지 않음 (status={status}, cf_blocked={is_cf_blocked}, has_items={has_qz_items})")
                    return None
            elif "fmkorea.com" in url:
                is_fm_430 = html and ("에펨코리아 보안 시스템" in html or "adcForm" in html)
                has_fm_items = html and any(sel in html for sel in ["hotdeal_info", "bd_lst", "rd_body", "li.li"])
                if not is_cf_blocked and not is_fm_430 and (has_fm_items or len(html) > 50000):
                    logger.info(f"✅ [{self.platform_name}] 펨코 Stealth 우회 성공! (HTML: {len(html):,} bytes, initial_status: {status})")
                    return html
                else:
                    logger.warning(f"⚠️ [{self.platform_name}] 펨코 응답이 430/차단 페이지임 (status={status}, cf_blocked={is_cf_blocked}, has_items={has_fm_items})")
                    return None
            elif html and len(html) > 1000 and status == 200 and not is_cf_blocked:
                return html
        except Exception as pw_err:
            logger.warning(f"⚠️ [{self.platform_name}] Playwright Stealth 우회 실패 ({url}): {pw_err}")
        return None

    async def _fetch_via_seoul_relay(self, url: str) -> Optional[str]:
        """미국(GCP us-central1) 서버 IP 차단 시 다중 릴레이 페일오버로 한국 커뮤니티 HTML 페칭 (릴레이별/글로벌 회로 차단기 내장)"""
        try:
            import re
            from urllib.parse import quote

            relay_urls = get_scraper_relay_urls()
            is_multi_relay = len(relay_urls) > 1
            relay_timeout = 10.0 if IS_CLOUD_ENV else 15.0
            cf_blocked_signals = [
                "Attention Required! | Cloudflare",
                "Just a moment...",
                "cf-browser-verification",
                "Ray ID:",
                "Cloudflare Ray ID",
                "cf-turnstile",
            ]

            async with httpx.AsyncClient(timeout=relay_timeout, follow_redirects=True) as client:
                for relay_base in relay_urls:
                    scope_relay_arg = relay_base if is_multi_relay else None
                    blocked, reason = is_relay_blocked(url, relay_url=scope_relay_arg)
                    if blocked and (
                        reason in ("disabled_by_env", "http_402", "http_429", "http_503", "global_paused", "relay_paused")
                    ):
                        log_k = f"{relay_base}::{reason}" if is_multi_relay else reason
                        if log_k not in _LOGGED_BREAKER_KEYS:
                            _LOGGED_BREAKER_KEYS.add(log_k)
                            logger.warning(f"⛔ [{self.platform_name}] 서울 릴레이 회로 차단 활성({reason}) - 릴레이 호출 건너뜀 ({relay_base})")
                        if reason == "disabled_by_env":
                            return None
                        continue

                    if not blocked:
                        relay_url = f"{relay_base}?url={quote(url, safe='')}"
                        try:
                            relay_headers = build_scraper_relay_headers(url)
                            res = await client.get(relay_url, headers=relay_headers or None)
                            record_relay_status(url, res.status_code, relay_url=scope_relay_arg)
                            is_upstream_resp = str((res.headers or {}).get("x-relay-upstream", "")).strip() == "1"
                            if res.status_code == 200:
                                self._last_http_status = 200
                            elif is_upstream_resp:
                                self._last_http_status = res.status_code

                            if res.status_code in (402, 429):
                                log_k = f"{relay_base}::http_{res.status_code}" if is_multi_relay else f"http_{res.status_code}"
                                _LOGGED_BREAKER_KEYS.add(log_k)
                                logger.warning(
                                    f"⛔ [{self.platform_name}] 서울 릴레이 HTTP {res.status_code} 감지 ({relay_base}) -> 60분 회로 차단 발동: {url}"
                                )
                                continue
                            if res.status_code in (401, 403, 503):
                                is_upstream = str(res.headers.get("x-relay-upstream", "")).strip() == "1"
                                if res.status_code == 403 and is_upstream:
                                    logger.warning(f"⚠️ [{self.platform_name}] 업스트림 403 차단 (릴레이 경유, {relay_base}): {url}")
                                else:
                                    logger.warning(f"⚠️ [{self.platform_name}] 서울 리전 릴레이 인증/설정 오류 (HTTP {res.status_code}, {relay_base}): {url}")
                            if res.status_code == 200 and len(res.text) > 500:
                                is_cf_blocked = any(sig in res.text for sig in cf_blocked_signals)
                                if not is_cf_blocked:
                                    logger.info(f"🌐 [{self.platform_name}] 서울 리전 릴레이 우회 페칭 성공: {url}")
                                    return res.text
                                logger.warning(f"⚠️ [{self.platform_name}] 서울 리전 릴레이 응답에 Cloudflare 차단 시그니처 감지: {url}")
                        except Exception as single_err:
                            logger.warning(f"⚠️ [{self.platform_name}] 릴레이 요청 실패 ({relay_base}): {single_err}")
                            continue
                    else:
                        host, scope = _classify_relay_scope(url)
                        cd_key = f"{relay_base}::{host}::{scope}::{reason}" if is_multi_relay else f"{host}::{scope}::{reason}"
                        if cd_key not in _LOGGED_BREAKER_KEYS:
                            _LOGGED_BREAKER_KEYS.add(cd_key)
                            logger.info(f"⏳ [{self.platform_name}] 서울 릴레이 {host}({scope}) 쿨다운({reason}) - 직접 호출 생략")

                    if "ppomppu.co.kr/zboard/zboard.php" in url and "page=" not in url:
                        m_id = re.search(r"id=([a-zA-Z0-9_]+)", url)
                        board_id = m_id.group(1) if m_id else "ppomppu"
                        rss_target = f"https://www.ppomppu.co.kr/rss.php?id={board_id}"
                        rss_blocked, _ = is_relay_blocked(rss_target, relay_url=scope_relay_arg)
                        if rss_blocked:
                            continue
                        rss_relay = f"{relay_base}?url={quote(rss_target, safe='')}"
                        try:
                            rss_headers = build_scraper_relay_headers(rss_target)
                            rss_res = await client.get(rss_relay, headers=rss_headers or None)
                            record_relay_status(rss_target, rss_res.status_code, relay_url=scope_relay_arg)
                            if rss_res.status_code in (402, 429):
                                log_k = f"{relay_base}::http_{rss_res.status_code}" if is_multi_relay else f"http_{rss_res.status_code}"
                                _LOGGED_BREAKER_KEYS.add(log_k)
                                logger.warning(
                                    f"⛔ [{self.platform_name}] 서울 RSS 릴레이 HTTP {rss_res.status_code} 감지 ({relay_base}) -> 60분 회로 차단 발동"
                                )
                                continue
                            if rss_res.status_code in (401, 403, 503):
                                is_rss_upstream = str(rss_res.headers.get("x-relay-upstream", "")).strip() == "1"
                                if rss_res.status_code == 403 and is_rss_upstream:
                                    logger.warning(f"⚠️ [{self.platform_name}] RSS 업스트림 403 차단 (릴레이 경유, {relay_base}): {rss_target}")
                                else:
                                    logger.warning(f"⚠️ [{self.platform_name}] 서울 리전 RSS 릴레이 인증/설정 오류 (HTTP {rss_res.status_code}): {rss_target}")
                            if rss_res.status_code == 200 and "<item>" in rss_res.text:
                                logger.info(f"🌐 [{self.platform_name}] 서울 리전 RSS 릴레이 우회 페칭 성공: {rss_target}")
                                return rss_res.text
                        except Exception as rss_re_err:
                            logger.warning(f"⚠️ [{self.platform_name}] RSS 릴레이 요청 실패 ({relay_base}): {rss_re_err}")
                            continue
        except Exception as re_err:
            logger.warning(f"⚠️ [{self.platform_name}] 서울 리전 릴레이 페칭 실패 ({url}): {re_err}")
        return None

    async def fetch_og_image(self, url: str = "", fallback_title: str = "") -> Optional[str]:
        """외부 쇼핑몰 URL의 정적 CDN 또는 og:image 메타 태그만 파싱 (웹검색 기반 엉뚱한 이미지 추측 전면 배제)."""
        import re
        from urllib.parse import parse_qs, unquote, urljoin, urlparse

        if url:
            url = url.strip()
            if "unsafelink.com/" in url.lower():
                m_unsafe = re.search(r"unsafelink\.com/(https?://.+)$", url, re.IGNORECASE)
                if m_unsafe:
                    url = m_unsafe.group(1).strip()
            try:
                parsed_wrap = urlparse(url)
                qs_wrap = parse_qs(parsed_wrap.query)
                tu_vals = qs_wrap.get("tu") or qs_wrap.get("url")
                if tu_vals and tu_vals[0] and ("newtip.net" in parsed_wrap.netloc.lower() or "linkprice" in parsed_wrap.netloc.lower() or "click." in parsed_wrap.netloc.lower()):
                    unwrapped_tu = unquote(tu_vals[0]).strip()
                    if unwrapped_tu.startswith("http"):
                        url = unwrapped_tu
            except Exception:
                pass

        def _is_valid_product_img(candidate_url: str) -> bool:
            if not candidate_url or not candidate_url.startswith('http'):
                return False
            low = candidate_url.lower().split('?')[0]
            if low.endswith('.svg') or low.endswith('.ico'):
                return False
            bad_tokens = [
                'logo', 'icon', 'noimage', 'no_image', 'blank', 'transparent',
                'common/', 'btn_', 'button', 'share_', 'footer', 'header', 'avatar', 'lazyload',
                '11st_', 'gmarket_logo', 'auction_logo', 'naver_logo',
                'd2w999htn2iva3.cloudfront.net', 'kakaocdn.net/argon',
                '_next/static/og/', 'nplus-store/og_', 'default_og', 'og_default', 'og_image_default', 'shopv.pstatic.net/web/r/',
                'lookaside.fbsbx.com', 'facebook.com', 'instagram.com',
                'close.jpg', 'close.png', 'close.gif', 'tvcast', 'sstatic/search', 'cafefiles.naver', '아이콘',
                'skin/', 'customizing/', 'sns_', 'bnr_', 'design/', 'popup/',
                'sprites/', 'nav-sprite', '/gno/',
            ]
            return not any(tok in low for tok in bad_tokens)

        # 1. 지마켓(Gmarket) · 다나와(Danawa) 정적 CDN 이미지 규칙 적용
        if url and 'gmarket.co.kr' in url.lower():
            match = re.search(r'(?:goodscode=|/vi/product/|/item/)([0-9]+)', url, re.IGNORECASE)
            if match:
                g_id = match.group(1)
                return f"https://gdimg.gmarket.co.kr/{g_id}/still/600"
            if 'link.gmarket.co.kr' in url.lower() and self.client:
                try:
                    gm_res = await self.client.get(url, timeout=4.0, allow_redirects=True, headers={
                        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                        "Accept-Language": "ko-KR,ko;q=0.9",
                    })
                    final_gm_url = str(getattr(gm_res, 'url', '') or '')
                    gm_match = re.search(r'(?:goodscode=|/vi/product/|/item/)([0-9]+)', final_gm_url, re.IGNORECASE)
                    if gm_match:
                        return f"https://gdimg.gmarket.co.kr/{gm_match.group(1)}/still/600"
                except Exception:
                    pass

        if url and 'danawa.com' in url.lower():
            m_dnw = re.search(r'pcode=([0-9]{6,})', url, re.IGNORECASE)
            if m_dnw and self.client:
                pcode = m_dnw.group(1)
                dnw_cand = f"https://img.danawa.com/prod_img/500000/{pcode[-3:]}/{pcode[-6:-3]}/img/{pcode}_1.jpg?shrink=500:500"
                try:
                    dnw_res = await self.client.head(
                        dnw_cand,
                        headers={"Referer": "https://prod.danawa.com/"},
                        timeout=3.0,
                    )
                    dnw_hdrs = {str(k).lower(): str(v) for k, v in (getattr(dnw_res, "headers", None) or {}).items()}
                    if getattr(dnw_res, "status_code", 0) == 200 and dnw_hdrs.get("content-type", "").lower().startswith("image/"):
                        return dnw_cand
                except Exception:
                    pass

        def _extract_valid_img_from_html(html_text: str, base_u: str) -> Optional[str]:
            if not html_text:
                return None
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html_text, 'html.parser')
            meta_img = (
                soup.find('meta', property='og:image')
                or soup.find('meta', attrs={'name': 'twitter:image'})
                or soup.find('meta', itemprop='image')
            )
            if meta_img and meta_img.get('content'):
                img_url = meta_img['content'].strip()
                if img_url.startswith('//'):
                    img_url = 'https:' + img_url
                elif not img_url.startswith('http'):
                    img_url = urljoin(base_u, img_url)
                if _is_valid_product_img(img_url):
                    return img_url

            for img in soup.select('img'):
                raw_src = (img.get('data-original') or img.get('data-src') or img.get('src') or '').strip()
                if not raw_src or raw_src.startswith('data:'):
                    continue
                if raw_src.startswith('//'):
                    full_src = 'https:' + raw_src
                elif not raw_src.startswith('http'):
                    full_src = urljoin(base_u, raw_src)
                else:
                    full_src = raw_src
                if _is_valid_product_img(full_src) and any(
                    k in full_src.lower() for k in ['product', 'goods', 'item', 'prd', 'upload', 'shop', 'image', 'img']
                ):
                    return full_src
            return None

        # 2. 외부 쇼핑몰 직접 파싱 시도 (검색 폴백 URL·커뮤니티 내부 링크는 제외)
        from backend.core.url_utils import is_search_or_community_url
        is_community_internal = any(
            x in (url or '') for x in ['ppomppu.co.kr', 'fmkorea.com', 'fmkorea.org', 'quasarzone.com', 'clien.net', 'ruliweb.com', 'bbasak.com', 'dealbada.com', 'eomisae.co.kr', 'coolenjoy.net', 'arca.live']
        )
        is_kr_mall_blocked_in_cloud = IS_CLOUD_ENV and any(
            x in (url or '').lower() for x in ['11st.co.kr', 'auction.co.kr', 'hmall.com', 'ssg.com']
        )
        if (
            url
            and url.startswith('http')
            and not is_community_internal
            and not is_search_or_community_url(url)
            and not is_kr_mall_blocked_in_cloud
            and self.client
        ):
            candidate_urls = [url]
            st11_m = re.search(r'11st\.co\.kr/products/([0-9]+)', url)
            if st11_m:
                candidate_urls.append(f"https://m.11st.co.kr/products/m/{st11_m.group(1)}")

            og_timeout = 5.0 if IS_CLOUD_ENV else 8.0
            tried_urls: set[str] = set()
            pending_urls = list(candidate_urls)
            while pending_urls:
                target_url = pending_urls.pop(0)
                if not target_url or target_url in tried_urls:
                    continue
                tried_urls.add(target_url)
                try:
                    logger.info(f"🔍 [og:image] 외부 쇼핑몰 og:image 탐색 시도: {target_url}")
                    response = await self.client.get(target_url, timeout=og_timeout, allow_redirects=True, headers={
                        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                        "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
                    })
                    t_low = target_url.lower()
                    if getattr(response, 'status_code', 0) in (403, 429, 490) and any(
                        h in t_low for h in ('brand.naver.com', 'smartstore.naver.com', 'naver.me', 'musinsa.com')
                    ):
                        response = await self.client.get(target_url, timeout=og_timeout, allow_redirects=True, headers={
                            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                            "Accept-Language": "ko-KR,ko;q=0.9",
                            "User-Agent": "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)",
                        })
                    final_base_url = str(getattr(response, 'url', target_url) or target_url)
                    if "app-bridge" in final_base_url.lower():
                        try:
                            dst_vals = parse_qs(urlparse(final_base_url).query).get("dst") or []
                            if dst_vals:
                                dst_url = unquote(dst_vals[0]).strip()
                                if dst_url.startswith(("http://", "https://")) and dst_url not in tried_urls:
                                    pending_urls.insert(0, dst_url)
                        except Exception:
                            pass
                    if response.status_code == 200 and response.text:
                        found_img = _extract_valid_img_from_html(response.text, final_base_url)
                        if found_img:
                            return found_img
                    if 'aliexpress.com' in t_low:
                        for ali_ua in ("Twitterbot/1.0", "WhatsApp/2.23.20.0"):
                            try:
                                ali_res = await self.client.get(target_url, timeout=og_timeout, allow_redirects=True, headers={
                                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                                    "Accept-Language": "ko-KR,ko;q=0.9",
                                    "User-Agent": ali_ua,
                                })
                                if getattr(ali_res, 'status_code', 0) == 200 and getattr(ali_res, 'text', ''):
                                    ali_base = str(getattr(ali_res, 'url', target_url) or target_url)
                                    found_ali = _extract_valid_img_from_html(ali_res.text, ali_base)
                                    if found_ali:
                                        return found_ali
                            except Exception:
                                pass
                except Exception as e:
                    logger.warning(f"⚠️ [og:image] 외부 쇼핑몰 이미지 파싱 실패 ({target_url}): {e}")

        # 3. GEMINI.md 5조 & 오매칭 제로 원칙: 네이버/다음/빙 키워드 웹검색 및 외부 쇼핑몰 검색 API 추측은 전면 배제하고 None 반환
        return None

    async def fetch_ppomppu_cdn_thumb(self, post_url: str) -> Optional[str]:
        """HD 이미지가 없고 기존 썸네일이 비었거나 오염된 뽐뿌 글의 공식 CDN 썸네일만 HEAD 검증 후 반환."""
        import re
        from urllib.parse import parse_qs, urlparse

        if not post_url or "ppomppu.co.kr" not in post_url.lower() or not self.client:
            return None
        try:
            qs = parse_qs(urlparse(post_url).query)
            bid = (qs.get("id") or [""])[0].strip()
            no = (qs.get("no") or [""])[0].strip()
            if not re.fullmatch(r"ppomppu\d*", bid) or not re.fullmatch(r"\d+", no):
                return None
            candidate = f"https://cdn4.ppomppu.co.kr/zboard/data/_thumb/{bid}/{no[-1]}/small_{no}.jpg"
            resp = await self.client.head(
                candidate,
                headers={"Referer": "https://www.ppomppu.co.kr/"},
                timeout=3.0,
            )
            headers_lc = {str(k).lower(): str(v) for k, v in (getattr(resp, "headers", None) or {}).items()}
            ct = headers_lc.get("content-type", "").lower()
            if getattr(resp, "status_code", 0) == 200 and ct.startswith("image/"):
                return candidate
        except Exception as e:
            logger.debug(f"[뽐뿌 CDN 썸네일] HEAD 검증 실패 ({post_url}): {e}")
        return None

    @abstractmethod
    async def parse_list(self, html: str) -> List[dict]:
        """리스트 페이지 파싱 (자식 구현)"""
        pass

    @abstractmethod
    async def get_detail(self, url: str) -> Optional[dict]:
        """상세 페이지 파싱 (자식 구현)"""
        pass

    async def run(self, url: str) -> List[dict]:
        """메인 실행 파이프라인"""
        logger.info(f"▶️ [{self.platform_name}] 핫딜 수집 시작: {url}")
        try:
            html = await self.fetch_html(url)
            if not html:
                return []
        except Exception as e:
            logger.error(f"❌ [{self.platform_name}] fetch_html 실패: {e}")
            return []
        
        try:
            deals = await self.parse_list(html)
            # Validate with Pydantic schema
            from backend.scrapers.schemas import ScrapedDeal
            validated_deals = []
            for d in deals:
                try:
                    # Remove empty strings to let Pydantic handle default values or None
                    cleaned = {k: v for k, v in d.items() if v != ""}
                    ScrapedDeal(**cleaned)
                    validated_deals.append(d)
                except Exception as e:
                    logger.warning(f"[{self.platform_name}] 스키마 검증 실패: {e} | 데이터: {d.get('title')}")
            
            logger.info(f"✅ [{self.platform_name}] 수집 완료: 총 {len(validated_deals)}건 (유효)")
            return validated_deals
        except Exception as e:
            logger.error(f"❌ [{self.platform_name}] 파싱 실패: {e}")
            return []

    @staticmethod
    def parse_time_str(time_str: str) -> Optional[str]:
        """다양한 형식의 시간 문자열을 UTC ISO 8601 형식(시간대 오프셋 제거)으로 변환"""
        import re
        from datetime import datetime, timedelta, timezone
        
        if not time_str: return None
        time_str = time_str.strip()
        kst = timezone(timedelta(hours=9))
        now_kst = datetime.now(kst)
        posted_dt_kst = None
        
        try:
            # 분 전, 시간 전, 방금 전 등의 상대 시간 처리
            if '분 전' in time_str or '분전' in time_str:
                match = re.search(r'(\d+)\s*분', time_str)
                if match:
                    posted_dt_kst = now_kst - timedelta(minutes=int(match.group(1)))
            elif '시간 전' in time_str or '시간전' in time_str:
                match = re.search(r'(\d+)\s*시간', time_str)
                if match:
                    posted_dt_kst = now_kst - timedelta(hours=int(match.group(1)))
            elif '방금' in time_str:
                posted_dt_kst = now_kst
            elif ':' in time_str and not ('/' in time_str or '-' in time_str or '.' in time_str):
                # 14:20 or 14:20:10
                parts = time_str.split(':')
                if len(parts) >= 2:
                    h, m = int(parts[0]), int(parts[1])
                    s = int(parts[2]) if len(parts) > 2 else 0
                    posted_dt_kst = now_kst.replace(hour=h, minute=m, second=s, microsecond=0)
                    # 만약 미래 시간이면 작년/어제로 간주
                    if posted_dt_kst > now_kst + timedelta(hours=1):
                        posted_dt_kst -= timedelta(days=1)
            else:
                # 2024.04.28 or 24/04/28 12:34:56 (세 개의 날짜 세그먼트)
                date_match_3 = re.search(r'(\d{2,4})[/.-](\d{1,2})[/.-](\d{1,2})(?:\s+(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?)?', time_str)
                # 06.02 or 06/02 12:34:56 (두 개의 날짜 세그먼트, 연도 생략)
                date_match_2 = re.search(r'(?<!\d)(\d{1,2})[/.-](\d{1,2})(?:\s+(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?)?', time_str)
                
                if date_match_3:
                    y_str = date_match_3.group(1)
                    y = int(y_str)
                    if y < 100: y += 2000
                    # 혹시 파싱 오류로 2012년 등이 되면 2024년으로 자동 교정 (안전망)
                    if y < 2020: y = now_kst.year
                    
                    month, d = int(date_match_3.group(2)), int(date_match_3.group(3))
                    h = int(date_match_3.group(4)) if date_match_3.group(4) else 0
                    m_val = int(date_match_3.group(5)) if date_match_3.group(5) else 0
                    s_val = int(date_match_3.group(6)) if date_match_3.group(6) else 0
                    
                    if 1 <= month <= 12 and 1 <= d <= 31:
                        try:
                            posted_dt_kst = datetime(y, month, d, h, m_val, s_val, tzinfo=kst)
                            if posted_dt_kst and posted_dt_kst > now_kst + timedelta(hours=1):
                                posted_dt_kst = posted_dt_kst.replace(year=posted_dt_kst.year - 1)
                        except ValueError:
                            pass
                elif date_match_2:
                    y = now_kst.year
                    month, d = int(date_match_2.group(1)), int(date_match_2.group(2))
                    h = int(date_match_2.group(3)) if date_match_2.group(3) else 0
                    m_val = int(date_match_2.group(4)) if date_match_2.group(4) else 0
                    s_val = int(date_match_2.group(5)) if date_match_2.group(5) else 0
                    
                    if 1 <= month <= 12 and 1 <= d <= 31:
                        try:
                            posted_dt_kst = datetime(y, month, d, h, m_val, s_val, tzinfo=kst)
                            if posted_dt_kst and posted_dt_kst > now_kst + timedelta(hours=1):
                                posted_dt_kst = posted_dt_kst.replace(year=posted_dt_kst.year - 1)
                        except ValueError:
                            pass
                else:
                    # 한국어 날짜 형식 지원: "6월 1일" 또는 "2024년 6월 1일 15:30"
                    kor_date_match = re.search(r'(?:(\d{2,4})년\s*)?(\d{1,2})월\s*(\d{1,2})일(?:\s+(\d{1,2})[:시]\s*(\d{1,2})(?:분)?)?', time_str)
                    if kor_date_match:
                        y_str = kor_date_match.group(1)
                        if y_str:
                            y = int(y_str)
                            if y < 100: y += 2000
                        else:
                            y = now_kst.year
                        
                        month = int(kor_date_match.group(2))
                        d = int(kor_date_match.group(3))
                        h = int(kor_date_match.group(4)) if kor_date_match.group(4) else 0
                        m_val = int(kor_date_match.group(5)) if kor_date_match.group(5) else 0
                        s_val = 0
                        
                        if 1 <= month <= 12 and 1 <= d <= 31:
                            try:
                                posted_dt_kst = datetime(y, month, d, h, m_val, s_val, tzinfo=kst)
                                if posted_dt_kst and posted_dt_kst > now_kst + timedelta(hours=1):
                                    posted_dt_kst = posted_dt_kst.replace(year=posted_dt_kst.year - 1)
                            except ValueError:
                                pass
            
            if posted_dt_kst:
                utc_dt = posted_dt_kst.astimezone(timezone.utc)
                # Android가 완벽히 파싱할 수 있도록 Z 부착
                return utc_dt.replace(tzinfo=None).isoformat(timespec='seconds') + "Z"
        except Exception as e:
            logger.warning(f"시간 파싱 실패 '{time_str}': {e}")
        
        return None
