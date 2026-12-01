# -*- coding: utf-8 -*-
"""
backend/tests/unit/test_security_and_monetization.py

보안, 수익화, 논블로킹 프로브 및 장애 격리 단위 테스트:
1. /api/community/ingest-batch 토큰 인증(X-Feeder-Token) 및 미설정 시 외부 IP 차단(Fail-Closed)
2. /admin/* 엔드포인트 인증(X-Admin-Key 헤더, api_key 쿼리) 및 미설정 시 외부 IP 차단(Fail-Closed)
3. /api/coupang/redirect 허용 도메인 화이트리스트 검증 및 오픈 리다이렉트 차단
4. 단축 제휴 링크(coupa.ng, s.click.aliexpress.com) 복원, 자체 제휴 태그 보존 및 AggregatorService 수익화 적용
5. is_linkprice_merchant_approved 논블로킹 캐시 미스 처리 및 백그라운드 데몬 스레드 갱신
6. 스크레이퍼 개별 행 파싱 오류 격리 및 스케줄러 DB 세션 close 보장
"""

import json
import os
import sys
import threading
import time
import pytest
import requests
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

_TEST_DIR = os.path.dirname(os.path.abspath(__file__))
_BACKEND_DIR = os.path.dirname(os.path.dirname(_TEST_DIR))
_PROJECT_ROOT = os.path.dirname(_BACKEND_DIR)
for _p in (_PROJECT_ROOT, _BACKEND_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.core import url_utils
from backend.database.models import Base, Community, Deal
from backend.database.session import get_db_session
from backend.routers import admin, community, coupang
from backend.scrapers.clien_scraper import ClienScraper
from backend.scrapers.ruliweb_scraper import RuliwebScraper
from backend.services.aggregator_service import AggregatorService


@pytest.fixture()
def isolated_app_and_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    test_app = FastAPI()
    test_app.include_router(community.router, prefix="/api/community")
    test_app.include_router(admin.router, prefix="/admin")
    test_app.include_router(coupang.router, prefix="/api/coupang")
    test_app.dependency_overrides[get_db_session] = override_get_db

    yield test_app, TestingSessionLocal
    push_exec = getattr(AggregatorService, "_push_executor", None)
    if push_exec is not None:
        push_exec.shutdown(wait=True)
        delattr(AggregatorService, "_push_executor")
    engine.dispose()


def _client_with_ip(asgi_app, ip: str, port: int = 51000) -> TestClient:
    async def _wrapped(scope, receive, send):
        if scope["type"] in ("http", "websocket"):
            scope = dict(scope)
            scope["client"] = (ip, port)
        await asgi_app(scope, receive, send)

    return TestClient(_wrapped)


# ---------------------------------------------------------------------------
# 1. /api/community/ingest-batch 토큰 인증 및 Fail-Closed 검증
# ---------------------------------------------------------------------------

def test_ingest_batch_token_auth_and_fail_closed(isolated_app_and_db, monkeypatch):
    test_app, _ = isolated_app_and_db
    payload = {
        "community_name": "ppomppu",
        "display_name": "뽐뿌",
        "base_url": "https://www.ppomppu.co.kr",
        "deals": [],
    }

    # (A) FEEDER_API_TOKEN 설정 시: 누락/오류 토큰은 401, 일치 토큰은 200
    monkeypatch.setenv("FEEDER_API_TOKEN", "prod-feeder-secret-123")
    external_client = _client_with_ip(test_app, "203.0.113.10", 51000)

    r_missing = external_client.post("/api/community/ingest-batch", json=payload)
    assert r_missing.status_code == 401
    assert r_missing.json()["detail"] == "Invalid or missing feeder token"

    r_wrong = external_client.post(
        "/api/community/ingest-batch",
        json=payload,
        headers={"X-Feeder-Token": "wrong-token"},
    )
    assert r_wrong.status_code == 401

    r_valid = external_client.post(
        "/api/community/ingest-batch",
        json=payload,
        headers={"X-Feeder-Token": "prod-feeder-secret-123"},
    )
    assert r_valid.status_code == 200
    assert r_valid.json()["status"] == "ok"

    # (B) FEEDER_API_TOKEN 미설정 시: 외부 IP 및 리버스 프록시(X-Forwarded-For)는 503 Fail-Closed, 순수 루프백은 200 허용
    monkeypatch.delenv("FEEDER_API_TOKEN", raising=False)

    r_ext_no_cfg = external_client.post("/api/community/ingest-batch", json=payload)
    assert r_ext_no_cfg.status_code == 503
    assert r_ext_no_cfg.json()["detail"] == "FEEDER_API_TOKEN is not configured"

    loopback_client = _client_with_ip(test_app, "127.0.0.1", 51001)
    r_proxied_ext = loopback_client.post(
        "/api/community/ingest-batch",
        json=payload,
        headers={"X-Forwarded-For": "203.0.113.10"},
    )
    assert r_proxied_ext.status_code == 503

    r_local = loopback_client.post("/api/community/ingest-batch", json=payload)
    assert r_local.status_code == 200


# ---------------------------------------------------------------------------
# 2. /admin/* 인증 보호 및 Fail-Closed 검증
# ---------------------------------------------------------------------------

def test_admin_routes_require_key_and_fail_closed(isolated_app_and_db, monkeypatch):
    test_app, _ = isolated_app_and_db
    external_client = _client_with_ip(test_app, "198.51.100.77", 52000)
    loopback_client = _client_with_ip(test_app, "127.0.0.1", 52001)

    # (A) ADMIN_API_KEY 미설정 시 외부 IP 요청은 대시보드(/admin/)와 로그(/admin/logs) 모두 503 차단
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    monkeypatch.delenv("ENV", raising=False)
    for path in ("/admin/", "/admin/logs"):
        res = external_client.get(path)
        assert res.status_code == 503
        assert res.json()["detail"] == "ADMIN_API_KEY is not configured"
    assert external_client.post("/admin/backup-db").status_code == 503

    # 로컬 루프백에서는 미설정 시 개발 편의상 접근 허용
    res_local = loopback_client.get("/admin/")
    assert res_local.status_code == 200
    assert "X-Admin-Key" in res_local.text

    # (B) ADMIN_API_KEY 설정 시 헤더(X-Admin-Key) 전용 인증 검증 (?api_key= 쿼리 차단)
    monkeypatch.setenv("ADMIN_API_KEY", "super-admin-key-999")

    assert external_client.get("/admin/").status_code == 403
    assert external_client.get("/admin/logs").status_code == 403
    assert external_client.get("/admin/?api_key=wrong").status_code == 403
    assert external_client.get("/admin/?api_key=super-admin-key-999").status_code == 403

    assert external_client.get("/admin/", headers={"X-Admin-Key": "super-admin-key-999"}).status_code == 200
    assert external_client.get("/admin/logs", headers={"X-Admin-Key": "super-admin-key-999"}).status_code == 200


@pytest.mark.parametrize("prod_env", ["production", "PRODUCTION", "prod", "Prod", "prod-gcp"])
def test_admin_and_force_scrape_fail_closed_in_production_even_for_loopback(
    isolated_app_and_db, monkeypatch, prod_env
):
    test_app, _ = isolated_app_and_db
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    monkeypatch.setenv("ENV", prod_env)

    protected_requests = (
        ("GET", "/admin/"),
        ("GET", "/admin/logs"),
        ("POST", "/admin/backup-db"),
        ("POST", "/admin/renormalize-deals"),
        ("POST", "/admin/trigger-update"),
        ("POST", "/api/community/force-scrape"),
    )

    for host in ("127.0.0.1", "::1", "localhost", "testclient"):
        client = _client_with_ip(test_app, host, 52010)
        for method, path in protected_requests:
            res = client.request(method, path)
            assert res.status_code == 503, f"{prod_env} 환경 {host} -> {method} {path} 차단 실패: {res.status_code}"
            assert res.json()["detail"] == "ADMIN_API_KEY is not configured"
        res_proxied_loopback = client.post(
            "/api/community/force-scrape",
            headers={"X-Forwarded-For": "127.0.0.1", "X-Real-IP": "127.0.0.1"},
        )
        assert res_proxied_loopback.status_code == 503
        assert res_proxied_loopback.json()["detail"] == "ADMIN_API_KEY is not configured"

    # ADMIN_API_KEY가 설정되어 있으면 프로덕션에서도 X-Admin-Key 검증(403/200)으로 정상 동작
    monkeypatch.setenv("ADMIN_API_KEY", "prod-admin-secret-123")
    scrape_calls = []
    monkeypatch.setattr(community, "run_scraper_script", lambda: scrape_calls.append(True))
    monkeypatch.setattr(community, "_LAST_SCRAPE_TRIGGER_TS", 0.0)
    monkeypatch.setattr(community, "_SCRAPE_RUNNING_LOCK", False)

    loopback_client = _client_with_ip(test_app, "127.0.0.1", 52011)
    assert loopback_client.get("/admin/").status_code == 403
    assert loopback_client.get("/admin/", headers={"X-Admin-Key": "wrong"}).status_code == 403
    assert loopback_client.post("/api/community/force-scrape").status_code == 403
    assert loopback_client.post("/api/community/force-scrape", headers={"X-Admin-Key": "wrong"}).status_code == 403

    assert loopback_client.get("/admin/", headers={"X-Admin-Key": "prod-admin-secret-123"}).status_code == 200
    res_scrape_ok = loopback_client.post(
        "/api/community/force-scrape",
        headers={"X-Admin-Key": "prod-admin-secret-123"},
    )
    assert res_scrape_ok.status_code == 200
    assert res_scrape_ok.json()["status"] == "success"
    assert len(scrape_calls) == 1


@pytest.mark.parametrize("dev_env", [None, "development", "test"])
def test_admin_and_force_scrape_allow_loopback_in_non_production_when_key_unset(
    isolated_app_and_db, monkeypatch, dev_env
):
    test_app, _ = isolated_app_and_db
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    if dev_env is None:
        monkeypatch.delenv("ENV", raising=False)
    else:
        monkeypatch.setenv("ENV", dev_env)

    scrape_calls = []
    monkeypatch.setattr(community, "run_scraper_script", lambda: scrape_calls.append(True))
    monkeypatch.setattr(community, "_SCRAPE_RUNNING_LOCK", False)

    for host in ("127.0.0.1", "::1", "localhost", "testclient"):
        client = _client_with_ip(test_app, host, 52020)
        monkeypatch.setattr(community, "_LAST_SCRAPE_TRIGGER_TS", 0.0)

        assert client.get("/admin/").status_code == 200
        assert client.get("/admin/logs").status_code == 200
        res_scrape = client.post("/api/community/force-scrape")
        assert res_scrape.status_code == 200
        assert res_scrape.json()["status"] == "success"

    assert len(scrape_calls) == 4

    external_client = _client_with_ip(test_app, "198.51.100.77", 52021)
    assert external_client.get("/admin/").status_code == 503
    assert external_client.post("/api/community/force-scrape").status_code == 503


# ---------------------------------------------------------------------------
# 3. /api/coupang/redirect 오픈 리다이렉트 방어 검증
# ---------------------------------------------------------------------------

def test_coupang_redirect_domain_whitelist(isolated_app_and_db, monkeypatch):
    test_app, _ = isolated_app_and_db
    client = TestClient(test_app)

    # 네트워크 언랩 호출이 테스트 중 외부로 나가지 않도록 고정
    monkeypatch.setattr(url_utils, "unwrap_third_party_affiliate_url", lambda u, allow_network=True: u)

    # 허용된 쇼핑몰 도메인/서브도메인 -> 302
    allowed_urls = [
        "https://www.coupang.com/vp/products/777777",
        "https://item.gmarket.co.kr/Item?goodscode=123456789",
        "https://ko.aliexpress.com/item/100500600700.html",
        "https://www.11st.co.kr/products/555555",
    ]
    for target in allowed_urls:
        resp = client.get("/api/coupang/redirect", params={"url": target}, follow_redirects=False)
        assert resp.status_code == 302, f"허용 도메인이 거부됨: {target}"

    # 비허용 도메인, 스킴 변조, 사용자정보(@) 우회 시도 -> 400 차단
    disallowed_urls = [
        "https://evil-phishing.example.com/login",
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "https://www.coupang.com@evil.com/steal",
        "https://fakecoupang.com/vp/products/1",
    ]
    for bad_url in disallowed_urls:
        resp = client.get("/api/coupang/redirect", params={"url": bad_url}, follow_redirects=False)
        assert resp.status_code == 400, f"비허용 URL이 차단되지 않음: {bad_url}"
        assert resp.json()["detail"] == "Disallowed redirect domain"


# ---------------------------------------------------------------------------
# 4. 단축 링크 복원, 자체 태그 보존 및 AggregatorService 수익화 검증
# ---------------------------------------------------------------------------

def test_shortlink_unwrap_and_affiliate_preservation(monkeypatch):
    # 이미 우리 파트너스 ID(AF4452088) 또는 링크프라이스 ID(A100709825)가 적용된 링크는 그대로 보존
    own_coupang = "https://www.coupang.com/vp/products/12345?lptag=AF4452088&subid=insightdeal"
    assert url_utils.unwrap_third_party_affiliate_url(own_coupang, allow_network=True) == own_coupang
    assert url_utils.apply_affiliate_monetization(own_coupang) == own_coupang

    own_lp = "https://click.linkprice.com/click.php?m=gmarket&a=A100709825&l=9999&l_cd1=3&l_cd2=q&tu=https%3A%2F%2Fitem.gmarket.co.kr%2FItem%3Fgoodscode%3D999"
    assert url_utils.unwrap_third_party_affiliate_url(own_lp, allow_network=True) == own_lp
    assert url_utils.apply_affiliate_monetization(own_lp) == own_lp

    url_utils._SHORTLINK_UNWRAP_CACHE.clear()

    # 제3자 coupa.ng 단축 링크 -> 원본 상품 URL 복원 후 우리 lptag(AF4452088) 적용
    class DummyResp:
        def __init__(self, final_url="", headers=None, status_code=302):
            self.url = final_url
            self.headers = headers or {}
            self.status_code = status_code

        def close(self):
            pass

    def fake_get(u, **kwargs):
        if "coupa.ng" in u:
            return DummyResp(
                headers={
                    "Location": "https://www.coupang.com/vp/products/888888?itemId=111&vendorItemId=222&lptag=AF9999999&subid=otheruser"
                },
                status_code=302,
            )
        if "s.click.aliexpress.com" in u:
            return DummyResp(
                final_url="https://ko.aliexpress.com/item/100500999888.html?aff_fcid=thirdparty&aff_fsk=_abc",
                status_code=200,
            )
        return DummyResp(final_url=u, status_code=200)

    monkeypatch.setattr(requests, "get", fake_get)
    monkeypatch.delenv("COUPANG_ACCESS_KEY", raising=False)
    monkeypatch.delenv("COUPANG_SECRET_KEY", raising=False)

    unwrapped_cp = url_utils.unwrap_third_party_affiliate_url("https://coupa.ng/bMockTest1", allow_network=True)
    assert "www.coupang.com/vp/products/888888" in unwrapped_cp
    assert "AF9999999" not in unwrapped_cp

    monetized_cp = url_utils.apply_affiliate_monetization(unwrapped_cp)
    assert "lptag=AF4452088" in monetized_cp

    unwrapped_ali = url_utils.unwrap_third_party_affiliate_url("https://s.click.aliexpress.com/e/_oDxyz", allow_network=True)
    assert "aliexpress.com/item/100500999888.html" in unwrapped_ali
    assert "aff_fcid=" not in unwrapped_ali


@pytest.mark.asyncio
async def test_aggregator_unwraps_shortlinks_and_monetizes_before_save(isolated_app_and_db, monkeypatch):
    _, SessionLocal = isolated_app_and_db
    db = SessionLocal()
    try:
        comm = Community(name="ppomppu", display_name="뽐뿌", base_url="https://www.ppomppu.co.kr")
        db.add(comm)
        db.commit()
        db.refresh(comm)

        def fake_unwrap(url: str, allow_network: bool = True) -> str:
            if "coupa.ng/bTest1" in url:
                return "https://www.coupang.com/vp/products/9123456?itemId=10&vendorItemId=20"
            if "coupa.ng/bTest2" in url:
                return "https://item.gmarket.co.kr/Item?goodscode=44556677"
            return url

        monkeypatch.setattr(url_utils, "unwrap_third_party_affiliate_url", fake_unwrap)
        monkeypatch.delenv("COUPANG_ACCESS_KEY", raising=False)
        monkeypatch.delenv("COUPANG_SECRET_KEY", raising=False)

        agg = AggregatorService(db)
        scraped = {
            "title": "[쿠팡] 테스트 무선 마우스 외 1종 (19,900원/무료)",
            "url": "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=808080",
            "price": 19900,
            "currency": "KRW",
            "ecommerce_link": "https://coupa.ng/bTest1",
            "image_url": "https://cdn.ppomppu.co.kr/data3/mouse.jpg",
            "content_html": (
                "<p>1. 무선 마우스 블랙 19,900원 https://coupa.ng/bTest1<br/>"
                "2. 마우스 패드 XL 9,900원 https://coupa.ng/bTest2</p>"
            ),
            "shipping_fee": "무료배송",
            "is_closed": False,
        }

        saved = await agg.process_scraped_deal(comm.id, scraped)
        assert saved is not None
        assert "coupa.ng/bTest1" not in saved.ecommerce_link
        assert "pageKey=9123456" in saved.ecommerce_link or "www.coupang.com/vp/products/9123456" in saved.ecommerce_link
        assert "lptag=AF4452088" in saved.ecommerce_link

        if saved.options_data:
            opts = json.loads(saved.options_data)
            urls = [o.get("url", "") for o in opts]
            assert any("lptag=AF4452088" in u for u in urls)
            assert any("A100709825" in u for u in urls)
    finally:
        db.close()


def test_community_router_has_no_dummy_af_insightdeal_param():
    router_path = os.path.join(_BACKEND_DIR, "routers", "community.py")
    with open(router_path, "r", encoding="utf-8") as f:
        src = f.read()
    assert "af=insightdeal" not in src


# ---------------------------------------------------------------------------
# 5. is_linkprice_merchant_approved 논블로킹 프로브 검증
# ---------------------------------------------------------------------------

def test_linkprice_probe_is_non_blocking_and_populates_cache(monkeypatch):
    url_utils._LINKPRICE_APPROVAL_CACHE.clear()
    url_utils._INFLIGHT_LINKPRICE_PROBES.clear()

    # 1) 사전 승인 머천트(gmarket)는 네트워크 호출 없이 즉시 True
    assert url_utils.is_linkprice_merchant_approved("gmarket", "A100709825") is True

    # 2) 미승인/미캐시 머천트는 API 요청 스레드를 블로킹하지 않고 즉시 False 반환 후 백그라운드 갱신
    probe_started = threading.Event()
    allow_finish = threading.Event()
    call_count = {"n": 0}

    class DummyProbeResp:
        status_code = 302
        headers = {"Location": "https://www.musinsa.com/products/12345"}

    def slow_probe_get(url, timeout=1.8, allow_redirects=False):
        call_count["n"] += 1
        probe_started.set()
        allow_finish.wait(timeout=2.0)
        return DummyProbeResp()

    monkeypatch.setattr(requests, "get", slow_probe_get)

    t0 = time.perf_counter()
    first_result = url_utils.is_linkprice_merchant_approved("musinsa", "A100709825", ttl_sec=900)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    # 동기 블로킹이 없으므로 즉시 False 반환되어야 함
    assert first_result is False
    assert elapsed_ms < 200.0
    assert probe_started.wait(timeout=1.0) is True

    # 프로브 진행 중 중복 호출 시 추가 스레드를 띄우지 않아야 함
    second_result = url_utils.is_linkprice_merchant_approved("musinsa", "A100709825", ttl_sec=900)
    assert second_result is False
    assert call_count["n"] == 1

    # 백그라운드 프로브 완료 허용 후 캐시가 True로 갱신되는지 확인
    allow_finish.set()
    deadline = time.time() + 1.5
    cached_val = False
    while time.time() < deadline:
        cached_val = url_utils.is_linkprice_merchant_approved("musinsa", "A100709825", ttl_sec=900)
        if cached_val is True:
            break
        time.sleep(0.02)

    assert cached_val is True
    assert call_count["n"] == 1


# ---------------------------------------------------------------------------
# 6. 스크레이퍼 개별 행 예외 격리 검증
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_scraper_row_fault_isolation():
    # 루리웹: href가 누락된 깨진 행이 섞여 있어도 정상 행은 유실 없이 파싱되어야 함
    ruliweb_html = """
    <table>
      <tr class="table_body blocktarget">
        <td><a class="board_list_item">깨진 링크 행</a></td>
      </tr>
      <tr class="table_body blocktarget">
        <td class="subject"><a class="subject_link" href="/market/board/1020/read/99999">[쿠팡] 정상 파싱 상품 (12,900원)</a></td>
        <td class="recomd">7</td>
        <td class="hit">1200</td>
        <td class="time">12:30</td>
      </tr>
    </table>
    """
    rw_scraper = RuliwebScraper(community_id=1)
    rw_deals = await rw_scraper.parse_list(ruliweb_html)
    assert len(rw_deals) == 1
    assert "정상 파싱 상품" in rw_deals[0]["title"]

    # 클리앙: 개별 행 처리 중 예외가 발생해도 나머지 행은 정상 반환되어야 함
    clien_html = """
    <div class="list_item">
      <span class="list_subject"><a href="/service/board/jirum/111">[G마켓] 첫번째 딜</a></span>
      <span class="timestamp">2026-11-11 10:00:00</span>
    </div>
    <div class="list_item">
      <span class="list_subject"><a href="/service/board/jirum/222">[11번가] 두번째 딜</a></span>
      <span class="timestamp">BAD_TRIGGER</span>
    </div>
    """
    cl_scraper = ClienScraper(community_id=2)
    orig_parse_time = cl_scraper.parse_time_str

    def flaky_parse_time(ts):
        if ts == "BAD_TRIGGER":
            raise ValueError("깨진 타임스탬프 예외")
        return orig_parse_time(ts)

    cl_scraper.parse_time_str = flaky_parse_time
    cl_deals = await cl_scraper.parse_list(clien_html)
    assert len(cl_deals) == 1
    assert "첫번째 딜" in cl_deals[0]["title"]


@pytest.mark.asyncio
async def test_ingest_batch_semaphore_limits_concurrency(monkeypatch):
    import asyncio
    from backend.routers import community as community_router

    monkeypatch.setenv("INGEST_BATCH_MAX_CONCURRENCY", "2")
    active = 0
    max_active = 0

    async def worker():
        nonlocal active, max_active
        sem = community_router._get_ingest_batch_semaphore()
        async with sem:
            active += 1
            max_active = max(max_active, active)
            await asyncio.sleep(0.03)
            active -= 1

    await asyncio.gather(*(worker() for _ in range(5)))
    assert max_active <= 2


def test_scraper_stats_recovers_from_corrupt_utf8_file(tmp_path, monkeypatch):
    from backend.routers import community as community_router

    runtime_path = tmp_path / "logs" / "scraper_stats.json"
    seed_path = tmp_path / "seed_scraper_stats.json"
    runtime_path.parent.mkdir(parents=True, exist_ok=True)
    runtime_path.write_bytes(b"\x82\xff\xfe{corrupt")
    seed_path.write_text('{"뽐뿌": {"status": "Success"}}', encoding="utf-8")

    monkeypatch.setattr(
        community_router,
        "_get_scraper_stats_paths",
        lambda: (str(runtime_path), str(seed_path)),
    )

    community_router._update_runtime_scraper_stats("펨코", status="Success", fetched_count=10, inserted_count=2)
    merged = community_router._load_merged_scraper_stats()
    assert merged["펨코"]["fetched_count"] == 10
    assert merged["뽐뿌"]["status"] == "Success"


def test_is_network_monetized_aliexpress_checks_real_approval(monkeypatch):
    monkeypatch.delenv("AFFILIATE_ALIEXPRESS_ID", raising=False)
    monkeypatch.delenv("ALIEXPRESS_TRACKING_ID", raising=False)
    monkeypatch.delenv("ALIEXPRESS_APP_KEY", raising=False)
    monkeypatch.setattr(url_utils, "is_linkprice_merchant_approved", lambda _m, _a: False)

    assert coupang._is_network_monetized("aliexpress") is False

    monkeypatch.setenv("AFFILIATE_ALIEXPRESS_ID", "ali_track_123")
    assert coupang._is_network_monetized("aliexpress") is True


def test_monetization_stats_reports_active_coverage_and_unmonetized_gaps(isolated_app_and_db, monkeypatch):
    test_app, SessionLocal = isolated_app_and_db
    monkeypatch.delenv("AFFILIATE_ALIEXPRESS_ID", raising=False)
    monkeypatch.delenv("ALIEXPRESS_TRACKING_ID", raising=False)
    monkeypatch.delenv("ALIEXPRESS_APP_KEY", raising=False)
    monkeypatch.setattr(url_utils, "is_linkprice_merchant_approved", lambda m, _a: m == "gmarket")

    db = SessionLocal()
    try:
        comm = Community(name="뽐뿌", base_url="https://ppomppu.co.kr")
        db.add(comm)
        db.commit()
        db.refresh(comm)

        deals = [
            Deal(
                source_community_id=comm.id,
                title="알리 특가",
                price="10000",
                post_link="https://ppomppu.co.kr/1",
                ecommerce_link="https://ko.aliexpress.com/item/1005001.html",
                shop_name="알리익스프레스",
                category="PC/하드웨어",
            ),
            Deal(
                source_community_id=comm.id,
                title="알리 특가 2",
                price="20000",
                post_link="https://ppomppu.co.kr/2",
                ecommerce_link="https://ko.aliexpress.com/item/1005002.html",
                shop_name="알리익스프레스",
                category="생활용품",
            ),
            Deal(
                source_community_id=comm.id,
                title="쿠팡 특가",
                price="15000",
                post_link="https://ppomppu.co.kr/3",
                ecommerce_link="https://link.coupang.com/re/AFFSDP?lptag=AF4452088&pageKey=12345",
                shop_name="쿠팡",
                category="식품",
            ),
            Deal(
                source_community_id=comm.id,
                title="G마켓 특가",
                price="12000",
                post_link="https://ppomppu.co.kr/4",
                ecommerce_link="https://newtip.net/click.php?m=gmarket&a=A100709825&tu=https%3A%2F%2Fitem.gmarket.co.kr%2FItem%3Fgoodscode%3D12345",
                shop_name="G마켓",
                category="생활용품",
            ),
        ]
        db.add_all(deals)
        db.commit()
    finally:
        db.close()

    client = TestClient(test_app)
    res = client.get("/api/coupang/stats")
    assert res.status_code == 200
    body = res.json()

    assert body["networks"]["aliexpress"]["configured"] is False
    cov = body["db_coverage"]
    assert cov["sampled_deals"] == 4
    assert cov["monetizable_deals"] == 4
    assert cov["monetizable_ratio_pct"] == 100.0
    assert cov["active_monetized_deals"] == 2
    assert cov["active_monetized_ratio_pct"] == 50.0
    assert cov["unmonetized_gaps"] == [
        {
            "network": "aliexpress",
            "deals": 2,
            "reason": "AFFILIATE_ALIEXPRESS_ID 미설정 및 링크프라이스 aliexpress 미승인",
        }
    ]


def test_aliexpress_deep_link_gateway_monetization_and_canonical_guards(monkeypatch):
    monkeypatch.setenv("AFFILIATE_ALIEXPRESS_ID", "_c4t7H1zb")
    monkeypatch.delenv("ALIEXPRESS_TRACKING_ID", raising=False)

    clean_product = "https://ko.aliexpress.com/item/1005012353846431.html"
    expected_own = (
        "https://s.click.aliexpress.com/deep_link.htm"
        "?aff_short_key=_c4t7H1zb"
        "&dl_target_url=https%3A%2F%2Fko.aliexpress.com%2Fitem%2F1005012353846431.html"
    )

    # 1. 정식 deep_link.htm 변환 및 재호출 멱등성 보장
    monetized = url_utils.apply_affiliate_monetization(clean_product)
    assert monetized == expected_own
    assert url_utils.apply_affiliate_monetization(monetized) == expected_own

    # 2. 자체 deep_link.htm은 오프라인 unwrap 시 보존
    assert url_utils.unwrap_third_party_affiliate_url(monetized, allow_network=False) == expected_own

    # 3. 타인 deep_link.htm은 네트워크 없이 오프라인 해독 후 우리 _c4t7H1zb로 교체
    third_party = (
        "https://s.click.aliexpress.com/deep_link.htm"
        "?aff_short_key=_OTHER999"
        "&dl_target_url=https%3A%2F%2Fko.aliexpress.com%2Fitem%2F1005012353846431.html%3Faff_fcid%3Dabc"
    )
    assert url_utils.apply_affiliate_monetization(third_party) == expected_own

    # 4. 래핑된 deep_link.htm에서도 상품 키(aliexpress_<id>) 추출 및 검색 폴백 판별 정확성 유지
    assert url_utils.extract_canonical_product_key(expected_own) == "aliexpress_1005012353846431"
    assert url_utils.is_search_or_community_url(expected_own) is False

    wrapped_search = url_utils.apply_affiliate_monetization("https://ko.aliexpress.com/w/wholesale-macmini.html")
    assert url_utils.is_search_or_community_url(wrapped_search) is True
