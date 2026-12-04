"""전 커뮤니티 공통 성지폰/통신/인터넷+TV 광고 및 파트너 게시판 필터링 모듈."""

from __future__ import annotations

import re
from urllib.parse import urlparse

AD_AUTHOR_RE = re.compile(
    r"(?:텔레콤|성지|맘스폰|폰성지|통신대리점)",
    re.IGNORECASE,
)

_UNCONDITIONAL_AD_TITLE_RES = (
    re.compile(
        r"(?:성지폰|휴대폰\s*성지|핸드폰\s*성지|성지\s*좌표|성지의\s*기준|폰성지|맘스폰)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:인터넷\s*\+\s*TV|인터넷\s*(?:가입|변경|바꿀\s*때)).*(?:현금|사은품|지원금|만원|@@)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:현금\s*\d+\s*만|사은품|지원금).*(?:인터넷\s*\+\s*TV|인터넷\s*(?:가입|변경))",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:수도권\s*방문|매장\s*방문|내방).*(?:성지|아이폰|갤럭시|번호이동|기변|부가\s*X)",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:부가\s*X|부가서비스\s*없).*(?:아이폰|갤럭시|S2[456]|번호이동|기변)",
        re.IGNORECASE,
    ),
)

_CARRIER_RE = re.compile(
    r"(?<![A-Za-z])(?:SKT|SK|KT|LGU\+|LG\s*U\+|LG)(?![A-Za-z])",
    re.IGNORECASE,
)
_PORTING_CONTRACT_RE = re.compile(
    r"(?:번호이동|번이|기변|기기변경|선약|선택약정|공시지원금|신규가입)",
    re.IGNORECASE,
)
_PROMO_INCENTIVE_RE = re.compile(
    r"(?:공짜|현금|페이백|차비|지원금|선약\s*\d+\s*개월|부가\s*X|부가서비스\s*없|내방|성지)",
    re.IGNORECASE,
)
_MVNO_OR_SIM_RE = re.compile(r"(?:알뜰폰|유심|eSIM|esim)", re.IGNORECASE)
_HANDSET_PROMO_RE = re.compile(
    r"(?:기변|기기변경|선약|선택약정|공시지원금|차비|내방|성지|갤럭시|아이폰)",
    re.IGNORECASE,
)


def is_ad_deal(title: str, author: str = "") -> bool:
    """성지폰·통신 번호이동/기변 페이백·인터넷+TV 사은품 광고 여부를 판별합니다."""
    if author and AD_AUTHOR_RE.search(author):
        return True

    clean_title = (title or "").strip()
    if not clean_title:
        return False

    if any(pat.search(clean_title) for pat in _UNCONDITIONAL_AD_TITLE_RES):
        return True

    # 정상 자급제/알뜰폰 유심 요금제 딜 오탐 방어
    if "자급제" in clean_title and not (
        "내방" in clean_title or "차비" in clean_title or "부가" in clean_title
    ):
        return False

    has_carrier = bool(_CARRIER_RE.search(clean_title))
    has_porting = bool(_PORTING_CONTRACT_RE.search(clean_title))
    has_incentive = bool(_PROMO_INCENTIVE_RE.search(clean_title))
    if has_carrier and has_porting and has_incentive:
        # 순수 알뜰폰/유심 요금제 이벤트는 허용 (단말/차비/내방/기변/선약 결합 업자 글만 차단)
        if _MVNO_OR_SIM_RE.search(clean_title) and not _HANDSET_PROMO_RE.search(clean_title):
            return False
        return True

    return False


def is_blocked_partner_url(url: str) -> bool:
    """파트너 유료 홍보 게시판 등 비허용 게시판 URL 여부를 반환합니다."""
    low = (url or "").strip().lower()
    if not low:
        return False
    if "qb_partnersaleinfo" in low:
        return True
    try:
        parsed = urlparse(low)
    except Exception:
        return False
    if "quasarzone.com" in parsed.netloc and "/bbs/" in parsed.path:
        return not parsed.path.startswith("/bbs/qb_saleinfo/")
    return False
