import asyncio
import logging
import re
from typing import Optional
from urllib.parse import parse_qs, unquote, urljoin, urlparse

from bs4 import BeautifulSoup

from backend.core.deal_normalizer import parse_title_price_and_shipping
from backend.scrapers.base_scraper import AsyncBaseScraper

logger = logging.getLogger(__name__)

_SKIP_IMAGE_RE = re.compile(
    r"icon|emoticon|skin/|btn_|logo|blank|noimg|no_image|/member/|avatar|profile",
    re.IGNORECASE,
)
_IMAGE_EXT_RE = re.compile(r"\.(?:jpg|jpeg|png|gif|webp|avif|svg)(?:$|\?)", re.IGNORECASE)
_COOLENJOY_AD_AUTHOR_RE = re.compile(
    r"(?:텔레콤|성지|맘스폰|폰성지|통신대리점)",
    re.IGNORECASE,
)
_COOLENJOY_AD_TITLE_RES = (
    re.compile(r"휴대폰\s*성지|핸드폰\s*성지|성지의\s*기준|성지\s*좌표", re.IGNORECASE),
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


def _is_coolenjoy_ad_post(title: str, author: str = "") -> bool:
    """쿨엔조이 휴대폰 성지/인터넷+TV 현금지원 광고성 홍보글 여부를 판별합니다."""
    if author and _COOLENJOY_AD_AUTHOR_RE.search(author):
        return True
    clean_title = (title or "").strip()
    if not clean_title:
        return False
    return any(pat.search(clean_title) for pat in _COOLENJOY_AD_TITLE_RES)


def _unwrap_coolenjoy_link(href: Optional[str]) -> str:
    if not href:
        return ""
    u = href.strip()
    if u.startswith("//"):
        u = "https:" + u
    if u.startswith(("javascript:", "#")):
        return ""
    if "coolenjoy.net/bbs/link2.php" in u or u.startswith("/bbs/link2.php"):
        parsed = urlparse(urljoin("https://coolenjoy.net", u))
        linkp_vals = parse_qs(parsed.query).get("linkp")
        if not linkp_vals or not linkp_vals[0].strip():
            return ""
        u = linkp_vals[0].strip()
        if u.lower().startswith(("http%3a", "https%3a")):
            u = unquote(u)
    if not u.startswith(("http://", "https://")):
        return ""
    if "coolenjoy.net" in u.lower():
        return ""
    return u


def _map_coolenjoy_category(raw_cat: str) -> Optional[str]:
    cat = (raw_cat or "").strip()
    if not cat:
        return None
    mapping = {
        "PC관련": "PC용품",
        "PC/하드웨어": "PC용품",
        "모바일": "모바일/기프티콘",
        "가전": "가전제품",
        "게임": "SW/게임",
        "소프트웨어": "SW/게임",
        "식품": "음식",
        "음식": "음식",
        "먹거리": "음식",
        "의류": "패션",
        "패션": "패션",
        "뷰티": "뷰티",
        "화장품": "뷰티",
        "생활": "생활용품",
        "상품권": "상품권",
        "이벤트": "이벤트",
    }
    return mapping.get(cat)


class CoolenjoyScraper(AsyncBaseScraper):
    """쿨엔조이 지름/알뜰정보(/bbs/jirum) 스크래퍼."""

    def __init__(self, community_id: int = 13):
        super().__init__("쿨엔조이", max_concurrent_requests=5)
        self.community_id = community_id
        self.list_url = "https://coolenjoy.net/bbs/jirum"
        self.extra_list_urls = []

    @staticmethod
    def _parse_soup(html: str) -> BeautifulSoup:
        try:
            return BeautifulSoup(html, "lxml")
        except Exception:
            return BeautifulSoup(html, "html.parser")

    @staticmethod
    def _sr_field_value(row, label: str) -> str:
        for sr in row.select("span.sr-only"):
            if sr.get_text(strip=True) == label and sr.parent:
                parent_clone = BeautifulSoup(str(sr.parent), "html.parser")
                for s_el in parent_clone.select("span.sr-only"):
                    s_el.decompose()
                return parent_clone.get_text(" ", strip=True)
        return ""

    async def parse_list(self, html: str) -> list[dict]:
        soup = self._parse_soup(html)
        rows = soup.select("#bo_list li.d-md-table-row")
        seen_urls: set[str] = set()

        async def process_row(row) -> Optional[dict]:
            row_cls = " ".join(row.get("class") or []).lower()
            if "bg-light" in row_cls or "notice" in row_cls:
                return None

            link_el = row.select_one("a.na-subject")
            if not link_el or not link_el.get("href"):
                return None

            raw_url = urljoin("https://coolenjoy.net", link_el["href"].strip())
            m_id = re.search(r"/bbs/jirum/(\d+)", raw_url)
            if not m_id:
                return None
            url = f"https://coolenjoy.net/bbs/jirum/{m_id.group(1)}"
            if url in seen_urls:
                return None
            seen_urls.add(url)

            full_title = link_el.get_text(" ", strip=True)
            if not full_title:
                return None

            item_box = row.select_one(".na-item") or link_el
            if (
                row.select_one("i.fa-lock, .icon_secret, img[alt*='비밀']")
                or "비밀글" in str(item_box)
            ):
                logger.info(f"🔒 [쿨엔조이] 목록 비밀글 필터링 제외: {full_title}")
                return None

            author_el = row.select_one(".sv_member, .member")
            author = author_el.get_text(" ", strip=True) if author_el else ""
            if not author:
                reg_txt = self._sr_field_value(row, "등록자")
                author = reg_txt.split("쪽지보내기")[0].strip() if reg_txt else ""
            if _is_coolenjoy_ad_post(full_title, author):
                logger.info(
                    f"🚫 [쿨엔조이] 통신/성지/인터넷 광고글 필터링 제외: {full_title} (작성자={author or '-'})"
                )
                return None

            cat_el = row.select_one("#abcd")
            category = _map_coolenjoy_category(cat_el.get_text(" ", strip=True) if cat_el else "")

            comment_count = 0
            cmt_el = row.select_one(".count-plus a, .count-plus")
            if cmt_el:
                cmt_digits = re.sub(r"[^\d]", "", cmt_el.get_text(strip=True))
                if cmt_digits.isdigit():
                    comment_count = int(cmt_digits)

            # 전용 가격 컬럼 파싱 + 제목 폴백
            price_col_txt = self._sr_field_value(row, "가격")
            price = 0
            currency = None
            if price_col_txt and "본문" not in price_col_txt:
                p_val, p_cur, _, _ = parse_title_price_and_shipping(price_col_txt)
                if p_val > 0:
                    price = p_val
                    currency = p_cur or "KRW"

            t_price, t_currency, shipping_fee, _ = parse_title_price_and_shipping(full_title)
            if price == 0 and t_price > 0:
                price = t_price
                currency = t_currency

            # 날짜/조회/추천
            raw_date = self._sr_field_value(row, "등록일")
            if re.match(r"^\d{2}\.\d{2}\.\d{2}$", raw_date):
                raw_date = "20" + raw_date
            posted_at = self.parse_time_str(raw_date) if raw_date else None

            view_txt = re.sub(r"[^\d]", "", self._sr_field_value(row, "조회"))
            view_count = int(view_txt) if view_txt.isdigit() else 0

            like_txt = re.sub(r"[^\d]", "", self._sr_field_value(row, "추천"))
            like_count = int(like_txt) if like_txt.isdigit() else 0

            item_box = row.select_one(".na-item") or link_el
            item_html = str(item_box).lower()
            is_closed = (
                "line-through" in item_html
                or bool(item_box.select_one("del, s, strike, .end, .closed"))
                or any(kw in full_title for kw in ("종료", "품절", "마감"))
            )

            shop_name = ""
            m_shop = re.match(r"^\[([^\]]{1,20})\]", full_title)
            if m_shop:
                cand_shop = m_shop.group(1).strip()
                if cand_shop not in ("기타", "일반", "정보", "공유"):
                    shop_name = cand_shop

            return {
                "title": full_title,
                "url": url,
                "price": price,
                "currency": currency,
                "shop_name": shop_name,
                "image_url": "",
                "ecommerce_link": "",
                "is_closed": is_closed,
                "shipping_fee": shipping_fee,
                "is_super_hotdeal": (view_count >= 2000 or like_count >= 5),
                "posted_at": posted_at,
                "view_count": view_count,
                "like_count": like_count,
                "comment_count": comment_count,
                "category": category,
            }

        results = await asyncio.gather(
            *(process_row(r) for r in rows), return_exceptions=True
        )
        return [r for r in results if isinstance(r, dict)]

    async def get_detail(self, url: str, full_title: str = "") -> Optional[dict]:
        html = await self.fetch_html(url)
        if not html:
            return None
        if any(
            kw in html
            for kw in ("글이 존재하지 않습니다", "삭제되었거나 이동된", "존재하지 않는 게시물")
        ):
            return {"is_closed": True}

        soup = self._parse_soup(html)
        if (
            "비밀번호 입력" in html
            or "password_check.php" in html
            or bool(soup.select_one('input[name="wr_password"], form[name="fboardpassword"]'))
        ):
            logger.info(f"🔒 [쿨엔조이] 비밀번호 잠금(비밀글) 감지 -> 수집 스킵: {url}")
            return {"_skip_secret": True}

        is_closed = False

        parsed_title = full_title
        title_el = soup.select_one("#bo_v_title, .bo_v_tit")
        if title_el:
            t_clone = BeautifulSoup(str(title_el), "html.parser")
            for cat_span in t_clone.select(".bo_v_cate, .sound_only"):
                cat_span.decompose()
            cand_t = t_clone.get_text(" ", strip=True)
            cand_t = re.sub(r"^\s*[^|\n]{1,20}분류\s*\|\s*", "", cand_t).strip()
            if cand_t:
                parsed_title = cand_t
            t_html = str(title_el).lower()
            if (
                "line-through" in t_html
                or bool(title_el.select_one("del, s, strike"))
                or any(kw in parsed_title for kw in ("종료", "품절", "마감"))
            ):
                is_closed = True

        author_el = soup.select_one("#bo_v_info .sv_member, .sv_member, .member")
        detail_author = author_el.get_text(" ", strip=True) if author_el else ""
        if _is_coolenjoy_ad_post(parsed_title or full_title, detail_author):
            logger.info(
                f"🚫 [쿨엔조이] 상세 페이지 광고글 감지 -> 수집 스킵: {parsed_title or full_title} (작성자={detail_author or '-'})"
            )
            return {"_skip_ad": True}

        # 작성일
        posted_at = None
        info_el = soup.select_one("#bo_v_info")
        if info_el:
            m_dt = re.search(r"(\d{4}\.\d{2}\.\d{2}\s+\d{2}:\d{2})", info_el.get_text(" ", strip=True))
            if m_dt:
                posted_at = self.parse_time_str(m_dt.group(1))

        # 아웃링크 추출 (coolenjoy link2.php?linkp= 언랩 + link2.php 302 리다이렉트 추적 + 본문 외부 링크)
        outlinks: list[str] = []
        seen_links: set[str] = set()

        async def resolve_link2_redirect(raw_href: Optional[str]) -> str:
            if not raw_href or not self.client:
                return ""
            u = raw_href.strip()
            if u.startswith("//"):
                u = "https:" + u
            elif u.startswith("/"):
                u = urljoin("https://coolenjoy.net", u)
            if "coolenjoy.net/bbs/link2.php" not in u.lower():
                return ""
            try:
                res = await self.client.get(
                    u,
                    headers={
                        "Referer": url,
                        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    },
                    allow_redirects=False,
                    timeout=6.0,
                )
                loc = (res.headers or {}).get("location") or (res.headers or {}).get("Location") or ""
                loc = loc.strip()
                if loc.startswith("//"):
                    loc = "https:" + loc
                elif loc.startswith("/"):
                    loc = urljoin("https://coolenjoy.net", loc)
                if loc.startswith(("http://", "https://")) and "coolenjoy.net" not in loc.lower():
                    return loc
            except Exception as redir_err:
                logger.debug(f"[쿨엔조이] link2.php 리다이렉트 추적 실패 ({u}): {redir_err}")
            return ""

        async def add_link(raw_href: Optional[str]) -> None:
            unwrapped = _unwrap_coolenjoy_link(raw_href)
            if not unwrapped and raw_href and "link2.php" in raw_href.lower():
                unwrapped = await resolve_link2_redirect(raw_href)
            if not unwrapped or _IMAGE_EXT_RE.search(unwrapped.lower()):
                return
            if unwrapped not in seen_links:
                seen_links.add(unwrapped)
                outlinks.append(unwrapped)

        con_el = soup.select_one("#bo_v_con, .bo_v_con")
        for a in soup.select("#bo_v_link a[href], .view-link a[href], a[href*='link2.php']"):
            await add_link(a.get("href"))
        if con_el:
            for a in con_el.select("a[href]"):
                await add_link(a.get("href"))
            if not outlinks:
                for raw_u in re.findall(r"https?://[^\s<>\"']+", con_el.get_text(" ")):
                    await add_link(raw_u)

        # 실제 쇼핑몰 직링크가 있으면 우선 배치하고, 카카오 오픈채팅/채널만 있을 때는 ecommerce_link에서 제외
        non_kakao = [u for u in outlinks if not any(k in u.lower() for k in ("pf.kakao.com", "open.kakao.com"))]
        kakao_only = [u for u in outlinks if any(k in u.lower() for k in ("pf.kakao.com", "open.kakao.com"))]
        outlinks = non_kakao + kakao_only

        # 본문 이미지
        body_images: list[str] = []
        seen_imgs: set[str] = set()
        for img in soup.select("#bo_v_img img, .view-img img, #bo_v_con img, .bo_v_con img"):
            src = (img.get("src") or img.get("data-src") or "").strip()
            if not src or src.startswith("data:"):
                continue
            if src.startswith("//"):
                src = "https:" + src
            elif src.startswith("/"):
                src = urljoin("https://coolenjoy.net", src)
            if _SKIP_IMAGE_RE.search(src):
                continue
            if src not in seen_imgs:
                seen_imgs.add(src)
                body_images.append(src)

        return {
            "title": parsed_title or full_title,
            "content_html": str(con_el) if con_el else "",
            "ecommerce_link": non_kakao[0] if non_kakao else "",
            "body_outlinks": outlinks,
            "image_url": body_images[0] if body_images else "",
            "body_images": body_images,
            "posted_at": posted_at,
            "is_closed": is_closed,
        }
