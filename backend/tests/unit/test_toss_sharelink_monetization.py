import requests
from fastapi.testclient import TestClient

from backend.core import url_utils
from backend.database.models import Community, Deal
from backend.tests.unit.test_security_and_monetization import isolated_app_and_db  # noqa: F401


class _MockResp:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


def test_extract_toss_shopping_product_ref_variants():
    assert url_utils.extract_toss_shopping_product_ref("https://toss.shopping/i/289214771") == (289214771, None)
    assert url_utils.extract_toss_shopping_product_ref("https://toss.shopping/t/2339555199") == (None, 2339555199)
    assert url_utils.extract_toss_shopping_product_ref("https://service.toss.im/shopping-discovery/c/2656116827") == (
        None,
        2656116827,
    )
    assert url_utils.extract_canonical_product_key("https://toss.shopping/i/289214771") == "toss_289214771"


def test_toss_sharelink_oauth_caching_link_conversion_and_fail_fallback(monkeypatch):
    url_utils._TOSS_OAUTH_TOKEN_CACHE.clear()
    url_utils._TOSS_SHARELINK_CACHE.clear()

    monkeypatch.setenv("TOSS_SHARELINK_ACCESS_KEY", "ak_test_123")
    monkeypatch.setenv("TOSS_SHARELINK_SECRET_KEY", "sk_test_456")
    monkeypatch.setenv("TOSS_SHARELINK_PUBLISHER_ID", "a2cb16b5-2f59-46ad-a9e4-88ccfc7af527")

    calls = {"token": 0, "links": 0}

    def fake_post(url, data=None, json=None, headers=None, timeout=None):
        if "oauth2.cert.toss.im/token" in url:
            calls["token"] += 1
            return _MockResp(200, {"access_token": "tok_abc", "expires_in": 31535999})
        if "sharelink.toss.im/openapi/links" in url:
            calls["links"] += 1
            assert headers["Authorization"] == "Bearer tok_abc"
            if json.get("tacaItemId") == 999999999:
                return _MockResp(200, {"resultType": "FAIL", "error": {"reason": "제한 상품"}})
            if json.get("tacaId") == 999999999:
                return _MockResp(200, {"resultType": "FAIL", "error": {"reason": "제한 상품"}})
            item_or_taca = json.get("tacaItemId") or json.get("tacaId")
            return _MockResp(
                200,
                {
                    "resultType": "SUCCESS",
                    "success": {"shortUrl": f"https://toss.shopping/_m/t{item_or_taca}", "tacaItemId": item_or_taca},
                },
            )
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(requests, "post", fake_post)

    # 1. 정상 상품 변환 + 캐시 히트 검증 (실제 응답 형식 https://toss.shopping/_m/...)
    out1 = url_utils.apply_affiliate_monetization("https://toss.shopping/i/289214771")
    out1_cached = url_utils.apply_affiliate_monetization("https://toss.shopping/i/289214771")
    assert out1 == "https://toss.shopping/_m/t289214771"
    assert out1_cached == out1

    # 2. 이미 toss.shopping/_m/ 또는 sharelink.toss.im 인 경우 API 호출 없이 그대로 반환
    assert url_utils.apply_affiliate_monetization(out1) == out1
    assert url_utils.apply_affiliate_monetization("https://sharelink.toss.im/s/abc") == "https://sharelink.toss.im/s/abc"

    # 3. 다른 URL (/t/) 호출 시 OAuth 토큰 캐시 재사용 (token 호출은 여전히 1회!)
    out2 = url_utils.apply_affiliate_monetization("https://toss.shopping/t/2339555199")
    assert out2 == "https://toss.shopping/_m/t2339555199"
    assert calls["token"] == 1
    assert calls["links"] == 2

    # 4. 발급 제한 상품(FAIL)은 원본 clean_url 그대로 폴백
    out_fail = url_utils.apply_affiliate_monetization("https://toss.shopping/i/999999999")
    assert out_fail == "https://toss.shopping/i/999999999"


def test_coupang_stats_includes_toss_sharelink_network(isolated_app_and_db, monkeypatch):  # noqa: F811
    test_app, SessionLocal = isolated_app_and_db
    monkeypatch.setenv("TOSS_SHARELINK_ACCESS_KEY", "ak_test")
    monkeypatch.setenv("TOSS_SHARELINK_SECRET_KEY", "sk_test")
    monkeypatch.setenv("TOSS_SHARELINK_PUBLISHER_ID", "pub_test")

    db = SessionLocal()
    try:
        comm = Community(name="뽐뿌", base_url="https://ppomppu.co.kr")
        db.add(comm)
        db.commit()
        db.refresh(comm)
        db.add(
            Deal(
                source_community_id=comm.id,
                title="[토스] 테스트 핫딜",
                price="10000",
                post_link="https://ppomppu.co.kr/99",
                ecommerce_link="https://toss.shopping/i/289214771",
                shop_name="토스쇼핑",
            )
        )
        db.commit()
    finally:
        db.close()

    client = TestClient(test_app)
    res = client.get("/api/coupang/stats")
    assert res.status_code == 200
    body = res.json()
    assert body["networks"]["toss_sharelink"]["configured"] is True
    assert body["db_coverage"]["by_network"]["toss_sharelink"] == 1
    assert body["db_coverage"]["active_monetized_deals"] == 1
