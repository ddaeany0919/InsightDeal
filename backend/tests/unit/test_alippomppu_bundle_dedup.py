import json
from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database.models import Base, Community, Deal
from backend.services.aggregator_service import AggregatorService, is_duplicate_alippomppu_bundle


def test_is_duplicate_alippomppu_bundle_conditions():
    opts_a = [
        {"name": "에디파이어 M90", "price": 120000, "url": "https://ko.aliexpress.com/item/1005012789156162.html"},
        {"name": "에디파이어 MR5", "price": 105000, "url": "https://ko.aliexpress.com/item/1005012789000001.html"},
        {"name": "에디파이어 MR4 MK2", "price": 95000, "url": "https://ko.aliexpress.com/item/1005012789000002.html"},
    ]
    opts_b = [
        {"name": "에디파이어 MR5", "price": 103000, "url": "https://ko.aliexpress.com/item/1005012789000001.html"},
        {"name": "에디파이어 M90", "price": 119000, "url": "https://ko.aliexpress.com/item/1005012789156162.html"},
        {"name": "에디파이어 MR4 MK2", "price": 94000, "url": "https://ko.aliexpress.com/item/1005012789000002.html"},
    ]
    # 조건 1: 옵션 상품 ID 2개 이상 겹치고 Jaccard >= 0.50 -> True
    assert (
        is_duplicate_alippomppu_bundle(
            "[신규코드리필] 스피커 3종 ($77)",
            opts_b,
            opts_b[0]["url"],
            "[블프 스피커] 에디파이어 모음전 ($87)",
            opts_a,
            opts_a[0]["url"],
        )
        is True
    )

    # 조건 2: 상품 ID 1개 일치 + 제목 핵심 토큰 유사도 >= 0.65 -> True
    assert (
        is_duplicate_alippomppu_bundle(
            "[특가] 네이처하이크 발열 USB담요($20), 발열 조끼 USB 포트($13)/무료",
            [{"name": "담요", "url": "https://ko.aliexpress.com/item/1005001111222233.html"}],
            "https://ko.aliexpress.com/item/1005001111222233.html",
            "[알리특가] 네이처하이크 발열 USB담요($19), 발열 조끼 USB 포트($13)/무료",
            [{"name": "담요", "url": "https://ko.aliexpress.com/item/1005001111222233.html"}],
            "https://ko.aliexpress.com/item/1005001111222233.html",
        )
        is True
    )

    # 오병합 방지: 끼워팔기 링크 1개만 겹치고 나머지 옵션과 제목이 완전히 다르면 False
    opts_unrelated = [
        {"name": "샤오신 2025 11인치", "url": "https://ko.aliexpress.com/item/1005009999888877.html"},
        {"name": "AMD 5600", "url": "https://ko.aliexpress.com/item/1005009999888878.html"},
        {"name": "ETENWOLF V3 에어펌프", "url": "https://ko.aliexpress.com/item/1005009132563753.html"},
    ]
    opts_pump = [
        {"name": "ETENWOLF V3 에어펌프", "url": "https://ko.aliexpress.com/item/1005009132563753.html"},
        {"name": "42인치 천장 팬", "url": "https://ko.aliexpress.com/item/1005007777619686.html"},
    ]
    assert (
        is_duplicate_alippomppu_bundle(
            "샤오신 2025 11인치($83.92/무료) AMD5600($73.44)",
            opts_unrelated,
            opts_unrelated[0]["url"],
            "[특가] ETENWOLF V3 휴대용 에어펌프 ($26) 42인치 천장 팬",
            opts_pump,
            opts_pump[0]["url"],
        )
        is False
    )


@pytest.mark.asyncio
async def test_aggregator_refreshes_duplicate_alippomppu_bundle_in_place_and_keeps_unrelated_separate(monkeypatch):
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionCls()

    monkeypatch.setattr(
        AggregatorService,
        "_monetize_outbound_url",
        classmethod(lambda cls, raw_url: raw_url),
    )

    async def _noop_monetize(cls, raw_url: str) -> str:
        return raw_url

    monkeypatch.setattr(AggregatorService, "_monetize_outbound_url_async", classmethod(_noop_monetize))

    comm = Community(id=4, name="ali_ppomppu", display_name="알리뽐뿌", base_url="https://www.ppomppu.co.kr")
    db.add(comm)
    db.commit()

    agg = AggregatorService(db)
    base_dt = datetime.utcnow() - timedelta(hours=4)

    bundle_a = {
        "title": "[특가] 에디파이어 M90 / MR5 / MR4 MK2 (120,000원)",
        "url": "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu8&no=1001",
        "ecommerce_link": "https://ko.aliexpress.com/item/1005012789156162.html",
        "price": 120000,
        "currency": "KRW",
        "posted_at": base_dt.isoformat() + "Z",
        "content_html": "<p>기존 코드 OLD10 적용</p>",
        "options_data": [
            {"name": "에디파이어 M90", "price": 120000, "currency": "KRW", "code": "OLD10", "url": "https://ko.aliexpress.com/item/1005012789156162.html"},
            {"name": "에디파이어 MR5", "price": 105000, "currency": "KRW", "code": "OLD10", "url": "https://ko.aliexpress.com/item/1005012789000001.html"},
            {"name": "에디파이어 MR4 MK2", "price": 95000, "currency": "KRW", "code": "OLD10", "url": "https://ko.aliexpress.com/item/1005012789000002.html"},
        ],
    }
    d1 = await agg.process_scraped_deal(comm.id, bundle_a)
    assert d1.id is not None

    # 재업로드된 동일 모음전(순서 변경 + 신규 코드 NEW20) -> 기존 카드 1장으로 최신화
    reupload_dt = datetime.utcnow() - timedelta(minutes=20)
    bundle_b = {
        "title": "[신규코드리필] 에디파이어 MR5 / M90 / MR4 MK2 (118,000원)",
        "url": "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu8&no=1002",
        "ecommerce_link": "https://ko.aliexpress.com/item/1005012789000001.html",
        "price": 118000,
        "currency": "KRW",
        "posted_at": reupload_dt.isoformat() + "Z",
        "content_html": "<p>최신 코드 NEW20 적용</p>",
        "options_data": [
            {"name": "에디파이어 MR5", "price": 102000, "currency": "KRW", "code": "NEW20", "url": "https://ko.aliexpress.com/item/1005012789000001.html"},
            {"name": "에디파이어 M90", "price": 118000, "currency": "KRW", "code": "NEW20", "url": "https://ko.aliexpress.com/item/1005012789156162.html"},
            {"name": "에디파이어 MR4 MK2", "price": 93000, "currency": "KRW", "code": "NEW20", "url": "https://ko.aliexpress.com/item/1005012789000002.html"},
        ],
    }
    d2 = await agg.process_scraped_deal(comm.id, bundle_b)
    deals_after_b = db.query(Deal).all()
    assert len(deals_after_b) == 1
    assert d2.id == d1.id
    assert d2.post_link == "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu8&no=1002"
    assert d2.title == "[신규코드리필] 에디파이어 MR5 / M90 / MR4 MK2 (118,000원)"
    assert d2.price == "118000"
    assert d2.ai_summary_status == "pending"
    parsed_opts = json.loads(d2.options_data)
    assert all(o.get("code") == "NEW20" for o in parsed_opts)

    # 끼워팔기 1개만 겹치는 전혀 다른 모음전 -> 별도 카드로 분리 유지
    bundle_c = {
        "title": "샤오신 2025 11인치($83.92) · AMD5600($73.44) 특가",
        "url": "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu8&no=1003",
        "ecommerce_link": "https://ko.aliexpress.com/item/1005009999888877.html",
        "price": 8392,
        "currency": "KRW",
        "posted_at": datetime.utcnow().isoformat() + "Z",
        "content_html": "<p>태블릿 및 CPU</p>",
        "options_data": [
            {"name": "샤오신 2025", "price": 8392, "currency": "KRW", "url": "https://ko.aliexpress.com/item/1005009999888877.html"},
            {"name": "AMD5600", "price": 7344, "currency": "KRW", "url": "https://ko.aliexpress.com/item/1005009999888878.html"},
            {"name": "에디파이어 M90", "price": 118000, "currency": "KRW", "url": "https://ko.aliexpress.com/item/1005012789156162.html"},
        ],
    }
    await agg.process_scraped_deal(comm.id, bundle_c)
    assert db.query(Deal).count() == 2
    db.close()
