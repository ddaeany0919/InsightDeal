from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import logging
import os
import re
from typing import Any, Optional
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
import uuid

import httpx
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.core.url_utils import (
    _get_toss_sharelink_access_token,
    create_toss_sharelink_details,
    is_toss_sharelink_configured,
    is_toss_shopping_url,
)
from backend.core.utils import to_utc_iso
from backend.database import models

logger = logging.getLogger(__name__)

_DEFAULT_API_BASE = "https://apps-in-toss-api.toss.im"
_OAUTH_TOKEN_PATH = "/api-partner/v1/apps-in-toss/user/oauth2/generate-token"
_LOGIN_ME_PATH = "/api-partner/v1/apps-in-toss/user/oauth2/login-me"
_GET_PROMOTION_KEY_PATH = "/api-partner/v1/apps-in-toss/promotion/execute-promotion/get-key"
_EXECUTE_PROMOTION_PATH = "/api-partner/v1/apps-in-toss/promotion/execute-promotion"

KEYWORD_MISSION_REWARD_KRW = 5
PAYBACK_MIN_ORDER_KRW = 10000
PAYBACK_REWARD_KRW = 300


def get_keyword_mission_reward_krw() -> int:
    """키워드 알림 첫 등록 리워드 금액(기본 5원, TOSS_PROMO_KEYWORD_AMOUNT_KRW 오버라이드 허용)."""
    raw = os.getenv("TOSS_PROMO_KEYWORD_AMOUNT_KRW", "").strip()
    if raw:
        try:
            parsed = int(raw)
            if parsed > 0:
                return parsed
        except ValueError:
            pass
    return KEYWORD_MISSION_REWARD_KRW
DAILY_USER_REWARD_CAP_KRW = 5000
_DEFAULT_SESSION_TTL_SECONDS = 86400 * 30
_KST = timezone(timedelta(hours=9))
_DEV_FALLBACK_SESSION_SECRET = "insightdeal-dev-toss-session-secret-local-only"
_WARNED_DEV_FALLBACK = False

_CANCELED_STATUSES = {
    "취소",
    "주문취소",
    "환불",
    "환불완료",
    "부분취소",
    "CANCEL",
    "CANCELED",
    "CANCELLED",
    "REFUND",
    "REFUNDED",
    "ORDER_CANCELED",
    "PURCHASE_CANCELED",
}
_CONFIRMED_STATUSES = {
    "구매확정",
    "CONFIRMED",
    "PURCHASE_CONFIRMED",
    "CONFIRM",
    "SETTLED",
}


class TossAuthError(Exception):
    """토스 로그인 세션 또는 웹훅/콜백 인증 실패"""


class TossConfigError(Exception):
    """필수 런타임 설정(mTLS 인증서 등) 누락"""


class TossValidationError(Exception):
    """요청 입력값 또는 URL Allowlist 검증 실패"""


class TossUpstreamError(Exception):
    """토스 파트너 API 연동 실패"""


def _utc_now_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _get_toss_session_secret() -> str:
    global _WARNED_DEV_FALLBACK
    explicit = os.getenv("TOSS_SESSION_SECRET", "").strip()
    if explicit:
        return explicit
    for env_name in ("ADMIN_API_KEY", "APP_SECRET_KEY", "SERVER_DEVICE_SECRET"):
        base_secret = os.getenv(env_name, "").strip()
        if base_secret:
            return hmac.new(
                base_secret.encode("utf-8"),
                b"insightdeal-toss-session-v1",
                hashlib.sha256,
            ).hexdigest()
    if not _WARNED_DEV_FALLBACK:
        logger.warning("[toss_rewards] TOSS_SESSION_SECRET 미설정 — 개발용 폴백 시크릿을 사용합니다.")
        _WARNED_DEV_FALLBACK = True
    return _DEV_FALLBACK_SESSION_SECRET


def get_toss_rewards_config() -> dict[str, Any]:
    cert_path = os.getenv("TOSS_MTLS_CERT_PATH", "").strip()
    key_path = os.getenv("TOSS_MTLS_KEY_PATH", "").strip()
    cert_exists = bool(cert_path and os.path.isfile(cert_path))
    key_exists = bool(key_path and os.path.isfile(key_path))
    api_base = (
        os.getenv("TOSS_PUSH_API_BASE", _DEFAULT_API_BASE).strip().rstrip("/")
        or _DEFAULT_API_BASE
    )
    return {
        "api_base": api_base,
        "cert_path": cert_path,
        "key_path": key_path,
        "cert_exists": cert_exists,
        "key_exists": key_exists,
        "mtls_configured": bool(cert_exists and key_exists),
        "keyword_promo_code": os.getenv("TOSS_PROMO_KEYWORD_CODE", "").strip(),
        "payback_promo_code": os.getenv("TOSS_PROMO_PAYBACK_CODE", "").strip(),
        "session_secret_configured": bool(
            os.getenv("TOSS_SESSION_SECRET", "").strip()
            or os.getenv("ADMIN_API_KEY", "").strip()
            or os.getenv("APP_SECRET_KEY", "").strip()
            or os.getenv("SERVER_DEVICE_SECRET", "").strip()
        ),
        "unlink_basic_auth": os.getenv("TOSS_UNLINK_BASIC_AUTH", "").strip(),
        "webhook_secret": os.getenv("TOSS_SHARELINK_WEBHOOK_SECRET", "").strip(),
        "sharelink_configured": is_toss_sharelink_configured(),
    }


def get_toss_rewards_status() -> dict[str, bool]:
    """런타임 준비 상태 요약 (불리언 값만 반환, 시크릿·파일 경로 절대 미노출)."""
    cfg = get_toss_rewards_config()
    return {
        "ok": True,
        "mtls_configured": bool(cfg["mtls_configured"]),
        "cert_exists": bool(cfg["cert_exists"]),
        "key_exists": bool(cfg["key_exists"]),
        "session_secret_configured": bool(cfg["session_secret_configured"]),
        "keyword_promo_configured": bool(cfg["keyword_promo_code"]),
        "payback_promo_configured": bool(cfg["payback_promo_code"]),
        "sharelink_configured": bool(cfg["sharelink_configured"]),
        "webhook_secret_configured": bool(cfg["webhook_secret"]),
        "unlink_auth_configured": bool(cfg["unlink_basic_auth"]),
    }


def mask_user_key(user_key: str) -> str:
    cleaned = (user_key or "").strip()
    if len(cleaned) <= 6:
        return "***"
    return f"{cleaned[:3]}***{cleaned[-3:]}"


def create_toss_session_token(user_key: str, ttl_seconds: Optional[int] = None) -> str:
    """무상태 HMAC-SHA256 서명 기반 토스 세션 토큰(ts1.<payload>.<sig>)을 발급합니다."""
    import base64

    cleaned = (user_key or "").strip()
    if not cleaned:
        raise TossValidationError("user_key must not be empty")
    ttl = ttl_seconds if ttl_seconds is not None else int(
        os.getenv("TOSS_SESSION_TTL_SECONDS", str(_DEFAULT_SESSION_TTL_SECONDS)) or _DEFAULT_SESSION_TTL_SECONDS
    )
    now_ts = int(datetime.now(timezone.utc).timestamp())
    payload = {"uk": cleaned, "iat": now_ts, "exp": now_ts + max(60, ttl)}
    raw_json = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(raw_json).decode("ascii").rstrip("=")
    signing_input = f"ts1.{payload_b64}"
    sig = hmac.new(
        _get_toss_session_secret().encode("utf-8"),
        signing_input.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"ts1.{payload_b64}.{sig}"


def verify_toss_session_token(token: Optional[str]) -> str:
    """X-Toss-Session 토큰을 검증하고 서명된 user_key를 반환합니다."""
    import base64

    raw = (token or "").strip()
    if not raw:
        raise TossAuthError("Missing X-Toss-Session header")
    parts = raw.split(".")
    if len(parts) != 3 or parts[0] != "ts1" or not parts[1] or not parts[2]:
        raise TossAuthError("Invalid X-Toss-Session format")
    _, payload_b64, provided_sig = parts
    expected_sig = hmac.new(
        _get_toss_session_secret().encode("utf-8"),
        f"ts1.{payload_b64}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        raise TossAuthError("Invalid X-Toss-Session signature")
    try:
        padded = payload_b64 + "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
    except Exception:
        raise TossAuthError("Invalid X-Toss-Session payload")
    if not isinstance(payload, dict):
        raise TossAuthError("Invalid X-Toss-Session payload")
    user_key = str(payload.get("uk") or "").strip()
    exp = payload.get("exp")
    if not user_key or not isinstance(exp, int):
        raise TossAuthError("Invalid X-Toss-Session claims")
    now_ts = int(datetime.now(timezone.utc).timestamp())
    if exp < now_ts:
        raise TossAuthError("Toss session token expired")
    return user_key


def _coerce_user_key(raw_value: Any) -> str:
    if raw_value is None or isinstance(raw_value, bool):
        return ""
    return str(raw_value).strip()


def _extract_toss_api_payload(res: httpx.Response) -> tuple[bool, dict[str, Any], str]:
    data: dict[str, Any] = {}
    try:
        parsed = res.json()
        if isinstance(parsed, dict):
            data = parsed
    except Exception:
        data = {}

    result_type = str(data.get("resultType") or "").upper()
    raw_error = data.get("error")
    err_obj = raw_error if isinstance(raw_error, dict) else {}
    has_error = bool(raw_error)
    err_code = str(
        err_obj.get("errorCode")
        or err_obj.get("code")
        or data.get("errorCode")
        or data.get("code")
        or (raw_error if isinstance(raw_error, str) and raw_error.strip() else "")
        or f"http_{res.status_code}"
    )

    if 200 <= res.status_code < 300 and (result_type == "SUCCESS" or not result_type) and not has_error:
        success_obj = data.get("success")
        if isinstance(success_obj, dict):
            return True, success_obj, ""
        inner_data = data.get("data")
        if isinstance(inner_data, dict):
            return True, inner_data, ""
        return True, data, ""

    return False, data, err_code


def exchange_toss_login_code(
    authorization_code: str,
    referrer: str = "DEFAULT",
    http_client: Optional[httpx.Client] = None,
) -> str:
    """
    토스 로그인 인가 코드(authorizationCode)를 mTLS OAuth2 API로 교환해 userKey를 조회합니다.
    (이메일·이름·전화번호 등 PII는 일체 저장하거나 반환하지 않습니다.)
    """
    clean_code = (authorization_code or "").strip()
    if not clean_code:
        raise TossValidationError("authorization_code is required")
    clean_referrer = (referrer or "DEFAULT").strip() or "DEFAULT"

    cfg = get_toss_rewards_config()
    own_client = http_client is None
    if own_client and not cfg["mtls_configured"]:
        raise TossConfigError("Toss mTLS certificate is not configured")

    client: Optional[httpx.Client] = None
    try:
        client = http_client or httpx.Client(
            cert=(cfg["cert_path"], cfg["key_path"]),
            timeout=8.0,
        )
        token_url = f"{cfg['api_base']}{_OAUTH_TOKEN_PATH}"
        token_res = client.post(
            token_url,
            json={"authorizationCode": clean_code, "referrer": clean_referrer},
            headers={"Content-Type": "application/json"},
        )
        ok, token_body, err_code = _extract_toss_api_payload(token_res)
        if not ok:
            logger.warning("[TossLogin] generate-token 실패: code=%s", err_code)
            raise TossUpstreamError(f"Toss OAuth token exchange failed ({err_code})")

        access_token = str(
            token_body.get("accessToken") or token_body.get("access_token") or ""
        ).strip()
        if not access_token:
            raise TossUpstreamError("Toss OAuth accessToken missing in response")

        me_url = f"{cfg['api_base']}{_LOGIN_ME_PATH}"
        me_res = client.get(
            me_url,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        ok_me, me_body, me_err = _extract_toss_api_payload(me_res)
        if not ok_me:
            logger.warning("[TossLogin] login-me 실패: code=%s", me_err)
            raise TossUpstreamError(f"Toss login-me failed ({me_err})")

        raw_user_key = me_body.get("userKey")
        if raw_user_key is None:
            raw_user_key = me_body.get("user_key")
        user_key = _coerce_user_key(raw_user_key)
        if not user_key:
            raise TossUpstreamError("Toss userKey missing in login-me response")
        return user_key
    except (TossConfigError, TossValidationError, TossUpstreamError):
        raise
    except Exception as exc:
        logger.warning("[TossLogin] OAuth2 통신 예외: %s", type(exc).__name__)
        raise TossUpstreamError(f"Toss OAuth2 communication error ({type(exc).__name__})")
    finally:
        if own_client and client is not None:
            try:
                client.close()
            except Exception:
                pass


def upsert_toss_user_session(
    db: Session,
    user_key: str,
    device_uuid: Optional[str] = None,
) -> models.TossUserSession:
    clean_uk = (user_key or "").strip()
    clean_dev = (device_uuid or "").strip() or None
    now_utc = _utc_now_naive()
    row = (
        db.query(models.TossUserSession)
        .filter(models.TossUserSession.user_key == clean_uk)
        .first()
    )
    if row is None:
        row = models.TossUserSession(
            user_key=clean_uk,
            device_uuid=clean_dev,
            created_at=now_utc,
            last_seen_at=now_utc,
            unlinked_at=None,
        )
        db.add(row)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            row = (
                db.query(models.TossUserSession)
                .filter(models.TossUserSession.user_key == clean_uk)
                .first()
            )
            if row is None:
                raise
            row.last_seen_at = now_utc
            row.unlinked_at = None
            if clean_dev:
                row.device_uuid = clean_dev
            db.commit()
    else:
        row.last_seen_at = now_utc
        row.unlinked_at = None
        if clean_dev:
            row.device_uuid = clean_dev
        db.commit()
    db.refresh(row)
    return row


def mark_toss_user_unlinked(db: Session, user_key: str) -> bool:
    clean_uk = (user_key or "").strip()
    if not clean_uk:
        return False
    row = (
        db.query(models.TossUserSession)
        .filter(models.TossUserSession.user_key == clean_uk)
        .first()
    )
    now_utc = _utc_now_naive()
    if row is None:
        row = models.TossUserSession(
            user_key=clean_uk,
            device_uuid=None,
            created_at=now_utc,
            last_seen_at=now_utc,
            unlinked_at=now_utc,
        )
        db.add(row)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            row = (
                db.query(models.TossUserSession)
                .filter(models.TossUserSession.user_key == clean_uk)
                .first()
            )
            if row is None:
                raise
            row.device_uuid = None
            row.unlinked_at = now_utc
            db.commit()
    else:
        row.device_uuid = None
        row.unlinked_at = now_utc
        db.commit()
    return True


def is_toss_user_unlinked(db: Session, user_key: str) -> bool:
    row = (
        db.query(models.TossUserSession)
        .filter(models.TossUserSession.user_key == (user_key or "").strip())
        .first()
    )
    return bool(row is not None and row.unlinked_at is not None)


def get_user_daily_reward_total_krw(
    db: Session,
    user_key: str,
    now_kst: Optional[datetime] = None,
    exclude_claim_id: Optional[int] = None,
) -> int:
    """오늘(KST 00:00 이후) 사용자의 paid/pending 리워드 합계를 반환합니다."""
    ref_kst = now_kst or datetime.now(_KST)
    if ref_kst.tzinfo is None:
        ref_kst = ref_kst.replace(tzinfo=_KST)
    else:
        ref_kst = ref_kst.astimezone(_KST)
    day_start_utc_naive = (
        ref_kst.replace(hour=0, minute=0, second=0, microsecond=0)
        .astimezone(timezone.utc)
        .replace(tzinfo=None)
    )
    q = db.query(func.coalesce(func.sum(models.TossRewardClaim.amount_krw), 0)).filter(
        models.TossRewardClaim.user_key == user_key,
        models.TossRewardClaim.created_at >= day_start_utc_naive,
        models.TossRewardClaim.status.in_(("paid", "pending", "processing")),
    )
    if exclude_claim_id is not None:
        q = q.filter(models.TossRewardClaim.id != exclude_claim_id)
    total = q.scalar() or 0
    return int(total)


def call_toss_promotion_2step(
    client: httpx.Client,
    api_base: str,
    user_key: str,
    promotion_code: str,
    amount_krw: int,
) -> dict[str, Any]:
    """
    앱인토스 공식 2단계 프로모션 지급(get-key → execute-promotion, x-toss-user-key 헤더)을 호출합니다.
    """
    headers = {
        "Content-Type": "application/json",
        "x-toss-user-key": user_key,
    }
    key_url = f"{api_base}{_GET_PROMOTION_KEY_PATH}"
    key_res = client.post(
        key_url,
        json={"promotionCode": promotion_code, "amount": int(amount_krw)},
        headers=headers,
    )
    ok_key, key_body, key_err = _extract_toss_api_payload(key_res)
    payout_key = str(key_body.get("key") or "").strip() if isinstance(key_body, dict) else ""
    if not ok_key or not payout_key:
        err_msg = ""
        if isinstance(key_body, dict) and isinstance(key_body.get("error"), dict):
            err_msg = str(key_body["error"].get("message") or key_body["error"].get("reason") or "")
        return {
            "ok": False,
            "step": "get-key",
            "error_code": key_err or "missing_key",
            "error_message": err_msg[:200],
            "key_issued": False,
        }

    promo_url = f"{api_base}{_EXECUTE_PROMOTION_PATH}"
    res = client.post(
        promo_url,
        json={
            "promotionCode": promotion_code,
            "key": payout_key,
            "amount": int(amount_krw),
        },
        headers=headers,
    )
    ok_exec, exec_body, exec_err = _extract_toss_api_payload(res)
    err_msg = ""
    if not ok_exec and isinstance(exec_body, dict) and isinstance(exec_body.get("error"), dict):
        err_msg = str(exec_body["error"].get("message") or exec_body["error"].get("reason") or "")
    return {
        "ok": ok_exec,
        "step": "execute-promotion",
        "error_code": "" if ok_exec else (exec_err or "execute_failed"),
        "error_message": err_msg[:200],
        "key_issued": True,
        "result_type": "SUCCESS" if ok_exec else "FAIL",
    }


def run_toss_promotion_test_call(
    promotion_code: str,
    amount_krw: int = 5,
    test_user_key: str = "TEST_INSIGHTDEAL_USER_01",
    http_client: Optional[httpx.Client] = None,
) -> dict[str, Any]:
    """
    TEST_ 프리픽스 프로모션 코드에 대해서만 2단계 mTLS 테스트 지급 호출을 수행합니다.
    (실제 포인트 차감은 토스 서버가 TEST_ 코드에서 원천 차단하며, 토스 사양상 실제 userKey 전달도 허용)
    """
    clean_promo = (promotion_code or "").strip()
    clean_user = (test_user_key or "").strip()
    if not clean_promo.startswith("TEST_"):
        raise TossValidationError("promotion_code must start with 'TEST_'")
    if not clean_user or re.search(r"[\x00-\x1f\x7f]", clean_user):
        raise TossValidationError("test_user_key must be non-empty")
    if int(amount_krw) <= 0:
        raise TossValidationError("amount_krw must be positive")

    cfg = get_toss_rewards_config()
    own_client = http_client is None
    if own_client and not cfg["mtls_configured"]:
        raise TossConfigError("Toss mTLS certificate is not configured")

    client: Optional[httpx.Client] = None
    try:
        client = http_client or httpx.Client(
            cert=(cfg["cert_path"], cfg["key_path"]),
            timeout=8.0,
        )
        return call_toss_promotion_2step(
            client=client,
            api_base=cfg["api_base"],
            user_key=clean_user,
            promotion_code=clean_promo,
            amount_krw=int(amount_krw),
        )
    except Exception as exc:
        return {
            "ok": False,
            "step": "exception",
            "error_code": f"error:{type(exc).__name__}",
            "error_message": str(exc)[:200],
            "key_issued": False,
        }
    finally:
        if own_client and client is not None:
            try:
                client.close()
            except Exception:
                pass


def execute_promotion_payout(
    db: Session,
    claim: models.TossRewardClaim,
    promotion_code: str,
    http_client: Optional[httpx.Client] = None,
    now_kst: Optional[datetime] = None,
    timeout_seconds: float = 8.0,
) -> models.TossRewardClaim:
    """
    일일 한도(5,000원)를 검증한 뒤 mTLS 2단계(get-key → execute-promotion) API로 토스포인트를 지급합니다.
    프로모션 코드 또는 mTLS 인증서가 미설정된 환경에서는 pending 상태로 안전하게 보류합니다.
    """
    daily_used = get_user_daily_reward_total_krw(
        db,
        claim.user_key,
        now_kst=now_kst,
        exclude_claim_id=claim.id,
    )
    if daily_used + int(claim.amount_krw or 0) > DAILY_USER_REWARD_CAP_KRW:
        claim.status = "rejected"
        claim.amount_krw = 0
        claim.reason = "daily_cap_exceeded"
        db.commit()
        db.refresh(claim)
        return claim

    clean_promo = (promotion_code or "").strip()
    if not clean_promo:
        claim.status = "pending"
        claim.reason = "promo_not_configured"
        db.commit()
        db.refresh(claim)
        return claim

    cfg = get_toss_rewards_config()
    own_client = http_client is None
    if own_client and not cfg["mtls_configured"]:
        claim.status = "pending"
        claim.promotion_code = clean_promo
        claim.reason = "mtls_not_configured"
        db.commit()
        db.refresh(claim)
        return claim

    client: Optional[httpx.Client] = None
    try:
        client = http_client or httpx.Client(
            cert=(cfg["cert_path"], cfg["key_path"]),
            timeout=timeout_seconds,
        )
        res_2step = call_toss_promotion_2step(
            client=client,
            api_base=cfg["api_base"],
            user_key=claim.user_key,
            promotion_code=clean_promo,
            amount_krw=int(claim.amount_krw),
        )
        claim.promotion_code = clean_promo
        if res_2step["ok"]:
            claim.status = "paid"
            claim.paid_at = _utc_now_naive()
            claim.reason = "paid"
        else:
            err_code = res_2step.get("error_code") or "failed"
            err_msg = str(res_2step.get("error_message") or "").strip()
            prefix = "api_error_get_key_" if res_2step.get("step") == "get-key" else "api_error_"
            logger.warning(
                "[TossPromo] 지급 거부/실패: claim_id=%s step=%s code=%s msg=%s",
                claim.id,
                res_2step.get("step"),
                err_code,
                err_msg,
            )
            if str(err_code) == "4114" or "이미 지급" in err_msg or "중복" in err_msg:
                claim.status = "rejected"
                claim.reason = f"duplicate_reward:{err_code}"
            else:
                claim.status = "failed"
                claim.reason = f"{prefix}{err_code}"
    except Exception as exc:
        logger.warning("[TossPromo] 지급 통신 예외: claim_id=%s err=%s", claim.id, type(exc).__name__)
        claim.promotion_code = clean_promo
        claim.status = "failed"
        claim.reason = f"error:{type(exc).__name__}"
    finally:
        if own_client and client is not None:
            try:
                client.close()
            except Exception:
                pass

    db.commit()
    db.refresh(claim)
    return claim


def _resolve_toss_keyword_device_uuid(
    db: Session,
    user_key: str,
    explicit_device_uuid: Optional[str],
) -> str:
    cleaned = (explicit_device_uuid or "").strip()
    if cleaned:
        return cleaned[:100]
    session_row = (
        db.query(models.TossUserSession)
        .filter(models.TossUserSession.user_key == user_key)
        .first()
    )
    if session_row and session_row.device_uuid:
        return session_row.device_uuid[:100]
    raw_synthetic = f"toss_uk_{user_key}"
    if len(raw_synthetic) <= 100:
        return raw_synthetic
    digest = hashlib.sha256(user_key.encode("utf-8")).hexdigest()[:32]
    return f"toss_uk_{digest}"


def validate_keyword_input(raw_keyword: Optional[str]) -> str:
    if not isinstance(raw_keyword, str):
        raise TossValidationError("Keyword must be 1 to 100 characters")
    if re.search(r"[\x00-\x1f\x7f]", raw_keyword):
        raise TossValidationError("Keyword must not contain control characters")
    cleaned = raw_keyword.strip()
    if not cleaned or len(cleaned) > 100:
        raise TossValidationError("Keyword must be 1 to 100 characters")
    return cleaned


def claim_keyword_mission(
    db: Session,
    user_key: str,
    keyword: str,
    device_uuid: Optional[str] = None,
    http_client: Optional[httpx.Client] = None,
    now_kst: Optional[datetime] = None,
) -> dict[str, Any]:
    """
    키워드 알림을 등록하고, user_key당 최초 1회(dedup_key=kw:<user_key>) 5원 미션을 지급/예약합니다.
    """
    clean_kw = validate_keyword_input(keyword)
    target_device_uuid = _resolve_toss_keyword_device_uuid(db, user_key, device_uuid)

    device = (
        db.query(models.DeviceToken)
        .filter(models.DeviceToken.device_uuid == target_device_uuid)
        .first()
    )
    if device is None:
        device = models.DeviceToken(device_uuid=target_device_uuid, is_active=True)
        db.add(device)
        db.commit()
        db.refresh(device)

    existing_kw = (
        db.query(models.PushKeyword)
        .filter(
            models.PushKeyword.device_token_id == device.id,
            models.PushKeyword.keyword == clean_kw,
        )
        .first()
    )
    if existing_kw is None:
        db.add(models.PushKeyword(device_token_id=device.id, keyword=clean_kw, is_active=True))
    elif not existing_kw.is_active:
        existing_kw.is_active = True

    session_row = (
        db.query(models.TossUserSession)
        .filter(models.TossUserSession.user_key == user_key)
        .first()
    )
    if session_row is not None and device_uuid and device_uuid.strip() and not session_row.device_uuid:
        session_row.device_uuid = device_uuid.strip()[:100]
    db.commit()

    dedup_key = f"kw:{user_key}"
    existing_claim = (
        db.query(models.TossRewardClaim)
        .filter(models.TossRewardClaim.dedup_key == dedup_key)
        .first()
    )
    reward_krw = get_keyword_mission_reward_krw()
    if existing_claim is not None and existing_claim.status != "failed":
        return {
            "ok": True,
            "keyword": clean_kw,
            "rewarded": False,
            "reward_status": "already_claimed",
            "amount_krw": 0,
            "message": f"'{clean_kw}' 키워드 알림이 등록되었어요! ({reward_krw}원 첫 등록 리워드는 1회만 지급됩니다)",
        }

    daily_used = get_user_daily_reward_total_krw(
        db,
        user_key,
        now_kst=now_kst,
        exclude_claim_id=existing_claim.id if existing_claim is not None else None,
    )
    if daily_used + reward_krw > DAILY_USER_REWARD_CAP_KRW:
        if existing_claim is None:
            rejected_claim = models.TossRewardClaim(
                user_key=user_key,
                claim_type="keyword_mission",
                dedup_key=dedup_key,
                amount_krw=0,
                status="rejected",
                reason="daily_cap_exceeded",
            )
            try:
                db.add(rejected_claim)
                db.commit()
            except IntegrityError:
                db.rollback()
                return {
                    "ok": True,
                    "keyword": clean_kw,
                    "rewarded": False,
                    "reward_status": "already_claimed",
                    "amount_krw": 0,
                    "message": f"'{clean_kw}' 키워드 알림이 등록되었어요! ({reward_krw}원 첫 등록 리워드는 1회만 지급됩니다)",
                }
        return {
            "ok": True,
            "keyword": clean_kw,
            "rewarded": False,
            "reward_status": "rejected",
            "amount_krw": 0,
            "message": f"'{clean_kw}' 키워드 알림이 등록되었어요! (일일 리워드 한도 초과로 지급이 제한되었습니다)",
        }

    cfg = get_toss_rewards_config()
    promo_code = cfg["keyword_promo_code"]
    if existing_claim is not None:
        updated = (
            db.query(models.TossRewardClaim)
            .filter(
                models.TossRewardClaim.id == existing_claim.id,
                models.TossRewardClaim.status == "failed",
            )
            .update(
                {
                    "status": "pending",
                    "amount_krw": reward_krw,
                    "promotion_code": promo_code or None,
                    "reason": "retrying",
                },
                synchronize_session=False,
            )
        )
        db.commit()
        if updated == 0:
            return {
                "ok": True,
                "keyword": clean_kw,
                "rewarded": False,
                "reward_status": "already_claimed",
                "amount_krw": 0,
                "message": f"'{clean_kw}' 키워드 알림이 등록되었어요! ({reward_krw}원 첫 등록 리워드는 1회만 지급됩니다)",
            }
        db.refresh(existing_claim)
        claim = existing_claim
    else:
        claim = models.TossRewardClaim(
            user_key=user_key,
            claim_type="keyword_mission",
            dedup_key=dedup_key,
            amount_krw=reward_krw,
            status="pending",
            promotion_code=promo_code or None,
            reason="pending",
        )
        try:
            db.add(claim)
            db.commit()
            db.refresh(claim)
        except IntegrityError:
            db.rollback()
            return {
                "ok": True,
                "keyword": clean_kw,
                "rewarded": False,
                "reward_status": "already_claimed",
                "amount_krw": 0,
                "message": f"'{clean_kw}' 키워드 알림이 등록되었어요! ({reward_krw}원 첫 등록 리워드는 1회만 지급됩니다)",
            }

    claim = execute_promotion_payout(
        db,
        claim,
        promo_code,
        http_client=http_client,
        now_kst=now_kst,
    )
    if claim.status == "paid":
        msg = f"'{clean_kw}' 키워드 알림 등록 완료! 토스포인트 {reward_krw}원이 지급되었어요."
    elif claim.status == "pending":
        msg = f"'{clean_kw}' 키워드 알림 등록 완료! {reward_krw}원 리워드 적립이 접수되었습니다."
    elif claim.status == "rejected":
        if str(claim.reason or "").startswith("duplicate_reward"):
            msg = f"'{clean_kw}' 키워드 알림이 등록되었어요! ({reward_krw}원 첫 등록 리워드는 1회만 지급됩니다)"
        else:
            msg = f"'{clean_kw}' 키워드 알림 등록 완료! (일일 적립 한도로 리워드가 제한되었습니다)"
    else:
        msg = f"'{clean_kw}' 키워드 알림이 등록되었어요! (리워드 지급 대기/재시도 필요)"

    return {
        "ok": True,
        "keyword": clean_kw,
        "rewarded": claim.status == "paid",
        "reward_status": claim.status,
        "amount_krw": int(claim.amount_krw or 0),
        "message": msg,
    }


def _append_partner_ref_params(base_url: str, partner_ref_id: str) -> str:
    parsed = urlparse(base_url.strip())
    scheme = "https" if parsed.scheme == "http" else parsed.scheme
    pairs = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k not in ("partner_ref_id", "referrer")
    ]
    pairs.append(("referrer", "affiliate"))
    pairs.append(("partner_ref_id", partner_ref_id))
    return urlunparse(parsed._replace(scheme=scheme, query=urlencode(pairs)))


def build_toss_payback_tracking_url(target_url: str, partner_ref_id: str) -> str:
    """
    SSRF 및 토스쇼핑 전용 도메인(toss.shopping, service.toss.im/shopping-discovery)을 엄격히 검증한 뒤,
    쉐어링크 originUrl 또는 정규화된 대상 URL에 partner_ref_id + referrer=affiliate를 부착합니다.
    """
    cleaned_url = (target_url or "").strip()
    if not is_toss_shopping_url(cleaned_url):
        raise TossValidationError(
            "토스쇼핑 공식 URL(toss.shopping 또는 service.toss.im/shopping-discovery)만 지원합니다."
        )
    cleaned_ref = (partner_ref_id or "").strip()
    if not cleaned_ref or not re.match(r"^[A-Za-z0-9_-]{4,128}$", cleaned_ref):
        raise TossValidationError("Invalid partner_ref_id")

    parsed = urlparse(cleaned_url)
    normalized_target = urlunparse(
        parsed._replace(scheme="https" if parsed.scheme == "http" else parsed.scheme)
    )

    base_tracking_url = normalized_target
    if is_toss_sharelink_configured():
        details = create_toss_sharelink_details(normalized_target)
        origin_url = (details.get("origin_url") or "").strip()
        if origin_url and is_toss_shopping_url(origin_url):
            base_tracking_url = origin_url

    return _append_partner_ref_params(base_tracking_url, cleaned_ref)


def create_payback_tracking_link(
    db: Session,
    user_key: str,
    target_url: str,
    deal_id: Optional[int] = None,
) -> dict[str, Any]:
    partner_ref_id = f"id_{uuid.uuid4().hex[:20]}"
    tracking_url = build_toss_payback_tracking_url(target_url, partner_ref_id)
    cleaned_target = (target_url or "").strip()

    click = models.TossPaybackClick(
        partner_ref_id=partner_ref_id,
        user_key=user_key,
        deal_id=deal_id,
        target_url=cleaned_target[:2048],
        tracking_url=tracking_url[:2048],
    )
    db.add(click)
    db.commit()
    db.refresh(click)

    return {
        "ok": True,
        "tracking_url": click.tracking_url,
        "partner_ref_id": click.partner_ref_id,
        "min_order_krw": PAYBACK_MIN_ORDER_KRW,
        "reward_krw": PAYBACK_REWARD_KRW,
    }


def _normalize_order_status(raw_status: Any) -> str:
    return re.sub(r"\s+", "", str(raw_status or "")).strip().upper()


def _parse_int_amount(raw_val: Any) -> Optional[int]:
    if raw_val is None or isinstance(raw_val, bool):
        return None
    if isinstance(raw_val, (int, float)):
        return int(raw_val)
    cleaned = re.sub(r"[^0-9-]", "", str(raw_val))
    if not cleaned or cleaned == "-":
        return None
    try:
        return int(cleaned)
    except ValueError:
        return None


def _extract_first_int_amount(payload: dict[str, Any], keys: tuple[str, ...]) -> Optional[int]:
    for key in keys:
        if key in payload and payload[key] is not None:
            parsed = _parse_int_amount(payload[key])
            if parsed is not None:
                return parsed
    return None


def handle_toss_order_event(
    db: Session,
    payload: dict[str, Any],
    http_client: Optional[httpx.Client] = None,
    now_kst: Optional[datetime] = None,
    payout_timeout: float = 8.0,
) -> dict[str, Any]:
    """
    토스쇼핑 쉐어링크 주문 이벤트를 멱등(dedup_key='order:<order_id>')하게 처리합니다.
    - 취소/환불: canceled (0원)
    - 구매확정/CONFIRMED & 결제금액 >= 10,000원: 300원 지급 (일일 5,000원 상한 적용)
    - 구매확정 & 결제금액 < 10,000원: rejected (0원)
    """
    if not isinstance(payload, dict):
        raise TossValidationError("Invalid order event payload")

    partner_ref_id = str(
        payload.get("partner_ref_id")
        or payload.get("partnerRefId")
        or ""
    ).strip()
    order_id = str(
        payload.get("order_id")
        or payload.get("orderId")
        or payload.get("orderProductId")
        or payload.get("order_product_id")
        or ""
    ).strip()
    raw_status = (
        payload.get("eventType")
        or payload.get("order_status")
        or payload.get("orderStatus")
        or payload.get("status")
        or ""
    )
    norm_status = _normalize_order_status(raw_status)
    order_amount_krw = _extract_first_int_amount(
        payload,
        (
            "order_amount_krw",
            "orderAmountKrw",
            "orderAmount",
            "commissionBaseAmount",
            "priceAmount",
            "amount",
        ),
    )

    if not order_id:
        raise TossValidationError("order_id is required")
    if not partner_ref_id:
        return {
            "ok": False,
            "processed": False,
            "status": "ignored",
            "reason": "missing_partner_ref_id",
        }

    click = (
        db.query(models.TossPaybackClick)
        .filter(models.TossPaybackClick.partner_ref_id == partner_ref_id)
        .first()
    )
    if click is None:
        return {
            "ok": False,
            "processed": False,
            "status": "ignored",
            "reason": "click_not_found",
        }

    dedup_key = f"order:{order_id}"
    is_canceled = norm_status in _CANCELED_STATUSES
    is_confirmed = norm_status in _CONFIRMED_STATUSES

    existing = (
        db.query(models.TossRewardClaim)
        .filter(models.TossRewardClaim.dedup_key == dedup_key)
        .first()
    )
    if existing is not None:
        if is_canceled and existing.status != "canceled":
            existing.status = "canceled"
            existing.amount_krw = 0
            existing.reason = "order_canceled"
            if order_amount_krw is not None:
                existing.order_amount_krw = order_amount_krw
            db.commit()
            db.refresh(existing)
            return {
                "ok": True,
                "processed": True,
                "idempotent": False,
                "claim_id": existing.id,
                "status": existing.status,
                "amount_krw": existing.amount_krw,
                "reason": existing.reason,
            }

        if is_confirmed and existing.status == "pending" and existing.reason == "awaiting_confirmation":
            # 결제완료 대기 건이 구매확정으로 전이된 경우 지급 처리
            existing.order_amount_krw = order_amount_krw
            if order_amount_krw is None or order_amount_krw < PAYBACK_MIN_ORDER_KRW:
                existing.status = "rejected"
                existing.amount_krw = 0
                existing.reason = "order_amount_below_minimum"
                db.commit()
                db.refresh(existing)
                return {
                    "ok": True,
                    "processed": True,
                    "idempotent": False,
                    "claim_id": existing.id,
                    "status": existing.status,
                    "amount_krw": existing.amount_krw,
                    "reason": existing.reason,
                }
            cfg = get_toss_rewards_config()
            existing.amount_krw = PAYBACK_REWARD_KRW
            existing.promotion_code = cfg["payback_promo_code"] or None
            existing = execute_promotion_payout(
                db,
                existing,
                cfg["payback_promo_code"],
                http_client=http_client,
                now_kst=now_kst,
                timeout_seconds=payout_timeout,
            )
            return {
                "ok": True,
                "processed": True,
                "idempotent": False,
                "claim_id": existing.id,
                "status": existing.status,
                "amount_krw": int(existing.amount_krw or 0),
                "reason": existing.reason,
            }

        if (
            is_confirmed
            and existing.status == "rejected"
            and existing.reason == "order_amount_below_minimum"
            and order_amount_krw is not None
            and order_amount_krw >= PAYBACK_MIN_ORDER_KRW
        ):
            # 다품목 동일 주문의 후속 상품 이벤트가 최소 금액 기준을 충족한 경우 지급 처리
            existing.order_amount_krw = order_amount_krw
            daily_used = get_user_daily_reward_total_krw(
                db,
                existing.user_key,
                now_kst=now_kst,
                exclude_claim_id=existing.id,
            )
            if daily_used + PAYBACK_REWARD_KRW > DAILY_USER_REWARD_CAP_KRW:
                existing.status = "rejected"
                existing.amount_krw = 0
                existing.reason = "daily_cap_exceeded"
                db.commit()
                db.refresh(existing)
                return {
                    "ok": True,
                    "processed": True,
                    "idempotent": False,
                    "claim_id": existing.id,
                    "status": existing.status,
                    "amount_krw": 0,
                    "reason": existing.reason,
                }
            cfg = get_toss_rewards_config()
            existing.amount_krw = PAYBACK_REWARD_KRW
            existing.status = "pending"
            existing.promotion_code = cfg["payback_promo_code"] or None
            existing.reason = "pending"
            existing = execute_promotion_payout(
                db,
                existing,
                cfg["payback_promo_code"],
                http_client=http_client,
                now_kst=now_kst,
                timeout_seconds=payout_timeout,
            )
            return {
                "ok": True,
                "processed": True,
                "idempotent": False,
                "claim_id": existing.id,
                "status": existing.status,
                "amount_krw": int(existing.amount_krw or 0),
                "reason": existing.reason,
            }

        return {
            "ok": True,
            "processed": True,
            "idempotent": True,
            "claim_id": existing.id,
            "status": existing.status,
            "amount_krw": int(existing.amount_krw or 0),
            "reason": existing.reason,
        }

    cfg = get_toss_rewards_config()
    if is_canceled:
        claim = models.TossRewardClaim(
            user_key=click.user_key,
            claim_type="shopping_payback",
            dedup_key=dedup_key,
            amount_krw=0,
            status="canceled",
            partner_ref_id=partner_ref_id,
            order_id=order_id,
            order_amount_krw=order_amount_krw,
            deal_id=click.deal_id,
            reason="order_canceled",
        )
    elif is_confirmed:
        if order_amount_krw is None or order_amount_krw < PAYBACK_MIN_ORDER_KRW:
            claim = models.TossRewardClaim(
                user_key=click.user_key,
                claim_type="shopping_payback",
                dedup_key=dedup_key,
                amount_krw=0,
                status="rejected",
                partner_ref_id=partner_ref_id,
                order_id=order_id,
                order_amount_krw=order_amount_krw,
                deal_id=click.deal_id,
                reason="order_amount_below_minimum",
            )
        else:
            daily_used = get_user_daily_reward_total_krw(db, click.user_key, now_kst=now_kst)
            if daily_used + PAYBACK_REWARD_KRW > DAILY_USER_REWARD_CAP_KRW:
                claim = models.TossRewardClaim(
                    user_key=click.user_key,
                    claim_type="shopping_payback",
                    dedup_key=dedup_key,
                    amount_krw=0,
                    status="rejected",
                    partner_ref_id=partner_ref_id,
                    order_id=order_id,
                    order_amount_krw=order_amount_krw,
                    deal_id=click.deal_id,
                    reason="daily_cap_exceeded",
                )
            else:
                claim = models.TossRewardClaim(
                    user_key=click.user_key,
                    claim_type="shopping_payback",
                    dedup_key=dedup_key,
                    amount_krw=PAYBACK_REWARD_KRW,
                    status="pending",
                    promotion_code=cfg["payback_promo_code"] or None,
                    partner_ref_id=partner_ref_id,
                    order_id=order_id,
                    order_amount_krw=order_amount_krw,
                    deal_id=click.deal_id,
                    reason="pending",
                )
    else:
        claim = models.TossRewardClaim(
            user_key=click.user_key,
            claim_type="shopping_payback",
            dedup_key=dedup_key,
            amount_krw=0,
            status="pending",
            partner_ref_id=partner_ref_id,
            order_id=order_id,
            order_amount_krw=order_amount_krw,
            deal_id=click.deal_id,
            reason="awaiting_confirmation",
        )

    try:
        db.add(claim)
        db.commit()
        db.refresh(claim)
    except IntegrityError:
        db.rollback()
        existing_race = (
            db.query(models.TossRewardClaim)
            .filter(models.TossRewardClaim.dedup_key == dedup_key)
            .first()
        )
        if existing_race is None:
            raise
        return {
            "ok": True,
            "processed": True,
            "idempotent": True,
            "claim_id": existing_race.id,
            "status": existing_race.status,
            "amount_krw": int(existing_race.amount_krw or 0),
            "reason": existing_race.reason,
        }

    if is_confirmed and claim.status == "pending" and claim.amount_krw == PAYBACK_REWARD_KRW:
        claim = execute_promotion_payout(
            db,
            claim,
            cfg["payback_promo_code"],
            http_client=http_client,
            now_kst=now_kst,
            timeout_seconds=payout_timeout,
        )

    return {
        "ok": True,
        "processed": True,
        "idempotent": False,
        "claim_id": claim.id,
        "status": claim.status,
        "amount_krw": int(claim.amount_krw or 0),
        "reason": claim.reason,
    }


def reconcile_toss_sharelink_order_events(
    db: Session,
    size: int = 50,
    http_client: Optional[httpx.Client] = None,
    now_kst: Optional[datetime] = None,
) -> dict[str, Any]:
    """
    토스쇼핑 쉐어링크 Pull API(`GET /openapi/order-events`)를 호출해
    웹훅 Push 누락·지연 이벤트를 멱등하게 대사/보정합니다.
    """
    if not is_toss_sharelink_configured():
        return {
            "ok": False,
            "reason": "sharelink_not_configured",
            "fetched": 0,
            "processed": 0,
            "skipped": 0,
            "errors": 0,
        }

    token = _get_toss_sharelink_access_token()
    if not token:
        return {
            "ok": False,
            "reason": "token_unavailable",
            "fetched": 0,
            "processed": 0,
            "skipped": 0,
            "errors": 0,
        }

    bounded_size = max(1, min(100, int(size)))
    own_client = http_client is None
    client: Optional[httpx.Client] = None
    try:
        client = http_client or httpx.Client(timeout=8.0)
        res = client.get(
            "https://sharelink.toss.im/openapi/order-events",
            params={"size": bounded_size},
            headers={"Authorization": f"Bearer {token}"},
        )
        ok, success_body, err_code = _extract_toss_api_payload(res)
        if not ok:
            logger.warning("[ShareLinkReconcile] order-events 조회 실패: code=%s", err_code)
            return {
                "ok": False,
                "reason": f"api_error_{err_code}",
                "fetched": 0,
                "processed": 0,
                "skipped": 0,
                "errors": 1,
            }
    except Exception as exc:
        logger.warning("[ShareLinkReconcile] order-events 통신 예외: %s", type(exc).__name__)
        return {
            "ok": False,
            "reason": f"error:{type(exc).__name__}",
            "fetched": 0,
            "processed": 0,
            "skipped": 0,
            "errors": 1,
        }
    finally:
        if own_client and client is not None:
            try:
                client.close()
            except Exception:
                pass

    raw_events = success_body.get("events") if isinstance(success_body, dict) else None
    events = raw_events if isinstance(raw_events, list) else []

    processed = 0
    skipped = 0
    errors = 0
    for ev in reversed(events):
        if not isinstance(ev, dict):
            skipped += 1
            continue
        pref = str(ev.get("partnerRefId") or ev.get("partner_ref_id") or "").strip()
        if not pref:
            skipped += 1
            continue
        try:
            res_item = handle_toss_order_event(
                db,
                ev,
                http_client=http_client,
                now_kst=now_kst,
            )
            if res_item.get("processed"):
                processed += 1
            else:
                skipped += 1
        except Exception as exc:
            errors += 1
            logger.warning("[ShareLinkReconcile] 이벤트 처리 실패: err=%s", type(exc).__name__)

    return {
        "ok": True,
        "fetched": len(events),
        "processed": processed,
        "skipped": skipped,
        "errors": errors,
    }


def serialize_claim(c: models.TossRewardClaim) -> dict[str, Any]:
    return {
        "id": c.id,
        "claim_type": c.claim_type,
        "amount_krw": int(c.amount_krw or 0),
        "status": c.status,
        "partner_ref_id": c.partner_ref_id,
        "order_id": c.order_id,
        "order_amount_krw": c.order_amount_krw,
        "deal_id": c.deal_id,
        "reason": c.reason,
        "created_at": to_utc_iso(c.created_at),
        "paid_at": to_utc_iso(c.paid_at),
    }


def get_user_rewards_summary(db: Session, user_key: str) -> dict[str, Any]:
    all_claims_q = db.query(models.TossRewardClaim).filter(
        models.TossRewardClaim.user_key == user_key
    )
    claims = (
        all_claims_q.order_by(
            models.TossRewardClaim.created_at.desc(),
            models.TossRewardClaim.id.desc(),
        )
        .limit(50)
        .all()
    )
    kw_claimed = (
        db.query(models.TossRewardClaim.id)
        .filter(
            models.TossRewardClaim.dedup_key == f"kw:{user_key}",
            models.TossRewardClaim.status != "failed",
        )
        .first()
        is not None
    )
    pending_count = int(
        all_claims_q.filter(models.TossRewardClaim.status == "pending").count()
    )
    paid_total_krw = int(
        db.query(func.coalesce(func.sum(models.TossRewardClaim.amount_krw), 0))
        .filter(
            models.TossRewardClaim.user_key == user_key,
            models.TossRewardClaim.status == "paid",
        )
        .scalar()
        or 0
    )
    payback_pending = int(
        all_claims_q.filter(
            models.TossRewardClaim.claim_type == "shopping_payback",
            models.TossRewardClaim.status == "pending",
        ).count()
    )
    payback_paid_count = int(
        all_claims_q.filter(
            models.TossRewardClaim.claim_type == "shopping_payback",
            models.TossRewardClaim.status == "paid",
        ).count()
    )
    payback_paid_krw = int(
        db.query(func.coalesce(func.sum(models.TossRewardClaim.amount_krw), 0))
        .filter(
            models.TossRewardClaim.user_key == user_key,
            models.TossRewardClaim.claim_type == "shopping_payback",
            models.TossRewardClaim.status == "paid",
        )
        .scalar()
        or 0
    )
    return {
        "authenticated": True,
        "user_key_masked": mask_user_key(user_key),
        "keyword_mission_claimed": kw_claimed,
        "keyword_mission_reward_krw": get_keyword_mission_reward_krw(),
        "payback_min_order_krw": PAYBACK_MIN_ORDER_KRW,
        "payback_reward_krw": PAYBACK_REWARD_KRW,
        "pending_count": pending_count,
        "paid_total_krw": paid_total_krw,
        "payback_summary": {
            "min_order_krw": PAYBACK_MIN_ORDER_KRW,
            "reward_krw": PAYBACK_REWARD_KRW,
            "pending_count": payback_pending,
            "paid_count": payback_paid_count,
            "paid_total_krw": payback_paid_krw,
        },
        "claims": [serialize_claim(c) for c in claims],
    }
