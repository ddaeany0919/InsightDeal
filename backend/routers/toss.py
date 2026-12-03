import base64
from datetime import datetime, timezone
import hashlib
import hmac
import json
import logging
import os
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from backend.core.url_utils import is_toss_shopping_url
from backend.core.utils import to_utc_iso
from backend.database import models
from backend.database.session import get_db_session
from backend.services.toss_rewards_service import (
    PAYBACK_MIN_ORDER_KRW,
    PAYBACK_REWARD_KRW,
    TossAuthError,
    TossConfigError,
    TossUpstreamError,
    TossValidationError,
    claim_keyword_mission,
    create_payback_tracking_link,
    create_toss_session_token,
    exchange_toss_login_code,
    get_toss_rewards_status,
    get_user_rewards_summary,
    handle_toss_order_event,
    is_toss_user_unlinked,
    mark_toss_user_unlinked,
    mask_user_key,
    reconcile_toss_sharelink_order_events,
    run_toss_promotion_test_call,
    upsert_toss_user_session,
    verify_toss_session_token,
)


class TossPromotionTestCallReq(BaseModel):
    promotion_code: str
    amount_krw: int = 5
    test_user_key: str = "TEST_INSIGHTDEAL_USER_01"

router = APIRouter()
logger = logging.getLogger(__name__)


class TossLoginReq(BaseModel):
    authorization_code: Optional[str] = None
    authorizationCode: Optional[str] = None
    referrer: str = "DEFAULT"
    device_uuid: Optional[str] = None
    deviceUuid: Optional[str] = None


class TossKeywordMissionReq(BaseModel):
    keyword: str
    device_uuid: Optional[str] = None
    deviceUuid: Optional[str] = None


class TossPaybackLinkReq(BaseModel):
    url: str
    deal_id: Optional[int] = None
    dealId: Optional[int] = None


def require_toss_session(
    x_toss_session: Optional[str] = Header(default=None, alias="X-Toss-Session"),
    db: Session = Depends(get_db_session),
) -> str:
    try:
        user_key = verify_toss_session_token(x_toss_session)
    except TossAuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    if is_toss_user_unlinked(db, user_key):
        raise HTTPException(status_code=401, detail="Toss session has been unlinked")
    return user_key


def _verify_basic_auth_header(auth_header: Optional[str], expected_raw: str) -> bool:
    raw = (auth_header or "").strip()
    if not raw.lower().startswith("basic "):
        return False
    provided_b64 = raw[6:].strip()
    expected = expected_raw.strip()
    if not expected:
        return False
    if expected.lower().startswith("basic "):
        expected_b64 = expected[6:].strip()
        return hmac.compare_digest(provided_b64, expected_b64)
    encoded_expected = base64.b64encode(expected.encode("utf-8")).decode("ascii")
    if ":" in expected:
        return hmac.compare_digest(provided_b64, encoded_expected)
    match_raw = hmac.compare_digest(provided_b64, expected)
    match_encoded = hmac.compare_digest(provided_b64, encoded_expected)
    return bool(match_raw or match_encoded)


def _verify_sharelink_webhook(request: Request, raw_body: bytes) -> None:
    trans_time = (request.headers.get("sharelink-webhook-transmission-time") or "").strip()
    sig_header = (request.headers.get("sharelink-webhook-signature") or "").strip()

    # 토스 쉐어링크 공식 HMAC-SHA256 서명 경로 (헤더가 하나라도 존재하면 폴백 없이 엄격 검증)
    if trans_time or sig_header:
        if not trans_time or not sig_header or not sig_header.startswith("v1:"):
            raise HTTPException(
                status_code=401,
                detail="Invalid ShareLink webhook signature headers",
            )
        try:
            sent_at = datetime.fromisoformat(trans_time.replace("Z", "+00:00"))
        except Exception:
            raise HTTPException(
                status_code=401,
                detail="Expired or invalid ShareLink webhook timestamp",
            )
        if sent_at.tzinfo is None:
            raise HTTPException(
                status_code=401,
                detail="Expired or invalid ShareLink webhook timestamp",
            )
        now_utc = datetime.now(timezone.utc)
        if abs((now_utc - sent_at.astimezone(timezone.utc)).total_seconds()) > 300:
            raise HTTPException(
                status_code=401,
                detail="Expired or invalid ShareLink webhook timestamp",
            )

        secret = os.getenv("TOSS_SHARELINK_SECRET_KEY", "").strip()
        if not secret:
            raise HTTPException(
                status_code=503,
                detail="TOSS_SHARELINK_SECRET_KEY is not configured",
            )

        expected_digest = hmac.new(
            secret.encode("utf-8"),
            raw_body + b":" + trans_time.encode("utf-8"),
            hashlib.sha256,
        ).digest()
        try:
            received_digest = base64.b64decode(sig_header[3:].strip(), validate=True)
        except Exception:
            raise HTTPException(
                status_code=401,
                detail="Invalid ShareLink webhook signature",
            )
        if len(received_digest) != len(expected_digest) or not hmac.compare_digest(
            received_digest, expected_digest
        ):
            raise HTTPException(
                status_code=401,
                detail="Invalid ShareLink webhook signature",
            )
        return

    # 레거시/내부 호출용 공유 시크릿 폴백 (HMAC 헤더가 없는 경우에만)
    expected = os.getenv("TOSS_SHARELINK_WEBHOOK_SECRET", "").strip()
    if not expected:
        env = os.getenv("ENV", "development").strip().lower()
        if env in ("production", "prod") or env.startswith("prod"):
            if os.getenv("TOSS_SHARELINK_SECRET_KEY", "").strip():
                raise HTTPException(
                    status_code=401,
                    detail="ShareLink webhook signature headers are required",
                )
            raise HTTPException(
                status_code=503,
                detail="TOSS_SHARELINK_WEBHOOK_SECRET is not configured",
            )
        return

    auth_hdr = (request.headers.get("authorization") or "").strip()
    bearer_token = ""
    if auth_hdr.lower().startswith("bearer "):
        bearer_token = auth_hdr[7:].strip()

    provided = (
        bearer_token
        or (request.headers.get("x-toss-webhook-secret") or "").strip()
        or (request.headers.get("x-sharelink-secret") or "").strip()
        or (request.headers.get("x-webhook-secret") or "").strip()
    )
    if not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Invalid webhook secret")


@router.post("/auth/login")
def toss_auth_login(
    req: TossLoginReq,
    db: Session = Depends(get_db_session),
):
    code = (req.authorization_code or req.authorizationCode or "").strip()
    device_uuid = (req.device_uuid or req.deviceUuid or "").strip() or None
    try:
        user_key = exchange_toss_login_code(code, referrer=req.referrer)
    except TossValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except TossConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except TossUpstreamError as exc:
        raise HTTPException(status_code=502, detail=str(exc))

    upsert_toss_user_session(db, user_key, device_uuid=device_uuid)
    session_token = create_toss_session_token(user_key)
    summary = get_user_rewards_summary(db, user_key)
    return {
        "authenticated": True,
        "user_key_masked": summary["user_key_masked"],
        "session_token": session_token,
        "keyword_mission_claimed": summary["keyword_mission_claimed"],
        "payback_summary": summary["payback_summary"],
    }


@router.get("/me")
def toss_get_me(
    user_key: str = Depends(require_toss_session),
    db: Session = Depends(get_db_session),
):
    return get_user_rewards_summary(db, user_key)


def _coerce_user_key(raw_value: Any) -> str:
    if raw_value is None or isinstance(raw_value, bool):
        return ""
    return str(raw_value).strip()


def _handle_toss_unlink(
    request: Request,
    db: Session,
    payload: Optional[dict[str, Any]] = None,
    user_key_camel: Optional[str] = None,
    user_key_snake: Optional[str] = None,
    referrer_query: Optional[str] = None,
    x_toss_session: Optional[str] = None,
) -> dict[str, Any]:
    expected_basic = os.getenv("TOSS_UNLINK_BASIC_AUTH", "").strip()
    auth_header = (request.headers.get("authorization") or "").strip()
    has_session_header = bool(x_toss_session and x_toss_session.strip())
    session_user_key: Optional[str] = None

    if auth_header:
        if expected_basic:
            if not _verify_basic_auth_header(auth_header, expected_basic):
                raise HTTPException(
                    status_code=401,
                    detail="Invalid Basic Auth credentials",
                    headers={"WWW-Authenticate": "Basic"},
                )
        else:
            env = os.getenv("ENV", "development").strip().lower()
            if env in ("production", "prod") or env.startswith("prod"):
                raise HTTPException(
                    status_code=503,
                    detail="TOSS_UNLINK_BASIC_AUTH is not configured",
                )
            if has_session_header:
                try:
                    session_user_key = verify_toss_session_token(x_toss_session)
                except TossAuthError as exc:
                    raise HTTPException(status_code=401, detail=str(exc))
    elif has_session_header:
        try:
            session_user_key = verify_toss_session_token(x_toss_session)
        except TossAuthError as exc:
            raise HTTPException(status_code=401, detail=str(exc))
    elif expected_basic:
        raise HTTPException(
            status_code=401,
            detail="Invalid Basic Auth credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    else:
        env = os.getenv("ENV", "development").strip().lower()
        if env in ("production", "prod") or env.startswith("prod"):
            raise HTTPException(
                status_code=503,
                detail="TOSS_UNLINK_BASIC_AUTH is not configured",
            )

    body = payload if isinstance(payload, dict) else {}
    target_user_key = ""
    for candidate in (
        body.get("userKey"),
        body.get("user_key"),
        user_key_camel,
        user_key_snake,
    ):
        coerced = _coerce_user_key(candidate)
        if coerced:
            target_user_key = coerced
            break

    if session_user_key is not None:
        if target_user_key and target_user_key != session_user_key:
            raise HTTPException(
                status_code=403,
                detail="X-Toss-Session does not match target userKey",
            )
        target_user_key = session_user_key

    if not target_user_key:
        raise HTTPException(status_code=400, detail="userKey is required")

    raw_referrer = body.get("referrer") if body.get("referrer") is not None else referrer_query
    clean_referrer = str(raw_referrer).strip() if raw_referrer is not None else ""
    if clean_referrer:
        logger.info(
            "[TossUnlink] user_key=%s referrer=%s",
            mask_user_key(target_user_key),
            clean_referrer[:64],
        )

    mark_toss_user_unlinked(db, target_user_key)
    res_payload: dict[str, Any] = {
        "ok": True,
        "unlinked": True,
        "user_key_masked": mask_user_key(target_user_key),
    }
    if clean_referrer:
        res_payload["referrer"] = clean_referrer
    return res_payload


@router.get("/unlink")
def toss_unlink_callback_get(
    request: Request,
    userKey: Optional[str] = Query(default=None),
    user_key_query: Optional[str] = Query(default=None, alias="user_key"),
    referrer: Optional[str] = Query(default=None),
    x_toss_session: Optional[str] = Header(default=None, alias="X-Toss-Session"),
    db: Session = Depends(get_db_session),
):
    return _handle_toss_unlink(
        request=request,
        db=db,
        user_key_camel=userKey,
        user_key_snake=user_key_query,
        referrer_query=referrer,
        x_toss_session=x_toss_session,
    )


@router.post("/unlink")
def toss_unlink_callback(
    request: Request,
    payload: Optional[dict[str, Any]] = Body(default=None),
    userKey: Optional[str] = Query(default=None),
    user_key_query: Optional[str] = Query(default=None, alias="user_key"),
    referrer: Optional[str] = Query(default=None),
    x_toss_session: Optional[str] = Header(default=None, alias="X-Toss-Session"),
    db: Session = Depends(get_db_session),
):
    return _handle_toss_unlink(
        request=request,
        db=db,
        payload=payload,
        user_key_camel=userKey,
        user_key_snake=user_key_query,
        referrer_query=referrer,
        x_toss_session=x_toss_session,
    )


@router.post("/missions/keyword-alert")
def toss_keyword_alert_mission(
    req: TossKeywordMissionReq,
    user_key: str = Depends(require_toss_session),
    db: Session = Depends(get_db_session),
):
    device_uuid = (req.device_uuid or req.deviceUuid or "").strip() or None
    try:
        return claim_keyword_mission(
            db,
            user_key=user_key,
            keyword=req.keyword,
            device_uuid=device_uuid,
        )
    except TossValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/payback/link")
def toss_create_payback_link(
    req: TossPaybackLinkReq,
    user_key: str = Depends(require_toss_session),
    db: Session = Depends(get_db_session),
):
    deal_id = req.deal_id if req.deal_id is not None else req.dealId
    try:
        return create_payback_tracking_link(
            db,
            user_key=user_key,
            target_url=req.url,
            deal_id=deal_id,
        )
    except TossValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/payback/deals")
def toss_get_payback_deals(
    limit: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db_session),
):
    rows = (
        db.query(models.Deal)
        .filter(
            models.Deal.is_closed == False,  # noqa: E712
            models.Deal.ecommerce_link.isnot(None),
            or_(
                models.Deal.ecommerce_link.ilike("%toss.shopping%"),
                models.Deal.ecommerce_link.ilike("%service.toss.im/shopping-discovery%"),
                models.Deal.shop_name == "토스쇼핑",
            ),
        )
        .order_by(models.Deal.indexed_at.desc(), models.Deal.id.desc())
        .limit(min(100, limit * 2))
        .all()
    )

    deals: list[dict[str, Any]] = []
    for d in rows:
        link = (d.ecommerce_link or "").strip()
        if not link or not is_toss_shopping_url(link):
            continue

        deals.append(
            {
                "id": d.id,
                "title": d.title,
                "price": d.price,
                "shipping_fee": d.shipping_fee,
                "shop_name": d.shop_name or "토스쇼핑",
                "image_url": d.image_url,
                "ecommerce_url": link,
                "post_url": d.post_link,
                "ecommerce_link": link,
                "post_link": d.post_link,
                "category": d.category,
                "indexed_at": to_utc_iso(d.indexed_at),
                "min_order_krw": PAYBACK_MIN_ORDER_KRW,
                "reward_krw": PAYBACK_REWARD_KRW,
            }
        )
        if len(deals) >= limit:
            break

    return {
        "deals": deals,
        "min_order_krw": PAYBACK_MIN_ORDER_KRW,
        "reward_krw": PAYBACK_REWARD_KRW,
    }


@router.post("/sharelink/order-event")
async def toss_sharelink_order_event(
    request: Request,
    db: Session = Depends(get_db_session),
):
    raw_body = await request.body()
    _verify_sharelink_webhook(request, raw_body)
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail="Invalid order event payload")
    try:
        return handle_toss_order_event(db, payload, payout_timeout=2.5)
    except TossValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/sharelink/reconcile")
def toss_sharelink_reconcile(
    size: int = Query(default=50, ge=1, le=100),
    x_admin_key: Optional[str] = Header(default=None, alias="X-Admin-Key"),
    db: Session = Depends(get_db_session),
):
    expected_admin = os.getenv("ADMIN_API_KEY", "").strip()
    if not expected_admin:
        raise HTTPException(status_code=503, detail="ADMIN_API_KEY is not configured")
    provided = (x_admin_key or "").strip()
    if not provided or not hmac.compare_digest(provided, expected_admin):
        raise HTTPException(status_code=401, detail="Invalid admin key")
    return reconcile_toss_sharelink_order_events(db, size=size)


@router.post("/promotions/test-call")
def toss_promotion_test_call(
    req: TossPromotionTestCallReq,
    x_admin_key: Optional[str] = Header(default=None, alias="X-Admin-Key"),
):
    expected_admin = os.getenv("ADMIN_API_KEY", "").strip()
    if not expected_admin:
        raise HTTPException(status_code=503, detail="ADMIN_API_KEY is not configured")
    provided = (x_admin_key or "").strip()
    if not provided or not hmac.compare_digest(provided, expected_admin):
        raise HTTPException(status_code=401, detail="Invalid admin key")
    try:
        return run_toss_promotion_test_call(
            promotion_code=req.promotion_code,
            amount_krw=req.amount_krw,
            test_user_key=req.test_user_key,
        )
    except TossValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except TossConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc))


@router.get("/status")
def toss_runtime_status():
    return get_toss_rewards_status()
