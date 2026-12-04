"""퀘이사존 파트너 광고 차단, 타 게시판 혼입 가드, 전 커뮤니티 성지폰/통신 광고 필터 단위 테스트."""

from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.core.ad_filter import is_ad_deal, is_blocked_partner_url
from backend.database.models import Base, Community
from backend.scrapers.bbasak_domestic_scraper import BbasakDomesticScraper
from backend.scrapers.clien_scraper import ClienScraper
from backend.scrapers.quasarzone_scraper import QuasarzoneScraper
from backend.scrapers.ruliweb_scraper import RuliwebScraper
from backend.services.aggregator_service import AggregatorService


@pytest.mark.parametrize(
    "title,author",
    [
        ("[기타] SK 번호이동🔥 퀀텀7 공짜 / 갤럭시 A18 공짜+현금 20만원｜선약 12개월", ""),
        ("KT 기변 아이폰 16 프로 페이백 차비 35만원 부가X 내방", ""),
        ("LG U+ 번호이동 갤럭시 S25 공시지원금 지원금 50만원", ""),
        ("휴대폰 성지 좌표 공유 / 서울 강남 폰성지 특가", ""),
        ("핸드폰 성지 시세표 성지의 기준 확인", ""),
        ("맘스폰 특가 성지폰 개통 이벤트", ""),
        ("인터넷 + TV 가입 시 현금 47만원 사은품 최대 지원", ""),
        ("정상 제목처럼 보이지만 대리점 홍보", "홍대성지텔레콤"),
    ],
)
def test_is_ad_deal_blocks_telecom_and_seongji_promos(title, author):
    assert is_ad_deal(title, author) is True


@pytest.mark.parametrize(
    "title",
    [
        "[쿠팡] 삼성 갤럭시 S25 자급제 256GB (990,000원/와우무배)",
        "[11번가] 애플 아이폰 16 자급제 128GB 카드할인 특가 (1,050,000원/무배)",
        "[KT 엠모바일] 알뜰폰 유심 요금제 월 1,980원 + 현금 1만원 페이백 이벤트",
        "[SK7모바일] 알뜰폰 번호이동 유심 0원 + 네이버페이 2만원",
        "[하이마트] LG 휘센 에어컨 2in1 설치비 무료 (1,450,000원)",
        "[아마존] Logitech G PRO X SUPERLIGHT Wireless Gaming Mouse ($89)",
    ],
)
def test_is_ad_deal_allows_legit_unlocked_phones_and_mvno_sim_deals(title):
    assert is_ad_deal(title, "") is False


def test_is_blocked_partner_url_catches_quasarzone_off_board():
    assert (
        is_blocked_partner_url("https://quasarzone.com/bbs/qb_partnersaleinfo/views/299251")
        is True
    )
    assert (
        is_blocked_partner_url("https://quasarzone.com/bbs/qb_free/views/12345")
        is True
    )
    assert (
        is_blocked_partner_url("https://quasarzone.com/bbs/qb_saleinfo/views/2006064")
        is False
    )


@pytest.mark.asyncio
async def test_quasarzone_parse_list_and_detail_block_partnersaleinfo():
    html = """
    <div class="market-info-type-list">
      <table>
        <tbody>
          <tr>
            <td><span class="category">기타</span></td>
            <td>
              <a class="subject-link" href="/bbs/qb_partnersaleinfo/views/299251">
                <span class="ellipsis-with-reply-cnt">[기타] SK 번호이동 퀀텀7 공짜 + 현금 20만원 선약 12개월</span>
              </a>
            </td>
            <td><span class="text-orange">0원</span></td>
          </tr>
          <tr>
            <td><span class="category">PC/하드웨어</span></td>
            <td>
              <a class="subject-link" href="/bbs/qb_saleinfo/views/2006999">
                <span class="ellipsis-with-reply-cnt">[컴퓨존] 라이젠 7800X3D 정품</span>
              </a>
            </td>
            <td><span class="text-orange">520,000원</span></td>
          </tr>
        </tbody>
      </table>
    </div>
    """
    sc = QuasarzoneScraper(community_id=5)
    deals = await sc.parse_list(html)
    assert len(deals) == 1
    assert deals[0]["url"] == "https://quasarzone.com/bbs/qb_saleinfo/views/2006999"

    with patch.object(sc, "fetch_html", new=AsyncMock(return_value="<html></html>")) as fetch_mock:
        detail = await sc.get_detail("https://quasarzone.com/bbs/qb_partnersaleinfo/views/299251")
    assert detail == {}
    fetch_mock.assert_not_awaited()


@pytest.mark.asyncio
async def test_other_community_scrapers_block_off_board_links():
    rw_html = """
    <table>
      <tr class="table_body blocktarget">
        <td class="subject"><a class="subject_link" href="/hobby/board/300143/read/111">[타게시판] 광고글</a></td>
      </tr>
      <tr class="table_body blocktarget">
        <td class="subject"><a class="subject_link" href="/market/board/1020/read/222">[쿠팡] 생수 24병 (10,900원)</a></td>
      </tr>
    </table>
    """
    rw_deals = await RuliwebScraper(community_id=3).parse_list(rw_html)
    assert len(rw_deals) == 1
    assert "/market/board/1020/read/222" in rw_deals[0]["url"]

    cl_html = """
    <div class="list_item">
      <span class="list_subject"><a href="/service/board/park/111">[타게시판] 일반글</a></span>
    </div>
    <div class="list_item">
      <span class="list_subject"><a href="/service/board/jirum/222">[G마켓] 라면 1박스 (15,000원)</a></span>
    </div>
    """
    cl_deals = await ClienScraper(community_id=8).parse_list(cl_html)
    assert len(cl_deals) == 1
    assert "/service/board/jirum/222" in cl_deals[0]["url"]

    bb_html = """
    <table class="t1"><tbody>
      <tr><td class="tit"><a href="/bbs/board.php?bo_table=other_board&wr_id=9">[광고] 타게시판</a></td></tr>
      <tr><td class="tit"><a href="/bbs/board.php?bo_table=bbasak1&wr_id=10">[11번가] 삼다수 2L (11,900원)</a></td></tr>
    </tbody></table>
    """
    bb_deals = await BbasakDomesticScraper(community_id=7).parse_list(bb_html)
    assert len(bb_deals) == 1
    assert "bo_table=bbasak1" in bb_deals[0]["url"]


@pytest.mark.asyncio
async def test_aggregator_process_scraped_deal_blocks_partner_and_telecom_ads():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    try:
        comm = Community(id=5, name="퀘이사존", base_url="https://quasarzone.com/bbs/qb_saleinfo")
        db.add(comm)
        db.commit()

        agg = AggregatorService(db_session=db)

        partner_res = await agg.process_scraped_deal(
            5,
            {
                "title": "[특가] 컴퓨터 주변기기",
                "url": "https://quasarzone.com/bbs/qb_partnersaleinfo/views/299251",
                "price": 10000,
            },
        )
        assert partner_res is None

        ad_res = await agg.process_scraped_deal(
            5,
            {
                "title": "[기타] SK 번호이동🔥 퀀텀7 공짜 / 갤럭시 A18 공짜+현금 20만원｜선약 12개월",
                "url": "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=999999",
                "price": 0,
            },
        )
        assert ad_res is None
    finally:
        db.close()
