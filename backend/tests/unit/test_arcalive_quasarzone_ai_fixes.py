# -*- coding: utf-8 -*-
"""
아카라이브 1시간 서명 이미지 영구 캐시·압축, 퀘이사존 복구, AI 요약 스킵 완화 회귀 테스트.
"""

import hashlib
import io
import os
import socket
import sys

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

_TEST_DIR = os.path.dirname(os.path.abspath(__file__))
_BACKEND_DIR = os.path.dirname(os.path.dirname(_TEST_DIR))
_PROJECT_ROOT = os.path.dirname(_BACKEND_DIR)
for _p in (_PROJECT_ROOT, _BACKEND_DIR):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from backend import main as main_mod  # noqa: E402
from backend.database.models import Base, Community, Deal  # noqa: E402
from backend.scheduler.batch_ai_worker import (  # noqa: E402
    _build_batch_prompt,
    _clean_content_for_ai,
    _should_skip_simple_deal,
)
from backend.scrapers.quasarzone_scraper import QuasarzoneScraper  # noqa: E402
from backend.services.aggregator_service import AggregatorService  # noqa: E402


def _public_dns_only(host, port, *args, **kwargs):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]


def _make_large_noisy_png(width: int = 900, height: int = 600) -> bytes:
    """250KB를 넘기도록 비압축 랜덤 픽셀 PNG 바이트 생성."""
    raw_rgb = os.urandom(width * height * 3)
    img = Image.frombytes("RGB", (width, height), raw_rgb)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_arcalive_canonical_cache_key_survives_expiry_and_host_change(monkeypatch, tmp_path):
    monkeypatch.setattr(main_mod, "IMAGE_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(main_mod, "_get_deal_backup_candidates_sync", lambda *a, **kw: (None, []))
    monkeypatch.setattr(socket, "getaddrinfo", _public_dns_only)

    small_png = b"\x89PNG\r\n\x1a\n" + (b"\x01" * 120)
    calls: list[str] = []

    async def fake_get(url, **kwargs):
        calls.append(url)
        if "expires=111" in url:
            return httpx.Response(200, content=small_png, request=httpx.Request("GET", url))
        return httpx.Response(410, content=b"Gone", request=httpx.Request("GET", url))

    monkeypatch.setattr(main_mod.proxy_client, "get", fake_get)
    client = TestClient(main_mod.app)

    u1 = "https://ac.arca.live/20261207sac/abc123.png?expires=111&key=AAA&type=list"
    u2 = "https://ac-o.arca.live/20261207sac/abc123.png?expires=222&key=BBB&type=orig"
    assert main_mod._canonical_cache_key_url(u1) == "https://arca.live/20261207sac/abc123.png"
    assert main_mod._canonical_cache_key_url(u2) == "https://arca.live/20261207sac/abc123.png"

    r1 = client.get("/api/proxy-image", params={"url": u1})
    assert r1.status_code == 200
    assert r1.content == small_png
    assert len(calls) == 1

    # 만료(410 Gone)된 다른 서명/호스트 URL로 요청해도 정규화 캐시에서 즉시 200 응답 (외부 요청 0회)
    r2 = client.get("/api/proxy-image", params={"url": u2})
    assert r2.status_code == 200
    assert r2.content == small_png
    assert len(calls) == 1


def test_proxy_image_migrates_legacy_cache_and_compresses_large_origin_to_webp(monkeypatch, tmp_path):
    monkeypatch.setattr(main_mod, "IMAGE_CACHE_DIR", str(tmp_path))
    monkeypatch.setattr(main_mod, "_get_deal_backup_candidates_sync", lambda *a, **kw: (None, []))
    monkeypatch.setattr(socket, "getaddrinfo", _public_dns_only)

    # 1) 기존 해시 파일이 있으면 정규화 키로 마이그레이션하여 외부 호출 없이 200 응답
    legacy_png = b"\x89PNG\r\n\x1a\n" + (b"\x02" * 100)
    legacy_url = "https://ac.arca.live/20261207sac/legacy999.png?expires=999&key=OLD&type=list"
    legacy_hash = hashlib.md5(legacy_url.encode("utf-8")).hexdigest()
    canon_hash = hashlib.md5(main_mod._canonical_cache_key_url(legacy_url).encode("utf-8")).hexdigest()
    assert legacy_hash != canon_hash
    with open(os.path.join(str(tmp_path), f"{legacy_hash}.cache"), "wb") as f:
        f.write(legacy_png)

    called: list[str] = []

    async def fake_get(url, **kwargs):
        called.append(url)
        return httpx.Response(410, content=b"Gone", request=httpx.Request("GET", url))

    monkeypatch.setattr(main_mod.proxy_client, "get", fake_get)
    client = TestClient(main_mod.app)

    res_legacy = client.get("/api/proxy-image", params={"url": legacy_url})
    assert res_legacy.status_code == 200
    assert res_legacy.content == legacy_png
    assert called == []
    assert os.path.exists(os.path.join(str(tmp_path), f"{canon_hash}.cache"))

    # 2) 250KB 초과 대형 PNG는 원본 캐시 저장 시 1200px 이하 WebP로 압축 저장
    large_png = _make_large_noisy_png(900, 600)
    assert len(large_png) > 250 * 1024

    async def fake_get_large(url, **kwargs):
        return httpx.Response(200, content=large_png, request=httpx.Request("GET", url))

    monkeypatch.setattr(main_mod.proxy_client, "get", fake_get_large)
    big_url = "https://ac-o.arca.live/20261207sac/bigposter.png?expires=333&key=XYZ&type=orig"
    res_big = client.get("/api/proxy-image", params={"url": big_url})
    assert res_big.status_code == 200
    assert res_big.headers["content-type"].startswith("image/webp")
    assert len(res_big.content) < len(large_png)

    big_canon_hash = hashlib.md5(main_mod._canonical_cache_key_url(big_url).encode("utf-8")).hexdigest()
    saved_bytes = open(os.path.join(str(tmp_path), f"{big_canon_hash}.cache"), "rb").read()
    assert saved_bytes[:4] == b"RIFF" and saved_bytes[8:12] == b"WEBP"


@pytest.mark.asyncio
async def test_quasarzone_detail_falls_back_to_page_og_image_and_upgrades_bridge_deal():
    html = """
    <html>
      <head>
        <meta property="og:title" content="[지마켓] 테스트 SSD 2TB - 퀘이사존" />
        <meta property="og:image" content="https://img2.quasarzone.com/editor/2026/12/07/ssd_thumb.jpg" />
      </head>
      <body>
        <table class="market-info-view-table">
          <tr><th>가격</th><td>149,000원</td></tr>
          <tr><th>배송비</th><td>무료</td></tr>
          <tr><th>링크</th><td><a href="https://smartstore.naver.com/test/products/123456">바로가기</a></td></tr>
        </table>
        <div class="view-content"><p>역대가 특가 상품입니다. 방열판 포함 정품 보증 5년 제공.</p></div>
      </body>
    </html>
    """
    sc = QuasarzoneScraper(5)

    async def fake_fetch(url):
        return html

    async def fake_ecom_og(ecom_url, title=""):
        return None

    sc.fetch_html = fake_fetch
    sc.fetch_og_image = fake_ecom_og
    detail = await sc.get_detail("https://quasarzone.com/bbs/qb_saleinfo/views/2007999", "[지마켓] 테스트 SSD 2TB")
    assert detail["image_url"] == "https://img2.quasarzone.com/editor/2026/12/07/ssd_thumb.jpg"
    assert detail["ecommerce_link"] == "https://smartstore.naver.com/test/products/123456"
    assert "방열판 포함" in detail["content_html"]

    # DB 내 브릿지 1줄 본문 + skipped_empty 퀘이사존 딜이 상세 본문 수신 시 교체 + pending 리셋되는지 검증
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSession()
    try:
        comm = Community(id=5, name="quasarzone", display_name="퀘이사존", base_url="https://quasarzone.com")
        db.add(comm)
        db.flush()
        deal = Deal(
            source_community_id=comm.id,
            title="[지마켓] 테스트 SSD 2TB",
            price="149000",
            currency="KRW",
            post_link="https://quasarzone.com/bbs/qb_saleinfo/views/2007999",
            image_url="",
            ecommerce_link="",
            content_html="<p>[PC/하드웨어] [지마켓] 테스트 SSD 2TB / ₩149,000</p>",
            ai_summary_status="skipped_empty",
        )
        db.add(deal)
        db.commit()

        agg = AggregatorService(db)
        updated = await agg.process_scraped_deal(
            comm.id,
            {
                "title": "[지마켓] 테스트 SSD 2TB",
                "price": 149000,
                "currency": "KRW",
                "url": "https://quasarzone.com/bbs/qb_saleinfo/views/2007999",
                "image_url": detail["image_url"],
                "ecommerce_link": detail["ecommerce_link"],
                "content_html": detail["content_html"],
                "shipping_fee": "무료배송",
                "is_closed": False,
            },
        )
        assert updated.image_url == "https://img2.quasarzone.com/editor/2026/12/07/ssd_thumb.jpg"
        assert "방열판 포함" in updated.content_html
        assert updated.ai_summary_status == "pending"
    finally:
        db.close()


def test_ai_skip_relaxation_passes_informative_short_posts_and_preserves_empty_guard():
    d = Deal(id=1, title="테스트 딜", price="10000", currency="KRW")

    # 10자 미만은 여전히 skipped_empty
    assert _should_skip_simple_deal(d, _clean_content_for_ai("핵매움주의")) == "skipped_empty"
    assert _should_skip_simple_deal(d, _clean_content_for_ai("")) == "skipped_empty"

    # 32자 이상 실속 후기는 통과 (None)
    useful_review = "남녀공용이고 후리스재질이라 부드러워요\n한파때는 패딩 안에 입어도 됩니다 데일리용으로 좋아요"
    assert _should_skip_simple_deal(d, useful_review) is None

    # 32자 미만이라도 사이즈/재입고/할인 등 실속 키워드 포함 시 통과
    assert _should_skip_simple_deal(d, "프리미엄라인이라 편합니다 사이즈 220~290") is None
    assert _should_skip_simple_deal(d, "방금 리스탁 확인됨 100g 3개 구성") is None

    # 프롬프트에 완화된 규칙 문구가 포함되어 환각 금지는 유지하면서 스펙/구성/주의 요약을 허용
    d.content_html = useful_review
    prompt = _build_batch_prompt([d])
    assert "유통기한" in prompt
    assert "지어내지 마라" in prompt
