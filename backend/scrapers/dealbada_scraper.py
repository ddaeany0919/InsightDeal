import asyncio
import logging
import re
from typing import Optional
from urllib.parse import parse_qs, urljoin, urlparse

from bs4 import BeautifulSoup

from backend.core.deal_normalizer import parse_title_price_and_shipping
from backend.scrapers.base_scraper import AsyncBaseScraper

logger = logging.getLogger(__name__)

_SKIP_IMAGE_RE = re.compile(
    r"icon|emoticon|skin/|btn_|logo|blank|noimg|no_image|badge|member/|avatar",
    re.IGNORECASE,
)
_IMAGE_EXT_RE = re.compile(r"\.(?:jpg|jpeg|png|gif|webp|avif|svg)(?:$|\?)", re.IGNORECASE)


def _normalize_dealbada_image(src: Optional[str]) -> str:
    if not src:
        return ""
    s = src.strip()
    if not s or s.startswith("data:") or _SKIP_IMAGE_RE.search(s):
        return ""
    if s.startswith("//"):
        s = "https:" + s
    elif s.startswith("/"):
        s = urljoin("https://www.dealbada.com", s)
    elif not s.startswith("http"):
        s = urljoin("https://www.dealbada.com/bbs/", s)
    if s.startswith("http://cdn.dealbada.com"):
        s = "https://" + s[len("http://"):]
    return s


def _map_dealbada_category(raw_cat: str, bo_table: str) -> Optional[str]:
    cat = (raw_cat or "").strip()
    if not cat:
        return "해외직구" if bo_table == "deal_oversea" else None
    mapping = {
        "식품/건강": "음식",
        "음식": "음식",
        "디지털": "PC용품",
        "컴퓨터": "PC용품",
        "가전": "가전제품",
        "의류/패션": "패션",
        "의류": "패션",
        "패션": "패션",
        "화장품": "뷰티",
        "뷰티": "뷰티",
        "생활용품": "생활용품",
        "생활": "생활용품",
        "육아": "육아/유아용품",
        "유아": "육아/유아용품",
        "게임": "SW/게임",
        "상품권": "상품권",
        "모바일": "모바일/기프티콘",
        "이벤트": "이벤트",
        "해외": "해외직구",
    }
    if cat in mapping:
        return mapping[cat]
    if bo_table == "deal_oversea":
        return "해외직구"
    return cat


class DealbadaScraper(AsyncBaseScraper):
    """딜바다 국내/해외 핫딜 게시판 스크래퍼 (robots.txt Allow: /)."""

    def __init__(self, community_id: int = 11):
        super().__init__("딜바다", max_concurrent_requests=5)
        self.community_id = community_id
        self.list_url = "https://www.dealbada.com/bbs/board.php?bo_table=deal_domestic"
        self.extra_list_urls = [
            "https://www.dealbada.com/bbs/board.php?bo_table=deal_oversea",
        ]

    @staticmethod
    def _parse_soup(html: str) -> BeautifulSoup:
        try:
            return BeautifulSoup(html, "lxml")
        except Exception:
            return BeautifulSoup(html, "html.parser")

    async def parse_list(self, html: str) -> list[dict]:
        soup = self._parse_soup(html)
        rows = soup.select("#fboardlist tbody tr, table tbody tr")
        seen_urls: set[str] = set()

        async def process_row(row) -> Optional[dict]:
            row_cls = " ".join(row.get("class") or []).lower()
            if "bo_notice" in row_cls or "notice" in row_cls:
                return None

            tds = row.select("td")
            if len(tds) < 4:
                return None
            num_txt = tds[0].get_text(" ", strip=True)
            if "공지" in num_txt:
                return None

            link_el = row.select_one('td.td_subject a[href*="bo_table=deal_"][href*="wr_id="]')
            if not link_el:
                for cand_a in row.select('a[href*="bo_table=deal_"][href*="wr_id="]'):
                    if cand_a.get_text(strip=True):
                        link_el = cand_a
                        break
            if not link_el or not link_el.get("href"):
                return None

            raw_href = urljoin("https://www.dealbada.com/bbs/", link_el["href"].strip())
            parsed_href = urlparse(raw_href)
            qs = parse_qs(parsed_href.query)
            bo_table = (qs.get("bo_table") or [""])[0].strip()
            wr_id = (qs.get("wr_id") or [""])[0].strip()
            if not bo_table or not wr_id or not wr_id.isdigit():
                return None
            url = f"https://www.dealbada.com/bbs/board.php?bo_table={bo_table}&wr_id={wr_id}"
            if url in seen_urls:
                return None
            seen_urls.add(url)

            subject_td = link_el.find_parent("td") or row
            subj_clone = BeautifulSoup(str(link_el), "html.parser")
            comment_count = 0
            for cmt_el in subj_clone.select(".cnt_cmt, .sound_only"):
                cmt_digits = re.sub(r"[^\d]", "", cmt_el.get_text(strip=True))
                if cmt_digits.isdigit() and comment_count == 0:
                    comment_count = int(cmt_digits)
                cmt_el.decompose()

            raw_title = subj_clone.get_text(" ", strip=True)
            m_cmt = re.search(r"댓글\s*(\d+)\s*개\s*$", raw_title)
            if m_cmt:
                if comment_count == 0:
                    comment_count = int(m_cmt.group(1))
                raw_title = raw_title[: m_cmt.start()].strip()
            full_title = re.sub(r"\s*\[\d+\]$", "", raw_title).strip()
            if not full_title:
                return None

            # TD 단위 댓글수 폴백
            if comment_count == 0:
                subj_txt = subject_td.get_text(" ", strip=True)
                m_sub_cmt = re.search(r"댓글\s*(\d+)\s*개", subj_txt)
                if m_sub_cmt:
                    comment_count = int(m_sub_cmt.group(1))

            # 카테고리 (통상 tds[2])
            raw_cat = ""
            cate_el = row.select_one("td.td_cate, .bo_cate_link")
            if cate_el:
                raw_cat = cate_el.get_text(" ", strip=True)
            elif len(tds) >= 5:
                cand_cat = tds[2].get_text(" ", strip=True)
                if cand_cat and len(cand_cat) <= 20:
                    raw_cat = cand_cat
            category = _map_dealbada_category(raw_cat, bo_table)

            # 썸네일
            image_url = ""
            for img in row.select("td img"):
                cand = _normalize_dealbada_image(img.get("src") or img.get("data-src"))
                if cand:
                    image_url = cand
                    break

            # 종료/품절 감지
            row_html = str(subject_td).lower()
            is_closed = (
                "line-through" in row_html
                or bool(subject_td.select_one("del, s, strike"))
                or any(kw in full_title for kw in ("종료", "품절", "마감"))
            )

            # 조회수/추천수/작성일
            view_count = 0
            like_count = 0
            posted_at = None

            like_txt = tds[-1].get_text(" ", strip=True)
            m_like = re.match(r"(\d+)\s*/\s*\d+", like_txt)
            if m_like:
                like_count = int(m_like.group(1))
            elif like_txt.replace(",", "").isdigit():
                like_count = int(like_txt.replace(",", ""))

            view_txt = tds[-2].get_text(" ", strip=True).replace(",", "")
            if view_txt.isdigit():
                view_count = int(view_txt)

            for td in reversed(tds[:-1]):
                t_val = td.get_text(" ", strip=True)
                if (
                    re.match(r"^\d{1,2}:\d{2}(?::\d{2})?$", t_val)
                    or re.match(r"^\d{2,4}[-./]\d{1,2}[-./]\d{1,2}$", t_val)
                    or re.match(r"^\d{1,2}[-./]\d{1,2}$", t_val)
                ):
                    posted_at = self.parse_time_str(t_val)
                    if posted_at:
                        break

            price, currency, shipping_fee, _ = parse_title_price_and_shipping(full_title)
            shop_name = ""
            m_shop = re.match(r"^\[([^\]]{1,20})\]", full_title)
            if m_shop:
                cand_shop = m_shop.group(1).strip()
                if cand_shop not in ("국내", "해외", "기타", "일반", "정보", "공유"):
                    shop_name = cand_shop

            return {
                "title": full_title,
                "url": url,
                "price": price,
                "currency": currency,
                "shop_name": shop_name,
                "image_url": image_url,
                "ecommerce_link": "",
                "is_closed": is_closed,
                "shipping_fee": shipping_fee,
                "is_super_hotdeal": (view_count >= 1500 or like_count >= 5),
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
        is_closed = False

        # 제목 및 종료 확인
        parsed_title = full_title
        title_el = soup.select_one("#bo_v_title, .bo_v_tit")
        if title_el:
            t_clone = BeautifulSoup(str(title_el), "html.parser")
            for tag in t_clone.select(".bo_v_cate, .sound_only"):
                tag.decompose()
            cand_t = t_clone.get_text(" ", strip=True)
            cand_t = re.sub(r"^\s*[^|\n]{1,20}\|\s*", "", cand_t).strip()
            if cand_t:
                parsed_title = cand_t
            t_html = str(title_el).lower()
            if (
                "line-through" in t_html
                or bool(title_el.select_one("del, s, strike"))
                or any(kw in parsed_title for kw in ("종료", "품절", "마감"))
            ):
                is_closed = True

        # 정확한 작성일시
        posted_at = None
        info_el = soup.select_one("#bo_v_info")
        if info_el:
            info_txt = info_el.get_text(" ", strip=True)
            m_dt = re.search(r"작성일\s*:\s*(\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2})", info_txt)
            if m_dt:
                posted_at = self.parse_time_str(m_dt.group(1))
            if any(kw in info_txt for kw in ("종료됨", "품절됨", "마감됨")):
                is_closed = True

        # 관련링크 & 본문 아웃링크 추출
        outlinks: list[str] = []
        seen_links: set[str] = set()

        def add_link(cand: Optional[str]) -> None:
            if not cand:
                return
            u = cand.strip()
            if not u.startswith(("http://", "https://")):
                return
            if u.endswith("...") or u.endswith("…"):
                return
            u_low = u.lower()
            if "dealbada.com" in u_low or _IMAGE_EXT_RE.search(u_low):
                return
            if u not in seen_links:
                seen_links.add(u)
                outlinks.append(u)

        for a in soup.select("#bo_v_link a"):
            strong_el = a.select_one("strong")
            cand_txt = (
                strong_el.get_text(" ", strip=True)
                if strong_el
                else a.get_text(" ", strip=True)
            )
            add_link(cand_txt)
            add_link(a.get("href"))

        con_el = soup.select_one("#bo_v_con")
        if con_el:
            for a in con_el.select("a[href]"):
                add_link(a.get("href"))
            if not outlinks:
                for raw_u in re.findall(r"https?://[^\s<>\"']+", con_el.get_text(" ")):
                    add_link(raw_u)

        # 본문 이미지 추출
        body_images: list[str] = []
        seen_imgs: set[str] = set()
        for img in soup.select("#bo_v_img img, #bo_v_con img"):
            norm_img = _normalize_dealbada_image(img.get("src") or img.get("data-src"))
            if norm_img and norm_img not in seen_imgs:
                seen_imgs.add(norm_img)
                body_images.append(norm_img)

        return {
            "title": parsed_title or full_title,
            "content_html": str(con_el) if con_el else "",
            "ecommerce_link": outlinks[0] if outlinks else "",
            "body_outlinks": outlinks,
            "image_url": body_images[0] if body_images else "",
            "body_images": body_images,
            "posted_at": posted_at,
            "is_closed": is_closed,
        }
