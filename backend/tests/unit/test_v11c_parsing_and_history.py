# -*- coding: utf-8 -*-
"""
backend/tests/unit/test_v11c_parsing_and_history.py

v1.1c 감사(P0/P1/P2 + 가격 추이 고도화) 회귀 테스트:
- '100 불독' 등 한국어 '불X' USD 오탐 차단 + 후행 천단위 콤마 원화/파운드(£)/어미새 '발'·소수점 만원/도트 배송비(39.65.무료) 파싱
- 루리웹 'https://[' 무효 링크 차단 & 쿨엔조이 카카오 오픈채팅/채널 링크 ecommerce_link 배제
- 가격 추이: Canonical URL ID 후보 쿼리, 2~3자 짧은 모델코드(M6), 복합어 띄어쓰기 매칭, 24h 동일가 중복 압축(반등 보존), Additive 메타(deal_id/shop_name/site_name)
"""

import os
import sys
from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

_TEST_DIR = os.path.dirname(os.path.abspath(__file__))
_BACKEND_DIR = os.path.dirname(os.path.dirname(_TEST_DIR))
_PROJECT_ROOT = os.path.dirname(_BACKEND_DIR)
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from backend.core.deal_normalizer import (
    extract_body_fallback_price,
    parse_price_string,
    parse_title_price_and_shipping,
    renormalize_existing_deals,
)
from backend.database import models
from backend.database.models import Base
from backend.routers.community import _compute_deal_history
from backend.scrapers.coolenjoy_scraper import CoolenjoyScraper
from backend.scrapers.eomisae_scraper import EomisaeScraper
from backend.scrapers.ruliweb_scraper import RuliwebScraper


async def _async_val(v):
    return v


def test_normalizer_fixes_bulldog_gbp_bal_dot_ship_and_coupon_mask():
    # 1) '100 불독' false USD 차단 + 399,500 원화 정상 추출
    p, curr, _, _ = parse_title_price_and_shipping("폴로 캐시미어100 불독 니트(s) 399,500")
    assert (p, curr) == (399500, "KRW")
    assert parse_price_string("캐시미어100 불독") == (0, "KRW")
    assert parse_price_string("캐시미어100 불독", allow_bare_number=True)[1] != "USD"
    assert parse_price_string("10불", allow_bare_number=True) == (1000, "USD")

    # 2) 파운드(35£)
    assert parse_title_price_and_shipping("[Tiltify] jingle jam 징글잼2026 35£")[:2] == (3500, "GBP")

    # 3) '(39.65.무료)' 도트 구분 해외 소수점 + 배송비
    assert parse_title_price_and_shipping("UGREEN 200W Gan 충전기 8 in 1 (39.65.무료)")[:3] == (
        3965,
        "USD",
        "무료배송",
    )

    # 4) 어미새 '2.1발~' (=21,000원)
    assert parse_title_price_and_shipping("무탠다드 루즈 스트레이트 데님 2.1발~")[:2] == (21000, "KRW")

    # 5) 본문 '$19짜리 코드' 마스킹 -> 주 가격 88.91 우선 (단 0.6$ 소액 애드온보다 1달러 이상 본체 우선)
    fb_p, fb_c = extract_body_fallback_price(
        "이 상품도 0.6$짜리 3개 선택해서 장바구니 담으면 $19짜리 코드 먹힙니다. 롯데비자카드가 최대이면 $88.91달러까지 가능합니다.",
        "샤오신패드 프로 13, iPlay 80 mini Pro (다양/무료)",
    )
    assert (fb_p, fb_c) == (8891, "USD")


@pytest.mark.asyncio
async def test_scrapers_eomisae_shorthand_ruliweb_invalid_url_and_coolenjoy_kakao_filter():
    # 어미새 '22.9 (무배)', '1.5' 만원 표기 보정
    eo = EomisaeScraper()
    eo_html = """
    <div class="bd_lst">
      <div class="card_el"><div class="card_content"><p><span>국내,</span><span>26.12.03</span></p>
        <h3><a class="pjax" href="/fs/9001">온 러닝 x PAF 클라우드붐 볼트 22.9 (무배)</a></h3></div></div>
      <div class="card_el"><div class="card_content"><p><span>국내,</span><span>26.12.03</span></p>
        <h3><a class="pjax" href="/fs/9002">에잇세컨즈 리얼레더 웨스턴벨트 1.5</a></h3></div></div>
    </div>
    """
    eo_deals = await eo.parse_list(eo_html)
    by_url = {d["url"]: d for d in eo_deals}
    assert by_url["https://eomisae.co.kr/fs/9001"]["price"] == 229000
    assert by_url["https://eomisae.co.kr/fs/9002"]["price"] == 15000

    # 루리웹 'https://[' 오염 링크 차단
    ruli = RuliwebScraper(4)
    ruli_html = """
    <html><body>
      <div class="source_url"><a href="https://[">링크</a></div>
      <div class="view_content">상품가격 1,477,000원</div>
    </body></html>
    """
    ruli.fetch_html = lambda *_a, **_kw: _async_val(ruli_html)
    ruli.fetch_og_image = lambda *_a, **_kw: _async_val("")
    r_det = await ruli.get_detail("https://bbs.ruliweb.com/market/board/1020/read/25886", "이븐 리얼리티 1,477,000원")
    assert r_det["ecommerce_link"] == ""

    # 쿨엔조이 open.kakao / pf.kakao 는 ecommerce_link 에서 배제
    cool = CoolenjoyScraper()
    cool_html = """
    <h1 id="bo_v_title">테스트 특가 138,910원</h1>
    <div id="bo_v_con"><a href="https://open.kakao.com/o/gDbkq5Mi">오픈채팅</a></div>
    """
    cool.fetch_html = lambda *_a, **_kw: _async_val(cool_html)
    c_det = await cool.get_detail("https://coolenjoy.net/bbs/jirum/31154", "테스트 특가")
    assert c_det["ecommerce_link"] == ""


def test_history_canonical_id_short_model_compact_24h_dedup_and_additive_meta():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionCls()

    try:
        c1 = models.Community(id=1, name="ppomppu", display_name="뽐뿌", base_url="https://ppomppu.co.kr")
        c2 = models.Community(id=2, name="fmkorea", display_name="펨코", base_url="https://fmkorea.com")
        db.add_all([c1, c2])

        base_utc = datetime(2026, 12, 3, 6, 0, 0)

        # Canonical URL ID + 복합어 공백 ('현미곤약밥' vs '현미 곤약밥') + 24h 동일가 압축
        d1 = models.Deal(
            id=7001,
            source_community_id=1,
            title="저당 현미 곤약밥 150g 30개",
            price="25900",
            currency="KRW",
            shop_name="쿠팡",
            post_link="https://ppomppu.co.kr/7001",
            ecommerce_link="https://www.coupang.com/vp/products/99887766",
            indexed_at=base_utc - timedelta(days=5),
        )
        # 5시간 뒤 타 커뮤니티에서 동일 가격 재수집 -> 24h 이내 동일가는 압축되어야 함
        d2 = models.Deal(
            id=7002,
            source_community_id=2,
            title="저당 현미곤약밥 150g 30개",
            price="25900",
            currency="KRW",
            shop_name="쿠팡",
            post_link="https://fmkorea.com/7002",
            ecommerce_link="https://www.coupang.com/vp/products/99887766",
            indexed_at=base_utc - timedelta(days=5) + timedelta(hours=5),
        )
        # 2일 뒤 가격 인하 -> 보존 + Additive 메타 포함
        d3 = models.Deal(
            id=7003,
            source_community_id=2,
            title="현미곤약밥 특가딜 150g 30개",
            price="23900",
            currency="KRW",
            shop_name="쿠팡",
            post_link="https://fmkorea.com/7003",
            ecommerce_link="https://www.coupang.com/vp/products/99887766",
            indexed_at=base_utc,
        )

        # 불독 false USD 및 35£ 레코드 자가치유 검증
        d_gbp = models.Deal(
            id=30912,
            source_community_id=1,
            title="[Tiltify] jingle jam 징글잼2026 35£",
            price="0",
            currency="KRW",
            post_link="https://bbs.ruliweb.com/30912",
            indexed_at=base_utc,
        )
        d_bul = models.Deal(
            id=30852,
            source_community_id=1,
            title="폴로 캐시미어100 불독 니트(s) 399,500",
            price="10000",
            currency="USD",
            post_link="https://eomisae.co.kr/30852",
            indexed_at=base_utc,
        )
        db.add_all([d1, d2, d3, d_gbp, d_bul])
        db.commit()

        hist = _compute_deal_history(7003, "7d", db)
        assert [pt["price"] for pt in hist] == [25900, 23900]
        assert hist[0]["deal_id"] == 7001
        assert hist[0]["shop_name"] == "쿠팡"
        assert hist[0]["site_name"] == "뽐뿌"
        assert hist[1]["deal_id"] == 7003
        assert hist[1]["site_name"] == "펨코"

        stats = renormalize_existing_deals(db, dry_run=False)
        assert stats["updated"] >= 2
        db.refresh(d_gbp)
        db.refresh(d_bul)
        assert (d_gbp.price, d_gbp.currency) == ("3500", "GBP")
        assert (d_bul.price, d_bul.currency) == ("399500", "KRW")
    finally:
        db.close()
