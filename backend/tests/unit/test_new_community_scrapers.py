import pytest

from backend.core.categories import STANDARD_SOURCES
from backend.scheduler.cloud_feeder import _extract_board_and_post_id
from backend.scrapers.coolenjoy_scraper import CoolenjoyScraper, _unwrap_coolenjoy_link
from backend.scrapers.dealbada_scraper import DealbadaScraper
from backend.scrapers.eomisae_scraper import EomisaeScraper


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
    assert STANDARD_SOURCES[-3:] == ["딜바다", "어미새", "쿨엔조이"]
    assert _extract_board_and_post_id(
        "https://www.dealbada.com/bbs/board.php?bo_table=deal_oversea&wr_id=308166"
    ) == ("dealbada:deal_oversea", 308166)
    assert _extract_board_and_post_id("https://eomisae.co.kr/os/214153396") == ("eomisae:os", 214153396)
    assert _extract_board_and_post_id("https://coolenjoy.net/bbs/jirum/3595667") == ("coolenjoy:jirum", 3595667)
