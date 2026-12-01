import base64
import json
from datetime import datetime, timedelta

import pytest
from bs4 import BeautifulSoup
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core.deal_normalizer import (
    clean_canonical_title,
    extract_body_fallback_price,
    has_currency_aware_price_conflict,
    normalize_shipping_fee,
    parse_price_string,
    parse_title_price_and_shipping,
    renormalize_existing_deals,
    resolve_canonical_shop_name,
    sanitize_ingested_title,
    to_krw_equivalent,
    unwrap_redirect_target_url,
)
from backend.core.url_utils import extract_canonical_product_key
from backend.database import models
from backend.database.models import Base, Community, Deal, PriceHistory
from backend.database.session import get_db_session
from backend.main import app
from backend.routers.community import invalidate_deals_cache
from backend.scrapers.alippomppu_scraper import AlippomppuScraper
from backend.scrapers.clien_scraper import ClienScraper
from backend.scrapers.fmkorea_scraper import FmkoreaScraper
from backend.scrapers.ppomppu_scraper import PpomppuScraper
from backend.scrapers.quasarzone_scraper import QuasarzoneScraper
from backend.scrapers.ruliweb_scraper import RuliwebScraper
from backend.services.aggregator_service import AggregatorService


@pytest.fixture
def mem_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSession()
    try:
        session.add_all(
            [
                Community(id=1, name="ppomppu", display_name="뽐뿌", base_url="https://www.ppomppu.co.kr"),
                Community(id=2, name="fmkorea", display_name="펨코", base_url="https://www.fmkorea.com"),
                Community(id=3, name="quasarzone", display_name="퀘이사존", base_url="https://quasarzone.com"),
                Community(id=4, name="ruliweb", display_name="루리웹", base_url="https://bbs.ruliweb.com"),
            ]
        )
        session.commit()
        invalidate_deals_cache()
        yield session
    finally:
        invalidate_deals_cache()
        session.close()


# ==============================================================================
# 1. 60+ 실전 한국 핫딜 Golden Corpus 회귀 테스트
# ==============================================================================
GOLDEN_TITLE_CORPUS = [
    # (1~6) 날짜+시간 괄호 선제 마스킹 (월/일 숫자가 가격으로 오인되지 않아야 함)
    ("(10/13 오전10:30) 네이버 쇼핑라이브 특가", 0, "KRW", "", False),
    ("(10/13 오전10:30) [네이버] 오설록 티세트 (19,900원/무배)", 19900, "KRW", "무료배송", False),
    ("[11/11 00시] 알리 광군제 무선 이어폰 ($24.90/무료)", 2490, "USD", "무료배송", False),
    ("(11/2~11/30) 삼성 세일 페스타 로봇청소기 (890,000원/무배)", 890000, "KRW", "무료배송", False),
    ("(12.25 오후 8시) 크리스마스 케이크 사전예약 (23,000원/무료배송)", 23000, "KRW", "무료배송", False),
    ("(5월 8일 밤11시) 어버이날 카네이션 세트", 0, "KRW", "", False),

    # (7~16) 스펙/연도/모델명 대괄호·소괄호 배제 및 우측 가격 괄호 우선 선택
    ("[2026 신형] LG 그램 프로 16 노트북 (1,490,000원/무배)", 1490000, "KRW", "무료배송", False),
    ("[2026년형] 삼성 비스포크 AI 무풍에어컨", 0, "KRW", "", False),
    ("[지마켓] 이엠텍 지포스 [5070 Ti] 미라클 (1,290,000원/무배)", 1290000, "KRW", "무료배송", False),
    ("[퀘이사존] MSI 지포스 RTX [5080] 슈프림 사전안내", 0, "KRW", "", False),
    ("[컴퓨존] AMD 라이젠 [9800X3D] 정품 멀티팩 (699,000원/2,500원)", 699000, "KRW", "2,500원", False),
    ("[알리] 제우스랩 포터블 모니터 (15.6인치) ($69.99/무배)", 6999, "USD", "무료배송", False),
    ("[쿠팡] 제우스랩 휴대용 모니터 (15.6인치)", 0, "KRW", "", False),
    ("[쿠팡] 오디오테크니카 유선 이어폰 (3.5mm) (14,900원/와우무료)", 14900, "KRW", "와우무료", False),
    ("[11번가] C타입 변환 젠더 케이블 (3.5mm)", 0, "KRW", "", False),
    ("[네이버] 종근당 락토핏 골드 유산균 (180일분) (28,900원/네멤무료)", 28900, "KRW", "네멤무료", False),

    # (17~21) 닫는 괄호 누락 후행 괄호 파싱
    ("[지마켓] CJ 비비고 왕교자 만두 세트 (16,680원/무료", 16680, "KRW", "무료배송", False),
    ("[쿠팡] 제주 삼다수 2L 12병 (10,900원/와우무배", 10900, "KRW", "와우무료", False),
    ("[알리] 유그린 100W GaN 충전기 ($ 17.97/무배", 1797, "USD", "무료배송", False),
    ("[네이버] 해남 꿀고구마 5kg 특상 (13,500원/무배", 13500, "KRW", "무료배송", False),
    ("[옥션] 동원참치 라이트스탠다드 150g 10캔 (18,900/무료", 18900, "KRW", "무료배송", False),

    # (22~31) 다중 통화(USD, EUR, CNY, JPY) 및 기호 뒤 공백 허용 / '불' 오탐 차단
    ("[알리] 앤커 C타입 140W 충전기 ($ 17.97 / 무료)", 1797, "USD", "무료배송", False),
    ("[타오바오] 독거미 키보드 F99 프로 (¥189/무배)", 18900, "CNY", "무료배송", False),
    ("[타오바오] 샤오미 미지아 무선 선풍기 189위안 무배", 18900, "CNY", "무료배송", False),
    ("[타오바오] VXE 잠자리 마우스 R1 Pro Max (￥ 159.5 / 무료)", 15950, "CNY", "무료배송", False),
    ("[아마존재팬] 소니 WH-1000XM5 정품 이어패드 (3,980엔/무료)", 3980, "JPY", "무료배송", False),
    ("[아마존재팬] 닌텐도 프로콘 스플래툰 에디션 7,480엔", 7480, "JPY", "", False),
    ("[아마존독일] 브라운 시리즈9 프로 면도기 (€149.50/무배)", 14950, "EUR", "무료배송", False),
    ("[아마존] 커세어 DDR5 32GB 6000MHz 램 (89.99달러/무배)", 8999, "USD", "무료배송", False),
    ("[뽐뿌] 해외직구 WD SN850X 2TB NVMe (119불/무배)", 11900, "USD", "무료배송", False),
    ("[퀘이사존] 알파스캔 Q27G4 게이밍 모니터 불량화소 무결점 (259,000원/무배)", 259000, "KRW", "무료배송", False),
    ("[옥션] 다이슨 리퍼비시 청소기 단순변심 환불불가 (189,000원/3,000원)", 189000, "KRW", "3,000원", False),

    # (33~37) 알리/큐텐/직구 원화 저가 딜 보존 (과거 KRW<=10000 -> USD*100 독소 휴리스틱 영구 차단)
    ("[알리] 천원마트 다용도 케이블 정리함 (2,500원/무배)", 2500, "KRW", "무료배송", False),
    ("[알익] 코인딜 실리콘 맥세이프 케이스 (1,900원/무료)", 1900, "KRW", "무료배송", False),
    ("[큐텐] 직구 특가 일본 카레 블럭 4개입 (8,900원/무배)", 8900, "KRW", "무료배송", False),
    ("[알리익스프레스] 한국발송 아기 물티슈 10팩 (9,900원/무료배송)", 9900, "KRW", "무료배송", False),
    ("[알리] 코인샵 초이스 USB C타입 케이블 (1,500원/무배)", 1500, "KRW", "무료배송", False),

    # (38~43) 한국식 '만' / '만 천원' / '천원' 표기 및 보조배터리 mAh 보호
    ("[하이마트] 삼성 갤럭시북4 프로 16인치 139만원 무배", 1390000, "KRW", "무료배송", False),
    ("[롯데온] 나이키 에어맥스 운동화 5.9만 무료배송", 59000, "KRW", "무료배송", False),
    ("[네이버] 횡성 한우 1등급 등심 세트 3만9천원 무료배송", 39000, "KRW", "무료배송", False),
    ("[11번가] 샤오미 보조배터리 2만mAh 고속충전 (19,900원/무배)", 19900, "KRW", "무료배송", False),
    ("[쿠팡] 아트뮤 보조배터리 1만mAh PD충전 (15,900원/와우무배)", 15900, "KRW", "와우무료", False),
    ("[지마켓] 맥심 모카골드 커피믹스 5천원 할인쿠폰 적용가 (24,500원/무배)", 24500, "KRW", "무료배송", False),

    # (44~47) 단위당 가격(100g당 / 개당 / ml당) 선제 마스킹
    ("[쿠팡] 국내산 한돈 삼겹살 1kg 100g당 1,490원 (14,900원/와우무료)", 14900, "KRW", "와우무료", False),
    ("[지마켓] 코카콜라 제로 355ml 24캔 개당 750원 (18,000원/무배)", 18000, "KRW", "무료배송", False),
    ("[11번가] 다우니 섬유유연제 1L 3개 10ml당 39원 (11,700원/무배)", 11700, "KRW", "무료배송", False),
    ("[네이버] 크리넥스 3겹 데코앤소프트 30롤 롤당 590원 (17,700원/무배)", 17700, "KRW", "무료배송", False),

    # (48~53) 모음전 더미 가격(777, 999, 111, 100, 1234, 9999) 원천 차단 vs 실제 저가 상품 보존
    ("[지마켓] 겨울 니트/가디건 의류 특가 모음전 (777원/무배)", 0, "KRW", "무료배송", False),
    ("[옥션] 생필품 골라담기 다양한 구성 (999원/무료)", 0, "KRW", "무료배송", False),
    ("[11번가] CJ제일제당 브랜드 기획전 (111원/무배)", 0, "KRW", "무료배송", False),
    ("[알리] 광군제 할인코드 총정리 이벤트 (100원/무료)", 0, "KRW", "무료배송", False),
    ("[롯데온] 키즈 겨울 패딩 모음전 (9,999원/무배)", 0, "KRW", "무료배송", False),
    ("[쿠팡] 하리보 골드베렌 미니 젤리 단품 (990원/와우무배)", 990, "KRW", "와우무료", False),

    # (54~58) 네이버페이/폐지/라방 소액 적립 딜(5~90원) 보존
    ("[네이버페이] 클릭 적립 20원", 20, "KRW", "", False),
    ("[네페] 라이브 방송 폐지 줍기 15원 적립", 15, "KRW", "", False),
    ("[네이버페이] 출석체크 포인트 10원", 10, "KRW", "", False),
    ("[네이버] 라방 클릭 포인트 5원", 5, "KRW", "", False),
    ("[네이버페이] 퀴즈 정답 맞추고 50원 적립", 50, "KRW", "", False),

    # (59~62) 무료 배포 / 시드 오염 플레이스홀더 정제 후 파싱
    ("[에픽게임즈] 문명6 플래티넘 에디션 무료배포 (0원)", 0, "KRW", "", True),
    ("[스팀] 주말 한정 100% 할인 무료 배포", 0, "KRW", "", True),
    ("[지마켓] 로지텍 G304 마우스 1,000단위 구분 쉼표 (39,000원/무배)", 39000, "KRW", "무료배송", False),
    ("[쿠팡] 맥세이프 충전기 (에어 미니 프로 35w 택배배송) (24,900원/와우무료)", 24900, "KRW", "와우무료", False),
    # (63~64) 쉼표 직후 '불'/'만'/'$' 구두점 충돌 방어 (실서버 19,615건 전수 스캔 검출 케이스)
    ("무선 무드등, 불빛 조절 스탠드 (15,900원/무배)", 15900, "KRW", "무료배송", False),
    ("특가 세일 $, 원가 이하 정리 ,만족 보장", 0, "KRW", "", False),
    # (65~70) 슬래시 배송비·단독 배송비 괄호·매장/배달 병기·백만원대 천단위 콤마 회귀 방어
    ("[네이버] PS5 콜오브듀티 모던 워페어4 /88,900원/2500원", 88900, "KRW", "2,500원", False),
    ("[루리웹] PS5 콜오브듀티 모던 워페어4 85,900원 택배비 2,500원", 85900, "KRW", "2,500원", False),
    ("[레고] 연꽃 #40647 8,360원 (배송비 3,000원)", 8360, "KRW", "3,000원", False),
    ("[29cm]아디다스 반바지/에센셜 스몰 로고 첼시 쇼츠 JF1117/22050원/무배", 22050, "KRW", "무료배송", False),
    ("[크리스피크림도넛] 오리지널 글레이즈드 더즌 8900/9900원 (7/2)", 9900, "KRW", "", False),
    ("[지마켓]갤럭시북5 프로 NT960XHA-K51A 결제가 1,899,000+상품권", 1899000, "KRW", "", False),
]


@pytest.mark.parametrize(
    "raw_title,expected_price,expected_currency,expected_ship,expected_free",
    GOLDEN_TITLE_CORPUS,
)
def test_golden_corpus_title_parsing(
    raw_title, expected_price, expected_currency, expected_ship, expected_free
):
    price, curr, ship, is_free = parse_title_price_and_shipping(raw_title)
    assert price == expected_price, f"Failed price for: {raw_title}"
    assert curr == expected_currency, f"Failed currency for: {raw_title}"
    assert ship == expected_ship, f"Failed shipping for: {raw_title}"
    assert is_free is expected_free, f"Failed free flag for: {raw_title}"


# ==============================================================================
# 2. 제목 정제(clean_canonical_title / sanitize_ingested_title) 및 배송비·쇼핑몰 표준화
# ==============================================================================
def test_title_cleaning_preserves_regions_specs_and_safe_backslashes():
    assert clean_canonical_title("[지마켓] 로지텍 마우스 1,000단위 구분 쉼표 (39,000원/무배)") == "[지마켓] 로지텍 마우스"
    assert clean_canonical_title("[쿠팡] 맥세이프 충전기 (에어 미니 프로 35w 택배배송) (24,900원/무배)") == "[쿠팡] 맥세이프 충전기"
    assert clean_canonical_title("[지마켓] CJ 비비고 왕교자 만두 세트 (16,680원/무료") == "[지마켓] CJ 비비고 왕교자 만두 세트"
    assert clean_canonical_title("[트레이더스] 발베니 12년 위스키 오프라인 행사 (수원) (89,800원)") == "[트레이더스] 발베니 12년 위스키 오프라인 행사 (수원)"
    assert clean_canonical_title("[롯데마트] 동해안 활꽃게 행사 (강원) (19,900원/무배)") == "[롯데마트] 동해안 활꽃게 행사 (강원)"
    assert clean_canonical_title("[알리] 제우스랩 포터블 모니터 (15.6인치) ($69.99/무배)") == "[알리] 제우스랩 포터블 모니터 (15.6인치)"
    assert clean_canonical_title(r"[퀘이사존] C:\Windows 드라이버 호환 USB 어댑터 \ 15,000") == r"[퀘이사존] C:\Windows 드라이버 호환 USB 어댑터"
    assert clean_canonical_title("잔여공구코드] 알리 미니PC &amp; 독 세트 ($98.50/무배)") == "[잔여공구코드] 알리 미니PC & 독 세트"

    # DB 저장용 sanitize_ingested_title은 오염 플레이스홀더만 제거하고 정상 가격 괄호는 보존
    assert sanitize_ingested_title("[11번가] LG 27인치 게이밍 모니터 27GP850 (289,000원/무배)") == "[11번가] LG 27인치 게이밍 모니터 27GP850 (289,000원/무배)"
    assert sanitize_ingested_title("[지마켓] 로지텍 마우스 1,000단위 구분 쉼표 (39,000원/무배)") == "[지마켓] 로지텍 마우스 (39,000원/무배)"


@pytest.mark.parametrize(
    "raw_fee,title_hint,expected",
    [
        ("쿠팡와우0무료", "", "와우무료"),
        ("와우무배", "", "와우무료"),
        ("멤버십0무료", "", "네멤무료"),
        ("네이버멤버십 무료", "", "네멤무료"),
        ("3만원이상무료배송", "", "조건부무료"),
        ("조건부 무료배송", "", "조건부무료"),
        ("무배", "", "무료배송"),
        ("0원", "", "무료배송"),
        ("2500", "", "2,500원"),
        ("배송비 3,000원", "", "3,000원"),
        ("$3.50", "", "$3.50"),
        ("정보 없음", "", ""),
        ("-", "", ""),
        ("", "[지마켓] 비비고 왕교자 (16,680원/무료", "무료배송"),
    ],
)
def test_shipping_fee_normalization(raw_fee, title_hint, expected):
    assert normalize_shipping_fee(raw_fee, title_hint=title_hint) == expected


@pytest.mark.parametrize(
    "raw_title,ecom_url,current_shop,expected_shop",
    [
        ("[G마켓] 비비고 왕교자", "", "G마켓", "지마켓"),
        ("[알익] 유그린 충전기", "", "", "알리익스프레스"),
        ("[스마트스토어] 한우 세트", "", "", "네이버"),
        ("[네쇼라] 설화수 세트", "", "", "네이버"),
        ("[SSG] 신세계 푸드", "", "SSG", "SSG닷컴"),
        ("[특가] RTX 5070 Ti 그래픽카드", "https://www.compuzone.co.kr/product/product_detail.htm?ProductNo=112233", "기타", "컴퓨존"),
        ("[재입고] 조텍 그래픽카드", "https://www.tagtag.co.kr/product/detail.html?product_no=991", "", "탁탁몰"),
        ("[역대가] 독거미 키보드", "https://item.taobao.com/item.htm?id=77889900", "기타", "타오바오"),
        ("[광군제 공구] 스팀덱 OLED", "https://store.steampowered.com/app/1675200/", "", "스팀"),
        ("[핫딜] 문명6 무료", "https://store.epicgames.com/ko/p/sid-meiers-civilization-vi", "[핫딜]", "에픽게임즈"),
        ("[브랜드데이] 어센틱 로고 후드", "https://covernat.net/product/detail.html?product_no=5544", "", "커버낫"),
        (
            "[잔여공구코드] 무선 청소기",
            "https://newtip.net/click.php?m=11st&a=A100&l=9999&tu=https%3A%2F%2Fwww.11st.co.kr%2Fproducts%2F6543210",
            "잔여공구코드",
            "11번가",
        ),
        ("[기타] 출처 미상 게시글", "", "기타", ""),
    ],
)
def test_shop_canonicalization_and_domain_inference(raw_title, ecom_url, current_shop, expected_shop):
    resolved = resolve_canonical_shop_name(
        raw_title=raw_title,
        ecommerce_url=ecom_url,
        current_shop=current_shop,
        default_empty="",
    )
    assert resolved == expected_shop


def test_redirect_unwrap_and_canonical_product_keys():
    raw_coupang = "https://link.coupang.com/re/AFFSDP?lptag=AF123&pageKey=789123&itemId=456789&vendorItemId=999"
    assert extract_canonical_product_key(raw_coupang) == "coupang_789123_456789"

    b64_target = base64.b64encode(
        b"https://smartstore.naver.com/main/products/1029384756"
    ).decode("ascii")
    ppomppu_redir = f"https://s.ppomppu.co.kr/?idno=ppomppu_123&target={b64_target}&encode=on"
    assert unwrap_redirect_target_url(ppomppu_redir) == "https://smartstore.naver.com/main/products/1029384756"
    assert extract_canonical_product_key(ppomppu_redir) == "naver_1029384756"

    lp_wrapped = (
        "https://click.linkprice.com/click.php?m=gmarket&a=A100702333"
        "&tu=https%3A%2F%2Fitem.gmarket.co.kr%2FItem%3Fgoodscode%3D4701840459"
    )
    assert extract_canonical_product_key(lp_wrapped) == "gmarket_4701840459"


# ==============================================================================
# 3. 스크래퍼 계층 단위 검증 (펨코 무배 증발, 퀘이사존 외화/불 오탐, 뽐뿌/루리웹/클리앙 본문 마스킹)
# ==============================================================================
def test_body_fallback_masks_contextual_surcharges_and_original_prices():
    body = (
        "기존가: 32,000원 / 정가 28,000원 / 양념치킨 소스 추가: 200원 (+500원) / "
        "배송비: 3,000원 / 쿠폰 할인 4,000원 / 실결제 특가 16,900원입니다."
    )
    price, curr = extract_body_fallback_price(body, "[배민] 후라이드 치킨 세트 특가")
    assert price == 16900
    assert curr == "KRW"


@pytest.mark.asyncio
async def test_fmkorea_scraper_preserves_price_with_free_shipping_label(monkeypatch):
    scraper = FmkoreaScraper(2)
    html_doc = """
    <html><body>
      <table>
        <tr><th>쇼핑몰</th><td>네이버스토어</td></tr>
        <tr><th>가격</th><td>12,900원 (무배)</td></tr>
        <tr><th>배송</th><td>무료</td></tr>
      </table>
      <div class="xe_content"><a href="https://smartstore.naver.com/shop/products/111">구매링크</a> 본문 설명</div>
    </body></html>
    """
    monkeypatch.setattr(scraper, "fetch_html", lambda url: _async_return(html_doc))
    monkeypatch.setattr(scraper, "fetch_og_image", lambda url, title="": _async_return(""))
    detail = await scraper.get_detail("https://www.fmkorea.com/12345", "[네이버] 테스트 딜")
    assert detail["price"] == 12900
    assert detail["currency"] == "KRW"


@pytest.mark.asyncio
async def test_quasarzone_scraper_foreign_currencies_and_bul_guard(monkeypatch):
    scraper = QuasarzoneScraper(3)
    list_html = """
    <div class="market-info-type-list">
      <table><tbody>
        <tr>
          <td><a class="subject-link" href="/bbs/qb_saleinfo/views/101">독거미 키보드 직구</a></td>
          <td><span class="text-orange">¥ 189</span></td>
        </tr>
      </tbody></table>
    </div>
    """
    deals = await scraper.parse_list(list_html)
    assert len(deals) == 1
    assert deals[0]["price"] == 18900
    assert deals[0]["currency"] == "CNY"

    # '불량화소'에 포함된 '불' 때문에 원화가 USD로 둔갑하지 않는지 확인
    p_krw, c_krw = parse_price_string("259,000원 (불량화소 무결점)", allow_bare_number=True)
    assert (p_krw, c_krw) == (259000, "KRW")
    p_usd, c_usd = parse_price_string("25.5불", allow_bare_number=True)
    assert (p_usd, c_usd) == (2550, "USD")


@pytest.mark.asyncio
async def test_ppomppu_ruliweb_clien_scrapers_no_usd_explosion_and_context_mask(monkeypatch):
    ppomppu_ali = AlippomppuScraper(8)
    ali_list_html = """
    <table>
      <tr class="baseList">
        <td><a class="baseList-title" href="view.php?id=ppomppu8&no=777">[알리] 천원마트 케이블 홀더 (2,500원/무배)</a></td>
      </tr>
    </table>
    """
    monkeypatch.setattr(ppomppu_ali, "get_detail", lambda url, full_title="": _async_return({}))
    parsed_ali_list = await ppomppu_ali.parse_list(ali_list_html)
    assert len(parsed_ali_list) == 1
    assert parsed_ali_list[0]["price"] == 2500
    assert parsed_ali_list[0]["currency"] == "KRW"

    ppomppu_dom = PpomppuScraper(1)
    ppomppu_html = """
    <html><body>
      <td class="board-contents">정가: 45,000원 / 추가금: 300원 / 최종가 $19.99 배송비 무배</td>
    </body></html>
    """
    monkeypatch.setattr(ppomppu_dom, "fetch_html", lambda *args, **kwargs: _async_return(ppomppu_html))
    monkeypatch.setattr(ppomppu_dom, "fetch_og_image", lambda *args, **kwargs: _async_return(""))
    p_det = await ppomppu_dom.get_detail("https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=888", "[아마존] 직구 특가")
    assert p_det["price"] == 1999
    assert p_det["currency"] == "USD"
    assert p_det["shipping_fee"] == "무료배송"

    ruli = RuliwebScraper(4)
    ruli_html = """
    <html><body>
      <div class="view_content">정상가: 29,000원\n치킨무 추가: 500원\n실구매가 17,900원 무료배송</div>
    </body></html>
    """
    monkeypatch.setattr(ruli, "fetch_html", lambda *args, **kwargs: _async_return(ruli_html))
    monkeypatch.setattr(ruli, "fetch_og_image", lambda *args, **kwargs: _async_return(""))
    r_det = await ruli.get_detail("https://bbs.ruliweb.com/market/board/1020/read/1", "[쿠팡잇츠] 치킨 특가")
    assert r_det["price"] == 17900
    assert r_det["currency"] == "KRW"

    clien = ClienScraper(5)
    clien_html = """
    <html><body>
      <div class="post_article">출시가: 59,000원 / 택배비: 3,000원 / 특가 29,900원</div>
    </body></html>
    """
    monkeypatch.setattr(clien, "fetch_html", lambda *args, **kwargs: _async_return(clien_html))
    monkeypatch.setattr(clien, "fetch_og_image", lambda *args, **kwargs: _async_return(""))
    c_det = await clien.get_detail("https://www.clien.net/service/board/jirum/1", "[지마켓] 무선 마우스")
    assert c_det["price"] == 29900
    assert c_det["currency"] == "KRW"


def _async_return(val):
    async def _coro():
        return val
    return _coro()


# ==============================================================================
# 4. Aggregator + API 서빙 + 통화 인지 DSU 클러스터링 + PriceHistory 반등 곡선 검증
# ==============================================================================
@pytest.mark.asyncio
async def test_aggregator_preserves_micro_points_blocks_dummy_and_keeps_discount_code_deals(mem_db):
    agg = AggregatorService(mem_db)

    d_point = await agg.process_scraped_deal(
        1,
        {
            "title": "[네이버페이] 클릭 적립 20원",
            "url": "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=1001",
            "price": 20,
            "currency": "KRW",
            "content_html": "<p>네페 20원 적립 링크</p>",
        },
    )
    assert d_point.price == "20"
    assert d_point.currency == "KRW"

    d_dummy = await agg.process_scraped_deal(
        1,
        {
            "title": "[G마켓] 겨울 니트 의류 특가 모음전 (777원/무배)",
            "url": "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=1002",
            "price": 777,
            "currency": "KRW",
            "ecommerce_link": "https://www.gmarket.co.kr/n/plan?plan_id=1",
            "content_html": "<p>다양한 니트 모음전</p>",
        },
    )
    assert d_dummy.price == "0"
    assert d_dummy.shop_name == "지마켓"
    assert d_dummy.shipping_fee == "무료배송"

    d_code_product = await agg.process_scraped_deal(
        1,
        {
            "title": "[알리] 파이어배트 미니PC N100 할인코드 적용 특가",
            "url": "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu8&no=1003",
            "price": 9850,
            "currency": "USD",
            "ecommerce_link": "https://ko.aliexpress.com/item/100500998877.html",
            "content_html": "<p>할인코드 KR10 입력 시 최종 $98.50 무료배송</p>",
        },
    )
    assert d_code_product.price == "9850"
    assert d_code_product.currency == "USD"
    assert d_code_product.shop_name == "알리익스프레스"


def test_api_serving_currency_aware_dsu_sorting_shop_options_and_rebound_history(mem_db):
    now = datetime.utcnow()
    # 동일 모델명·동일 숫자 '15000'이지만 통화가 USD($150.00 = 약 21만원) vs KRW(15,000원) -> 절대 병합 금지!
    deal_usd = Deal(
        id=501,
        source_community_id=1,
        title="[아마존] 로지텍 무선 헤드셋 G733 ($150.00/배송비 3,000원)",
        price="15000",
        currency="USD",
        shipping_fee="3,000원",
        post_link="https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu4&no=501",
        ecommerce_link="https://www.amazon.com/dp/B08141501",
        shop_name="[특가]",
        honey_score=100,
        indexed_at=now - timedelta(hours=2),
    )
    deal_krw = Deal(
        id=502,
        source_community_id=2,
        title="[특가] 로지텍 무선 헤드셋 G733 전용 이어패드 (15,000원/쿠팡와우0무료)",
        price="15000",
        currency="KRW",
        shipping_fee="쿠팡와우0무료",
        post_link="https://www.fmkorea.com/502",
        ecommerce_link="https://www.compuzone.co.kr/product/product_detail.htm?ProductNo=502",
        shop_name="기타",
        honey_score=100,
        indexed_at=now - timedelta(hours=1),
    )
    deal_cny_opts = Deal(
        id=503,
        source_community_id=3,
        title="[역대가] 독거미 키보드 F99 모음 (¥189/무배",
        price="18900",
        currency="CNY",
        shipping_fee="",
        post_link="https://quasarzone.com/bbs/qb_saleinfo/views/503",
        ecommerce_link="https://item.taobao.com/item.htm?id=503503",
        shop_name="[역대가]",
        has_options=True,
        options_data=json.dumps(
            [
                {"name": "F99 경해축", "price": 18900, "currency": "CNY", "url": "https://item.taobao.com/item.htm?id=5031"},
                {"name": "F99 황축", "price": 20900, "currency": "CNY", "url": "https://item.taobao.com/item.htm?id=5032"},
            ],
            ensure_ascii=False,
        ),
        honey_score=100,
        indexed_at=now - timedelta(minutes=30),
    )
    # 반등 곡선 테스트용 딜: 20,000원(T-3d) -> 25,000원(T-2d) -> 20,000원(T-1h)
    deal_rebound = Deal(
        id=504,
        source_community_id=1,
        title="[지마켓] 삼성 EVO Plus 256GB 메모리카드 (20,000원/무배)",
        price="20000",
        currency="KRW",
        shipping_fee="무배",
        model_code="MBMC256SA",
        post_link="https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=504",
        ecommerce_link="https://item.gmarket.co.kr/Item?goodscode=504504",
        shop_name="G마켓",
        honey_score=90,
        indexed_at=now - timedelta(days=3),
    )
    mem_db.add_all([deal_usd, deal_krw, deal_cny_opts, deal_rebound])
    mem_db.add_all(
        [
            PriceHistory(deal_id=504, price="20000", checked_at=now - timedelta(days=3)),
            PriceHistory(deal_id=504, price="25000", checked_at=now - timedelta(days=2)),
            PriceHistory(deal_id=504, price="20000", checked_at=now - timedelta(hours=1)),
        ]
    )
    mem_db.commit()

    assert has_currency_aware_price_conflict(15000, 15000, "USD", "KRW") is True
    assert to_krw_equivalent(18900, "CNY") == pytest.approx(18900 * 1.95)

    def _override_db():
        yield mem_db

    invalidate_deals_cache()
    app.dependency_overrides[get_db_session] = _override_db
    try:
        client = TestClient(app)

        # 1) /api/community/hot-deals?sort=price_asc 검증
        res_hot = client.get("/api/community/hot-deals?sort=price_asc&limit=20")
        assert res_hot.status_code == 200
        hot_items = res_hot.json()["deals"]
        ids_in_order = [item["id"] for item in hot_items]
        # 502(15,000원) < 504(20,000원) < 503(¥189 ≈ 36,855원) < 501($150.00 ≈ 210,000원)
        assert ids_in_order == [502, 504, 503, 501]

        by_id = {item["id"]: item for item in hot_items}
        # 외화(USD) 가격 15000센트에 원화 배송비 3,000원이 합산되지 않아야 함!
        assert by_id[501]["total_price"] == 15000
        assert by_id[501]["shop_name"] == "아마존"
        assert by_id[501]["options_data"] == []

        assert by_id[502]["shop_name"] == "컴퓨존"
        assert by_id[502]["shipping_fee"] == "와우무료"

        assert by_id[503]["shop_name"] == "타오바오"
        assert by_id[503]["shipping_fee"] == "무료배송"
        assert by_id[503]["title"] == "[역대가] 독거미 키보드 F99 모음"
        assert isinstance(by_id[503]["options_data"], list)
        assert len(by_id[503]["options_data"]) == 2

        # 2) /api/community/top-hot-deals 필드 일관성 검증
        res_top = client.get("/api/community/top-hot-deals?limit=10")
        assert res_top.status_code == 200
        top_by_id = {item["id"]: item for item in res_top.json()["deals"]}
        assert 501 in top_by_id and 502 in top_by_id  # USD/KRW 오병합 없음
        assert top_by_id[503]["shop_name"] == "타오바오"
        assert isinstance(top_by_id[503]["options_data"], list)

        # 3) /api/community/deals/{id} 상세 응답 검증
        res_detail = client.get("/api/community/deals/503")
        assert res_detail.status_code == 200
        det = res_detail.json()
        assert det["shop_name"] == "타오바오"
        assert det["shipping_fee"] == "무료배송"
        assert det["title"] == "[역대가] 독거미 키보드 F99 모음"
        assert isinstance(det["options_data"], list) and len(det["options_data"]) == 2

        # 4) /api/community/deals/504/history 시세 차트 반등 곡선(20,000 -> 25,000 -> 20,000) 검증
        res_hist = client.get("/api/community/deals/504/history?period=7d")
        assert res_hist.status_code == 200
        hist_pts = res_hist.json()
        assert [pt["price"] for pt in hist_pts] == [20000, 25000, 20000]
    finally:
        invalidate_deals_cache()
        app.dependency_overrides.pop(get_db_session, None)


# ==============================================================================
# 5. 운영 DB 오염 레코드 일괄 치유(renormalize_existing_deals) 및 멱등성 검증
# ==============================================================================
def test_renormalize_existing_deals_heals_audit_anomalies_idempotently(mem_db, monkeypatch):
    monkeypatch.setenv("ADMIN_API_KEY", "test-secret-admin-key")
    mem_db.add_all(
        [
            # ID=16 유형: 날짜 괄호 '10'월이 10원으로 오파싱된 레코드
            Deal(
                id=16,
                source_community_id=1,
                title="(10/13 오전10:30) 네이버 쇼핑라이브 한우 특가",
                price="10",
                currency="KRW",
                shipping_fee="정보 없음",
                post_link="https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=16",
                ecommerce_link="https://shoppinglive.naver.com/lives/16",
                shop_name="기타",
                content_html="<p>정가: 59,000원 / 라이브 할인가 34,900원</p>",
            ),
            # ID=19198 유형: 타오바오 ¥189 딜이 KRW 189원으로 잘못 적재된 레코드
            Deal(
                id=19198,
                source_community_id=3,
                title="[타오바오] 독거미 키보드 직구 특가",
                price="189",
                currency="KRW",
                shipping_fee="무배",
                post_link="https://quasarzone.com/bbs/qb_saleinfo/views/19198",
                ecommerce_link="https://item.taobao.com/item.htm?id=19198",
                shop_name="[직구]",
                content_html="<p>타오바오 ¥189 무료배송</p>",
            ),
            # ID=19394 유형: 본문 치킨 소스 추가금 200원이 대표가로 잡힌 레코드
            Deal(
                id=19394,
                source_community_id=4,
                title="[배민] 처갓집 슈프림 양념치킨 특가",
                price="200",
                currency="KRW",
                shipping_fee="-",
                post_link="https://bbs.ruliweb.com/market/board/1020/read/19394",
                ecommerce_link="",
                shop_name="기타",
                content_html="<p>소스 추가: 200원 / 쿠폰 적용 실결제가 15,900원</p>",
            ),
            # ID=19533 유형: 모음전 더미 가격 777원 레코드
            Deal(
                id=19533,
                source_community_id=1,
                title="[G마켓] 겨울 아우터 빅세일 모음전 (777원/무배)",
                price="777",
                currency="KRW",
                shipping_fee="0",
                post_link="https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=19533",
                ecommerce_link="https://www.gmarket.co.kr/n/plan?id=19533",
                shop_name="G마켓",
            ),
            # ID=19640 유형: 닫는 괄호 누락 '(16,680원/무료' 및 플레이스홀더/시드 꼬리표 오염 레코드
            Deal(
                id=19640,
                source_community_id=1,
                title="[특가] 비비고 만두 1,000단위 구분 쉼표 (에어 미니 35w 택배배송) (16,680원/무료",
                price="0",
                currency="KRW",
                shipping_fee="정보 없음",
                post_link="https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=19640",
                ecommerce_link="https://www.tagtag.co.kr/product/detail.html?product_no=19640",
                shop_name="특가",
            ),
            # 과거 독소 휴리스틱 피해 레코드: '[알리] 2,500원' 원화 딜이 USD 250000($2,500.00)으로 저장된 케이스
            Deal(
                id=19700,
                source_community_id=1,
                title="[알익] 천원마트 다용도 파우치 (2,500원/무배)",
                price="250000",
                currency="USD",
                shipping_fee="쿠팡와우0무료",
                post_link="https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu8&no=19700",
                ecommerce_link="https://ko.aliexpress.com/item/19700.html",
                shop_name="알익",
            ),
            # 네페 소액 적립 딜은 절대 0원으로 지워지지 않고 그대로 보존되어야 함
            Deal(
                id=19800,
                source_community_id=1,
                title="[네이버페이] 클릭 적립 15원",
                price="15",
                currency="KRW",
                shipping_fee="",
                post_link="https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=19800",
                ecommerce_link="https://campaign2.naver.com/npay/19800",
                shop_name="네이버페이",
            ),
        ]
    )
    mem_db.commit()

    # 1차 dry_run 검증 (DB 미변경 확인)
    dry_stats = renormalize_existing_deals(mem_db, dry_run=True)
    assert dry_stats["updated"] >= 6
    assert mem_db.query(Deal).filter_by(id=19198).first().currency == "KRW"

    # 2차 실제 치유 실행
    stats = renormalize_existing_deals(mem_db, dry_run=False)
    assert stats["updated"] >= 6

    d16 = mem_db.query(Deal).filter_by(id=16).first()
    assert d16.price == "34900" and d16.currency == "KRW" and d16.shop_name == "네이버"

    d19198 = mem_db.query(Deal).filter_by(id=19198).first()
    assert d19198.price == "18900" and d19198.currency == "CNY" and d19198.shop_name == "타오바오"

    d19394 = mem_db.query(Deal).filter_by(id=19394).first()
    assert d19394.price == "15900" and d19394.currency == "KRW" and d19394.shop_name == "배달의민족"

    d19533 = mem_db.query(Deal).filter_by(id=19533).first()
    assert d19533.price == "0" and d19533.shop_name == "지마켓" and d19533.shipping_fee == "무료배송"

    d19640 = mem_db.query(Deal).filter_by(id=19640).first()
    assert d19640.price == "16680"
    assert d19640.shipping_fee == "무료배송"
    assert d19640.shop_name == "탁탁몰"
    assert "1,000단위 구분 쉼표" not in d19640.title
    assert "택배배송" not in d19640.title

    d19700 = mem_db.query(Deal).filter_by(id=19700).first()
    assert d19700.price == "2500" and d19700.currency == "KRW"
    assert d19700.shop_name == "알리익스프레스"
    assert d19700.shipping_fee == "와우무료"

    d19800 = mem_db.query(Deal).filter_by(id=19800).first()
    assert d19800.price == "15" and d19800.currency == "KRW" and d19800.shop_name == "네이버"

    # 3차 재실행 시 멱등성(updated == 0) 100% 보장 검증
    second_stats = renormalize_existing_deals(mem_db, dry_run=False)
    assert second_stats["updated"] == 0

    # 4차 관리자 엔드포인트(/admin/renormalize-deals) 인증 및 실행 검증
    def _override_db():
        yield mem_db

    app.dependency_overrides[get_db_session] = _override_db
    try:
        client = TestClient(app)
        unauth = client.post("/admin/renormalize-deals")
        assert unauth.status_code == 403

        auth_res = client.post(
            "/admin/renormalize-deals?dry_run=true",
            headers={"X-Admin-Key": "test-secret-admin-key"},
        )
        assert auth_res.status_code == 200
        body = auth_res.json()
        assert body["status"] == "ok"
        assert body["stats"]["updated"] == 0
    finally:
        app.dependency_overrides.pop(get_db_session, None)


def test_p1_p2_unmerged_pairs_image_guard_similar_deals_time_weighted_and_heartbeat(
    mem_db, tmp_path, monkeypatch
):
    """P1/P2 전사 회귀 검증: 미병합 3쌍 해소, 오병합 0건, kakaocdn 차단, similar_deals 정밀화, 시간가중 품절, 제목/배송비 정규화, Heartbeat."""
    from backend.database.models import DealClosedReport
    from backend.routers.community import _resolve_best_image_url, build_dsu, get_deal

    # 1) 제목/배송비 정규화 (골드박스, 무료배, 네맴, 미국내free, 배대지, 상품권/스펙 보존)
    assert clean_canonical_title("[골드박스 12300원] 동원샘물 무라벨, 2L, 30개") == "동원샘물 무라벨, 2L, 30개"
    assert clean_canonical_title("[네이버]아트뮤 갤럭시용 맥세이프 고속충전 무선배터리 41700원/무료배") == "[네이버]아트뮤 갤럭시용 맥세이프 고속충전 무선배터리"
    assert clean_canonical_title("[네이버] 신세계백화점 5만원권") == "[네이버] 신세계백화점 5만원권"
    assert clean_canonical_title("[알리] 유그린 100W") == "[알리] 유그린 100W"
    assert normalize_shipping_fee("네맴무료") == "네멤무료"
    assert normalize_shipping_fee("미국내free") == "무료배송"
    assert normalize_shipping_fee("배대지") == "배대지별도"

    # 2) kakaocdn/search.pstatic 차단 & 원글 첨부 이미지 복원
    class _ImgDummy:
        def __init__(self, image_url, content_html="", title="일반 상품"):
            self.image_url = image_url
            self.content_html = content_html
            self.title = title

    assert _resolve_best_image_url(_ImgDummy("https://search4.kakaocdn.net/argon/600x0_65_wr/BoRopR20Ne7"), "") is None
    assert _resolve_best_image_url(_ImgDummy("https://search.pstatic.net/common/?src=foo"), "") is None
    assert (
        _resolve_best_image_url(
            _ImgDummy(
                "https://search4.kakaocdn.net/argon/600x0_65_wr/BoRopR20Ne7",
                "[첨부된 이미지 링크들]: https://cdn4.ppomppu.co.kr/zboard/data3/2026/1118/test.jpeg",
            ),
            "",
        )
        == "https://cdn4.ppomppu.co.kr/zboard/data3/2026/1118/test.jpeg"
    )

    # 3) 미병합 3쌍 병합 + 이종 상품 ID 오병합 0건
    now = datetime.utcnow()
    assert (
        extract_canonical_product_key("https://www.compuzone.co.kr/product/product_detail.htm?ProductNo=12749")
        == "compuzone_12749"
    )
    assert (
        extract_canonical_product_key(
            "https://newtip.net/click.php?m=hmall&tu=https%3A%2F%2Fwww.hmall.com%2Fp%2Fpda%2FitemPtc.do%3FslitmCd%3D2123456"
        )
        == "hmall_2123456"
    )

    artmu_a = Deal(
        id=8101,
        source_community_id=3,
        title="[네이버] 아트뮤 Qi2 25w 맥세이프 보조배터리 10000mah(갤럭시용)",
        price="41700",
        currency="KRW",
        shop_name="네이버",
        ecommerce_link="https://brand.naver.com/artmu/products/13891267753",
        post_link="https://quasarzone.com/bbs/qb_saleinfo/views/2004021",
        category="PC용품",
        indexed_at=now - timedelta(hours=1),
    )
    artmu_b = Deal(
        id=8102,
        source_community_id=4,
        title="[네이버]아트뮤 갤럭시용 맥세이프 고속충전 무선배터리 41700원/무료배",
        price="41700",
        currency="KRW",
        shop_name="네이버",
        ecommerce_link="https://m.brand.naver.com/artmu/store-content/detail/10000011184",
        post_link="https://bbs.ruliweb.com/market/board/1020/read/109341",
        category="PC용품",
        indexed_at=now - timedelta(hours=5),
    )
    water_a = Deal(
        id=8103,
        source_community_id=3,
        title="[기타] 동원 샘물 2리터 X 6개",
        price="1800",
        currency="KRW",
        shop_name="현대Hmall",
        ecommerce_link="https://newtip.net/click.php?m=hmall&tu=https%3A%2F%2Fwww.hmall.com%2Fp%2Fpda%2FitemPtc.do%3FslitmCd%3D2199999",
        post_link="https://quasarzone.com/bbs/qb_saleinfo/views/8103",
        category="음식",
        indexed_at=now - timedelta(hours=2),
    )
    water_b = Deal(
        id=8104,
        source_community_id=4,
        title="[Hmall] 동원 샘물 2L 6개 3800원",
        price="1800",
        currency="KRW",
        shop_name="현대Hmall",
        ecommerce_link="https://www.hmall.com/p/pda/itemPtc.do?slitmCd=2199999",
        post_link="https://bbs.ruliweb.com/market/board/1020/read/8104",
        category="음식",
        indexed_at=now - timedelta(hours=7),
    )
    epson_a = Deal(
        id=8105,
        source_community_id=3,
        title="[기타] EPSON WorkForce DS-1730 고속 양면 평판 스캐너",
        price="349000",
        currency="KRW",
        shop_name="컴퓨존",
        ecommerce_link="https://www.compuzone.co.kr/product/product_detail.htm?ProductNo=12749",
        post_link="https://quasarzone.com/bbs/qb_saleinfo/views/8105",
        category="PC용품",
        indexed_at=now - timedelta(hours=3),
    )
    epson_b = Deal(
        id=8106,
        source_community_id=2,
        title="엡손 DS-1730 평판 하이브리드 스캐너",
        price="349000",
        currency="KRW",
        shop_name="컴퓨존",
        ecommerce_link="https://www.compuzone.co.kr/product/product_detail.htm?ProductNo=12749",
        post_link="https://www.fmkorea.com/8106",
        category="PC용품",
        indexed_at=now - timedelta(hours=6),
    )
    # 500원짜리 단일 '맥세이프' 토큰 + 품절 제보 1건 보유 오래된 홀더 (similar_deals에 절대 노출 금지)
    beluga_old = Deal(
        id=8107,
        source_community_id=1,
        title="[네이버] 벨루가 퓨어웨이브 맥세이프 홀더 베이스",
        price="500",
        currency="KRW",
        shop_name="네이버",
        ecommerce_link="https://smartstore.naver.com/mobilelounge/products/803834583",
        post_link="https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=749820",
        category="PC용품",
        indexed_at=now - timedelta(days=6),
        is_closed=False,
    )
    # 동일 가격/동일 브랜드라도 다른 상품 ID + 다른 스펙/컬러 조합은 절대 오병합 금지
    diff_id_a = Deal(
        id=8108,
        source_community_id=2,
        title="[쿠팡] 테스트 브랜드 로지텍 G304 256GB 무선 마우스",
        price="25000",
        currency="KRW",
        shop_name="쿠팡",
        ecommerce_link="https://www.coupang.com/vp/products/1111111",
        post_link="https://www.fmkorea.com/8108",
        category="PC용품",
        indexed_at=now - timedelta(hours=1),
    )
    diff_id_b = Deal(
        id=8109,
        source_community_id=3,
        title="[쿠팡] 테스트 브랜드 로지텍 G304 512GB 유선 키보드",
        price="25000",
        currency="KRW",
        shop_name="쿠팡",
        ecommerce_link="https://www.coupang.com/vp/products/2222222",
        post_link="https://quasarzone.com/bbs/qb_saleinfo/views/8109",
        category="PC용품",
        indexed_at=now - timedelta(hours=1),
    )

    all_test_deals = [artmu_a, artmu_b, water_a, water_b, epson_a, epson_b, beluga_old, diff_id_a, diff_id_b]
    mem_db.add_all(all_test_deals)
    mem_db.flush()
    mem_db.add(DealClosedReport(deal_id=8107, device_uuid="existing-reporter-1"))
    mem_db.commit()

    dsu = build_dsu(all_test_deals, time_window_days=1)
    assert dsu.find(8101) == dsu.find(8102)
    assert dsu.find(8103) == dsu.find(8104)
    assert dsu.find(8105) == dsu.find(8106)
    assert dsu.find(8108) != dsu.find(8109)

    # 4) similar_deals: 맥세이프 1토큰 & 제보 보유 딜 제거 -> 빈 배열([]) 반환
    detail_8101 = get_deal(8101, db=mem_db)
    assert detail_8101["similarDeals"] == []

    # 5) 시간 가중 품절 제보 (72h+ -> 임계치 1, <24h -> 임계치 3) + feeder-heartbeat
    from fastapi import Header
    from backend.core.device_auth import require_device_token

    def _override_db():
        yield mem_db

    def _override_device(x_device_token: str = Header(default="test-dev-1", alias="X-Device-Token")):
        return x_device_token

    seed_file = tmp_path / "seed_stats.json"
    runtime_file = tmp_path / "runtime_stats.json"
    monkeypatch.setattr(
        "backend.routers.community._get_scraper_stats_paths",
        lambda: (str(runtime_file), str(seed_file)),
    )
    monkeypatch.setenv("FEEDER_API_TOKEN", "hb-secret-token")

    app.dependency_overrides[get_db_session] = _override_db
    app.dependency_overrides[require_device_token] = _override_device
    try:
        client = TestClient(app)
        # 6일 지난 8107에 신규 제보 1건 추가 -> report_count=2 >= threshold(1) 즉시 종료
        r_old = client.post(
            "/api/community/deals/8107/report-closed",
            headers={"X-Device-Token": "00000000-0000-4000-8000-000000000101"},
        )
        assert r_old.status_code == 200
        assert r_old.json()["threshold"] == 1
        assert r_old.json()["is_closed"] is True

        # 신규 1시간 전 8108에 제보 1건 -> threshold=3, is_closed=False
        r_new = client.post(
            "/api/community/deals/8108/report-closed",
            headers={"X-Device-Token": "00000000-0000-4000-8000-000000000102"},
        )
        assert r_new.status_code == 200
        assert r_new.json()["threshold"] == 3
        assert r_new.json()["is_closed"] is False

        # feeder-heartbeat OK_EMPTY 기록 후 /scraper-stats 반영 확인
        hb_res = client.post(
            "/api/community/feeder-heartbeat",
            json={
                "community_name": "bbasak_parenting",
                "display_name": "빠삭육아",
                "status": "OK_EMPTY",
                "fetched_count": 30,
                "inserted_count": 0,
            },
            headers={"X-Feeder-Token": "hb-secret-token"},
        )
        assert hb_res.status_code == 200
        stats_res = client.get("/api/community/scraper-stats")
        assert stats_res.status_code == 200
        assert stats_res.json()["빠삭육아"]["status"] == "OK_EMPTY"
        assert "last_attempt_at" in stats_res.json()["빠삭육아"]
    finally:
        app.dependency_overrides.pop(get_db_session, None)
        app.dependency_overrides.pop(require_device_token, None)


def test_option_reward_shipping_misparse_chimera_cluster_and_detail_price_floor(mem_db):
    """적립금/배송비 옵션 오파싱 + 단일/모음전 키메라 병합 + 무제목가 딜 최저가 하한선 회귀 검증."""
    from backend.routers.community import build_dsu, get_deal
    from backend.services.aggregator_service import extract_structured_multi_options

    # 1) '3,406,000 일반구매 / 프라임 10만원적립' 본문에서 100,000원 적립금이 옵션 가격으로 오파싱되지 않아야 함
    pc_html_with_specs = """
    <p>1. 9800X3D RX9070XT 32GB 1TB<br/>
    <a href="https://toss.shopping/i/2740700789">https://toss.shopping/i/2740700789</a><br/>
    3,406,000 일반구매 / 프라임 10만원적립</p>
    <p>2. 9800X3D RTX5070Ti 32GB 1TB<br/>
    <a href="https://toss.shopping/i/2740700790">https://toss.shopping/i/2740700790</a><br/>
    2,909,000 삼성,롯데 / 5만원적립</p>
    """
    opts_pc = extract_structured_multi_options(
        "9800X3D RX9070XT +32GB +1~2TB 5종",
        pc_html_with_specs,
        default_currency="KRW",
        default_url="https://www.fmkorea.com/23887",
    )
    assert all(o["price"] != 100000 and o["price"] != 50000 for o in opts_pc)
    assert any(o["price"] == 3406000 for o in opts_pc)
    assert any(o["price"] == 2909000 for o in opts_pc)

    # 가격 줄만 있고 옵션명이 없는 토스 쇼핑 다중 링크에서도 '3,406,000 일반구매'가 100,000원 옵션으로 생성되면 안 됨
    pc_html_bare_links = """
    <p><a href="https://toss.shopping/i/2740700789">https://toss.shopping/i/2740700789</a><br/>
    3,406,000 일반구매 / 프라임 10만원적립</p>
    <p><a href="https://toss.shopping/i/2740700790">https://toss.shopping/i/2740700790</a><br/>
    3,406,000 일반구매 / 프라임구독 10만원적립</p>
    """
    opts_bare = extract_structured_multi_options(
        "9800X3D RX9070XT +32GB +1~2TB 5종",
        pc_html_bare_links,
        default_currency="KRW",
        default_url="https://www.fmkorea.com/23887",
    )
    assert all(o["price"] != 100000 for o in opts_bare)

    # 2) 제목 끝 '/88,900/3,000' 배송비가 '3,000' 3,000원 옵션으로 생성되지 않아야 함
    opts_ship = extract_structured_multi_options(
        "[게임터치몰] PS5 콜 오브 듀티 모던 워페어 4 /88,900/3,000",
        "<p>배송비 3,000원</p>",
        default_currency="KRW",
        default_url="https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=24397",
    )
    assert opts_ship == []

    # 3) build_dsu: 단일 고가 PC 완본체(24226 유형)와 5종 다중 옵션 글(23887 유형) 키메라 병합 차단
    now = datetime.utcnow()
    single_pc = Deal(
        id=24226,
        source_community_id=3,
        title="[지마켓] 9800X3D RX9070XT 16GB +32GB +1TB 완본체",
        price="3571290",
        currency="KRW",
        shipping_fee="무료배송",
        shop_name="지마켓",
        post_link="https://quasarzone.com/bbs/qb_saleinfo/views/24226",
        ecommerce_link="https://item.gmarket.co.kr/Item?goodscode=24226",
        category="PC/하드웨어",
        indexed_at=now - timedelta(hours=2),
        has_options=False,
    )
    multi_pc = Deal(
        id=23887,
        source_community_id=2,
        title="9800X3D RX9070XT +32GB +1~2TB 5종",
        price="2909000",
        currency="KRW",
        shipping_fee="무료배송",
        shop_name="쿠팡",
        post_link="https://www.fmkorea.com/23887",
        ecommerce_link="https://www.fmkorea.com/23887",
        category="PC/하드웨어",
        indexed_at=now - timedelta(hours=1),
        has_options=True,
        options_data=json.dumps(
            [
                {"name": "옵션 A", "price": 100000, "currency": "KRW", "url": "https://toss.shopping/i/1"},
                {"name": "옵션 B", "price": 100000, "currency": "KRW", "url": "https://toss.shopping/i/2"},
            ],
            ensure_ascii=False,
        ),
    )
    # 4) 제목에 가격이 없는 단일 고가 딜에 100,000원 오염 옵션이 붙어 있어도 상세 최저가 하한선이 방어해야 함
    poisoned_single = Deal(
        id=24999,
        source_community_id=3,
        title="[지마켓] 9800X3D RX9070XT 16GB +32GB +1TB 완본체",
        price="3571290",
        currency="KRW",
        shipping_fee="무료배송",
        shop_name="지마켓",
        post_link="https://quasarzone.com/bbs/qb_saleinfo/views/24999",
        ecommerce_link="https://item.gmarket.co.kr/Item?goodscode=24999",
        category="PC/하드웨어",
        indexed_at=now - timedelta(minutes=30),
        has_options=True,
        options_data=json.dumps(
            [{"name": "적립 오파싱", "price": 100000, "currency": "KRW", "url": "https://toss.shopping/i/1"}],
            ensure_ascii=False,
        ),
    )
    mem_db.add_all([single_pc, multi_pc, poisoned_single])
    mem_db.commit()

    dsu = build_dsu([single_pc, multi_pc], time_window_days=3)
    assert dsu.find(24226) != dsu.find(23887)

    det_24226 = get_deal(24226, db=mem_db)
    assert det_24226["price"] == 3571290
    assert det_24226["shop_name"] == "지마켓"

    det_24999 = get_deal(24999, db=mem_db)
    assert det_24999["price"] == 3571290


def test_swarm_audit_parser_normalizer_and_endpoint_consistency_hardening(mem_db):
    """4대 감사 팀 도출 엣지케이스: 쿠폰가 보존, 23887 가짜 옵션명 차단, deal_normalizer 방어, 3종 API 가격 일관성."""
    from backend.routers.community import build_dsu
    from backend.services.aggregator_service import extract_structured_multi_options

    # 1) extract_structured_multi_options: 쿠폰가/할인가 보존 + 프라임 적립 10만원/2,966,700 쿠왕와우 + 23887 가짜 옵션명 차단
    edge_html = """
    <p>1. 로지텍 G PRO X 2<br/>
    <a href="https://item.gmarket.co.kr/Item?goodscode=9001">구매</a><br/>
    25,000원 쿠폰가</p>
    <p>2. 로지텍 G304<br/>
    <a href="https://item.gmarket.co.kr/Item?goodscode=9002">구매</a><br/>
    25,000원 할인가</p>
    <p>3. 9800X3D RX9070XT 32GB 1TB<br/>
    <a href="https://www.coupang.com/vp/products/9802964831">구매</a><br/>
    2,966,700 쿠왕와우<br/>
    3,390,000 일반구매</p>
    """
    opts_edge = extract_structured_multi_options(
        "테스트 3종 모음",
        edge_html,
        default_currency="KRW",
        default_url="https://www.fmkorea.com/9000",
    )
    assert [o["price"] for o in opts_edge] == [25000, 25000, 2966700]

    # 23887 실제 본문 구조에서 가격+카드사·안내문·디램 O 같은 노이즈 옵션명이 생성되지 않아야 함
    body_23887_noise = """
    9800X3D / RX9070XT / D5-5600 16Gx2 / Gen4 1TB 디램 O
    https://www.e-himart.co.kr/app/goods/goodsDetail?goodsNo=0069966164
    2,909,000 삼성,롯데
    https://www.coupang.com/vp/products/9802964831?itemId=29354794450
    2,966,700 쿠왕와우
    https://toss.shopping/i/2740700789
    3,406,000 일반구매 / 프라임 10만원적립
    토스는 어플에서만 주문가능
    https://item.gmarket.co.kr/Item?goodscode=4839535724
    3,522,890 기업나라사랑,지마켓삼성
    """
    opts_23887 = extract_structured_multi_options(
        "9800X3D RX9070XT +32GB +1~2TB 5종",
        body_23887_noise,
        default_currency="KRW",
        default_url="https://www.fmkorea.com/23887",
    )
    for o in opts_23887:
        assert not any(
            bad in o["name"]
            for bad in ("삼성,롯데", "쿠왕와우", "어플에서만", "기업나라사랑", "일반구매", "디램 O")
        )
        assert o["price"] != 100000

    # 2) deal_normalizer: 적립/배송비 차폐 + 쿠폰가/할인가 보존 + HTML 태그 스트립
    assert parse_price_string("3,406,000원 (프라임 10만원적립)") == (3406000, "KRW")
    assert parse_price_string("12,900원 (배송비 3천원)") == (12900, "KRW")
    assert parse_price_string("10만원적립") == (0, "KRW")

    tp_coupon, _, _, _ = parse_title_price_and_shipping("[지마켓] 마우스 / 25,000원 쿠폰가")
    assert tp_coupon == 25000
    tp_rew, _, _, _ = parse_title_price_and_shipping("[지마켓] 완본체 100,000원 적립")
    assert tp_rew == 0
    tp_slash_rew, _, _, _ = parse_title_price_and_shipping("[지마켓] 완본체 / 10,000원 할인")
    assert tp_slash_rew == 0

    assert extract_body_fallback_price("<p><b>100,000원</b> 적립 / 3,406,000원</p>", "[지마켓] 완본체") == (3406000, "KRW")
    assert extract_body_fallback_price("<p>19,900원 쿠폰가</p>", "[지마켓] 키보드") == (19900, "KRW")

    # 3) build_dsu: 23887이 옵션 정제 후 has_options=False여도 '5종' 제목으로 단일 딜 24226과 병합되지 않아야 함
    now = datetime.utcnow()
    d_single = Deal(
        id=99101,
        source_community_id=3,
        title="[지마켓] 9800X3D RX9070XT 16GB +32GB +1TB 완본체",
        price="3571290",
        currency="KRW",
        shop_name="지마켓",
        post_link="https://quasarzone.com/bbs/qb_saleinfo/views/99101",
        ecommerce_link="https://item.gmarket.co.kr/Item?goodscode=99101",
        indexed_at=now - timedelta(hours=1),
        has_options=False,
    )
    d_multi_cleaned = Deal(
        id=99102,
        source_community_id=2,
        title="9800X3D RX9070XT +32GB +1~2TB 5종",
        price="2909000",
        currency="KRW",
        shop_name="하이마트",
        post_link="https://www.fmkorea.com/99102",
        ecommerce_link="https://www.fmkorea.com/99102",
        indexed_at=now - timedelta(hours=1),
        has_options=False,
    )
    dsu_clean = build_dsu([d_single, d_multi_cleaned], time_window_days=3)
    assert dsu_clean.find(99101) != dsu_clean.find(99102)

    # 4) get_hot_deals / get_top_hot_deals / get_deal 일관성 + 고가 외화($350.00) 하한 방어
    poisoned_krw = Deal(
        id=99103,
        source_community_id=3,
        title="[지마켓] 9800X3D RX9070XT 완본체 테스트",
        price="3571290",
        currency="KRW",
        shop_name="지마켓",
        category="PC/하드웨어",
        honey_score=120,
        post_link="https://quasarzone.com/bbs/qb_saleinfo/views/99103",
        ecommerce_link="https://item.gmarket.co.kr/Item?goodscode=99103",
        indexed_at=now - timedelta(minutes=20),
        has_options=True,
        options_data=json.dumps([{"name": "적립 오파싱", "price": 100000, "currency": "KRW"}], ensure_ascii=False),
    )
    poisoned_usd = Deal(
        id=99104,
        source_community_id=1,
        title="[아마존] 테스트 고가 모니터",
        price="35000",
        currency="USD",
        shop_name="아마존",
        category="PC/하드웨어",
        honey_score=120,
        post_link="https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu4&no=99104",
        ecommerce_link="https://www.amazon.com/dp/B099104",
        indexed_at=now - timedelta(minutes=15),
        has_options=True,
        options_data=json.dumps([{"name": "쿠폰 오파싱", "price": 500, "currency": "USD"}], ensure_ascii=False),
    )
    mem_db.add_all([poisoned_krw, poisoned_usd])
    mem_db.commit()

    def _override_db():
        yield mem_db

    invalidate_deals_cache()
    app.dependency_overrides[get_db_session] = _override_db
    try:
        client = TestClient(app)
        hot_map = {d["id"]: d for d in client.get("/api/community/hot-deals?limit=30").json()["deals"]}
        top_map = {d["id"]: d for d in client.get("/api/community/top-hot-deals?limit=30").json()["deals"]}
        det_krw = client.get("/api/community/deals/99103").json()
        det_usd = client.get("/api/community/deals/99104").json()

        assert hot_map[99103]["price"] == 3571290
        assert top_map[99103]["price"] == 3571290
        assert det_krw["price"] == 3571290

        assert hot_map[99104]["price"] == 35000
        assert top_map[99104]["price"] == 35000
        assert det_usd["price"] == 35000
    finally:
        invalidate_deals_cache()
        app.dependency_overrides.pop(get_db_session, None)


@pytest.mark.asyncio
async def test_truncated_comma_price_in_title_and_upsert_preservation(mem_db):
    assert (
        sanitize_ingested_title("[무신사] PS5 PRO 선착순 판매 11/28 오후8시 (1,298,0...")
        == "[무신사] PS5 PRO 선착순 판매 11/28 오후8시"
    )
    assert (
        sanitize_ingested_title("[무신사] PS5 PRO 선착순 판매 11/28 오후8시 (1,298,...")
        == "[무신사] PS5 PRO 선착순 판매 11/28 오후8시"
    )
    assert (
        sanitize_ingested_title("[무신사] PS5 PRO 선착순 판매 11/28 오후8시 (1,298,0")
        == "[무신사] PS5 PRO 선착순 판매 11/28 오후8시"
    )
    assert (
        sanitize_ingested_title("[지마켓] CJ 비비고 왕교자 만두 세트 (16,680원/무료")
        == "[지마켓] CJ 비비고 왕교자 만두 세트 (16,680원/무료)"
    )

    assert parse_title_price_and_shipping("[무신사] PS5 PRO 선착순 판매 11/28 오후8시 (1,298,0)") == (0, "KRW", "", False)
    assert parse_title_price_and_shipping("[무신사] PS5 PRO 선착순 판매 11/28 오후8시 (1,298,00)") == (0, "KRW", "", False)
    assert parse_title_price_and_shipping("[지마켓] 비비고 (19,900원, 무배)") == (19900, "KRW", "무료배송", False)
    assert parse_title_price_and_shipping("[지마켓] 비비고 (19,900원, 0원)") == (19900, "KRW", "무료배송", False)

    agg = AggregatorService(mem_db)
    post_url = "https://bbs.ruliweb.com/market/board/1020/read/109427"
    full_title = "[무신사] PS5 PRO 선착순 판매 11/28 오후8시 (1,298,000원)"
    created = await agg.process_scraped_deal(
        4,
        {
            "title": full_title,
            "url": post_url,
            "price": 1298000,
            "currency": "KRW",
            "shop_name": "무신사",
            "ecommerce_link": "https://www.musinsa.com/products/7883566",
            "content_html": "순삭 될거같긴한데\n필요하신분들 꼭 성공하시길 바랍니다.",
            "shipping_fee": "",
            "like_count": 3,
            "view_count": 1500,
        },
    )
    assert created is not None
    assert created.title == full_title
    assert str(created.price) == "1298000"

    updated = await agg.process_scraped_deal(
        4,
        {
            "title": "[무신사] PS5 PRO 선착순 판매 11/28 오후8시 (1,298,0...",
            "url": post_url,
            "price": 0,
            "currency": "KRW",
            "shop_name": "",
            "ecommerce_link": "",
            "content_html": "",
            "shipping_fee": "",
            "like_count": 5,
            "view_count": 2600,
            "is_super_hotdeal": True,
        },
    )
    assert updated is not None
    assert updated.id == created.id
    assert updated.title == full_title
    assert str(updated.price) == "1298000"
    assert updated.is_super_hotdeal is True


def test_truncated_shipping_fee_and_reward_use_option_guard():
    from backend.services.aggregator_service import extract_structured_multi_options

    assert normalize_shipping_fee("...", title_hint="[g마켓] Gta6 (80,800 / 무배)") == "무료배송"
    assert normalize_shipping_fee("무료...", title_hint="[지마켓] 피오 FT1 (145,540원/무료)") == "무료배송"
    assert normalize_shipping_fee("무...", title_hint="[쿠팡와우] 하늘보리 (11,120원/무료)") == "무료배송"
    assert normalize_shipping_fee("배송비 다양...", title_hint="[소프라노] 스위치 (46,000원/배송비 다양)") == ""

    opts = extract_structured_multi_options(
        "[GS#] 제주 삼다수 무라벨 2L X 6병 (6,800/0) 이벤트 적립금 사용시 3,800원",
        "",
        default_currency="KRW",
        default_url="https://www.gsshop.com/prd/prd.gs?prdid=65430051",
    )
    assert all("적립금 사용" not in str(o.get("name") or "") for o in opts)


@pytest.mark.asyncio
async def test_ppomppu_nested_board_contents_keeps_outer_multi_links(monkeypatch):
    from backend.scrapers.alippomppu_scraper import AlippomppuScraper

    nested_html = """
    <html>
      <head><meta property="og:title" content="[마지막추가코드] G3S N95($100),FIREBAT F1($325)" /></head>
      <body>
        <div class="topTitle-link"><a href="https://ko.aliexpress.com/item/1005007777619686.html">잘못된 대표 링크</a></div>
        <table><tr><td class="board-contents">
          <p>FIREBAT F1 7640HS<br/>예상할인가 $325.17~<br/>
          <a href="https://ko.aliexpress.com/item/1005012353846431.html">FIREBAT F1 링크</a></p>
          <table><tr><td class="board-contents">
            레노버 프로 13<br/>할인가 $204.26~
          </td></tr></table>
          <p>GMKtec G3S N95<br/>예상할인가 $100.65~<br/>
          <a href="https://ko.aliexpress.com/item/1005009999376748.html">G3S N95 링크</a></p>
        </td></tr></table>
      </body>
    </html>
    """

    scraper = AlippomppuScraper(1)

    async def fake_fetch_html(*_args, **_kwargs):
        return nested_html

    async def fake_fetch_og(*_args, **_kwargs):
        return ""

    monkeypatch.setattr(scraper, "fetch_html", fake_fetch_html)
    monkeypatch.setattr(scraper, "fetch_og_image", fake_fetch_og)

    detail = await scraper.get_detail("https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu8&no=107506")
    assert "FIREBAT F1 7640HS" in detail["content_html"]
    assert "GMKtec G3S N95" in detail["content_html"]
    assert "1005012353846431.html" in detail["content_html"]
    assert "1005009999376748.html" in detail["content_html"]
    assert "1005007777619686.html" not in detail["ecommerce_link"]
    assert "1005012353846431.html" in detail["ecommerce_link"]


def test_multi_options_ignore_discount_preamble_and_flag_emoji():
    from backend.services.aggregator_service import extract_structured_multi_options

    body = "\n".join([
        "1. 신규 할인코드",
        "- 21달러 이상 구매 시, 3달러 즉시 할인➡KLBP03",
        "$60 이상 : 마스터카드(우리) → $9 할인",
        "$100 이상 : 비자(우리) → $20 할인",
        "🇰🇷 [직구 + 한국발송 상품 할인]",
        "10만원 이상 : 카카오페이, 토스페이 → 8,000원 할인",
        "12/1~12/3 사용가능",
        "FIREBAT F1 7640HS / RAM 24GB / SSD 512GB",
        "시작가 $388.95",
        "코드할인 $26 <KLBP26>",
        "예상할인가 $325.17~",
        ">>>>>FIREBAT F1 7640HS / RAM 24GB / SSD 512GB (링크: https://ko.aliexpress.com/item/1005012353846431.html)",
        "GMKtec G3S N95",
        "시작가 $146.59",
        "코드할인 $13 <KLBP13>",
        "예상할인가 $100.65~",
        ">>>GMKtec G3S N95 (링크: https://ko.aliexpress.com/item/1005009999376748.html)",
    ])

    opts = extract_structured_multi_options(
        "[마지막추가코드] G3S N95($100),FIREBAT F1($325)",
        body,
        default_currency="USD",
        default_url="https://ko.aliexpress.com/item/1005007777619686.html",
    )
    assert len(opts) == 2
    assert all("🇰🇷" not in o["name"] for o in opts)
    assert all("사용가능" not in o["name"] for o in opts)
    assert all(o["price"] != 900 for o in opts)

    by_name = {o["name"]: o for o in opts}
    assert any("FIREBAT F1" in k and v["price"] == 32517 and v["currency"] == "USD" and "1005012353846431.html" in v["url"] and v["code"] == "KLBP26" for k, v in by_name.items())
    assert any("GMKtec G3S N95" in k and v["price"] == 10065 and v["currency"] == "USD" and "1005009999376748.html" in v["url"] and v["code"] == "KLBP13" for k, v in by_name.items())


def test_multi_options_extract_final_purchase_price_across_english_card_line_and_coupon_discount_code():
    from backend.services.aggregator_service import extract_structured_multi_options

    body = "\n".join([
        "보기>>>로지텍 MX 마스터 4 무선 블루투스 마우스 (링크: https://ko.aliexpress.com/item/1005012667096716.html)",
        "[옵션] blcak7569/ for Mac white7582",
        "앱사용가 $122.37",
        "코인할인 $2.44 장비구니>코인>최근본상품",
        "쿠폰할인 $13 KLBP13",
        "결제할인 $30",
        "Lotte Visa Card",
        "구매가 : $76.93",
        "보기>>>로지텍 MX 마스터 3S 무선 블루투스 인체공학 마우스 (링크: https://ko.aliexpress.com/item/1005005100713047.html)",
        "앱사용가 $83.27",
        "코인할인 $0.83 장비구니>코인>최근본상품",
        "쿠폰할인 $8 KLBP08",
        "결제할인 $5.8 카카오, 토스페이",
        "구매가 : $68.64",
        "보기>>>AULA F75 2.4G 무선 블루투스 유선 게임용 기계식 키보드 (링크: https://ko.aliexpress.com/item/1005007099240050.html)",
        "앱사용가 $35.34",
        "쿠폰할인 $3 KLBP03",
        "코인할인 $0.35",
        "합계 $34.99",
    ])

    opts = extract_structured_multi_options(
        "[특가] 로지텍 마우스 MX 마스터4($76), MX3($68), 독거미키보드 F75 ($34)외/무료",
        body,
        default_currency="USD",
        default_url="https://ko.aliexpress.com/item/1005012667096716.html",
    )
    assert len(opts) == 3
    by_name = {o["name"]: o for o in opts}
    assert any("MX 마스터 4" in k and v["price"] == 7693 and v["code"] == "KLBP13" for k, v in by_name.items())
    assert any("MX 마스터 3S" in k and v["price"] == 6864 and v["code"] == "KLBP08" for k, v in by_name.items())
    assert any("AULA F75" in k and v["price"] == 3499 and v["code"] == "KLBP03" for k, v in by_name.items())





