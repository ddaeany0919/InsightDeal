# -*- coding: utf-8 -*-
import base64
from datetime import datetime, timedelta, timezone
import json
import os
import sys

import httpx
import pytest
import requests
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

_TEST_DIR = os.path.dirname(os.path.abspath(__file__))
_BACKEND_DIR = os.path.dirname(os.path.dirname(_TEST_DIR))
_PROJECT_ROOT = os.path.dirname(_BACKEND_DIR)
for _p in (_PROJECT_ROOT, _BACKEND_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend.core import url_utils
from backend.database.models import (
    Base as CommunityBase,
    Community,
    Deal,
    DeviceToken,
    PushKeyword,
    TossPaybackClick,
    TossRewardClaim,
    TossUserSession,
)
from backend.database.session import DatabaseManager, get_db, get_db_session
from backend.main import app
from backend.models.wishlist_models import Base as WishlistBase
from backend.services import toss_rewards_service as trs


@pytest.fixture()
def isolated_toss_rewards_env(tmp_path, monkeypatch):
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    CommunityBase.metadata.create_all(bind=engine)
    WishlistBase.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(autocommit=False, autoflush=False, expire_on_commit=False, bind=engine)

    cert_file = tmp_path / "client.crt"
    key_file = tmp_path / "client.key"
    cert_file.write_text("dummy-cert", encoding="utf-8")
    key_file.write_text("dummy-key", encoding="utf-8")

    monkeypatch.setenv("ENV", "development")
    monkeypatch.setenv("ENABLE_SCHEDULER", "false")
    monkeypatch.setenv("TOSS_MTLS_CERT_PATH", str(cert_file))
    monkeypatch.setenv("TOSS_MTLS_KEY_PATH", str(key_file))
    monkeypatch.setenv("TOSS_SESSION_SECRET", "unit-test-toss-session-secret-12345")
    monkeypatch.delenv("TOSS_PROMO_KEYWORD_CODE", raising=False)
    monkeypatch.delenv("TOSS_PROMO_PAYBACK_CODE", raising=False)
    monkeypatch.delenv("TOSS_UNLINK_BASIC_AUTH", raising=False)
    monkeypatch.delenv("TOSS_SHARELINK_WEBHOOK_SECRET", raising=False)

    seed_db = SessionCls()
    seed_db.add(Community(id=1, name="ppomppu", display_name="뽐뿌", base_url="https://www.ppomppu.co.kr"))
    seed_db.commit()
    seed_db.close()

    def override_get_db():
        db = SessionCls()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_db_session] = override_get_db

    with TestClient(app) as client:
        yield client, SessionCls

    app.dependency_overrides.clear()
    engine.dispose()


def _install_mock_toss_http(monkeypatch, handler):
    orig_client_cls = httpx.Client

    def fake_client_factory(*args, **kwargs):
        return orig_client_cls(transport=httpx.MockTransport(handler))

    monkeypatch.setattr(trs.httpx, "Client", fake_client_factory)


def test_login_token_exchange_session_verification_and_no_pii_stored(isolated_toss_rewards_env, monkeypatch):
    client, SessionCls = isolated_toss_rewards_env
    seen_requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_requests.append((request.method, str(request.url), dict(request.headers)))
        if request.url.path.endswith("/user/oauth2/generate-token"):
            body = json.loads(request.content.decode("utf-8"))
            assert body == {"authorizationCode": "auth-code-xyz", "referrer": "DEFAULT"}
            return httpx.Response(
                200,
                json={"resultType": "SUCCESS", "success": {"accessToken": "toss-access-999"}},
            )
        if request.url.path.endswith("/user/oauth2/login-me"):
            assert request.headers.get("authorization") == "Bearer toss-access-999"
            return httpx.Response(
                200,
                json={
                    "resultType": "SUCCESS",
                    "success": {
                        "userKey": 4455667788,
                        "name": "홍길동",
                        "email": "hong@example.com",
                        "phone": "010-1234-5678",
                    },
                },
            )
        raise AssertionError(f"Unexpected path: {request.url.path}")

    _install_mock_toss_http(monkeypatch, handler)

    res = client.post(
        "/api/toss/auth/login",
        json={"authorization_code": "auth-code-xyz", "referrer": "DEFAULT", "device_uuid": "dev-toss-1"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["authenticated"] is True
    assert data["user_key_masked"] == "445***788"
    assert data["keyword_mission_claimed"] is False
    assert data["payback_summary"] == {
        "min_order_krw": 10000,
        "reward_krw": 300,
        "pending_count": 0,
        "paid_count": 0,
        "paid_total_krw": 0,
    }
    session_token = data["session_token"]
    assert session_token.startswith("ts1.")
    assert trs.verify_toss_session_token(session_token) == "4455667788"

    # DB에는 user_key와 device_uuid만 저장되고 PII 컬럼이 없음을 확인
    db = SessionCls()
    try:
        sess_row = db.query(TossUserSession).filter(TossUserSession.user_key == "4455667788").first()
        assert sess_row is not None
        assert sess_row.device_uuid == "dev-toss-1"
        col_names = {c.name for c in TossUserSession.__table__.columns}
        assert col_names.isdisjoint({"email", "phone", "name", "ci"})
    finally:
        db.close()

    # /api/toss/me 정상 조회 및 변조/누락 토큰 401 검증
    me_ok = client.get("/api/toss/me", headers={"X-Toss-Session": session_token})
    assert me_ok.status_code == 200
    me_data = me_ok.json()
    assert me_data["authenticated"] is True
    assert me_data["keyword_mission_reward_krw"] == 5
    assert me_data["payback_min_order_krw"] == 10000
    assert me_data["payback_reward_krw"] == 300

    assert client.get("/api/toss/me").status_code == 401
    tampered = session_token[:-4] + ("0000" if not session_token.endswith("0000") else "1111")
    assert client.get("/api/toss/me", headers={"X-Toss-Session": tampered}).status_code == 401


def test_session_secret_derivation_fallback(monkeypatch):
    monkeypatch.delenv("TOSS_SESSION_SECRET", raising=False)
    monkeypatch.setenv("ADMIN_API_KEY", "admin-secret-for-test")
    tok = trs.create_toss_session_token("user-999")
    assert trs.verify_toss_session_token(tok) == "user-999"

    # ADMIN_API_KEY가 달라지면 기존 토큰 검증 실패
    monkeypatch.setenv("ADMIN_API_KEY", "different-admin-secret")
    with pytest.raises(trs.TossAuthError):
        trs.verify_toss_session_token(tok)


def test_keyword_mission_1_per_user_key_dedup_and_payout(isolated_toss_rewards_env, monkeypatch):
    client, SessionCls = isolated_toss_rewards_env
    promo_calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert "userkey" not in request.headers
        promo_calls.append((
            request.url.path,
            request.headers.get("x-toss-user-key"),
            json.loads(request.content.decode("utf-8")),
        ))
        if request.url.path.endswith("/execute-promotion/get-key"):
            return httpx.Response(200, json={"resultType": "SUCCESS", "success": {"key": "promo-tx-1"}})
        if request.url.path.endswith("/execute-promotion"):
            return httpx.Response(200, json={"resultType": "SUCCESS", "success": {"key": "promo-tx-1"}})
        raise AssertionError(f"Unexpected path: {request.url.path}")

    _install_mock_toss_http(monkeypatch, handler)

    # 1) 프로모션 코드 미설정 유저: pending 상태로 안전 보류
    tok_pending_user = trs.create_toss_session_token("user-pending-1")
    res_p = client.post(
        "/api/toss/missions/keyword-alert",
        json={"keyword": "삼다수", "device_uuid": "dev-p-1"},
        headers={"X-Toss-Session": tok_pending_user},
    )
    assert res_p.status_code == 200
    bp = res_p.json()
    assert bp["ok"] is True
    assert bp["keyword"] == "삼다수"
    assert bp["rewarded"] is False
    assert bp["reward_status"] == "pending"
    assert bp["amount_krw"] == 5
    assert len(promo_calls) == 0

    # 2) 프로모션 코드 설정 유저: 2단계 get-key -> execute-promotion 5원 지급 + user_key당 1회 중복 차단
    monkeypatch.setenv("TOSS_PROMO_KEYWORD_CODE", "PROMO_KW_5")
    tok_paid_user = trs.create_toss_session_token("user-paid-1")

    res1 = client.post(
        "/api/toss/missions/keyword-alert",
        json={"keyword": "생수", "device_uuid": "dev-paid-1"},
        headers={"X-Toss-Session": tok_paid_user},
    )
    assert res1.status_code == 200
    b1 = res1.json()
    assert b1["ok"] is True
    assert b1["keyword"] == "생수"
    assert b1["rewarded"] is True
    assert b1["reward_status"] == "paid"
    assert b1["amount_krw"] == 5
    assert len(promo_calls) == 2
    assert promo_calls[0][0].endswith("/api-partner/v1/apps-in-toss/promotion/execute-promotion/get-key")
    assert promo_calls[0][1] == "user-paid-1"
    assert promo_calls[0][2] == {"promotionCode": "PROMO_KW_5", "amount": 5}
    assert promo_calls[1][0].endswith("/api-partner/v1/apps-in-toss/promotion/execute-promotion")
    assert promo_calls[1][1] == "user-paid-1"
    assert promo_calls[1][2] == {"promotionCode": "PROMO_KW_5", "key": "promo-tx-1", "amount": 5}

    # 2-1) TOSS_PROMO_KEYWORD_AMOUNT_KRW=10 환경변수 오버라이드 검증
    monkeypatch.setenv("TOSS_PROMO_KEYWORD_AMOUNT_KRW", "10")
    assert trs.get_keyword_mission_reward_krw() == 10
    me_override = client.get("/api/toss/me", headers={"X-Toss-Session": trs.create_toss_session_token("user-override-10")})
    assert me_override.status_code == 200
    assert me_override.json()["keyword_mission_reward_krw"] == 10
    monkeypatch.delenv("TOSS_PROMO_KEYWORD_AMOUNT_KRW", raising=False)
    assert trs.get_keyword_mission_reward_krw() == 5

    # 다른 키워드로 2번째 요청해도 키워드 알림은 등록되나 리워드는 1회 제한
    res2 = client.post(
        "/api/toss/missions/keyword-alert",
        json={"keyword": "햇반", "device_uuid": "dev-paid-1"},
        headers={"X-Toss-Session": tok_paid_user},
    )
    assert res2.status_code == 200
    b2 = res2.json()
    assert b2["ok"] is True
    assert b2["keyword"] == "햇반"
    assert b2["rewarded"] is False
    assert b2["reward_status"] == "already_claimed"
    assert b2["amount_krw"] == 0
    assert len(promo_calls) == 2

    # 잘못된 키워드(빈 값, 제어문자, 101자) 거부
    assert client.post(
        "/api/toss/missions/keyword-alert",
        json={"keyword": "   "},
        headers={"X-Toss-Session": tok_paid_user},
    ).status_code == 400
    assert client.post(
        "/api/toss/missions/keyword-alert",
        json={"keyword": "생수\x00"},
        headers={"X-Toss-Session": tok_paid_user},
    ).status_code == 400
    assert client.post(
        "/api/toss/missions/keyword-alert",
        json={"keyword": "a" * 101},
        headers={"X-Toss-Session": tok_paid_user},
    ).status_code == 400

    db = SessionCls()
    try:
        dev = db.query(DeviceToken).filter(DeviceToken.device_uuid == "dev-paid-1").first()
        assert dev is not None
        kws = {k.keyword for k in db.query(PushKeyword).filter(PushKeyword.device_token_id == dev.id).all()}
        assert kws == {"생수", "햇반"}
    finally:
        db.close()


def test_toss_shopping_host_allowlist_ssrf_and_sharelink_origin_url(isolated_toss_rewards_env, monkeypatch):
    client, SessionCls = isolated_toss_rewards_env
    tok = trs.create_toss_session_token("user-shop-1")

    blocked_urls = [
        "https://www.coupang.com/vp/products/123",
        "https://smartstore.naver.com/shop/products/123",
        "https://service.toss.im/admin",
        "https://service.toss.im/shopping-discovery-evil/i/1",
        "https://toss.shopping.evil.com/i/123",
        "https://evil-toss.shopping/i/123",
        "http://127.0.0.1/i/123",
        "http://localhost:8080/i/123",
        "http://169.254.169.254/latest/meta-data",
        "http://0177.0.0.1/i/123",
        "https://user:pass@toss.shopping/i/123",
        "javascript:alert(1)",
    ]
    for bad_url in blocked_urls:
        r = client.post(
            "/api/toss/payback/link",
            json={"url": bad_url},
            headers={"X-Toss-Session": tok},
        )
        assert r.status_code == 400, f"Expected 400 for {bad_url}, got {r.status_code}"

    # ShareLink 미설정 시에도 origin 대상 URL에 partner_ref_id + referrer=affiliate 안전 부착
    monkeypatch.delenv("TOSS_SHARELINK_ACCESS_KEY", raising=False)
    r_ok1 = client.post(
        "/api/toss/payback/link",
        json={"url": "https://toss.shopping/i/289214771?foo=bar", "deal_id": 42},
        headers={"X-Toss-Session": tok},
    )
    assert r_ok1.status_code == 200
    d1 = r_ok1.json()
    assert d1["ok"] is True
    assert d1["min_order_krw"] == 10000
    assert d1["reward_krw"] == 300
    assert f"partner_ref_id={d1['partner_ref_id']}" in d1["tracking_url"]
    assert "referrer=affiliate" in d1["tracking_url"]
    assert "foo=bar" in d1["tracking_url"]

    # ShareLink 설정 시 originUrl에 partner_ref_id 부착 검증
    url_utils._TOSS_OAUTH_TOKEN_CACHE.clear()
    url_utils._TOSS_SHARELINK_CACHE.clear()
    url_utils._TOSS_SHARELINK_ORIGIN_CACHE.clear()
    monkeypatch.setenv("TOSS_SHARELINK_ACCESS_KEY", "ak_1")
    monkeypatch.setenv("TOSS_SHARELINK_SECRET_KEY", "sk_1")
    monkeypatch.setenv("TOSS_SHARELINK_PUBLISHER_ID", "pub_1")

    def fake_requests_post(url, data=None, json=None, headers=None, timeout=None):
        class _R:
            def __init__(self, code, body):
                self.status_code = code
                self._body = body

            def json(self):
                return self._body

        if "oauth2.cert.toss.im/token" in url:
            return _R(200, {"access_token": "sl_tok", "expires_in": 7200})
        if "sharelink.toss.im/openapi/links" in url:
            return _R(
                200,
                {
                    "resultType": "SUCCESS",
                    "success": {
                        "shortUrl": "https://toss.shopping/_m/t2656116827",
                        "originUrl": "https://service.toss.im/shopping-discovery/c/2656116827?k=abc&referrer=affiliate",
                    },
                },
            )
        raise AssertionError(f"Unexpected requests.post URL: {url}")

    monkeypatch.setattr(requests, "post", fake_requests_post)
    r_ok2 = client.post(
        "/api/toss/payback/link",
        json={"url": "https://service.toss.im/shopping-discovery/c/2656116827"},
        headers={"X-Toss-Session": tok},
    )
    assert r_ok2.status_code == 200
    d2 = r_ok2.json()
    assert d2["tracking_url"].startswith("https://service.toss.im/shopping-discovery/c/2656116827")
    assert f"partner_ref_id={d2['partner_ref_id']}" in d2["tracking_url"]
    assert "referrer=affiliate" in d2["tracking_url"]
    assert "k=abc" in d2["tracking_url"]

    db = SessionCls()
    try:
        click_row = db.query(TossPaybackClick).filter(TossPaybackClick.partner_ref_id == d2["partner_ref_id"]).first()
        assert click_row is not None
        assert click_row.user_key == "user-shop-1"
    finally:
        db.close()


def test_order_event_payout_threshold_cancel_idempotency_and_webhook_auth(isolated_toss_rewards_env, monkeypatch):
    client, _ = isolated_toss_rewards_env
    monkeypatch.setenv("TOSS_PROMO_PAYBACK_CODE", "PROMO_PAYBACK_300")
    monkeypatch.setenv("TOSS_SHARELINK_WEBHOOK_SECRET", "wh-secret-999")

    promo_calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert "userkey" not in request.headers
        promo_calls.append((
            request.url.path,
            request.headers.get("x-toss-user-key"),
            json.loads(request.content.decode("utf-8")),
        ))
        if request.url.path.endswith("/execute-promotion/get-key"):
            return httpx.Response(200, json={"resultType": "SUCCESS", "success": {"key": "pb-tx"}})
        if request.url.path.endswith("/execute-promotion"):
            return httpx.Response(200, json={"resultType": "SUCCESS", "success": {"key": "pb-tx"}})
        raise AssertionError(f"Unexpected path: {request.url.path}")

    _install_mock_toss_http(monkeypatch, handler)

    tok = trs.create_toss_session_token("user-pb-1")
    link_res = client.post(
        "/api/toss/payback/link",
        json={"url": "https://toss.shopping/i/777777", "deal_id": 101},
        headers={"X-Toss-Session": tok},
    )
    ref_id = link_res.json()["partner_ref_id"]

    # 웹훅 시크릿 불일치/누락 401
    assert client.post(
        "/api/toss/sharelink/order-event",
        json={"partner_ref_id": ref_id, "order_id": "ord-1", "order_status": "구매확정", "order_amount_krw": 15000},
    ).status_code == 401
    assert client.post(
        "/api/toss/sharelink/order-event",
        json={"partner_ref_id": ref_id, "order_id": "ord-1", "order_status": "구매확정", "order_amount_krw": 15000},
        headers={"Authorization": "Bearer wrong-secret"},
    ).status_code == 401

    wh_headers = {"Authorization": "Bearer wh-secret-999"}

    # 1) 10,000원 이상 구매확정 -> 2단계 get-key + execute-promotion 300원 지급
    r_paid = client.post(
        "/api/toss/sharelink/order-event",
        json={"partner_ref_id": ref_id, "order_id": "ord-10000", "order_status": "구매확정", "order_amount_krw": 10000},
        headers=wh_headers,
    )
    assert r_paid.status_code == 200
    assert r_paid.json()["status"] == "paid"
    assert r_paid.json()["amount_krw"] == 300
    assert len(promo_calls) == 2
    assert promo_calls[0][0].endswith("/execute-promotion/get-key")
    assert promo_calls[0][1] == "user-pb-1"
    assert promo_calls[0][2] == {"promotionCode": "PROMO_PAYBACK_300", "amount": 300}
    assert promo_calls[1][0].endswith("/execute-promotion")
    assert promo_calls[1][1] == "user-pb-1"
    assert promo_calls[1][2] == {"promotionCode": "PROMO_PAYBACK_300", "key": "pb-tx", "amount": 300}

    # 동일 order_id 재전송 -> 멱등 처리 (중복 지급 0회)
    r_dup = client.post(
        "/api/toss/sharelink/order-event",
        json={"partner_ref_id": ref_id, "order_id": "ord-10000", "order_status": "CONFIRMED", "order_amount_krw": 10000},
        headers=wh_headers,
    )
    assert r_dup.status_code == 200
    assert r_dup.json()["idempotent"] is True
    assert r_dup.json()["status"] == "paid"
    assert len(promo_calls) == 2

    # 2) 10,000원 미만(9,999원) 구매확정 -> rejected 0원
    r_low = client.post(
        "/api/toss/sharelink/order-event",
        json={"partnerRefId": ref_id, "orderId": "ord-9999", "orderStatus": "CONFIRMED", "orderAmountKrw": 9999},
        headers=wh_headers,
    )
    assert r_low.status_code == 200
    assert r_low.json()["status"] == "rejected"
    assert r_low.json()["amount_krw"] == 0
    assert len(promo_calls) == 2

    # 3) 취소/환불 -> canceled 0원
    r_cancel = client.post(
        "/api/toss/sharelink/order-event",
        json={"partner_ref_id": ref_id, "order_id": "ord-cancel", "order_status": "취소", "order_amount_krw": 25000},
        headers=wh_headers,
    )
    assert r_cancel.status_code == 200
    assert r_cancel.json()["status"] == "canceled"
    assert r_cancel.json()["amount_krw"] == 0

    # 4) 결제완료 후 추후 취소 전이도 canceled / 0원으로 전환
    r_wait = client.post(
        "/api/toss/sharelink/order-event",
        json={"partner_ref_id": ref_id, "order_id": "ord-later-cancel", "order_status": "결제완료", "order_amount_krw": 18000},
        headers=wh_headers,
    )
    assert r_wait.status_code == 200
    assert r_wait.json()["status"] == "pending"
    r_later_cancel = client.post(
        "/api/toss/sharelink/order-event",
        json={"partner_ref_id": ref_id, "order_id": "ord-later-cancel", "order_status": "CANCELED", "order_amount_krw": 18000},
        headers=wh_headers,
    )
    assert r_later_cancel.status_code == 200
    assert r_later_cancel.json()["status"] == "canceled"
    assert r_later_cancel.json()["amount_krw"] == 0

    me = client.get("/api/toss/me", headers={"X-Toss-Session": tok}).json()
    assert me["paid_total_krw"] == 300
    assert me["payback_summary"]["paid_count"] == 1


def test_daily_5000_krw_cap_enforced(isolated_toss_rewards_env, monkeypatch):
    client, SessionCls = isolated_toss_rewards_env
    monkeypatch.setenv("TOSS_PROMO_KEYWORD_CODE", "PROMO_KW_5")
    monkeypatch.setenv("TOSS_PROMO_PAYBACK_CODE", "PROMO_PB_300")

    promo_calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert "userkey" not in request.headers
        promo_calls.append((
            request.url.path,
            request.headers.get("x-toss-user-key"),
            json.loads(request.content.decode("utf-8")),
        ))
        if request.url.path.endswith("/execute-promotion/get-key"):
            return httpx.Response(200, json={"resultType": "SUCCESS", "success": {"key": "ok"}})
        if request.url.path.endswith("/execute-promotion"):
            return httpx.Response(200, json={"resultType": "SUCCESS", "success": {"key": "ok"}})
        raise AssertionError(f"Unexpected path: {request.url.path}")

    _install_mock_toss_http(monkeypatch, handler)

    user_key = "user-cap-1"
    tok = trs.create_toss_session_token(user_key)
    link_res = client.post(
        "/api/toss/payback/link",
        json={"url": "https://toss.shopping/i/888"},
        headers={"X-Toss-Session": tok},
    )
    ref_id = link_res.json()["partner_ref_id"]

    now_utc_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    yesterday_utc_naive = now_utc_naive - timedelta(days=2)

    db = SessionCls()
    try:
        # 어제 적립(한도 미포함) + 오늘 이미 4800원 적립(paid 4500 + pending 300)
        db.add_all([
            TossRewardClaim(
                user_key=user_key,
                claim_type="shopping_payback",
                dedup_key="order:old-1",
                amount_krw=3000,
                status="paid",
                created_at=yesterday_utc_naive,
            ),
            TossRewardClaim(
                user_key=user_key,
                claim_type="shopping_payback",
                dedup_key="order:today-1",
                amount_krw=4500,
                status="paid",
                created_at=now_utc_naive,
            ),
            TossRewardClaim(
                user_key=user_key,
                claim_type="shopping_payback",
                dedup_key="order:today-2",
                amount_krw=300,
                status="pending",
                created_at=now_utc_naive,
            ),
        ])
        db.commit()
    finally:
        db.close()

    # 4800 + 300 = 5100 > 5000 -> 페이백 거부 (API 미호출)
    r_pb = client.post(
        "/api/toss/sharelink/order-event",
        json={"partner_ref_id": ref_id, "order_id": "ord-over-cap", "order_status": "구매확정", "order_amount_krw": 20000},
    )
    assert r_pb.status_code == 200
    assert r_pb.json()["status"] == "rejected"
    assert r_pb.json()["reason"] == "daily_cap_exceeded"
    assert r_pb.json()["amount_krw"] == 0
    assert len(promo_calls) == 0

    # 4800 + 5 = 4805 <= 5000 -> 5원 키워드 미션은 통과 (2단계 호출)!
    r_kw = client.post(
        "/api/toss/missions/keyword-alert",
        json={"keyword": "커피"},
        headers={"X-Toss-Session": tok},
    )
    assert r_kw.status_code == 200
    assert r_kw.json()["reward_status"] == "paid"
    assert r_kw.json()["amount_krw"] == 5
    assert len(promo_calls) == 2
    assert promo_calls[0][0].endswith("/execute-promotion/get-key")
    assert promo_calls[0][1] == user_key
    assert promo_calls[1][0].endswith("/execute-promotion")
    assert promo_calls[1][1] == user_key
    assert promo_calls[1][2] == {"promotionCode": "PROMO_KW_5", "key": "ok", "amount": 5}

    # 일일 총합 4996원으로 올린 뒤 새 유저의 5원 요청도 5001 > 5000이면 차단 확인
    db = SessionCls()
    try:
        db.add(
            TossRewardClaim(
                user_key="user-cap-2",
                claim_type="shopping_payback",
                dedup_key="order:cap2-1",
                amount_krw=4996,
                status="paid",
                created_at=now_utc_naive,
            )
        )
        db.commit()
    finally:
        db.close()

    tok2 = trs.create_toss_session_token("user-cap-2")
    r_kw2 = client.post(
        "/api/toss/missions/keyword-alert",
        json={"keyword": "생수"},
        headers={"X-Toss-Session": tok2},
    )
    assert r_kw2.status_code == 200
    assert r_kw2.json()["rewarded"] is False
    assert r_kw2.json()["reward_status"] == "rejected"
    assert r_kw2.json()["amount_krw"] == 0
    assert len(promo_calls) == 2


def test_unlink_callback_payback_deals_status_and_additive_migration(isolated_toss_rewards_env, tmp_path, monkeypatch):
    client, SessionCls = isolated_toss_rewards_env
    monkeypatch.setenv("TOSS_UNLINK_BASIC_AUTH", "toss_partner:super_secret_pw")
    monkeypatch.setenv("TOSS_PROMO_KEYWORD_CODE", "SECRET_PROMO_CODE_SHOULD_NOT_LEAK")

    # /api/toss/status 는 불리언만 반환하고 시크릿/경로/코드 미노출
    st = client.get("/api/toss/status")
    assert st.status_code == 200
    st_json = st.json()
    assert st_json["ok"] is True
    assert st_json["mtls_configured"] is True
    assert st_json["keyword_promo_configured"] is True
    assert st_json["unlink_auth_configured"] is True
    assert all(isinstance(v, bool) for v in st_json.values())
    assert "SECRET_PROMO_CODE_SHOULD_NOT_LEAK" not in st.text
    assert "super_secret_pw" not in st.text

    # /api/toss/payback/deals 활성 토스쇼핑 딜만 반환
    db = SessionCls()
    try:
        db.add_all([
            Deal(
                source_community_id=1,
                title="[토스쇼핑] 삼다수 2L 24병",
                post_link="https://www.ppomppu.co.kr/1",
                ecommerce_link="https://toss.shopping/i/111222",
                shop_name="토스쇼핑",
                price="14900",
                is_closed=False,
            ),
            Deal(
                source_community_id=1,
                title="[토스쇼핑] 종료된 딜",
                post_link="https://www.ppomppu.co.kr/2",
                ecommerce_link="https://toss.shopping/i/333444",
                shop_name="토스쇼핑",
                price="12900",
                is_closed=True,
            ),
            Deal(
                source_community_id=1,
                title="[쿠팡] 타 쇼핑몰 딜",
                post_link="https://www.ppomppu.co.kr/3",
                ecommerce_link="https://www.coupang.com/vp/products/555",
                shop_name="쿠팡",
                price="15900",
                is_closed=False,
            ),
            Deal(
                source_community_id=1,
                title="[토스쇼핑] 위장 URL 딜",
                post_link="https://www.ppomppu.co.kr/4",
                ecommerce_link="https://evil.com/?q=sharelink.toss.im",
                shop_name="토스쇼핑",
                price="15900",
                is_closed=False,
            ),
            Deal(
                source_community_id=1,
                title="[토스쇼핑] 단축 sharelink 딜",
                post_link="https://www.ppomppu.co.kr/5",
                ecommerce_link="https://sharelink.toss.im/s/abc123",
                shop_name="토스쇼핑",
                price="15900",
                is_closed=False,
            ),
        ])
        db.commit()
    finally:
        db.close()

    deals_res = client.get("/api/toss/payback/deals?limit=10")
    assert deals_res.status_code == 200
    deals_data = deals_res.json()
    assert deals_data["min_order_krw"] == 10000
    assert deals_data["reward_krw"] == 300
    assert len(deals_data["deals"]) == 1
    deal_item = deals_data["deals"][0]
    assert deal_item["title"] == "[토스쇼핑] 삼다수 2L 24병"
    assert deal_item["ecommerce_url"] == "https://toss.shopping/i/111222"
    assert deal_item["post_url"] == "https://www.ppomppu.co.kr/1"
    assert deal_item["ecommerce_link"] == "https://toss.shopping/i/111222"
    assert deal_item["post_link"] == "https://www.ppomppu.co.kr/1"

    # Unlink Basic Auth 검증 및 세션 무효화
    tok = trs.create_toss_session_token("user-unlink-1")
    assert client.get("/api/toss/me", headers={"X-Toss-Session": tok}).status_code == 200

    assert client.post("/api/toss/unlink", json={"userKey": "user-unlink-1"}).status_code == 401
    wrong_b64 = base64.b64encode(b"toss_partner:wrong").decode("ascii")
    assert client.post(
        "/api/toss/unlink",
        json={"userKey": "user-unlink-1"},
        headers={"Authorization": f"Basic {wrong_b64}"},
    ).status_code == 401

    good_b64 = base64.b64encode(b"toss_partner:super_secret_pw").decode("ascii")
    unlink_ok = client.post(
        "/api/toss/unlink",
        json={"userKey": "user-unlink-1", "referrer": "UNLINK"},
        headers={"Authorization": f"Basic {good_b64}"},
    )
    assert unlink_ok.status_code == 200
    assert unlink_ok.json()["unlinked"] is True

    # unlink 이후 기존 X-Toss-Session 사용 차단
    assert client.get("/api/toss/me", headers={"X-Toss-Session": tok}).status_code == 401

    # TOSS_UNLINK_BASIC_AUTH 미설정 + X-Toss-Session 인증 시 타인 userKey unlink IDOR 차단 (403)
    monkeypatch.delenv("TOSS_UNLINK_BASIC_AUTH", raising=False)
    tok_self = trs.create_toss_session_token("user-self-1")
    idor_res = client.post(
        "/api/toss/unlink",
        json={"userKey": "victim-user-999"},
        headers={"X-Toss-Session": tok_self},
    )
    assert idor_res.status_code == 403
    self_unlink_res = client.post(
        "/api/toss/unlink",
        json={"userKey": "user-self-1"},
        headers={"X-Toss-Session": tok_self},
    )
    assert self_unlink_res.status_code == 200
    assert self_unlink_res.json()["unlinked"] is True
    assert client.get("/api/toss/me", headers={"X-Toss-Session": tok_self}).status_code == 401

    db = SessionCls()
    try:
        sess = db.query(TossUserSession).filter(TossUserSession.user_key == "user-unlink-1").first()
        assert sess is not None and sess.unlinked_at is not None
    finally:
        db.close()

    # SQLite additive auto-migration 검증
    legacy_db_path = tmp_path / "legacy_insight_deal.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{legacy_db_path}")
    mgr = DatabaseManager()
    try:
        mgr.ensure_schema_migrations()
        tables = set(inspect(mgr.engine).get_table_names())
        assert {"toss_user_sessions", "toss_reward_claims", "toss_payback_clicks"}.issubset(tables)
    finally:
        mgr.close_all_connections()


def test_sharelink_official_hmac_webhook_multi_item_upgrade_and_reconcile(isolated_toss_rewards_env, monkeypatch):
    import hashlib
    import hmac

    client, SessionCls = isolated_toss_rewards_env
    secret_key = "sharelink-official-client-secret-xyz"
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("TOSS_SHARELINK_SECRET_KEY", secret_key)
    monkeypatch.setenv("TOSS_SHARELINK_WEBHOOK_SECRET", "legacy-shared-secret")
    monkeypatch.setenv("TOSS_PROMO_PAYBACK_CODE", "PROMO_PB_300")
    monkeypatch.setenv("TOSS_SHARELINK_ACCESS_KEY", "sl-ak-1")
    monkeypatch.setenv("TOSS_SHARELINK_PUBLISHER_ID", "pub-123")
    monkeypatch.setenv("ADMIN_API_KEY", "admin-reconcile-secret")

    promo_calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/openapi/order-events"):
            assert request.headers.get("authorization") == "Bearer sl-access-token"
            return httpx.Response(
                200,
                json={
                    "resultType": "SUCCESS",
                    "success": {
                        "events": [
                            {
                                "eventId": "ev-confirm-2",
                                "eventType": "CONFIRM",
                                "orderId": "ord-reconcile-200",
                                "orderProductId": "op-200",
                                "commissionBaseAmount": 18000,
                                "partnerRefId": ref_id,
                            },
                            {
                                "eventId": "ev-no-ref",
                                "eventType": "CONFIRM",
                                "orderId": "ord-ignored",
                                "orderProductId": "op-ignored",
                                "commissionBaseAmount": 25000,
                                "partnerRefId": None,
                            },
                        ],
                        "nextCursor": None,
                        "hasMore": False,
                    },
                },
            )
        assert "userkey" not in request.headers
        promo_calls.append((
            request.url.path,
            request.headers.get("x-toss-user-key"),
            json.loads(request.content.decode("utf-8")),
        ))
        if request.url.path.endswith("/execute-promotion/get-key"):
            return httpx.Response(200, json={"resultType": "SUCCESS", "success": {"key": "ok"}})
        if request.url.path.endswith("/execute-promotion"):
            return httpx.Response(200, json={"resultType": "SUCCESS", "success": {"key": "ok"}})
        raise AssertionError(f"Unexpected path: {request.url.path}")

    _install_mock_toss_http(monkeypatch, handler)
    monkeypatch.setattr(trs, "_get_toss_sharelink_access_token", lambda *a, **k: "sl-access-token")

    tok = trs.create_toss_session_token("user-hmac-1")
    link_res = client.post(
        "/api/toss/payback/link",
        json={"url": "https://toss.shopping/i/777888"},
        headers={"X-Toss-Session": tok},
    )
    ref_id = link_res.json()["partner_ref_id"]

    def sign_raw(raw_bytes: bytes, trans_time_str: str) -> dict[str, str]:
        sig_b64 = base64.b64encode(
            hmac.new(
                secret_key.encode("utf-8"),
                raw_bytes + b":" + trans_time_str.encode("utf-8"),
                hashlib.sha256,
            ).digest()
        ).decode("ascii")
        return {
            "Content-Type": "application/json",
            "sharelink-webhook-transmission-time": trans_time_str,
            "sharelink-webhook-signature": f"v1:{sig_b64}",
        }

    now_kst_iso = datetime.now(timezone(timedelta(hours=9))).isoformat(timespec="seconds")

    # 1) 서명 불일치 / 만료 시각 / v1: 누락은 레거시 비밀키가 함께 있어도 절대 폴백 없이 401
    valid_payload = json.dumps(
        {
            "eventId": "ev-hmac-1",
            "eventType": "CONFIRM",
            "orderId": "ord-hmac-100",
            "orderProductId": "op-100",
            "commissionBaseAmount": 30000,
            "partnerRefId": ref_id,
        }
    ).encode("utf-8")

    # 변조된 본문 + legacy secret 동시 전송 -> 401
    bad_headers = sign_raw(valid_payload, now_kst_iso)
    bad_headers["X-Webhook-Secret"] = "legacy-shared-secret"
    tampered_body = valid_payload.replace(b"30000", b"99999")
    assert (
        client.post("/api/toss/sharelink/order-event", content=tampered_body, headers=bad_headers).status_code
        == 401
    )

    # 만료 시각 (> 5분 전) -> 401
    expired_iso = (datetime.now(timezone(timedelta(hours=9))) - timedelta(minutes=6)).isoformat(timespec="seconds")
    assert (
        client.post(
            "/api/toss/sharelink/order-event",
            content=valid_payload,
            headers=sign_raw(valid_payload, expired_iso),
        ).status_code
        == 401
    )

    # v1: 프리픽스 누락 -> 401
    no_prefix_headers = sign_raw(valid_payload, now_kst_iso)
    no_prefix_headers["sharelink-webhook-signature"] = no_prefix_headers["sharelink-webhook-signature"][3:]
    assert (
        client.post("/api/toss/sharelink/order-event", content=valid_payload, headers=no_prefix_headers).status_code
        == 401
    )

    # 2) 정상 토스 HMAC 서명 + 공식 payload (eventType=CONFIRM, commissionBaseAmount=30000) -> 200 paid
    ok_res = client.post(
        "/api/toss/sharelink/order-event",
        content=valid_payload,
        headers=sign_raw(valid_payload, now_kst_iso),
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["status"] == "paid"
    assert ok_res.json()["amount_krw"] == 300
    assert len(promo_calls) == 2
    assert promo_calls[0][0].endswith("/execute-promotion/get-key")
    assert promo_calls[1][0].endswith("/execute-promotion")
    assert promo_calls[1][1] == "user-hmac-1"
    assert promo_calls[1][2] == {"promotionCode": "PROMO_PB_300", "key": "ok", "amount": 300}

    # 3) 다품목 동일 주문 업그레이드 (5,000원 rejected -> 후속 15,000원 CONFIRM 시 paid 전환)
    small_payload = json.dumps(
        {
            "eventId": "ev-small-1",
            "eventType": "CONFIRM",
            "orderId": "ord-multi-1",
            "orderProductId": "op-m1",
            "commissionBaseAmount": 5000,
            "partnerRefId": ref_id,
        }
    ).encode("utf-8")
    r_small = client.post(
        "/api/toss/sharelink/order-event",
        content=small_payload,
        headers=sign_raw(small_payload, now_kst_iso),
    )
    assert r_small.status_code == 200
    assert r_small.json()["status"] == "rejected"
    assert r_small.json()["reason"] == "order_amount_below_minimum"

    big_payload = json.dumps(
        {
            "eventId": "ev-big-2",
            "eventType": "CONFIRM",
            "orderId": "ord-multi-1",
            "orderProductId": "op-m2",
            "commissionBaseAmount": 15000,
            "partnerRefId": ref_id,
        }
    ).encode("utf-8")
    r_big = client.post(
        "/api/toss/sharelink/order-event",
        content=big_payload,
        headers=sign_raw(big_payload, now_kst_iso),
    )
    assert r_big.status_code == 200
    assert r_big.json()["status"] == "paid"
    assert r_big.json()["amount_krw"] == 300
    assert len(promo_calls) == 4

    # 4) Pull 대사 엔드포인트 권한 검증 및 실행
    assert client.post("/api/toss/sharelink/reconcile").status_code == 401
    assert client.post("/api/toss/sharelink/reconcile", headers={"X-Admin-Key": "wrong"}).status_code == 401
    rec_res = client.post(
        "/api/toss/sharelink/reconcile?size=50",
        headers={"X-Admin-Key": "admin-reconcile-secret"},
    )
    assert rec_res.status_code == 200
    rec_data = rec_res.json()
    assert rec_data["ok"] is True
    assert rec_data["fetched"] == 2
    assert rec_data["processed"] == 1
    assert rec_data["skipped"] == 1
    assert rec_data["errors"] == 0
    assert len(promo_calls) == 6

    me = client.get("/api/toss/me", headers={"X-Toss-Session": tok}).json()
    assert me["paid_total_krw"] == 900
    assert me["payback_summary"]["paid_count"] == 3


def test_toss_promotion_test_call_endpoint(isolated_toss_rewards_env, monkeypatch):
    client, _ = isolated_toss_rewards_env
    promo_calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert "userkey" not in request.headers
        promo_calls.append((
            request.url.path,
            request.headers.get("x-toss-user-key"),
            json.loads(request.content.decode("utf-8")),
        ))
        if request.url.path.endswith("/execute-promotion/get-key"):
            return httpx.Response(200, json={"resultType": "SUCCESS", "success": {"key": "test-key-777"}})
        if request.url.path.endswith("/execute-promotion"):
            return httpx.Response(200, json={"resultType": "SUCCESS", "success": {"key": "test-key-777"}})
        raise AssertionError(f"Unexpected path: {request.url.path}")

    _install_mock_toss_http(monkeypatch, handler)

    # ADMIN_API_KEY 미설정 시 503
    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    assert (
        client.post(
            "/api/toss/promotions/test-call",
            json={"promotion_code": "TEST_PROMO_01"},
            headers={"X-Admin-Key": "any"},
        ).status_code
        == 503
    )

    monkeypatch.setenv("ADMIN_API_KEY", "admin-test-call-secret")

    # 401 without valid X-Admin-Key
    assert client.post("/api/toss/promotions/test-call", json={"promotion_code": "TEST_PROMO_01"}).status_code == 401
    assert (
        client.post(
            "/api/toss/promotions/test-call",
            json={"promotion_code": "TEST_PROMO_01"},
            headers={"X-Admin-Key": "wrong-key"},
        ).status_code
        == 401
    )

    # 400 if promotion_code lacks TEST_ prefix, test_user_key is empty, or non-positive amount
    admin_hdr = {"X-Admin-Key": "admin-test-call-secret"}
    assert (
        client.post(
            "/api/toss/promotions/test-call",
            json={"promotion_code": "REAL_PROMO_01", "test_user_key": "TEST_USER_01"},
            headers=admin_hdr,
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/toss/promotions/test-call",
            json={"promotion_code": "TEST_PROMO_01", "test_user_key": "   "},
            headers=admin_hdr,
        ).status_code
        == 400
    )
    assert (
        client.post(
            "/api/toss/promotions/test-call",
            json={"promotion_code": "TEST_PROMO_01", "test_user_key": "TEST_USER_01", "amount_krw": 0},
            headers=admin_hdr,
        ).status_code
        == 400
    )
    assert len(promo_calls) == 0

    # 실제 토스 숫자형 userKey + TEST_ 프로모션 코드도 허용되어 200 SUCCESS 반환
    res_real_user = client.post(
        "/api/toss/promotions/test-call",
        json={"promotion_code": "TEST_PROMO_01", "amount_krw": 5, "test_user_key": "4455667788"},
        headers=admin_hdr,
    )
    assert res_real_user.status_code == 200
    assert res_real_user.json()["ok"] is True
    assert promo_calls[0][1] == "4455667788"
    promo_calls.clear()

    # 200 {ok: True} when valid mock 2-step API succeeds
    res_ok = client.post(
        "/api/toss/promotions/test-call",
        json={"promotion_code": "TEST_PROMO_01", "amount_krw": 5, "test_user_key": "TEST_USER_01"},
        headers=admin_hdr,
    )
    assert res_ok.status_code == 200
    data = res_ok.json()
    assert data["ok"] is True
    assert data["step"] == "execute-promotion"
    assert data["key_issued"] is True
    assert data["result_type"] == "SUCCESS"
    assert len(promo_calls) == 2
    assert promo_calls[0] == (
        "/api-partner/v1/apps-in-toss/promotion/execute-promotion/get-key",
        "TEST_USER_01",
        {"promotionCode": "TEST_PROMO_01", "amount": 5},
    )
    assert promo_calls[1] == (
        "/api-partner/v1/apps-in-toss/promotion/execute-promotion",
        "TEST_USER_01",
        {"promotionCode": "TEST_PROMO_01", "key": "test-key-777", "amount": 5},
    )


def test_oauth2_and_unlink_spec_edge_cases(isolated_toss_rewards_env, monkeypatch):
    client, SessionCls = isolated_toss_rewards_env

    # 1) integer userKey=0 coercion + non-dict error / FAIL unwrapping in exchange_toss_login_code
    def oauth_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/user/oauth2/generate-token"):
            body = json.loads(request.content.decode("utf-8"))
            if body["authorizationCode"] == "fail-code":
                return httpx.Response(200, json={"resultType": "FAIL", "error": {"errorCode": "INVALID_GRANT"}})
            return httpx.Response(200, json={"resultType": "SUCCESS", "success": {"accessToken": "tok-zero"}})
        if request.url.path.endswith("/user/oauth2/login-me"):
            return httpx.Response(200, json={"resultType": "SUCCESS", "success": {"userKey": 0}})
        raise AssertionError(f"Unexpected path: {request.url.path}")

    _install_mock_toss_http(monkeypatch, oauth_handler)

    fail_res = client.post("/api/toss/auth/login", json={"authorizationCode": "fail-code", "referrer": "SANDBOX"})
    assert fail_res.status_code == 502

    zero_res = client.post("/api/toss/auth/login", json={"authorizationCode": "ok-zero", "referrer": "SANDBOX"})
    assert zero_res.status_code == 200
    assert trs.verify_toss_session_token(zero_res.json()["session_token"]) == "0"

    # 2) GET /api/toss/unlink with plain-text Basic Auth secret (without ':') + integer/query userKey & referrer
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("TOSS_UNLINK_BASIC_AUTH", "plain-unlink-secret")
    tok_get = trs.create_toss_session_token("443731103")
    assert client.get("/api/toss/me", headers={"X-Toss-Session": tok_get}).status_code == 200

    plain_b64 = base64.b64encode(b"plain-unlink-secret").decode("ascii")
    get_unlink = client.get(
        "/api/toss/unlink?userKey=443731103&referrer=WITHDRAWAL_TOSS",
        headers={"Authorization": f"Basic {plain_b64}"},
    )
    assert get_unlink.status_code == 200
    assert get_unlink.json()["unlinked"] is True
    assert get_unlink.json()["referrer"] == "WITHDRAWAL_TOSS"
    assert client.get("/api/toss/me", headers={"X-Toss-Session": tok_get}).status_code == 401

    # 3) POST /api/toss/unlink with integer userKey in JSON body
    tok_int = trs.create_toss_session_token("99887766")
    post_int_unlink = client.post(
        "/api/toss/unlink",
        json={"userKey": 99887766, "referrer": "UNLINK"},
        headers={"Authorization": f"Basic {plain_b64}"},
    )
    assert post_int_unlink.status_code == 200
    assert post_int_unlink.json()["unlinked"] is True
    assert post_int_unlink.json()["referrer"] == "UNLINK"
    assert client.get("/api/toss/me", headers={"X-Toss-Session": tok_int}).status_code == 401

    # 4) Production self-unlink via X-Toss-Session even when TOSS_UNLINK_BASIC_AUTH is configured (with IDOR guard)
    tok_self_prod = trs.create_toss_session_token("user-prod-self-1")
    assert (
        client.post(
            "/api/toss/unlink",
            json={"userKey": "other-user"},
            headers={"X-Toss-Session": tok_self_prod},
        ).status_code
        == 403
    )
    self_prod = client.post(
        "/api/toss/unlink",
        headers={"X-Toss-Session": tok_self_prod},
    )
    assert self_prod.status_code == 200
    assert self_prod.json()["unlinked"] is True
    assert client.get("/api/toss/me", headers={"X-Toss-Session": tok_self_prod}).status_code == 401

    db = SessionCls()
    try:
        row = db.query(TossUserSession).filter(TossUserSession.user_key == "user-prod-self-1").first()
        assert row is not None and row.unlinked_at is not None
    finally:
        db.close()


def test_failed_keyword_claim_retries_via_cas_and_blocks_duplicate_error(isolated_toss_rewards_env, monkeypatch):
    client, SessionCls = isolated_toss_rewards_env
    monkeypatch.setenv("TOSS_PROMO_KEYWORD_CODE", "PROMO_KW_RETRY")
    mode = {"behavior": "fail_4109"}
    promo_calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        promo_calls.append(request.url.path)
        if request.url.path.endswith("/execute-promotion/get-key"):
            return httpx.Response(200, json={"resultType": "SUCCESS", "success": {"key": "retry-key-1"}})
        if request.url.path.endswith("/execute-promotion"):
            if mode["behavior"] == "fail_4109":
                return httpx.Response(
                    200,
                    json={"resultType": "FAIL", "error": {"errorCode": "4109", "reason": "프로모션이 실행중이 아니에요"}},
                )
            if mode["behavior"] == "fail_duplicate":
                return httpx.Response(
                    200,
                    json={"resultType": "FAIL", "error": {"errorCode": "4114", "reason": "이미 지급된 프로모션입니다"}},
                )
            return httpx.Response(200, json={"resultType": "SUCCESS", "success": {"key": "retry-key-1"}})
        raise AssertionError(f"Unexpected path: {request.url.path}")

    _install_mock_toss_http(monkeypatch, handler)

    # 1) 4109 일시 실패 시 status=failed 기록 & /api/toss/me keyword_mission_claimed=False 유지
    tok_retry = trs.create_toss_session_token("user-retry-1")
    r_fail = client.post(
        "/api/toss/missions/keyword-alert",
        json={"keyword": "생수"},
        headers={"X-Toss-Session": tok_retry},
    )
    assert r_fail.status_code == 200
    assert r_fail.json()["rewarded"] is False
    assert r_fail.json()["reward_status"] == "failed"

    me_after_fail = client.get("/api/toss/me", headers={"X-Toss-Session": tok_retry})
    assert me_after_fail.status_code == 200
    assert me_after_fail.json()["keyword_mission_claimed"] is False

    # 2) 프로모션 활성화 후 재시도 -> CAS 선점으로 1회 지급(paid) 완료 및 이후 already_claimed 차단
    mode["behavior"] = "success"
    r_retry = client.post(
        "/api/toss/missions/keyword-alert",
        json={"keyword": "햇반"},
        headers={"X-Toss-Session": tok_retry},
    )
    assert r_retry.status_code == 200
    assert r_retry.json()["rewarded"] is True
    assert r_retry.json()["reward_status"] == "paid"
    assert r_retry.json()["amount_krw"] == 5

    me_after_paid = client.get("/api/toss/me", headers={"X-Toss-Session": tok_retry})
    assert me_after_paid.status_code == 200
    assert me_after_paid.json()["keyword_mission_claimed"] is True

    calls_before_dup = len(promo_calls)
    r_dup = client.post(
        "/api/toss/missions/keyword-alert",
        json={"keyword": "치킨"},
        headers={"X-Toss-Session": tok_retry},
    )
    assert r_dup.status_code == 200
    assert r_dup.json()["rewarded"] is False
    assert r_dup.json()["reward_status"] == "already_claimed"
    assert len(promo_calls) == calls_before_dup

    # 3) 토스 API가 중복 지급(4114 / 이미 지급) 반환 시 status=rejected 확정으로 무한 재시도 차단
    mode["behavior"] = "fail_duplicate"
    tok_dup_api = trs.create_toss_session_token("user-dup-api-1")
    r_api_dup = client.post(
        "/api/toss/missions/keyword-alert",
        json={"keyword": "커피"},
        headers={"X-Toss-Session": tok_dup_api},
    )
    assert r_api_dup.status_code == 200
    assert r_api_dup.json()["rewarded"] is False
    assert r_api_dup.json()["reward_status"] == "rejected"

    calls_after_rejected = len(promo_calls)
    r_api_dup2 = client.post(
        "/api/toss/missions/keyword-alert",
        json={"keyword": "라떼"},
        headers={"X-Toss-Session": tok_dup_api},
    )
    assert r_api_dup2.status_code == 200
    assert r_api_dup2.json()["reward_status"] == "already_claimed"
    assert len(promo_calls) == calls_after_rejected
