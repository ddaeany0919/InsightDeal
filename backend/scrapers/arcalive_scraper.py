import asyncio
import logging
import re
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import unquote, urljoin

from bs4 import BeautifulSoup

from backend.core.deal_normalizer import (
    normalize_shipping_fee,
    parse_price_string,
    parse_title_price_and_shipping,
)
from backend.scrapers.base_scraper import AsyncBaseScraper

logger = logging.getLogger(__name__)

_SKIP_IMAGE_RE = re.compile(
    r"emoticon|sticker|deal_channel_fire|/static/assets/|icon|btn_|logo|blank|noimg|no_image|avatar|profile",
    re.IGNORECASE,
)
_UNSAFELINK_PREFIX_RE = re.compile(r"^https?://unsafelink\.com/", re.IGNORECASE)


def _unwrap_arcalive_link(href: Optional[str]) -> str:
    if not href:
        return ""
    u = href.strip()
    if u.startswith("//"):
        u = "https:" + u
    if u.startswith(("javascript:", "#")):
        return ""
    u = _UNSAFELINK_PREFIX_RE.sub("", u).strip()
    if u.lower().startswith(("http%3a", "https%3a")):
        u = unquote(u).strip()
    if not u.startswith(("http://", "https://")):
        return ""
    if "arca.live" in u.lower():
        return ""
    return u


def _normalize_arcalive_datetime(raw_dt: Optional[str]) -> Optional[str]:
    if not raw_dt:
        return None
    s = raw_dt.strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        else:
            dt = dt.astimezone(timezone.utc)
        return dt.replace(tzinfo=None).isoformat(timespec="seconds") + "Z"
    except Exception:
        return None


def _map_arcalive_category(raw_cat: str) -> Optional[str]:
    cat = (raw_cat or "").strip()
    if not cat:
        return None
    mapping = {
        "식품": "음식",
        "먹거리": "음식",
        "음식": "음식",
        "음료": "음식",
        "PC/하드웨어": "PC용품",
        "PC제품": "PC용품",
        "컴퓨터": "PC용품",
        "가전": "가전제품",
        "가전/TV": "가전제품",
        "디지털": "가전제품",
        "생활용품": "생활용품",
        "의류": "패션",
        "패션": "패션",
        "뷰티": "뷰티",
        "화장품": "뷰티",
        "모바일": "모바일/기프티콘",
        "모바일/통신": "모바일/기프티콘",
        "상품권": "상품권",
        "SW/게임": "SW/게임",
        "게임": "SW/게임",
        "소프트웨어": "SW/게임",
        "육아": "육아/유아용품",
        "해외": "해외직구",
        "해외직구": "해외직구",
        "이벤트": "이벤트",
        "세일": "이벤트",
        "기타": "기타",
    }
    return mapping.get(cat)


class ArcaliveScraper(AsyncBaseScraper):
    """아카라이브 핫딜 채널(/b/hotdeal) 스크래퍼."""

    def __init__(self, community_id: int = 14):
        super().__init__("아카라이브", max_concurrent_requests=4)
        self.community_id = community_id
        self.list_url = "https://arca.live/b/hotdeal"
        self.extra_list_urls = []

    @staticmethod
    def _parse_soup(html: str) -> BeautifulSoup:
        try:
            return BeautifulSoup(html, "lxml")
        except Exception:
            return BeautifulSoup(html, "html.parser")

    async def parse_list(self, html: str) -> list[dict]:
        soup = self._parse_soup(html)
        rows = soup.select("div.vrow.hybrid")
        seen_urls: set[str] = set()

        async def process_row(row) -> Optional[dict]:
            row_cls = " ".join(row.get("class") or []).lower()
            if "notice" in row_cls:
                return None

            link_el = row.select_one("a.hybrid-title, a.title[href*='/b/hotdeal/']")
            if not link_el or not link_el.get("href"):
                return None

            raw_url = urljoin("https://arca.live", link_el["href"].strip())
            m_id = re.search(r"/b/hotdeal/(\d+)", raw_url)
            if not m_id:
                return None
            url = f"https://arca.live/b/hotdeal/{m_id.group(1)}"
            if url in seen_urls:
                return None
            seen_urls.add(url)

            # 댓글수 추출
            comment_count = 0
            cmt_el = row.select_one(".comment-count")
            if cmt_el:
                cmt_digits = re.sub(r"[^\d]", "", cmt_el.get_text(strip=True))
                if cmt_digits.isdigit():
                    comment_count = int(cmt_digits)

            # 제목 텍스트에서 댓글수/아이콘 노이즈 제거
            title_clone = self._parse_soup(str(link_el))
            for noise in title_clone.select(".info, .comment-count, .media-icon, span.title"):
                noise.decompose()
            full_title = title_clone.get_text(" ", strip=True)
            if not full_title:
                return None

            store_el = row.select_one(".deal-store")
            shop_name = store_el.get_text(" ", strip=True) if store_el else ""

            cat_el = row.select_one(".badges a.badge, a.badge")
            category = _map_arcalive_category(cat_el.get_text(" ", strip=True) if cat_el else "")

            # 가격 / 배송비 컬럼 파싱 + 제목 폴백
            price = 0
            currency = "KRW"
            price_el = row.select_one(".deal-price")
            if price_el:
                p_txt = price_el.get_text(" ", strip=True)
                p_val, p_cur = parse_price_string(p_txt, context_hint=full_title)
                if p_val > 0:
                    price = p_val
                    currency = p_cur or "KRW"

            t_price, t_currency, t_ship, is_free = parse_title_price_and_shipping(full_title)
            if price == 0 and t_price > 0 and not is_free:
                price = t_price
                currency = t_currency or "KRW"

            shipping_fee = ""
            deliv_el = row.select_one(".deal-delivery")
            if deliv_el:
                shipping_fee = normalize_shipping_fee(deliv_el.get_text(" ", strip=True), title_hint=full_title)
            if not shipping_fee and t_ship:
                shipping_fee = t_ship

            # 작성일 / 조회수 / 추천수
            posted_at = None
            time_el = row.select_one("span.col-time time[datetime], time[datetime]")
            if time_el and time_el.get("datetime"):
                posted_at = _normalize_arcalive_datetime(time_el["datetime"])

            view_el = row.select_one("span.col-view")
            view_txt = re.sub(r"[^\d]", "", view_el.get_text(strip=True)) if view_el else ""
            view_count = int(view_txt) if view_txt.isdigit() else 0

            rate_el = row.select_one("span.col-rate")
            rate_txt = re.sub(r"[^\d]", "", rate_el.get_text(strip=True)) if rate_el else ""
            like_count = int(rate_txt) if rate_txt.isdigit() else 0

            is_closed = (
                bool(row.select_one(".deal-close"))
                or "deal-close" in row_cls
                or any(kw in full_title for kw in ("종료", "품절", "마감"))
            )
            is_super_hotdeal = (
                bool(row.select_one('img[src*="deal_channel_fire"]'))
                or like_count >= 10
                or view_count >= 3000
            )

            # 미리보기 이미지(ac.arca.live는 1시간 만료 서명 URL이므로 임시 폴백으로만 사용)
            image_url = ""
            prev_img = row.select_one("div.vrow-preview img[src], .vrow-preview img[data-src]")
            if prev_img:
                raw_src = (prev_img.get("src") or prev_img.get("data-src") or "").strip()
                if raw_src and not _SKIP_IMAGE_RE.search(raw_src):
                    if raw_src.startswith("//"):
                        raw_src = "https:" + raw_src
                    elif raw_src.startswith("/"):
                        raw_src = urljoin("https://arca.live", raw_src)
                    if raw_src.startswith(("http://", "https://")):
                        image_url = raw_src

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
                "is_super_hotdeal": is_super_hotdeal,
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
            for kw in ("삭제된 게시물", "게시물을 찾을 수 없습니다", "존재하지 않는 게시물")
        ):
            return {"is_closed": True}

        soup = self._parse_soup(html)
        # 하단 채널 목록의 다른 게시글(.deal-close)에 오탐 매칭되지 않도록 현재 글 헤더(.title-row) 내부로 스코프 제한
        is_closed = bool(
            soup.select_one(
                ".article-head .title-row.close-deal, .article-head .title-row .close-deal, .title-row.close-deal, .title-row .close-deal"
            )
        )

        # 제목 및 카테고리
        parsed_title = full_title
        title_el = soup.select_one(".title-row .title")
        if title_el:
            t_clone = self._parse_soup(str(title_el))
            for rm in t_clone.select(".category-badge, span.title"):
                rm.decompose()
            cand_t = t_clone.get_text(" ", strip=True)
            if cand_t:
                parsed_title = cand_t

        # table.article-options 파싱 (링크 / 쇼핑몰 / 상품명 / 가격 / 배송비)
        ecommerce_link = ""
        shop_name = ""
        price = 0
        currency = ""
        shipping_fee = ""
        opt_table = soup.select_one("table.article-options")
        if opt_table:
            for tr in opt_table.select("tr"):
                tds = tr.select("td")
                if len(tds) < 2:
                    continue
                key = tds[0].get_text(" ", strip=True)
                val_td = tds[1]
                val_txt = val_td.get_text(" ", strip=True)
                if "링크" in key:
                    for a in val_td.select("a[href]"):
                        cand = _unwrap_arcalive_link(a.get("href"))
                        if cand:
                            ecommerce_link = cand
                            break
                    if not ecommerce_link and val_txt:
                        ecommerce_link = _unwrap_arcalive_link(val_txt)
                elif "쇼핑몰" in key and val_txt:
                    shop_name = val_txt
                elif "가격" in key and val_txt:
                    p_val, p_cur = parse_price_string(val_txt, context_hint=parsed_title)
                    if p_val > 0:
                        price = p_val
                        currency = p_cur or "KRW"
                elif "배송비" in key and val_txt:
                    shipping_fee = normalize_shipping_fee(val_txt, title_hint=parsed_title)

        # 본문 및 본문 링크 폴백
        content_el = soup.select_one(".fr-view.article-content, .article-body .fr-view")
        outlinks: list[str] = [ecommerce_link] if ecommerce_link else []
        if content_el:
            for a in content_el.select("a[href]"):
                cand = _unwrap_arcalive_link(a.get("href"))
                if cand and cand not in outlinks:
                    outlinks.append(cand)
            if not outlinks:
                for raw_u in re.findall(r"https?://[^\s<>\"']+", content_el.get_text(" ")):
                    cand = _unwrap_arcalive_link(raw_u)
                    if cand and cand not in outlinks:
                        outlinks.append(cand)
            if not ecommerce_link and outlinks:
                ecommerce_link = outlinks[0]

        posted_at = None
        time_el = soup.select_one(".article-info time[datetime], .date time[datetime]")
        if time_el and time_el.get("datetime"):
            posted_at = _normalize_arcalive_datetime(time_el["datetime"])

        # 본문 이미지 수집 (ac.arca.live / ac-o.arca.live URL은 expires 만료가 짧으므로 폴백용)
        body_images: list[str] = []
        seen_imgs: set[str] = set()
        if content_el:
            for img in content_el.select("img"):
                raw_src = (
                    img.get("data-originalurl")
                    or img.get("data-original")
                    or img.get("data-src")
                    or img.get("src")
                    or ""
                ).strip()
                if not raw_src or raw_src.startswith("data:") or _SKIP_IMAGE_RE.search(raw_src):
                    continue
                if raw_src.startswith("//"):
                    raw_src = "https:" + raw_src
                elif raw_src.startswith("/"):
                    raw_src = urljoin("https://arca.live", raw_src)
                if raw_src.startswith(("http://", "https://")) and raw_src not in seen_imgs:
                    seen_imgs.add(raw_src)
                    body_images.append(raw_src)

        # 만료 이미지 방어: 외부 쇼핑몰의 영구 CDN og:image를 최우선 확보하고, 실패 시에만 ac.arca.live 폴백
        image_url = ""
        if ecommerce_link:
            try:
                og_img = await self.fetch_og_image(ecommerce_link, parsed_title)
                if og_img and "arca.live" not in og_img.lower():
                    image_url = og_img
            except Exception as og_err:
                logger.debug(f"[아카라이브] og:image 우선 추출 실패 ({ecommerce_link}): {og_err}")
        if not image_url:
            non_expiring = [u for u in body_images if "arca.live" not in u.lower()]
            image_url = non_expiring[0] if non_expiring else (body_images[0] if body_images else "")

        result = {
            "title": parsed_title or full_title,
            "content_html": str(content_el) if content_el else "",
            "ecommerce_link": ecommerce_link,
            "body_outlinks": outlinks,
            "image_url": image_url,
            "body_images": body_images,
            "posted_at": posted_at,
            "is_closed": is_closed,
        }
        if shop_name:
            result["shop_name"] = shop_name
        if price > 0:
            result["price"] = price
            result["currency"] = currency or "KRW"
        if shipping_fee:
            result["shipping_fee"] = shipping_fee
        return result
