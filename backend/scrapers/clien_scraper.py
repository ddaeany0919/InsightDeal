import logging
import re
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup
from backend.scrapers.base_scraper import AsyncBaseScraper

logger = logging.getLogger(__name__)

class ClienScraper(AsyncBaseScraper):
    def __init__(self, community_id: int):
        super().__init__("클리앙", max_concurrent_requests=5)
        self.community_id = community_id
        self.list_url = "https://www.clien.net/service/board/jirum?od=T31&category=0"

    async def parse_list(self, html: str) -> list[dict]:
        """클리앙 알뜰구매 게시판 데이터 추출 (비동기 처리)"""
        soup = BeautifulSoup(html, 'html.parser')
        post_rows = soup.select('div.list_item:not(.notice)')

        deals = []
        for item in post_rows:
            try:
                # 광고글 제거
                if item.select_one('.label_ad'):
                    continue

                is_closed = False
                sold_out_tag = item.select_one('span.icon_info')
                if sold_out_tag and '품절' in sold_out_tag.get_text(strip=True):
                    is_closed = True
                
                title_element = item.select_one('span.list_subject a')
                if not title_element:
                    title_element = item.select_one('a[data-role="list-title-text"]')
                if not title_element:
                    continue

                raw_url = title_element.get('href', '')
                url = urljoin("https://www.clien.net", raw_url.split('?')[0])
                parsed_path = urlparse(url).path
                if "/service/board/" in parsed_path and "/service/board/jirum" not in parsed_path:
                    continue
                full_title = title_element.get_text(strip=True)
                
                if '종료' in full_title or '마감' in full_title or '품절' in full_title:
                    is_closed = True

                style = title_element.get('style', '')
                if 'line-through' in style or title_element.select_one('del, s, strike'):
                    is_closed = True
                    
                icon_info = item.select_one('.icon_info')
                if icon_info and ('품절' in icon_info.get_text() or '종료' in icon_info.get_text()):
                    is_closed = True
                
                is_super_hotdeal = False
                symph_el = item.select_one('.list_symph')
                hit_el = item.select_one('.list_hit')
                symph = int(symph_el.get_text(strip=True)) if symph_el and symph_el.get_text(strip=True).isdigit() else 0
                hit_txt = hit_el.get_text(strip=True).replace(',', '') if hit_el else '0'
                hit = 0
                try:
                    if 'k' in hit_txt.lower():
                        hit = int(float(re.sub(r'[^0-9.]', '', hit_txt)) * 1000)
                    elif hit_txt.isdigit():
                        hit = int(hit_txt)
                except Exception:
                    hit = 0
                if symph >= 5 or (hit >= 10000 and symph >= 3):
                    is_super_hotdeal = True

                image_url = ""
                img_tag = item.select_one('div.list_img img')
                if img_tag and img_tag.has_attr('src'):
                    src = img_tag['src']
                    if 'noimage' not in src:
                        image_url = src if src.startswith('http') else urljoin("https://www.clien.net", src)

                # 실제 게시글 작성 시간 추출
                posted_at_iso = None
                time_span = item.select_one('span.timestamp, span.time')
                if time_span:
                    posted_at_iso = self.parse_time_str(time_span.get('title') or time_span.get_text(strip=True))

                # 제목 맨 앞의 대괄호 [...] 에서 카테고리 추출
                category_extracted = None
                cat_match = re.search(r'^\s*\[([^\]]+)\]', full_title)
                if cat_match:
                    category_extracted = cat_match.group(1).strip()

                comment_count = 0
                cmt_el = item.select_one('.list_reply .rSymph05, span.rSymph05')
                if cmt_el:
                    cmt_digits = re.sub(r'[^\d]', '', cmt_el.get_text(strip=True))
                    if cmt_digits.isdigit():
                        comment_count = int(cmt_digits)

                deals.append({
                    "title": full_title,
                    "url": url,
                    "price": 0,
                    "shop_name": "",
                    "image_url": image_url,
                    "is_closed": is_closed,
                    "is_super_hotdeal": is_super_hotdeal,
                    "posted_at": posted_at_iso,
                    "view_count": hit,
                    "like_count": symph,
                    "comment_count": comment_count,
                    "category": category_extracted
                })
            except Exception as row_err:
                logger.warning(f"[{self.platform_name}] 행 파싱 오류로 건너뜀: {row_err}")
                continue
            
        return deals

    async def get_detail(self, url: str, full_title: str = "") -> dict:
        """상세 페이지 데이터 파싱 로직"""
        html = await self.fetch_html(url)
        if not html:
            if full_title:
                fb_img = await self.fetch_og_image("", full_title)
                if fb_img:
                    return {"image_url": fb_img}
            return {}
        if any(k in html for k in ("삭제되었거나 존재하지 않는", "존재하지 않는 게시물", "삭제된 게시물")):
            return {"is_closed": True}
        soup = BeautifulSoup(html, 'html.parser')

        is_closed = False
        sold_badge = soup.select_one('.post_subject .icon_info, .post_subject .sold_out, .sold_out')
        if sold_badge and re.search(r'(품절|종료|마감)', sold_badge.get_text(" ", strip=True)):
            is_closed = True
        subject_el = soup.select_one('.post_subject')
        if not is_closed and subject_el:
            subj_txt = subject_el.get_text(" ", strip=True)
            subj_html = str(subject_el).lower()
            if '품절' in subj_txt or re.search(r'\[(?:종료|마감|품절)\]', subj_txt) or 'line-through' in subj_html:
                is_closed = True
        
        image_url = ""
        # 클리앙 본문 이미지
        img_element = soup.select_one('.post_article img')
        if img_element and img_element.has_attr('src'):
            src = img_element['src']
            if not src.startswith('http'):
                if src.startswith('//'):
                    src = "https:" + src
                else:
                    src = urljoin("https://www.clien.net", src)
            if 'attachment' in src or 'image' in src or '.jpg' in src or '.png' in src:
                image_url = src
                
        # 구매링크 추출
        ecommerce_link = ""
        link_elem = soup.select_one('.outlink a')
        if not link_elem:
            link_elem = soup.select_one('.attached_link a')
        if not link_elem:
            link_elem = soup.select_one('.post_article a')
        if link_elem and link_elem.get('href'):
            ecommerce_link = link_elem['href']
            
        # 클리앙 자체 링크가 캡처되는 것을 방지
        if "clien.net" in ecommerce_link:
            ecommerce_link = ""
            
        price_fallback = 0
        extracted_currency = "KRW"
        shipping_fee = ""
        body_text = soup.get_text(separator=' ')
        
        # 가격 휴리스틱 추출 (문맥 숫자 마스킹 포함 단일 정규화 모듈 위임)
        from backend.core.deal_normalizer import extract_body_fallback_price
        price_fallback, extracted_currency = extract_body_fallback_price(body_text, full_title or "")
                
        # 배송비 휴리스틱 추출
        if re.search(r'(무료배송|무배|택배비\s*무료|배송비\s*무료|\(\s*무료\s*\)|/\s*무료|무료\s*/|무료\s*$)', body_text):
            shipping_fee = "무료배송"
            
        content_html = ""
        content_area = soup.select_one('.post_article')
        if content_area:
            content_html = content_area.get_text(separator=' ', strip=True)

        if not full_title:
            title_el = soup.select_one('.post_subject span:not(.post_category)') or soup.select_one('h3.post_subject')
            if title_el:
                full_title = title_el.get_text(strip=True)

        # 📸 [고화질 썸네일 복구 가드]: 본문에 이미지가 없거나 cache 관련 썸네일인 경우, 아웃링크 og:image 및 상품명 기반 폴백 추출
        if not image_url or "cache" in image_url:
            og_img = await self.fetch_og_image(ecommerce_link, full_title)
            if og_img:
                logger.info(f"✨ [클리앙 og:image] 외부 아웃링크/상품명에서 고화질 썸네일 확보: {og_img}")
                image_url = og_img

        return {"ecommerce_link": ecommerce_link, "image_url": image_url, "price": price_fallback, "currency": extracted_currency, "shipping_fee": shipping_fee, "content_html": content_html, "is_closed": is_closed}
