from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import backend.scheduler.cloud_feeder as scheduler_cloud_feeder
import backend.scripts.cloud_feeder as scripts_cloud_feeder
from backend.core.categories import STANDARD_SOURCES
from backend.core.deal_normalizer import format_price_display, parse_price_string, parse_title_price_and_shipping
from backend.database.models import Base, Community, Deal
from backend.scheduler.cloud_feeder import (
    _extract_board_and_post_id,
    clear_fmkorea_430_cooldown,
    is_fmkorea_cooldown_active,
    is_fmkorea_poll_due,
    record_fmkorea_430_cooldown,
    schedule_next_fmkorea_poll,
)
from backend.scrapers.arcalive_scraper import ArcaliveScraper
from backend.scrapers.bbasak_base_scraper import BbasakBaseScraper
from backend.scrapers.clien_scraper import ClienScraper
from backend.scrapers.coolenjoy_scraper import CoolenjoyScraper, _unwrap_coolenjoy_link
from backend.scrapers.dealbada_scraper import DealbadaScraper
from backend.scrapers.eomisae_scraper import EomisaeScraper
from backend.scrapers.fmkorea_scraper import FmkoreaScraper
from backend.scrapers.quasarzone_scraper import QuasarzoneScraper
from backend.scrapers.ruliweb_scraper import RuliwebScraper
from backend.scripts.laptop_kr_worker import _resolve_community_name
from backend.services.aggregator_service import AggregatorService


@pytest.mark.asyncio
async def test_dealbada_parse_list_and_detail_filters_notice_upgrades_cdn():
    list_html = """
    <table id="fboardlist"><tbody>
      <tr class="bo_notice best_article">
        <td class="td_num">공지</td>
        <td class="td_name">관리자</td>
        <td>공지</td>
        <td></td>
        <td class="td_subject"><a href="//www.dealbada.com/bbs/board.php?bo_table=deal_domestic&wr_id=1">이용안내 댓글 10 개</a></td>
        <td>01-01</td><td>100</td><td>0 / 0</td>
      </tr>
      <tr>
        <td class="td_num">33524</td>
        <td class="td_name">klala</td>
        <td>식품/건강</td>
        <td><img src="http://cdn.dealbada.com/data/editor/2612/thumb.jpg" /></td>
        <td class="td_subject"><a href="//www.dealbada.com/bbs/board.php?bo_table=deal_domestic&wr_id=573120&page=2">[네이버] 국내산 족발 1.2kg (9,900원/3,000원) <span class="cnt_cmt">댓글 4 개</span></a></td>
        <td>19:53</td><td>1800</td><td>2 / 0</td>
      </tr>
      <tr>
        <td class="td_num">33523</td>
        <td class="td_name">seller</td>
        <td>가전</td>
        <td></td>
        <td class="td_subject"><a href="//www.dealbada.com/bbs/board.php?bo_table=deal_oversea&wr_id=308166" style="text-decoration:line-through">[알리] 미니 온풍기 ($8.50/무료)</a></td>
        <td>11:47</td><td>371</td><td>0 / 0</td>
      </tr>
    </tbody></table>
    """
    sc = DealbadaScraper()
    deals = await sc.parse_list(list_html)
    assert len(deals) == 2

    d1 = deals[0]
    assert d1["url"] == "https://www.dealbada.com/bbs/board.php?bo_table=deal_domestic&wr_id=573120"
    assert d1["title"] == "[네이버] 국내산 족발 1.2kg (9,900원/3,000원)"
    assert d1["comment_count"] == 4
    assert d1["view_count"] == 1800
    assert d1["like_count"] == 2
    assert d1["is_super_hotdeal"] is True
    assert d1["image_url"] == "https://cdn.dealbada.com/data/editor/2612/thumb.jpg"
    assert d1["price"] == 9900
    assert d1["is_closed"] is False

    d2 = deals[1]
    assert d2["url"] == "https://www.dealbada.com/bbs/board.php?bo_table=deal_oversea&wr_id=308166"
    assert d2["is_closed"] is True
    assert d2["category"] == "가전제품"

    detail_html = """
    <h1 id="bo_v_title"><span class="bo_v_cate">식품/건강</span> [네이버] 국내산 족발 1.2kg</h1>
    <section id="bo_v_info">작성일: 2026-12-02 19:53:51 조회: 309</section>
    <section id="bo_v_link">
      <a href="//www.dealbada.com/bbs/link.php?bo_table=deal_domestic&wr_id=573120&no=1">
        <strong>https://smartstore.naver.com/luckypig777/products/13904656951</strong>
      </a>
    </section>
    <div id="bo_v_con"><p>살코기 많습니다.</p><img src="http://cdn.dealbada.com/data/editor/2612/detail.jpg" /></div>
    """

    async def fake_fetch(_url):
        return detail_html

    sc.fetch_html = fake_fetch
    detail = await sc.get_detail(d1["url"], d1["title"])
    assert detail["ecommerce_link"] == "https://smartstore.naver.com/luckypig777/products/13904656951"
    assert detail["image_url"] == "https://cdn.dealbada.com/data/editor/2612/detail.jpg"
    assert detail["posted_at"] == "2026-12-02T10:53:51Z"
    assert detail["is_closed"] is False


@pytest.mark.asyncio
async def test_eomisae_parse_list_and_detail_filters_ads_and_level_gates():
    list_html = """
    <div class="bd_lst">
      <div class="card_el n_bgcolor"><div class="card_content"><h3><a class="pjax" href="/os/915341">공지글</a></h3></div></div>
      <div class="card_el n_ntc">
        <div class="card_content">
          <p><span>국내</span><span>26.12.02</span></p>
          <h3><a class="pjax" href="/os/214161028">30분 뒤 전체 공개로 전환 (미달 조건 : 레벨)</a></h3>
        </div>
      </div>
      <div class="card_el n_ntc">
        <div class="card_content">
          <p><span>광고&nbsp;</span><span>26.12.02</span></p>
          <h3><a class="pjax" href="/os/212792264">list_ad_link</a></h3>
        </div>
      </div>
      <div class="card_el n_ntc">
        <div class="rt_area is_tmb">
          <div class="tmb_wrp"><img class="tmb" src="//img.eomisae.co.kr/files/thumbnails/samba.jpg" /></div>
          <div class="card_content">
            <p><span>패션국내,</span><span>26.12.02</span></p>
            <h3><a class="pjax" href="/fs/214153396">조공용 아디다스 삼바 ₩36,990</a></h3>
            <div class="infos">
              <span class="fr"><i class="ion-ios-eye"></i>3100</span>
              <span class="fr"><i class="ion-ios-chatbubble"></i>5</span>
              <span class="fr"><i class="ion-ios-heart"></i>12</span>
            </div>
          </div>
        </div>
      </div>
    </div>
    """
    sc = EomisaeScraper()
    deals = await sc.parse_list(list_html)
    assert len(deals) == 1
    d = deals[0]
    assert d["url"] == "https://eomisae.co.kr/fs/214153396"
    assert d["price"] == 36990
    assert d["currency"] == "KRW"
    assert d["category"] == "패션"
    assert d["image_url"] == "https://img.eomisae.co.kr/files/thumbnails/samba.jpg"
    assert d["view_count"] == 3100
    assert d["comment_count"] == 5
    assert d["like_count"] == 12
    assert d["is_super_hotdeal"] is True

    detail_html = """
    <html>
      <head><title>조공용 아디다스 삼바 ₩36,990 (00시 마감) - 패션정보 - 어미새</title></head>
      <body>
        <div class="et_vars"><a href="https://musinsa.onelink.me/PvkC/5wsf2or8">https://musinsa.onelink.me/PvkC/5wsf2or8</a></div>
        <div class="rd_body"><div class="xe_content">할인 정보입니다.<img src="//img.eomisae.co.kr/files/attach/real.jpg" /></div></div>
        <div class="btm_area">2026-12-02 22:13:05</div>
      </body>
    </html>
    """

    async def fake_fetch(_url):
        return detail_html

    sc.fetch_html = fake_fetch
    detail = await sc.get_detail(d["url"], d["title"])
    assert detail["title"] == "조공용 아디다스 삼바 ₩36,990 (00시 마감)"
    assert detail["ecommerce_link"] == "https://musinsa.onelink.me/PvkC/5wsf2or8"
    assert detail["image_url"] == "https://img.eomisae.co.kr/files/attach/real.jpg"
    assert detail["posted_at"] == "2026-12-02T13:13:05Z"


@pytest.mark.asyncio
async def test_coolenjoy_parse_list_and_link2_unwrap():
    assert (
        _unwrap_coolenjoy_link(
            "https://coolenjoy.net/bbs/link2.php?linkp=https://www.dtmall.net/coolenjoy?tag_id=494%26mem=256"
        )
        == "https://www.dtmall.net/coolenjoy?tag_id=494&mem=256"
    )
    assert _unwrap_coolenjoy_link("https://coolenjoy.net/bbs/link2.php?linkp=") == ""

    list_html = """
    <div id="bo_list"><ul>
      <li class="d-md-table-row bg-light"><a class="na-subject" href="https://coolenjoy.net/bbs/jirum/1">공지</a></li>
      <li class="d-md-table-row">
        <div><div id="abcd">PC관련</div></div>
        <div class="na-item">
          <a class="na-subject" href="https://coolenjoy.net/bbs/jirum/3595667">[G마켓] 삼성 스마트 모니터 M7 43인치</a>
          <span class="count-plus">[<a>7</a>]</span>
        </div>
        <div><span class="sr-only">가격</span><font>624,714원</font></div>
        <div><span class="sr-only">등록일</span>21:36</div>
        <div><span class="sr-only">조회</span>2500</div>
        <div><span class="sr-only">추천</span><span>8</span></div>
      </li>
    </ul></div>
    """
    sc = CoolenjoyScraper()
    deals = await sc.parse_list(list_html)
    assert len(deals) == 1
    d = deals[0]
    assert d["url"] == "https://coolenjoy.net/bbs/jirum/3595667"
    assert d["category"] == "PC용품"
    assert d["price"] == 624714
    assert d["comment_count"] == 7
    assert d["view_count"] == 2500
    assert d["like_count"] == 8
    assert d["is_super_hotdeal"] is True

    detail_html = """
    <h1 id="bo_v_title"><span class="bo_v_cate">PC관련 분류 |</span> [G마켓] 삼성 스마트 모니터 M7 43인치 특가!</h1>
    <section id="bo_v_info">작성일 2026.12.02 21:36</section>
    <div id="bo_v_con">
      <a href="https://coolenjoy.net/bbs/link2.php?linkp=https://item.gmarket.co.kr/Item?goodscode=3722263470">링크</a>
      <img src="https://photo.coolenjoy.co.kr/data/editor/2612/m7.png" />
    </div>
    """

    async def fake_fetch(_url):
        return detail_html

    sc.fetch_html = fake_fetch
    detail = await sc.get_detail(d["url"], d["title"])
    assert detail["title"] == "[G마켓] 삼성 스마트 모니터 M7 43인치 특가!"
    assert detail["ecommerce_link"] == "https://item.gmarket.co.kr/Item?goodscode=3722263470"
    assert detail["image_url"] == "https://photo.coolenjoy.co.kr/data/editor/2612/m7.png"
    assert detail["posted_at"] == "2026-12-02T12:36:00Z"


def test_feeder_and_sources_include_three_new_communities():
    assert len(STANDARD_SOURCES) == 15
    assert STANDARD_SOURCES[-4:] == ["딜바다", "어미새", "쿨엔조이", "아카라이브"]
    assert STANDARD_SOURCES[-1] == "아카라이브"
    assert _extract_board_and_post_id(
        "https://www.dealbada.com/bbs/board.php?bo_table=deal_oversea&wr_id=308166"
    ) == ("dealbada:deal_oversea", 308166)
    assert _extract_board_and_post_id("https://eomisae.co.kr/os/214153396") == ("eomisae:os", 214153396)
    assert _extract_board_and_post_id("https://coolenjoy.net/bbs/jirum/3595667") == ("coolenjoy:jirum", 3595667)
    assert _extract_board_and_post_id("https://arca.live/b/hotdeal/12345678") == ("arcalive:hotdeal", 12345678)


@pytest.mark.asyncio
async def test_arcalive_parse_list_filters_notice_and_parses_fields():
    list_html = """
    <div class="list-table">
      <div class="vrow hybrid notice">
        <a class="hybrid-title" href="/b/hotdeal/1">채널 공지사항 <span class="comment-count">[99]</span></a>
      </div>
      <div class="vrow hybrid">
        <div class="vrow-preview"><img src="https://ac.arca.live/vrow_preview.jpg?expires=100" /></div>
        <span class="badges"><a class="badge">식품</a></span>
        <a class="hybrid-title" href="/b/hotdeal/12345001?p=1">
          <img src="/static/assets/deal_channel_fire.png" />
          [쿠팡] 닭가슴살 20팩
          <span class="comment-count">[12]</span>
        </a>
        <span class="deal-store">쿠팡</span>
        <span class="deal-price">23,900원</span>
        <span class="deal-delivery">무료배송</span>
        <span class="col-time"><time datetime="2026-12-02T12:00:00+09:00"></time></span>
        <span class="col-view">1,540</span>
        <span class="col-rate">18</span>
      </div>
      <div class="vrow hybrid deal-close">
        <span class="badges"><a class="badge">PC/하드웨어</a></span>
        <a class="hybrid-title" href="/b/hotdeal/12345002">
          <span class="deal-close">[종료]</span> [네이버] SSD 2TB 특가
          <span class="comment-count">[3]</span>
        </a>
        <span class="deal-store">네이버</span>
        <span class="deal-price">149,000원</span>
        <span class="deal-delivery">3,000원</span>
        <span class="col-time"><time datetime="2026-12-02T05:30:00Z"></time></span>
        <span class="col-view">800</span>
        <span class="col-rate">2</span>
      </div>
    </div>
    """
    sc = ArcaliveScraper()
    deals = await sc.parse_list(list_html)
    assert len(deals) == 2

    d1 = deals[0]
    assert d1["url"] == "https://arca.live/b/hotdeal/12345001"
    assert d1["category"] == "음식"
    assert d1["shop_name"] == "쿠팡"
    assert d1["price"] == 23900
    assert d1["currency"] == "KRW"
    assert d1["shipping_fee"] == "무료배송"
    assert d1["comment_count"] == 12
    assert d1["view_count"] == 1540
    assert d1["like_count"] == 18
    assert d1["posted_at"] == "2026-12-02T03:00:00Z"
    assert d1["is_closed"] is False
    assert d1["is_super_hotdeal"] is True

    d2 = deals[1]
    assert d2["url"] == "https://arca.live/b/hotdeal/12345002"
    assert d2["category"] == "PC용품"
    assert d2["comment_count"] == 3
    assert d2["posted_at"] == "2026-12-02T05:30:00Z"
    assert d2["is_closed"] is True


@pytest.mark.asyncio
async def test_arcalive_get_detail_unwraps_unsafelink_options_closed_and_prioritizes_og_image():
    detail_html = """
    <html>
      <body>
        <div class="title-row">
          <div class="title">
            <span class="category-badge">가전</span>
            <span class="close-deal">종료</span>
            [스마트스토어] 미니 가습기
          </div>
        </div>
        <div class="article-info"><time datetime="2026-12-02T14:20:00+09:00"></time></div>
        <table class="article-options">
          <tr><td>링크</td><td><a href="https://unsafelink.com/https://smartstore.naver.com/shop/products/998877">구매하기</a></td></tr>
          <tr><td>쇼핑몰</td><td>네이버</td></tr>
          <tr><td>가격</td><td>29,900원</td></tr>
          <tr><td>배송비</td><td>무료배송</td></tr>
        </table>
        <div class="fr-view article-content">
          <p>가습기 상세 설명입니다.</p>
          <img src="https://ac.arca.live/img/expiring_token.jpg?expires=1700000000" />
        </div>
      </body>
    </html>
    """
    sc = ArcaliveScraper()

    async def fake_fetch(_url):
        return detail_html

    async def fake_og(ecom_url, _title=""):
        assert ecom_url == "https://smartstore.naver.com/shop/products/998877"
        return "https://shop-phinf.pstatic.net/20261202_permanent/humidifier.jpg"

    sc.fetch_html = fake_fetch
    sc.fetch_og_image = fake_og
    detail = await sc.get_detail("https://arca.live/b/hotdeal/12345001", "초기 제목")

    assert detail["ecommerce_link"] == "https://smartstore.naver.com/shop/products/998877"
    assert detail["shop_name"] == "네이버"
    assert detail["price"] == 29900
    assert detail["currency"] == "KRW"
    assert detail["shipping_fee"] == "무료배송"
    assert detail["is_closed"] is True
    assert detail["posted_at"] == "2026-12-02T05:20:00Z"
    assert detail["image_url"] == "https://shop-phinf.pstatic.net/20261202_permanent/humidifier.jpg"

    # og:image가 없을 때만 만료성 ac.arca.live 본문 이미지로 폴백
    async def fake_empty_og(_ecom_url, _title=""):
        return ""

    sc.fetch_og_image = fake_empty_og
    detail_fallback = await sc.get_detail("https://arca.live/b/hotdeal/12345001", "초기 제목")
    assert detail_fallback["image_url"] == "https://ac.arca.live/img/expiring_token.jpg?expires=1700000000"


@pytest.mark.asyncio
async def test_arcalive_get_detail_ignores_bottom_list_deal_close():
    open_detail_html = """
    <html>
      <body>
        <div class="title-row">
          <div class="title">
            <span class="category-badge">식품</span>
            [롯데온] 단감 10kg 랜덤과 (9,040원/무료)
          </div>
        </div>
        <div class="article-info"><time datetime="2026-12-03T07:12:07.000Z"></time></div>
        <div class="fr-view article-content"><p>신선한 단감입니다.</p></div>
        <div class="list-table">
          <div class="vrow hybrid">
            <div class="vrow-top deal deal-close">
              <a class="title hybrid-title" href="/b/hotdeal/191045938">하단 목록의 다른 종료 딜</a>
            </div>
          </div>
        </div>
      </body>
    </html>
    """
    sc = ArcaliveScraper()

    async def fake_fetch(_url):
        return open_detail_html

    sc.fetch_html = fake_fetch
    detail = await sc.get_detail("https://arca.live/b/hotdeal/191073831", "[롯데온] 단감 10kg 랜덤과")
    assert detail["is_closed"] is False


@pytest.mark.asyncio
async def test_coolenjoy_get_detail_unwraps_link2_redirect_and_prefers_real_mall_over_kakao():
    detail_html = """
    <h1 id="bo_v_title"><span class="bo_v_cate">가전 |</span> [쿠팡] 게이밍 헤드셋 특가</h1>
    <section id="bo_v_info">작성일 2026.12.02 22:15</section>
    <section id="bo_v_link">
      <a href="https://pf.kakao.com/_coolenjoy">카카오톡 채널</a>
      <a href="https://coolenjoy.net/bbs/link2.php?bo_table=jirum&wr_id=3595667&no=1">link2.php?bo_table=jirum&wr_id=3595667&no=1</a>
    </section>
    <div id="bo_v_con"><p>헤드셋 할인 정보</p></div>
    """
    sc = CoolenjoyScraper()
    redirect_calls: list[tuple[str, bool]] = []

    class FakeClient:
        async def get(self, req_url, headers=None, allow_redirects=True, timeout=None):
            redirect_calls.append((req_url, allow_redirects))
            return SimpleNamespace(headers={"location": "https://www.coupang.com/vp/products/778899"})

    async def fake_fetch(_url):
        return detail_html

    sc.client = FakeClient()
    sc.fetch_html = fake_fetch
    detail = await sc.get_detail("https://coolenjoy.net/bbs/jirum/3595667", "초기 제목")

    assert redirect_calls == [
        ("https://coolenjoy.net/bbs/link2.php?bo_table=jirum&wr_id=3595667&no=1", False)
    ]
    assert detail["ecommerce_link"] == "https://www.coupang.com/vp/products/778899"
    assert detail["body_outlinks"] == [
        "https://www.coupang.com/vp/products/778899",
        "https://pf.kakao.com/_coolenjoy",
    ]


@pytest.mark.asyncio
async def test_quasarzone_v2_view_head_label_done_marks_closed():
    detail_html = """
    <html>
      <body>
        <div class="v2-view-head">
          <h1 class="v2-view-head__title">
            <span class="label done">종료</span>
            [지마켓] 게이밍 모니터 27인치
          </h1>
        </div>
        <div class="view-content"><p>종료된 핫딜입니다.</p></div>
      </body>
    </html>
    """
    sc = QuasarzoneScraper(community_id=5)

    async def fake_fetch(_url):
        return detail_html

    async def fake_og(_ecom_url, _title=""):
        return ""

    sc.fetch_html = fake_fetch
    sc.fetch_og_image = fake_og
    detail = await sc.get_detail("https://quasarzone.com/bbs/qb_saleinfo/1900001", "[지마켓] 게이밍 모니터 27인치")
    assert detail["is_closed"] is True


@pytest.mark.asyncio
async def test_ruliweb_parse_list_excludes_daewon_ad():
    list_html = """
    <table><tbody>
      <tr class="table_body blocktarget daewon_ad">
        <td><a class="subject_link" href="/market/board/1020/read/9999999">[광고] 대원샵 스폰서 배너</a></td>
        <td class="recomd">99</td>
        <td class="hit">9999</td>
        <td class="time">12:00</td>
      </tr>
      <tr class="table_body blocktarget">
        <td><a class="subject_link" href="/market/board/1020/read/1000001">[SW/게임] 젤다의 전설 (49,800원/무배)<strong class="reply_count">(5)</strong></a></td>
        <td class="recomd">11</td>
        <td class="hit">1200</td>
        <td class="time">12:10</td>
      </tr>
    </tbody></table>
    """
    sc = RuliwebScraper(community_id=3)
    deals = await sc.parse_list(list_html)
    assert len(deals) == 1
    assert deals[0]["url"] == "https://bbs.ruliweb.com/market/board/1020/read/1000001"
    assert "대원샵" not in deals[0]["title"]


@pytest.mark.asyncio
async def test_clien_parse_list_parses_rsymph05_comment_count():
    list_html = """
    <div class="list_content">
      <div class="list_item">
        <span class="list_subject"><a href="/service/board/jirum/18999999">[쿠팡] 생수 2L 12병</a></span>
        <span class="list_reply"><span class="rSymph05">27</span></span>
        <span class="list_symph">6</span>
        <span class="list_hit">3,400</span>
        <span class="timestamp" title="2026-12-02 10:00:00">10:00</span>
      </div>
    </div>
    """
    sc = ClienScraper(community_id=8)
    deals = await sc.parse_list(list_html)
    assert len(deals) == 1
    assert deals[0]["comment_count"] == 27
    assert deals[0]["like_count"] == 6
    assert deals[0]["view_count"] == 3400


@pytest.mark.asyncio
async def test_dealbada_parse_list_parses_two_part_mm_dd_date():
    list_html = """
    <table id="fboardlist"><tbody>
      <tr>
        <td class="td_num">33525</td>
        <td class="td_name">tester</td>
        <td>디지털</td>
        <td></td>
        <td class="td_subject"><a href="//www.dealbada.com/bbs/board.php?bo_table=deal_domestic&wr_id=573999">[11번가] 보조배터리 (19,900원/무배)</a></td>
        <td>11-30</td><td>450</td><td>3 / 0</td>
      </tr>
    </tbody></table>
    """
    sc = DealbadaScraper()
    deals = await sc.parse_list(list_html)
    assert len(deals) == 1
    assert deals[0]["posted_at"] is not None
    assert deals[0]["posted_at"].endswith("-11-29T15:00:00Z")


@pytest.mark.asyncio
async def test_bbasak_get_detail_decomposes_exchange_money_box():
    detail_html = """
    <html>
      <body>
        <div id="view_content">
          <div class="exchange_money_box">오늘의 환율 1 USD = 1,400 KRW</div>
          <p>빠삭 실제 핫딜 본문입니다.</p>
        </div>
      </body>
    </html>
    """
    sc = BbasakBaseScraper("빠삭해외", "https://bbasak.com/bbs/board.php?bo_table=bbasak2", community_id=9)

    async def fake_fetch(_url):
        return detail_html

    async def fake_og(_ecom_url, _title=""):
        return ""

    sc.fetch_html = fake_fetch
    sc.fetch_og_image = fake_og
    detail = await sc.get_detail("https://bbasak.com/bbs/board.php?bo_table=bbasak2&wr_id=1001", "테스트")
    assert "환율" not in detail["content_html"]
    assert "빠삭 실제 핫딜 본문입니다." in detail["content_html"]


def test_fmkorea_chrome_ua_and_cloud_feeder_cooldown_helpers(tmp_path, monkeypatch):
    sc = FmkoreaScraper(community_id=6)
    headers = sc._get_headers()
    assert "User-Agent" not in headers
    assert "Daum/4.1" not in headers.get("User-Agent", "")
    assert headers["Referer"] == "https://www.fmkorea.com/"
    assert "image/avif,image/webp" in headers["Accept"]

    cooldown_file = tmp_path / "fmkorea_430_cooldown.json"
    monkeypatch.setattr(scheduler_cloud_feeder, "_FMKOREA_COOLDOWN_FILE", str(cooldown_file))
    monkeypatch.setattr(scripts_cloud_feeder, "_FMKOREA_COOLDOWN_FILE", str(cooldown_file))

    assert is_fmkorea_cooldown_active(now_ts=1000.0) == (False, 0)

    # 기본 연속 지수 백오프: 90분(5400s) -> 3시간(10800s) -> 6시간(21600s) 상한
    assert record_fmkorea_430_cooldown(now_ts=1000.0) == 5400
    assert cooldown_file.exists()
    assert is_fmkorea_cooldown_active(now_ts=1050.0) == (True, 5350)
    assert is_fmkorea_cooldown_active(now_ts=6500.0) == (False, 0)

    assert record_fmkorea_430_cooldown(now_ts=7000.0) == 10800
    assert is_fmkorea_cooldown_active(now_ts=7100.0) == (True, 10700)

    assert record_fmkorea_430_cooldown(now_ts=18000.0) == 21600
    assert record_fmkorea_430_cooldown(now_ts=40000.0) == 21600

    clear_fmkorea_430_cooldown()
    assert not cooldown_file.exists()
    assert is_fmkorea_cooldown_active(now_ts=1050.0) == (False, 0)

    # 초기화 후 명시적 쿨다운 지정 및 백오프 카운트 리셋 확인
    assert record_fmkorea_430_cooldown(cooldown_sec=3600, now_ts=50000.0) == 3600
    assert is_fmkorea_cooldown_active(now_ts=50050.0) == (True, 3550)


def test_fmkorea_randomized_poll_spacing_helpers(tmp_path, monkeypatch):
    poll_file = tmp_path / "fmkorea_poll_state.json"
    monkeypatch.setattr(scheduler_cloud_feeder, "_FMKOREA_POLL_STATE_FILE", str(poll_file))
    monkeypatch.setattr(scripts_cloud_feeder, "_FMKOREA_POLL_STATE_FILE", str(poll_file))

    assert is_fmkorea_poll_due(now_ts=2000.0) == (True, 0)
    delay = schedule_next_fmkorea_poll(now_ts=2000.0)
    assert 1800 <= delay <= 2400
    assert poll_file.exists()

    due, wait_sec = is_fmkorea_poll_due(now_ts=2050.0)
    assert due is False
    assert wait_sec == delay - 50

    assert is_fmkorea_poll_due(now_ts=2000.0 + delay + 1) == (True, 0)


@pytest.mark.asyncio
async def test_fmkorea_parse_list_preserves_70x50_inset_thumb_and_cloud_skips_fmkorea():
    import inspect

    sc = FmkoreaScraper(community_id=6)
    list_html = """
    <ul>
      <li class="li">
        <img class="thumb" src="//image.fmkorea.com/filesn/cache/thumb/20261203/10621452216_70x50.crop.webp?c=202612" />
        <a class="hotdeal_var8" href="/10621452216">저당 현미곤약밥 150g 30개 <span class="comment_count">[5]</span></a>
        <div class="hotdeal_info">
          <span>쇼핑몰: <span class="strong">쿠팡</span></span>
          <span>가격: <span class="strong">25,900원</span></span>
          <span>배송비: <span class="strong">무료</span></span>
        </div>
      </li>
      <li class="li">
        <img class="thumb" src="//image.fmkorea.com/common/blank_icon.png" />
        <a class="hotdeal_var8" href="/10621459999">로고 제외 테스트 상품 <span class="comment_count">[2]</span></a>
        <div class="hotdeal_info">
          <span>쇼핑몰: <span class="strong">지마켓</span></span>
          <span>가격: <span class="strong">15,000원</span></span>
          <span>배송비: <span class="strong">무료</span></span>
        </div>
      </li>
    </ul>
    """
    items = await sc.parse_list(list_html)
    assert len(items) == 2
    assert items[0]["image_url"] == "https://image.fmkorea.com/filesn/cache/thumb/20261203/10621452216_70x50.crop.webp?c=202612"
    assert items[1]["image_url"] == ""

    src = inspect.getsource(scheduler_cloud_feeder.scrape_and_push_once)
    assert 'if IS_CLOUD_ENV:' in src and 'KR 워커 전담' in src
    assert 'items_needing_detail[:FMKOREA_DETAIL_MAX_PER_CYCLE]' in src
    assert scheduler_cloud_feeder.FMKOREA_DETAIL_MAX_PER_CYCLE == 3
    assert 'random.uniform(10.0, 18.0)' in src
    assert 'asyncio.Semaphore(1 if name == "fmkorea"' in src
    assert 'record_fmkorea_430_cooldown()' in src


@pytest.mark.asyncio
async def test_fmkorea_kr_detail_cap_6_and_carryover_once_with_cloud_skip(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock
    import backend.scheduler.cloud_feeder as cf
    import backend.scrapers.fmkorea_scraper as fm_mod

    cf._SEEN_DETAIL_CACHE.clear()
    monkeypatch.setattr(cf, "IS_CLOUD_ENV", False)
    monkeypatch.setattr(cf, "_CACHE_FILE", str(tmp_path / "seen_cache.json"))
    monkeypatch.setattr(cf, "_FMKOREA_COOLDOWN_FILE", str(tmp_path / "fm_cd.json"))
    monkeypatch.setattr(cf, "_FMKOREA_POLL_STATE_FILE", str(tmp_path / "fm_poll.json"))
    monkeypatch.setattr(cf, "is_fmkorea_poll_due", lambda now_ts=None: (True, 0))
    monkeypatch.setattr(cf, "schedule_next_fmkorea_poll", lambda *a, **k: 1500)

    # 펨코 외 타 커뮤니티 스킵 (fmkorea 단독 검증)
    list_items_holder = {"items": []}
    detail_calls = []
    pushed_deals = []

    class _FakeFmkoreaScraper:
        list_url = "https://www.fmkorea.com/hotdeal"

        def __init__(self, cid=6):
            self.community_id = cid
            self.platform_name = "펨코"
            self._last_http_status = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def fetch_html(self, url: str) -> str:
            return "<ul></ul>"

        async def parse_list(self, html: str) -> list[dict]:
            return [dict(x) for x in list_items_holder["items"]]

        async def run(self, url: str) -> list[dict]:
            if "page=" in url and not url.endswith("page=1"):
                return []
            return [dict(x) for x in list_items_holder["items"]]

        async def get_detail(self, url: str, full_title: str = "") -> dict:
            detail_calls.append(url)
            self._last_http_status = 200
            item_id = url.rstrip("/").split("/")[-1]
            return {
                "ecommerce_link": f"https://www.lotteon.com/p/product/LO{item_id}",
                "image_url": f"https://image.fmkorea.com/files/attach/new5/20261203/{item_id}_hd.jpg.webp",
                "content_html": f"<p>상세본문 {item_id}</p>",
                "is_closed": False,
            }

        async def fetch_og_image(self, url: str = "", fallback_title: str = "") -> str:
            return ""

    class _DummyResp:
        def __init__(self, status_code=200, payload=None):
            self.status_code = status_code
            self._payload = payload or {}

        def json(self):
            return self._payload

    class _FakeHttpxClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return None

        async def get(self, url, **kw):
            return _DummyResp(200, {"deals": []})

        async def post(self, url, **kw):
            body = kw.get("json") or {}
            if "deals" in body:
                for d in body["deals"]:
                    pushed_deals.append(d)
                return _DummyResp(200, {"processed": len(body["deals"])})
            return _DummyResp(200, {"status": "ok"})

    # scrape_and_push_once 내부 타 스크래퍼를 비워 펨코만 실행되도록 경량 더미 교체
    class _EmptyOtherScraper:
        list_url = "https://example.invalid/list"

        def __init__(self, cid=1):
            pass
        async def __aenter__(self):
            return self
        async def __aexit__(self, *a):
            return None
        async def fetch_html(self, url: str) -> str:
            return ""
        async def parse_list(self, html: str) -> list[dict]:
            return []
        async def run(self, url: str) -> list[dict]:
            return []

    import backend.scrapers.ppomppu_scraper as pp_mod
    import backend.scrapers.quasarzone_scraper as qz_mod
    import backend.scrapers.alippomppu_scraper as ali_mod
    import backend.scrapers.ppomppu_overseas_scraper as po_mod
    import backend.scrapers.ruliweb_scraper as ru_mod
    import backend.scrapers.clien_scraper as cl_mod
    import backend.scrapers.bbasak_domestic_scraper as bd_mod
    import backend.scrapers.bbasak_overseas_scraper as bo_mod
    import backend.scrapers.bbasak_parenting_scraper as bp_mod
    import backend.scrapers.dealbada_scraper as db_mod
    import backend.scrapers.eomisae_scraper as eo_mod
    import backend.scrapers.coolenjoy_scraper as co_mod
    import backend.scrapers.arcalive_scraper as ar_mod

    monkeypatch.setattr(fm_mod, "FmkoreaScraper", _FakeFmkoreaScraper)
    for mod, cls_name in (
        (pp_mod, "PpomppuScraper"),
        (qz_mod, "QuasarzoneScraper"),
        (ali_mod, "AlippomppuScraper"),
        (po_mod, "PpomppuOverseasScraper"),
        (ru_mod, "RuliwebScraper"),
        (cl_mod, "ClienScraper"),
        (bd_mod, "BbasakDomesticScraper"),
        (bo_mod, "BbasakOverseasScraper"),
        (bp_mod, "BbasakParentingScraper"),
        (db_mod, "DealbadaScraper"),
        (eo_mod, "EomisaeScraper"),
        (co_mod, "CoolenjoyScraper"),
        (ar_mod, "ArcaliveScraper"),
    ):
        monkeypatch.setattr(mod, cls_name, _EmptyOtherScraper)

    import httpx as real_httpx
    monkeypatch.setattr(real_httpx, "AsyncClient", _FakeHttpxClient)
    monkeypatch.setattr(cf, "_preload_existing_urls", AsyncMock(return_value=None))
    monkeypatch.setattr(cf, "_fetch_jsmon_and_hotgusa_enrichment", AsyncMock(return_value={}))
    monkeypatch.setattr(cf, "_save_local_seen_cache", lambda: None)
    monkeypatch.setattr(cf.asyncio, "sleep", AsyncMock(return_value=None))

    def _mk_fm(idx: int):
        return {
            "url": f"https://www.fmkorea.com/10629000{idx:02d}",
            "title": f"펨코 테스트 딜 {idx}",
            "price": 15000,
            "currency": "KRW",
            "shop_name": "롯데온",
            "image_url": f"https://image.fmkorea.com/filesn/cache/thumb/20261203/{idx}_70x50.crop.webp",
            "ecommerce_link": "",
            "is_closed": False,
        }

    # Cycle 1: 신규 5건 -> 상한 3건(FMKOREA_DETAIL_MAX_PER_CYCLE)만 상세 호출, 나머지 2건(04, 05)은 detail_retry_count=0 이월 대기
    monkeypatch.setattr(cf, "FMKOREA_DETAIL_MAX_PER_CYCLE", 3)
    list_items_holder["items"] = [_mk_fm(i) for i in range(1, 6)]
    await cf.scrape_and_push_once()
    assert len(detail_calls) == 3
    assert detail_calls == [f"https://www.fmkorea.com/10629000{i:02d}" for i in range(1, 4)]
    assert cf._SEEN_DETAIL_CACHE[("펨코", "https://www.fmkorea.com/1062900004")]["detail_retry_count"] == 0
    assert cf._SEEN_DETAIL_CACHE[("펨코", "https://www.fmkorea.com/1062900005")]["detail_retry_count"] == 0

    # Cycle 2: 신규 3건(06~08) + 이월 후보(04, 05) 동시 존재 -> 신규 3건 최우선 소진, 04·05 밀려서 기회 보존(retry=0)
    detail_calls.clear()
    list_items_holder["items"] = [_mk_fm(i) for i in range(6, 9)] + [_mk_fm(4), _mk_fm(5)]
    await cf.scrape_and_push_once()
    assert detail_calls == [f"https://www.fmkorea.com/10629000{i:02d}" for i in range(6, 9)]
    assert cf._SEEN_DETAIL_CACHE[("펨코", "https://www.fmkorea.com/1062900004")]["detail_retry_count"] == 0
    assert cf._SEEN_DETAIL_CACHE[("펨코", "https://www.fmkorea.com/1062900005")]["detail_retry_count"] == 0

    # Cycle 3: 신규 1건(09) + 이월 후보(04, 05) -> 신규 1건 먼저 + 남는 슬롯에 04·05 1회 이월 보강(총 3건)
    detail_calls.clear()
    list_items_holder["items"] = [_mk_fm(9)] + [_mk_fm(4), _mk_fm(5)]
    await cf.scrape_and_push_once()
    assert detail_calls == [
        "https://www.fmkorea.com/1062900009",
        "https://www.fmkorea.com/1062900004",
        "https://www.fmkorea.com/1062900005",
    ]
    assert cf._SEEN_DETAIL_CACHE[("펨코", "https://www.fmkorea.com/1062900004")]["detail_retry_count"] == 1
    assert "LO1062900004" in cf._SEEN_DETAIL_CACHE[("펨코", "https://www.fmkorea.com/1062900004")]["ecommerce_link"]

    # Cycle 4: IS_CLOUD_ENV=True면 펨코 0회 완전 스킵
    detail_calls.clear()
    monkeypatch.setattr(cf, "IS_CLOUD_ENV", True)
    list_items_holder["items"] = [_mk_fm(18)]
    await cf.scrape_and_push_once()
    assert detail_calls == []
    cf._SEEN_DETAIL_CACHE.clear()


@pytest.mark.asyncio
async def test_aggregator_upgrades_newtip_lotteon_search_fallback_to_direct_url():
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.database.models import Base, Community, Deal
    from backend.services.aggregator_service import AggregatorService

    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionCls()
    try:
        db.add(Community(id=6, name="fmkorea", display_name="펨코", base_url="https://www.fmkorea.com"))
        db.flush()
        wrapped_search = (
            "https://newtip.net/click.php?m=lotteon&a=A100709825&l=9999&l_cd1=3&l_cd2=0"
            "&tu=https%3A%2F%2Fwww.lotteon.com%2Fsearch%2Fsearch%2Fsearch.ecn%3Frender%3Dsearch%26platform%3Dpc%26q%3Dcheese"
        )
        db.add(
            Deal(
                id=31413,
                source_community_id=6,
                title="필라델피아 치즈케익 28oz 플레인",
                price="23900",
                currency="KRW",
                post_link="https://www.fmkorea.com/10621843454",
                ecommerce_link=wrapped_search,
                image_url="https://image.fmkorea.com/filesn/cache/thumb/20261203/10621843454_70x50.crop.webp",
                is_closed=False,
            )
        )
        db.commit()

        agg = AggregatorService(db)
        updated = await agg.process_scraped_deal(
            6,
            {
                "title": "필라델피아 치즈케익 28oz 플레인",
                "url": "https://www.fmkorea.com/10621843454",
                "price": 23900,
                "currency": "KRW",
                "ecommerce_link": "https://www.lotteon.com/p/product/LO2049790089",
                "image_url": "https://image.fmkorea.com/files/attach/new5/20261203/hd.jpg.webp",
                "content_html": "<p>치즈케익 직링크 본문</p>",
                "is_closed": False,
            },
        )
        assert updated is not None
        assert "LO2049790089" in (updated.ecommerce_link or "")
        assert "search.ecn" not in (updated.ecommerce_link or "")
        assert updated.image_url == "https://image.fmkorea.com/files/attach/new5/20261203/hd.jpg.webp"
    finally:
        db.close()


@pytest.mark.asyncio
async def test_fmkorea_glued_779usd_and_shop_currency_fallback_parsing():
    from backend.core.deal_normalizer import parse_title_price_and_shipping

    assert parse_price_string("779USD", allow_bare_number=True) == (77900, "USD")
    assert parse_price_string("199.99USD", allow_bare_number=True) == (19999, "USD")
    assert parse_price_string("89EUR", allow_bare_number=True) == (8900, "EUR")
    assert parse_price_string("35GBP", allow_bare_number=True) == (3500, "GBP")
    assert parse_price_string("3980JPY", allow_bare_number=True) == (3980, "JPY")
    assert parse_price_string("189CNY", allow_bare_number=True) == (18900, "CNY")
    assert parse_price_string("779.99원", allow_bare_number=True) == (0, "KRW")
    assert parse_price_string("779.99원", fallback_currency="USD", allow_bare_number=True) == (77999, "USD")
    assert parse_title_price_and_shipping("[아마존] 맥미니 M6 기본 (779USD) (유료)")[:2] == (77900, "USD")

    sc = FmkoreaScraper(community_id=6)
    list_html = """
    <ul>
      <li class="li">
        <a class="hotdeal_var8" href="/10620898537">맥미니 M6 기본 <span class="comment_count">[30]</span></a>
        <div class="hotdeal_info">
          <span>쇼핑몰: <span class="strong">아마존</span></span>
          <span>가격: <span class="strong">779USD</span></span>
          <span>배송비: <span class="strong">유료</span></span>
        </div>
      </li>
      <li class="li">
        <a class="hotdeal_var8" href="/10620898538">베어 넘버 아마존 테스트</a>
        <div class="hotdeal_info">
          <span>가격: <span class="strong">499</span></span>
          <span>쇼핑몰: <span class="strong">아마존</span></span>
          <span>배송비: <span class="strong">무료</span></span>
        </div>
      </li>
    </ul>
    """
    items = await sc.parse_list(list_html)
    assert len(items) == 2
    assert items[0]["price"] == 77900
    assert items[0]["currency"] == "USD"
    assert items[1]["price"] == 49900
    assert items[1]["currency"] == "USD"


def test_deal_normalizer_gbp_parsing_and_formatting():
    assert parse_price_string("£35") == (3500, "GBP")
    assert parse_price_string("35£") == (3500, "GBP")
    assert parse_price_string("35파운드") == (3500, "GBP")
    assert parse_price_string("GBP 35.50") == (3550, "GBP")

    assert parse_title_price_and_shipping("[아마존UK] 커피 원두 (£35/무배)")[:2] == (3500, "GBP")
    assert parse_title_price_and_shipping("[아마존UK] 커피 원두 (35£)")[:2] == (3500, "GBP")
    assert parse_title_price_and_shipping("[아마존UK] 커피 원두 (35파운드)")[:2] == (3500, "GBP")
    assert parse_title_price_and_shipping("[아마존UK] 커피 원두 (GBP 35.50)")[:2] == (3550, "GBP")

    assert format_price_display(3500, "GBP") == "£35.00"


def test_laptop_kr_worker_resolve_community_name():
    assert _resolve_community_name("알리뽐뿌", "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu8&no=10") == "ali_ppomppu"
    assert _resolve_community_name("", "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu8&no=10") == "ali_ppomppu"
    assert _resolve_community_name("빠삭국내", "https://bbasak.com/bbs/board.php?bo_table=bbasak1&wr_id=10") == "bbasak_domestic"
    assert _resolve_community_name("빠삭해외", "https://bbasak.com/bbs/board.php?bo_table=bbasak2&wr_id=10") == "bbasak_overseas"
    assert _resolve_community_name("빠삭육아", "https://bbasak.com/bbs/board.php?bo_table=bbasak3&wr_id=10") == "bbasak_parenting"
    assert _resolve_community_name("아카라이브", "https://arca.live/b/hotdeal/12345") == "arcalive"


def _make_local_aggregator_env(monkeypatch):
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionCls()

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(
        AggregatorService,
        "_monetize_outbound_url",
        classmethod(lambda cls, raw_url: raw_url),
    )

    async def _noop_monetize(cls, raw_url: str) -> str:
        return raw_url

    async def _noop_unwrap(self, raw_url: str) -> str:
        return raw_url

    monkeypatch.setattr(AggregatorService, "_monetize_outbound_url_async", classmethod(_noop_monetize))
    monkeypatch.setattr(AggregatorService, "_unwrap_outbound_url_async", _noop_unwrap)
    return db


@pytest.mark.asyncio
async def test_aggregator_allows_baedaeji_and_closure_sale_deals(monkeypatch):
    db = _make_local_aggregator_env(monkeypatch)
    try:
        comm = Community(id=12, name="eomisae", display_name="어미새", base_url="https://eomisae.co.kr")
        db.add(comm)
        db.commit()

        agg = AggregatorService(db)
        now_iso = (datetime.utcnow() - timedelta(minutes=10)).isoformat() + "Z"

        d_baedaeji = await agg.process_scraped_deal(
            comm.id,
            {
                "title": "[아마존] 배대지 무료 배송 특가 스니커즈 (59,000원/무배)",
                "url": "https://eomisae.co.kr/os/21419901",
                "ecommerce_link": "https://www.amazon.com/dp/B0TEST0001",
                "image_url": "https://cdn.example.com/sneakers.jpg",
                "price": 59000,
                "currency": "KRW",
                "posted_at": now_iso,
                "content_html": "<p>배대지 무료 쿠폰 적용 특가입니다.</p>",
            },
        )
        d_closure = await agg.process_scraped_deal(
            comm.id,
            {
                "title": "[어미새] 편집샵 폐업 세일 전품목 (39,000원/무배)",
                "url": "https://eomisae.co.kr/os/21419902",
                "ecommerce_link": "https://www.example-shop.com/products/999",
                "image_url": "https://cdn.example.com/closure.jpg",
                "price": 39000,
                "currency": "KRW",
                "posted_at": now_iso,
                "content_html": "<p>오프라인 매장 폐업 정리 세일입니다.</p>",
            },
        )

        assert d_baedaeji is not None and d_baedaeji.id is not None
        assert d_closure is not None and d_closure.id is not None
        assert db.query(Deal).count() == 2
    finally:
        db.close()


@pytest.mark.asyncio
async def test_aggregator_monotonic_is_closed_latch_same_community_reupload_and_indexed_at_guard(monkeypatch):
    db = _make_local_aggregator_env(monkeypatch)
    try:
        comm_cool = Community(id=13, name="coolenjoy", display_name="쿨엔조이", base_url="https://coolenjoy.net")
        db.add(comm_cool)
        db.commit()

        agg = AggregatorService(db)
        precise_dt = datetime(2026, 12, 2, 4, 30, 0)
        precise_iso = precise_dt.isoformat() + "Z"

        # 1) 정밀한 indexed_at으로 최초 등록
        d1 = await agg.process_scraped_deal(
            comm_cool.id,
            {
                "title": "[쿠팡] 4K 모니터 32인치 특가 (399,000원/무배)",
                "url": "https://coolenjoy.net/bbs/jirum/3595001",
                "ecommerce_link": "https://www.coupang.com/vp/products/11223344",
                "image_url": "https://cdn.example.com/monitor.jpg",
                "price": 399000,
                "currency": "KRW",
                "posted_at": precise_iso,
                "content_html": "<p>최초 등록 본문입니다.</p>",
                "is_closed": False,
            },
        )
        assert d1.indexed_at == precise_dt

        # 2) 동일 글에 날짜-only KST 자정(15:00:00 UTC)이 들어와도 정밀 시각이 자정으로 롤백되지 않음
        midnight_kst_utc_iso = datetime(2026, 12, 1, 15, 0, 0).isoformat() + "Z"
        d1_midnight = await agg.process_scraped_deal(
            comm_cool.id,
            {
                "title": "[쿠팡] 4K 모니터 32인치 특가 (399,000원/무배)",
                "url": "https://coolenjoy.net/bbs/jirum/3595001",
                "ecommerce_link": "https://www.coupang.com/vp/products/11223344",
                "image_url": "https://cdn.example.com/monitor.jpg",
                "price": 399000,
                "currency": "KRW",
                "posted_at": midnight_kst_utc_iso,
                "content_html": "<p>최초 등록 본문입니다.</p>",
                "is_closed": True,
            },
        )
        assert d1_midnight.indexed_at == precise_dt
        assert d1_midnight.is_closed is True

        # 3) 단조 종료 래치: 동일 URL의 오래된 브릿지(is_closed=False)가 들어와도 종료 상태가 풀리지 않음
        d1_stale = await agg.process_scraped_deal(
            comm_cool.id,
            {
                "title": "[쿠팡] 4K 모니터 32인치 특가 (399,000원/무배)",
                "url": "https://coolenjoy.net/bbs/jirum/3595001",
                "ecommerce_link": "https://www.coupang.com/vp/products/11223344",
                "image_url": "https://cdn.example.com/monitor.jpg",
                "price": 399000,
                "currency": "KRW",
                "posted_at": precise_iso,
                "content_html": "<p>오래된 브릿지 캐시</p>",
                "is_closed": False,
            },
        )
        assert d1_stale.is_closed is True

        # 4) 동일 커뮤니티 재업로드(더 큰 글번호 + 새 가격/본문): post_link, price, content_html 갱신 및 재오픈 허용
        reupload_iso = datetime(2026, 12, 2, 7, 15, 0).isoformat() + "Z"
        d1_reupload = await agg.process_scraped_deal(
            comm_cool.id,
            {
                "title": "[쿠팡] 4K 모니터 32인치 특가 (399,000원/무배)",
                "url": "https://coolenjoy.net/bbs/jirum/3595999",
                "ecommerce_link": "https://www.coupang.com/vp/products/11223344",
                "image_url": "https://cdn.example.com/monitor.jpg",
                "price": 349000,
                "currency": "KRW",
                "posted_at": reupload_iso,
                "content_html": "<p>동일 커뮤니티 재업로드 최신 본문 및 할인 코드 적용 안내입니다.</p>",
                "is_closed": False,
            },
        )
        assert db.query(Deal).count() == 1
        assert d1_reupload.id == d1.id
        assert d1_reupload.post_link == "https://coolenjoy.net/bbs/jirum/3595999"
        assert d1_reupload.price == "349000"
        assert d1_reupload.content_html == "<p>동일 커뮤니티 재업로드 최신 본문 및 할인 코드 적용 안내입니다.</p>"
        assert d1_reupload.is_closed is False
        assert d1_reupload.indexed_at == datetime(2026, 12, 2, 7, 15, 0)
    finally:
        db.close()


@pytest.mark.asyncio
async def test_coolenjoy_filters_secret_and_telecom_ad_posts_but_keeps_legit_mvno():
    list_html = """
    <div id="bo_list"><ul>
      <li class="d-md-table-row">
        <div id="abcd">게임</div>
        <div class="na-item">
          <a class="na-subject" href="https://coolenjoy.net/bbs/jirum/3597080">[기타] 비밀 테스트 게임 <i class="fa fa-lock"></i></a>
        </div>
        <div><span class="sr-only">등록자</span><span class="sv_member">테스터</span></div>
      </li>
      <li class="d-md-table-row">
        <div id="abcd">모바일</div>
        <div class="na-item">
          <a class="na-subject" href="https://coolenjoy.net/bbs/jirum/3597043">[기타] 인터넷+TV 바꿀 때 됐으면 필독! 현금 52만원+@@ / 아이폰18프로 80.1만</a>
        </div>
        <div><span class="sr-only">등록자</span><span class="sv_member">빵삼텔레콤</span></div>
      </li>
      <li class="d-md-table-row">
        <div id="abcd">모바일</div>
        <div class="na-item">
          <a class="na-subject" href="https://coolenjoy.net/bbs/jirum/3596796">[기타] 휴대폰성지 / 수도권방문 / 성지의기준 휴대폰성지 순진</a>
        </div>
        <div><span class="sr-only">등록자</span><span class="sv_member">일반유저</span></div>
      </li>
      <li class="d-md-table-row">
        <div id="abcd">모바일</div>
        <div class="na-item">
          <a class="na-subject" href="https://coolenjoy.net/bbs/jirum/3596958">[기타] LG유플러스망 알뜰폰 요금제 0원</a>
        </div>
        <div><span class="sr-only">가격</span>0원</div>
        <div><span class="sr-only">등록자</span><span class="sv_member">정상유저</span></div>
        <div><span class="sr-only">등록일</span>17:22</div>
      </li>
    </ul></div>
    """
    sc = CoolenjoyScraper()
    deals = await sc.parse_list(list_html)
    assert len(deals) == 1
    assert deals[0]["url"] == "https://coolenjoy.net/bbs/jirum/3596958"

    async def fake_secret(_url):
        return "<title>비밀번호 입력 | 쿨엔조이</title><form name='fboardpassword'><input name='wr_password' /></form>"

    sc.fetch_html = fake_secret
    sec_res = await sc.get_detail("https://coolenjoy.net/bbs/jirum/3597078", "[기타] 게임 할인")
    assert sec_res == {"_skip_secret": True}

    async def fake_ad(_url):
        return (
            "<h1 id='bo_v_title'>특가 안내</h1>"
            "<section id='bo_v_info'><span class='sv_member'>성지맘스폰</span></section>"
            "<div id='bo_v_con'>내방 특가</div>"
        )

    sc.fetch_html = fake_ad
    ad_res = await sc.get_detail("https://coolenjoy.net/bbs/jirum/3596796", "[기타] 스마트폰")
    assert ad_res == {"_skip_ad": True}


@pytest.mark.asyncio
async def test_cloud_feeder_drops_coolenjoy_secret_and_ad_without_push_or_cache(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock
    import backend.scheduler.cloud_feeder as cf
    import backend.scrapers.ppomppu_scraper as pp_mod
    import backend.scrapers.quasarzone_scraper as qz_mod
    import backend.scrapers.alippomppu_scraper as ali_mod
    import backend.scrapers.ppomppu_overseas_scraper as po_mod
    import backend.scrapers.ruliweb_scraper as ru_mod
    import backend.scrapers.clien_scraper as cl_mod
    import backend.scrapers.bbasak_domestic_scraper as bd_mod
    import backend.scrapers.bbasak_overseas_scraper as bo_mod
    import backend.scrapers.bbasak_parenting_scraper as bp_mod
    import backend.scrapers.dealbada_scraper as db_mod
    import backend.scrapers.eomisae_scraper as eo_mod
    import backend.scrapers.coolenjoy_scraper as co_mod
    import backend.scrapers.fmkorea_scraper as fm_mod
    import backend.scrapers.arcalive_scraper as ar_mod

    cf._SEEN_DETAIL_CACHE.clear()
    monkeypatch.setattr(cf, "IS_CLOUD_ENV", False)
    monkeypatch.setattr(cf, "_CACHE_FILE", str(tmp_path / "seen_cache.json"))
    monkeypatch.setattr(cf, "is_fmkorea_cooldown_active", lambda now_ts=None: (True, 999))

    pushed_deals = []

    class _FakeCoolenjoy:
        list_url = "https://coolenjoy.net/bbs/jirum"

        def __init__(self, cid=13):
            self._last_http_status = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return None

        async def run(self, url):
            if "page=" in url:
                return []
            return [
                {
                    "url": "https://coolenjoy.net/bbs/jirum/3597078",
                    "title": "[기타] 비밀글 게임",
                    "price": 43890,
                    "currency": "KRW",
                    "image_url": "",
                    "ecommerce_link": "",
                    "is_closed": False,
                },
                {
                    "url": "https://coolenjoy.net/bbs/jirum/3597021",
                    "title": "[네이버] 채담카레 5+1팩",
                    "price": 8900,
                    "currency": "KRW",
                    "image_url": "",
                    "ecommerce_link": "",
                    "is_closed": False,
                },
            ]

        async def get_detail(self, url, full_title=""):
            if url.endswith("3597078"):
                return {"_skip_secret": True}
            return {
                "title": full_title,
                "ecommerce_link": "https://smartstore.naver.com/test/products/1",
                "image_url": "https://photo.coolenjoy.co.kr/data/editor/2612/curry.jpg",
                "content_html": "<p>채담카레 정상 본문</p>",
                "is_closed": False,
            }

        async def fetch_og_image(self, *a, **kw):
            return ""

    class _EmptyOther:
        list_url = "https://example.invalid"

        def __init__(self, cid=1):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return None

        async def run(self, url):
            return []

    class _DummyResp:
        def __init__(self, status_code=200, payload=None):
            self.status_code = status_code
            self._payload = payload or {}

        def json(self):
            return self._payload

    class _FakeHttpxClient:
        def __init__(self, *a, **kw):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return None

        async def get(self, url, **kw):
            return _DummyResp(200, {"deals": []})

        async def post(self, url, **kw):
            body = kw.get("json") or {}
            if "deals" in body:
                pushed_deals.extend(body["deals"])
                return _DummyResp(200, {"processed": len(body["deals"])})
            return _DummyResp(200, {"status": "ok"})

    monkeypatch.setattr(co_mod, "CoolenjoyScraper", _FakeCoolenjoy)
    for mod, cls_name in (
        (pp_mod, "PpomppuScraper"),
        (qz_mod, "QuasarzoneScraper"),
        (ali_mod, "AlippomppuScraper"),
        (po_mod, "PpomppuOverseasScraper"),
        (ru_mod, "RuliwebScraper"),
        (cl_mod, "ClienScraper"),
        (bd_mod, "BbasakDomesticScraper"),
        (bo_mod, "BbasakOverseasScraper"),
        (bp_mod, "BbasakParentingScraper"),
        (db_mod, "DealbadaScraper"),
        (eo_mod, "EomisaeScraper"),
        (fm_mod, "FmkoreaScraper"),
        (ar_mod, "ArcaliveScraper"),
    ):
        monkeypatch.setattr(mod, cls_name, _EmptyOther)

    import httpx as real_httpx
    monkeypatch.setattr(real_httpx, "AsyncClient", _FakeHttpxClient)
    monkeypatch.setattr(cf, "_preload_existing_urls", AsyncMock(return_value=None))
    monkeypatch.setattr(cf, "_fetch_jsmon_and_hotgusa_enrichment", AsyncMock(return_value={}))
    monkeypatch.setattr(cf, "_save_local_seen_cache", lambda: None)
    monkeypatch.setattr(cf.asyncio, "sleep", AsyncMock(return_value=None))

    await cf.scrape_and_push_once()

    pushed_urls = [d["url"] for d in pushed_deals]
    assert "https://coolenjoy.net/bbs/jirum/3597078" not in pushed_urls
    assert "https://coolenjoy.net/bbs/jirum/3597021" in pushed_urls
    assert ("쿨엔조이", "https://coolenjoy.net/bbs/jirum/3597078") not in cf._SEEN_DETAIL_CACHE
    assert ("쿨엔조이", "https://coolenjoy.net/bbs/jirum/3597021") in cf._SEEN_DETAIL_CACHE
    cf._SEEN_DETAIL_CACHE.clear()
