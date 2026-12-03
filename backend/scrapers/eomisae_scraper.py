import asyncio
import logging
import re
from typing import Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from backend.core.deal_normalizer import parse_title_price_and_shipping
from backend.scrapers.base_scraper import AsyncBaseScraper

logger = logging.getLogger(__name__)

_SKIP_IMAGE_RE = re.compile(
    r"member_extra_info|profile_image|icon|emoticon|noimg|no_image|btn_|logo|addon|widget",
    re.IGNORECASE,
)
_IMAGE_EXT_RE = re.compile(r"\.(?:jpg|jpeg|png|gif|webp|avif|svg)(?:$|\?)", re.IGNORECASE)
_LEVEL_GATE_MARKERS = ("미달 조건", "전체 공개로 전환")


def _normalize_eomisae_url(raw: Optional[str]) -> str:
    if not raw:
        return ""
    s = raw.strip()
    if not s or s.startswith("data:"):
        return ""
    if s.startswith("//"):
        s = "https:" + s
    elif s.startswith("/"):
        s = urljoin("https://eomisae.co.kr", s)
    return s


def _map_eomisae_category(raw_cat: str) -> Optional[str]:
    cat = (raw_cat or "").strip().rstrip(",").strip()
    if cat in ("패션국내", "패션해외", "패션"):
        return "패션"
    if cat in ("해외", "기타해외"):
        return "해외직구"
    return None


class EomisaeScraper(AsyncBaseScraper):
    """어미새 쇼핑정보(/os) & 패션정보(/fs) 스크래퍼."""

    def __init__(self, community_id: int = 12):
        super().__init__("어미새", max_concurrent_requests=5)
        self.community_id = community_id
        self.list_url = "https://eomisae.co.kr/os"
        self.extra_list_urls = ["https://eomisae.co.kr/fs"]

    @staticmethod
    def _parse_soup(html: str) -> BeautifulSoup:
        try:
            return BeautifulSoup(html, "lxml")
        except Exception:
            return BeautifulSoup(html, "html.parser")

    async def parse_list(self, html: str) -> list[dict]:
        soup = self._parse_soup(html)
        cards = soup.select(".card_el")
        seen_urls: set[str] = set()

        async def process_card(card) -> Optional[dict]:
            card_cls = " ".join(card.get("class") or []).lower()
            if "n_bgcolor" in card_cls or "notice" in card_cls:
                return None

            card_txt = card.get_text(" ", strip=True)
            if any(marker in card_txt for marker in _LEVEL_GATE_MARKERS):
                return None

            # 광고 및 카테고리/공지 필터링
            p_spans = [sp.get_text(" ", strip=True) for sp in card.select(".card_content > p > span")]
            raw_badge = p_spans[0] if p_spans else ""
            if "광고" in raw_badge or "list_adsense" in card_txt:
                return None

            link_el = (
                card.select_one("h3 a.pjax")
                or card.select_one('a.pjax[href*="/os/"], a.pjax[href*="/fs/"]')
                or card.select_one('a[href*="/os/"], a[href*="/fs/"]')
            )
            if not link_el or not link_el.get("href"):
                return None

            href = link_el["href"].strip()
            if "/category/" in href:
                return None
            m_doc = re.search(r"/(os|fs)/(\d+)", href)
            if not m_doc:
                return None
            board, doc_id = m_doc.group(1), m_doc.group(2)
            url = f"https://eomisae.co.kr/{board}/{doc_id}"
            if url in seen_urls:
                return None

            full_title = link_el.get_text(" ", strip=True)
            if not full_title or full_title.startswith("list_ad"):
                return None
            if any(marker in full_title for marker in _LEVEL_GATE_MARKERS):
                return None

            seen_urls.add(url)

            # 썸네일
            image_url = ""
            tmb_img = card.select_one(".tmb_wrp img.tmb, img.tmb")
            if tmb_img:
                cand = _normalize_eomisae_url(tmb_img.get("src") or tmb_img.get("data-src"))
                if cand and not _SKIP_IMAGE_RE.search(cand):
                    image_url = cand

            # 날짜/카테고리
            posted_at = None
            for sp_txt in p_spans:
                m_dt = re.match(r"(\d{2})\.(\d{2})\.(\d{2})", sp_txt)
                if m_dt:
                    posted_at = self.parse_time_str(
                        f"20{m_dt.group(1)}.{m_dt.group(2)}.{m_dt.group(3)}"
                    )
                    break

            category = _map_eomisae_category(raw_badge)
            if not category and board == "fs":
                category = "패션"

            # 조회수/댓글/추천
            view_count = 0
            comment_count = 0
            like_count = 0
            for fr_el in card.select(".infos span.fr"):
                num_txt = re.sub(r"[^\d]", "", fr_el.get_text(strip=True))
                if not num_txt.isdigit():
                    continue
                val = int(num_txt)
                if fr_el.select_one(".ion-ios-eye"):
                    view_count = val
                elif fr_el.select_one(".ion-ios-chatbubble"):
                    comment_count = val
                elif fr_el.select_one(".ion-ios-heart"):
                    like_count = val

            # 가격 추출 (₩ 표기 보강 + 어미새 관용 만원 단위 소수점 '22.9 (무배)', '1.5' 보정)
            title_for_price = re.sub(r"₩\s*([\d,]+)", r"\1원", full_title)
            title_for_price = re.sub(r"₩\s*", "", title_for_price)
            price, currency, shipping_fee, _ = parse_title_price_and_shipping(title_for_price)
            if price > 0 and "₩" in full_title and not currency:
                currency = "KRW"
            if price == 0 and not re.search(
                r"[$€£¥￥]|달러|USD|유로|EUR|파운드|GBP|위안|CNY|엔|JPY|무료|0원|공짜|나눔|%",
                full_title,
                re.IGNORECASE,
            ):
                cleaned_for_dec = re.sub(r"\[[^\]]*\]", " ", full_title).strip()
                cleaned_for_dec = re.sub(r"\(\s*(?:무배|무료배송|무료|직배|유배|배송비[^)]*)\s*\)", " ", cleaned_for_dec).strip()
                m_man_dec = re.search(
                    r"(?<![a-zA-Z0-9.])(\d{1,2}\.\d)(?![\d.%a-zA-Z]|(?:\s*(?:인치|inch|mm|cm|kg|g|oz|ml|l|gb|tb|세대|버전|ver|v)))\s*~?\s*$",
                    cleaned_for_dec,
                    re.IGNORECASE,
                )
                if m_man_dec:
                    man_val = float(m_man_dec.group(1))
                    if 0.5 <= man_val <= 99.9:
                        price = int(round(man_val * 10000))
                        currency = "KRW"

            link_html = str(card.select_one("h3") or link_el).lower()
            is_closed = (
                "line-through" in link_html
                or bool(link_el.select_one("del, s, strike"))
                or any(kw in full_title for kw in ("종료", "품절", "마감"))
            )

            return {
                "title": full_title,
                "url": url,
                "price": price,
                "currency": currency,
                "shop_name": "",
                "image_url": image_url,
                "ecommerce_link": "",
                "is_closed": is_closed,
                "shipping_fee": shipping_fee,
                "is_super_hotdeal": (view_count >= 2500 or like_count >= 10),
                "posted_at": posted_at,
                "view_count": view_count,
                "like_count": like_count,
                "comment_count": comment_count,
                "category": category,
            }

        results = await asyncio.gather(
            *(process_card(c) for c in cards), return_exceptions=True
        )
        return [r for r in results if isinstance(r, dict)]

    async def get_detail(self, url: str, full_title: str = "") -> Optional[dict]:
        html = await self.fetch_html(url)
        if not html:
            return None
        if any(
            kw in html
            for kw in ("존재하지 않는 게시물", "삭제되었거나 이동된", "잘못된 접근입니다")
        ):
            return {"is_closed": True}

        soup = self._parse_soup(html)
        xe_con = soup.select_one(".rd_body .xe_content, div.xe_content")
        if any(marker in html for marker in _LEVEL_GATE_MARKERS) and not xe_con:
            return {}

        # 전체 제목 추출
        parsed_title = full_title
        if soup.title:
            raw_page_title = soup.title.get_text(" ", strip=True)
            cand_t = re.sub(
                r"\s*-\s*(?:쇼핑정보|패션정보)\s*-\s*어미새\s*$", "", raw_page_title
            ).strip()
            if cand_t:
                parsed_title = cand_t
        if not parsed_title:
            h2_el = soup.select_one("h2")
            if h2_el:
                parsed_title = h2_el.get_text(" ", strip=True)

        # 정확한 작성일시
        posted_at = None
        btm_el = soup.select_one(".btm_area")
        if btm_el:
            m_dt = re.search(r"(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})", btm_el.get_text(" ", strip=True))
            if m_dt:
                posted_at = self.parse_time_str(m_dt.group(1))

        # 구매 링크 (.et_vars -> .xe_content <a> -> 텍스트 raw URL)
        outlinks: list[str] = []
        seen_links: set[str] = set()

        def add_link(cand: Optional[str]) -> None:
            if not cand:
                return
            u = cand.strip()
            if u.startswith("//"):
                u = "https:" + u
            if not u.startswith(("http://", "https://")):
                return
            u_low = u.lower()
            if (
                "eomisae.co.kr" in u_low
                or "procfiledownload" in u_low
                or _IMAGE_EXT_RE.search(u_low)
            ):
                return
            if u not in seen_links:
                seen_links.add(u)
                outlinks.append(u)

        for a in soup.select(".et_vars a[href]"):
            add_link(a.get("href"))
        if xe_con:
            for a in xe_con.select("a[href]"):
                add_link(a.get("href"))
            if not outlinks:
                for raw_u in re.findall(r"https?://[^\s<>\"']+", xe_con.get_text(" ")):
                    add_link(raw_u)

        # 본문 이미지
        body_images: list[str] = []
        seen_imgs: set[str] = set()
        if xe_con:
            for img in xe_con.select("img"):
                cand = _normalize_eomisae_url(img.get("src") or img.get("data-src"))
                if cand and not _SKIP_IMAGE_RE.search(cand) and cand not in seen_imgs:
                    seen_imgs.add(cand)
                    body_images.append(cand)

        is_closed = any(kw in (parsed_title or "") for kw in ("종료", "품절", "마감"))

        return {
            "title": parsed_title or full_title,
            "content_html": str(xe_con) if xe_con else "",
            "ecommerce_link": outlinks[0] if outlinks else "",
            "body_outlinks": outlinks,
            "image_url": body_images[0] if body_images else "",
            "body_images": body_images,
            "posted_at": posted_at,
            "is_closed": is_closed,
        }
