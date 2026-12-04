import fs from "node:fs";
import path from "node:path";
import React from "react";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import SeoInternalLinksSection from "@/app/components/SeoInternalLinksSection";
import { isTossMiniAppEnv } from "@/app/lib/tossBridge";
import { CATEGORIES, EVERGREEN_KEYWORDS } from "../../edge-seo/catalog.js";
import { computeDbPriceSummary } from "../../edge-seo/utils.js";
import { onRequestGet as onHotGet } from "../../functions/hot/[[path]].js";
import { onRequestGet as onCategoryGet } from "../../functions/category/[[path]].js";
import { onRequestGet as onDealGet } from "../../functions/deal/[[path]].js";
import { onRequestGet as onSitemapIndexGet } from "../../functions/sitemap.xml.js";
import { onRequestGet as onSitemapCoreGet } from "../../functions/sitemap-core.xml.js";
import { onRequestGet as onSitemapCategoriesGet } from "../../functions/sitemap-categories.xml.js";
import { onRequestGet as onSitemapKeywordsGet } from "../../functions/sitemap-keywords.xml.js";
import { onRequestGet as onSitemapDealsGet } from "../../functions/sitemap-deals.xml.js";
import { onRequestGet as onRssGet } from "../../functions/rss.xml.js";

interface EdgeContext {
  request: Request;
  params: { path?: string[] | string };
  env?: Record<string, string>;
  waitUntil?: (promise: Promise<unknown>) => void;
}

function makeCtx(
  url: string,
  pathSegments: string[] = [],
  extra: Partial<EdgeContext> = {}
): EdgeContext {
  return {
    request: new Request(url, { method: "GET" }),
    params: pathSegments.length > 0 ? { path: pathSegments } : {},
    env: { BACKEND_URL: "https://mock-backend.test" },
    ...extra,
  };
}

function makeDeal(overrides: Record<string, unknown> = {}) {
  return {
    id: 12345,
    title: "애플 에어팟 프로 2세대 USB-C 특가",
    price: 259000,
    currency: "KRW",
    is_free: false,
    shipping_fee: "무료배송",
    shop_name: "쿠팡",
    site_name: "뽐뿌",
    category: "모바일/기프티콘",
    image_url: "https://cdn.example.com/airpods.jpg",
    ecommerce_url: "https://www.coupang.com/vp/products/12345",
    post_url: "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=12345",
    created_at: "2026-12-04T10:00:00Z",
    is_closed: false,
    is_search_fallback: false,
    ai_summary: "역대 최저가 근접 특가",
    ai_summary_items: [
      { k: "실구매가", v: "259,000원" },
      { k: "배송비", v: "무료배송" },
    ],
    content_html: "<p>카드 즉시할인 적용 시 <strong>259,000원</strong>입니다.</p>",
    ...overrides,
  };
}

function extractJsonLdScripts(html: string): string[] {
  const matches: string[] = [];
  const re = /<script type="application\/ld\+json">([\s\S]*?)<\/script>/gi;
  let m: RegExpExecArray | null;
  while ((m = re.exec(html)) !== null) {
    matches.push(m[1]);
  }
  return matches;
}

describe("Cloudflare Edge SSR SEO 엔드포인트 및 정적 링크 허브 검증", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    delete (window as { __appsInTossConstants?: unknown }).__appsInTossConstants;
  });

  describe("/hot 및 /hot/[keyword] Edge SSR", () => {
    it("/hot 허브 페이지는 단일 h1, index robots, 52개 에버그린 링크 및 보안 헤더를 반환한다", async () => {
      const res = await onHotGet(makeCtx("https://eolmande.pages.dev/hot"));
      expect(res.status).toBe(200);
      expect(res.headers.get("X-Content-Type-Options")).toBe("nosniff");
      expect(res.headers.get("Referrer-Policy")).toBe("strict-origin-when-cross-origin");
      expect(res.headers.get("X-Robots-Tag")).toBeNull();
      expect(res.headers.get("Cache-Control")).toContain("s-maxage=300");

      const html = await res.text();
      expect(html.match(/<h1\b/gi)?.length).toBe(1);
      expect(html).toContain('<meta name="robots" content="index, follow" />');
      expect(html).toContain(`/hot/${encodeURIComponent("에어팟")}`);
      expect(html).toContain("/category/food");
    });

    it("/hot/에어팟은 단일 h1, 자체 DB 가격 요약, 비폴백 필터링, JSON-LD @graph, sponsored 링크를 렌더링한다", async () => {
      const fetchMock = vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            deals: [
              makeDeal({ id: 101, title: "에어팟 프로 2세대 정품", price: 250000, shop_name: "11번가" }),
              makeDeal({ id: 102, title: "에어팟 4세대 노캔", price: 210000, shop_name: "쿠팡" }),
              makeDeal({ id: 103, title: "에어팟 맥스 USB-C", price: 650000, shop_name: "G마켓" }),
              makeDeal({
                id: 999,
                title: "폴백 제외 대상 상품",
                price: 1000,
                is_search_fallback: true,
              }),
              makeDeal({
                id: 998,
                title: "폴백 camelCase 제외 대상",
                price: 2000,
                isSearchFallback: true,
              }),
            ],
          }),
          { status: 200, headers: { "Content-Type": "application/json" } }
        )
      );
      vi.stubGlobal("fetch", fetchMock);

      const res = await onHotGet(
        makeCtx(
          `https://eolmande.pages.dev/hot/${encodeURIComponent("에어팟")}`,
          [encodeURIComponent("에어팟")]
        )
      );
      expect(res.status).toBe(200);
      expect(res.headers.get("Cache-Control")).toBe(
        "public, s-maxage=300, stale-while-revalidate=600"
      );

      const html = await res.text();
      expect(html.match(/<h1\b/gi)?.length).toBe(1);
      expect(html).toContain("에어팟 실시간 핫딜 모음");
      expect(html).toContain("수집 건수: 3건 (진행중 3건)");
      expect(html).toContain("210,000원");
      expect(html).toContain("370,000원");
      expect(html).not.toContain("폴백 제외 대상 상품");
      expect(html).not.toContain("폴백 camelCase 제외 대상");
      expect(html).toContain('rel="nofollow sponsored noopener noreferrer"');
      expect(html).toContain(".ribbon-inner{justify-content:flex-start}");
      expect(html).toContain("onerror=\"this.onerror=null;this.src='/brand-logo.png'\"");
      expect(html).toContain("--btn-blue:#1b64da;--btn-accent:#006b47");
      expect(html).toContain("--btn-blue:#1d4ed8;--btn-accent:#047857");
      expect(html).toContain("background:var(--btn-blue)");
      expect(html).toContain("background:var(--btn-accent)");
      expect(html).toContain(".deal-top");
      expect(html).toContain("grid-template-columns:repeat(2,minmax(0,1fr))");
      expect(html).toContain("flex-wrap:nowrap");
      expect(html).toContain("웹 무료 키워드 알림 설정");
      expect(html).toContain("브라우저 알림 허용만 켜두면 새 핫딜 등록 시 바로 받아볼 수 있어요.");
      expect(html).toContain(".deal-actions > :last-child:nth-child(odd){grid-column:1 / -1}");
      expect(html).toContain(".detail-hero .deal-body{width:100%;min-width:0}");
      expect(html).toContain("overflow-wrap:anywhere");
      expect(html).toContain("가격 추이 보기");
      expect(html).toContain("구매처 이동");
      expect(html).not.toContain(">상세 요약</a>");
      expect(html).not.toContain("play.google.com");
      expect(html).not.toContain("intoss://");
      expect(html).not.toContain("토스 앱");
      expect(html).not.toContain("앱에서");

      const scripts = extractJsonLdScripts(html);
      expect(scripts.length).toBe(1);
      const parsed = JSON.parse(scripts[0]);
      const types = (parsed["@graph"] as Array<{ "@type": string }>).map(
        (node) => node["@type"]
      );
      expect(types).toEqual(["BreadcrumbList", "CollectionPage", "FAQPage"]);
      expect(scripts[0]).not.toContain("aggregateRating");
    });

    it("caches가 undefined인 환경에서도 안전하게 동작하고, caches.default 존재 시 쿼리 제거 키로 캐싱한다", async () => {
      vi.stubGlobal("caches", undefined);
      const resNoCache = await onHotGet(makeCtx("https://preview.pages.dev/hot"));
      expect(resNoCache.status).toBe(200);
      expect(resNoCache.headers.get("X-Robots-Tag")).toBe("noindex, nofollow");

      const putMock = vi.fn().mockResolvedValue(undefined);
      const matchMock = vi.fn().mockResolvedValue(null);
      vi.stubGlobal("caches", {
        default: { match: matchMock, put: putMock },
      });

      const waitUntil = vi.fn();
      const resWithCache = await onHotGet(
        makeCtx("https://eolmande.pages.dev/hot?fbclid=abc123", [], { waitUntil })
      );
      expect(resWithCache.status).toBe(200);
      expect(matchMock).toHaveBeenCalledTimes(1);
      const cacheKeyArg = matchMock.mock.calls[0][0] as Request;
      expect(cacheKeyArg.url).toBe("https://eolmande.pages.dev/hot");
      expect(putMock).toHaveBeenCalledTimes(1);
      expect(waitUntil).toHaveBeenCalledTimes(1);
    });

    it("Trailing slash 301 리다이렉트(쿼리 보존), malformed % 400 응답, NFD->NFC 정규화를 처리한다", async () => {
      const encodedAirpods = encodeURIComponent("에어팟");
      const trailingRes = await onHotGet(
        makeCtx(
          `https://eolmande.pages.dev/hot/${encodedAirpods}/?utm_source=naver&ref=2`,
          [encodedAirpods]
        )
      );
      expect(trailingRes.status).toBe(301);
      expect(trailingRes.headers.get("Location")).toBe(
        `https://eolmande.pages.dev/hot/${encodedAirpods}?utm_source=naver&ref=2`
      );

      const malformedRes = await onHotGet(
        makeCtx("https://eolmande.pages.dev/hot/%E0%A4%A", ["%E0%A4%A"])
      );
      expect(malformedRes.status).toBe(400);
      const malformedHtml = await malformedRes.text();
      expect(malformedHtml).toContain('<meta name="robots" content="noindex, follow" />');

      const nfdAirpods = "에어팟".normalize("NFD");
      const nfdEncoded = encodeURIComponent(nfdAirpods);
      const nfdRes = await onHotGet(
        makeCtx(
          `https://eolmande.pages.dev/hot/${nfdEncoded}?src=test`,
          [nfdEncoded]
        )
      );
      expect(nfdRes.status).toBe(301);
      expect(nfdRes.headers.get("Location")).toBe(
        `https://eolmande.pages.dev/hot/${encodedAirpods}?src=test`
      );
    });

    it("비큐레이션 키워드 매칭 3건 미만 시 noindex, follow + 인기 딜 보강 섹션을 출력한다", async () => {
      const fetchMock = vi.fn().mockImplementation((url: string) => {
        if (url.includes("keyword=")) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                deals: [
                  makeDeal({ id: 201, title: "희귀키워드 상품 1", price: 15000 }),
                  makeDeal({ id: 202, title: "희귀키워드 상품 2", price: 18000 }),
                ],
              }),
              { status: 200 }
            )
          );
        }
        return Promise.resolve(
          new Response(
            JSON.stringify({
              deals: [makeDeal({ id: 301, title: "실시간 인기 보강 상품", price: 9900 })],
            }),
            { status: 200 }
          )
        );
      });
      vi.stubGlobal("fetch", fetchMock);

      const kw = encodeURIComponent("희귀특수키워드");
      const res = await onHotGet(
        makeCtx(`https://eolmande.pages.dev/hot/${kw}`, [kw])
      );
      expect(res.status).toBe(200);
      const html = await res.text();
      expect(html).toContain('<meta name="robots" content="noindex, follow" />');
      expect(html).toContain("지금 인기 있는 실시간 핫딜");
      expect(html).toContain("실시간 인기 보강 상품");
    });

    it("JSON-LD </script> XSS 인젝션을 이스케이프하고 백엔드 타임아웃 시 200 폴백 + 30s TTL 및 캐시 저장 생략을 보장한다", async () => {
      const xssFetch = vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            deals: [
              makeDeal({
                id: 501,
                title: '에어팟 </script><script>alert("xss")</script> 특가',
                shop_name: "악성</script>몰",
              }),
            ],
          }),
          { status: 200 }
        )
      );
      vi.stubGlobal("fetch", xssFetch);

      const xssRes = await onHotGet(
        makeCtx(
          `https://eolmande.pages.dev/hot/${encodeURIComponent("에어팟")}`,
          [encodeURIComponent("에어팟")]
        )
      );
      const xssHtml = await xssRes.text();
      const ldBlocks = extractJsonLdScripts(xssHtml);
      expect(ldBlocks.length).toBe(1);
      expect(ldBlocks[0]).not.toContain("</script>");
      expect(ldBlocks[0]).toContain("\\u003c/script\\u003e");
      expect(xssHtml).not.toContain('<script>alert("xss")</script>');

      const putMock = vi.fn().mockResolvedValue(undefined);
      vi.stubGlobal("caches", {
        default: { match: vi.fn().mockResolvedValue(null), put: putMock },
      });
      vi.stubGlobal(
        "fetch",
        vi.fn().mockRejectedValue(new DOMException("The operation timed out", "TimeoutError"))
      );

      const timeoutRes = await onHotGet(
        makeCtx(
          `https://eolmande.pages.dev/hot/${encodeURIComponent("에어팟")}`,
          [encodeURIComponent("에어팟")]
        )
      );
      expect(timeoutRes.status).toBe(200);
      expect(timeoutRes.headers.get("Cache-Control")).toBe(
        "public, max-age=30, s-maxage=30"
      );
      expect(putMock).not.toHaveBeenCalled();
      const fallbackHtml = await timeoutRes.text();
      expect(fallbackHtml).toContain("일시 지연으로 기본 안내 화면을 표시 중입니다");
    });
  });

  describe("/category 및 /deal Edge SSR", () => {
    it("/category/food는 정상 200 렌더링, /category 허브는 15개 카테고리, 미등록 슬러그는 404를 반환한다", async () => {
      const hubRes = await onCategoryGet(
        makeCtx("https://eolmande.pages.dev/category")
      );
      expect(hubRes.status).toBe(200);
      const hubHtml = await hubRes.text();
      expect(hubHtml.match(/<h1\b/gi)?.length).toBe(1);
      for (const cat of CATEGORIES) {
        expect(hubHtml).toContain(`/category/${cat.slug}`);
      }

      const fetchMock = vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            deals: [
              makeDeal({
                id: 777,
                title: "횡성 한우 등심 1++ 특가",
                category: "음식",
                price: 39900,
              }),
            ],
          }),
          { status: 200 }
        )
      );
      vi.stubGlobal("fetch", fetchMock);

      const foodRes = await onCategoryGet(
        makeCtx("https://eolmande.pages.dev/category/food", ["food"])
      );
      expect(foodRes.status).toBe(200);
      expect(fetchMock.mock.calls[0][0]).toContain(encodeURIComponent("음식"));
      const foodHtml = await foodRes.text();
      expect(foodHtml).toContain('<meta name="robots" content="index, follow" />');
      expect(foodHtml).toContain("횡성 한우 등심 1++ 특가");

      const notFoundRes = await onCategoryGet(
        makeCtx("https://eolmande.pages.dev/category/unknown-slug", ["unknown-slug"])
      );
      expect(notFoundRes.status).toBe(404);
      const notFoundHtml = await notFoundRes.text();
      expect(notFoundHtml).toContain('<meta name="robots" content="noindex, follow" />');
    });

    it("/deal/12345는 활성 딜 index, follow / 종료 딜 noindex, follow 를 반환하며 meta refresh가 0건이다", async () => {
      vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(
          new Response(JSON.stringify(makeDeal({ id: 12345, is_closed: false })), {
            status: 200,
          })
        )
      );

      const activeRes = await onDealGet(
        makeCtx("https://eolmande.pages.dev/deal/12345", ["12345"])
      );
      expect(activeRes.status).toBe(200);
      const activeHtml = await activeRes.text();
      expect(activeHtml.match(/<h1\b/gi)?.length).toBe(1);
      expect(activeHtml).toContain('<meta name="robots" content="index, follow" />');
      expect(activeHtml).toContain("https://schema.org/InStock");
      expect(activeHtml).not.toMatch(/http-equiv=["']refresh["']/i);
      expect(activeHtml).toContain('rel="nofollow sponsored noopener noreferrer"');
      expect(activeHtml).not.toContain("play.google.com");
      expect(activeHtml).not.toContain("intoss://");
      expect(activeHtml).not.toContain("토스 앱");
      expect(activeHtml).not.toContain("앱에서");
      expect(activeHtml).toContain("'가격 추이 보기' 버튼을 누르면");

      vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(
          new Response(JSON.stringify(makeDeal({ id: 12345, is_closed: true })), {
            status: 200,
          })
        )
      );

      const closedRes = await onDealGet(
        makeCtx("https://eolmande.pages.dev/deal/12345", ["12345"])
      );
      expect(closedRes.status).toBe(200);
      const closedHtml = await closedRes.text();
      expect(closedHtml).toContain('<meta name="robots" content="noindex, follow" />');
      expect(closedHtml).toContain("https://schema.org/OutOfStock");
      expect(closedHtml).not.toMatch(/http-equiv=["']refresh["']/i);
      expect(closedHtml).not.toContain("토스 앱");
      expect(closedHtml).not.toContain("앱에서");
    });

    it("computeDbPriceSummary는 KRW가 없을 때 대표 외화(USD 등) 최저가/평균가를 집계한다", () => {
      const usdSummary = computeDbPriceSummary([
        makeDeal({ id: 1, price: 14900, currency: "USD" }),
        makeDeal({ id: 2, price: 19900, currency: "USD" }),
      ]);
      expect(usdSummary.minPriceKrw).toBeNull();
      expect(usdSummary.minPriceText).toBe("$149");
      expect(usdSummary.avgPriceText).toBe("$174");
    });
  });

  describe("/sitemap.xml 인덱스, 4종 하위 사이트맵 및 /rss.xml", () => {
    it("/sitemap.xml Index와 /sitemap-core.xml, /sitemap-categories.xml을 검증한다", async () => {
      const idxRes = await onSitemapIndexGet(
        makeCtx("https://eolmande.pages.dev/sitemap.xml")
      );
      expect(idxRes.status).toBe(200);
      expect(idxRes.headers.get("Content-Type")).toContain("application/xml");
      const idxXml = await idxRes.text();
      expect(idxXml).toContain("<sitemapindex");
      expect(idxXml).toContain("https://eolmande.pages.dev/sitemap-core.xml");
      expect(idxXml).toContain("https://eolmande.pages.dev/sitemap-categories.xml");
      expect(idxXml).toContain("https://eolmande.pages.dev/sitemap-keywords.xml");
      expect(idxXml).toContain("https://eolmande.pages.dev/sitemap-deals.xml");

      const coreRes = await onSitemapCoreGet(
        makeCtx("https://eolmande.pages.dev/sitemap-core.xml")
      );
      expect(coreRes.status).toBe(200);
      const coreXml = await coreRes.text();
      expect(coreXml).toContain("<loc>https://eolmande.pages.dev/</loc>");
      expect(coreXml).toContain("<loc>https://eolmande.pages.dev/hot</loc>");
      expect(coreXml).toContain("<loc>https://eolmande.pages.dev/category</loc>");
      expect(coreXml).not.toContain("/notifications");
      expect(coreXml).not.toContain("/settings/notifications");

      const catRes = await onSitemapCategoriesGet(
        makeCtx("https://eolmande.pages.dev/sitemap-categories.xml")
      );
      expect(catRes.status).toBe(200);
      const catXml = await catRes.text();
      for (const cat of CATEGORIES) {
        expect(catXml).toContain(`https://eolmande.pages.dev/category/${cat.slug}`);
      }
    });

    it("/sitemap-keywords.xml, /sitemap-deals.xml, /rss.xml 정상 응답과 타임아웃 폴백을 검증한다", async () => {
      vi.stubGlobal(
        "fetch",
        vi.fn().mockResolvedValue(
          new Response(
            JSON.stringify({
              keywords: ["에어팟", "맥미니M4", "가", "올리브영"],
            }),
            { status: 200 }
          )
        )
      );
      const kwRes = await onSitemapKeywordsGet(
        makeCtx("https://eolmande.pages.dev/sitemap-keywords.xml")
      );
      expect(kwRes.status).toBe(200);
      expect(kwRes.headers.get("Cache-Control")).toContain("s-maxage=300");
      const kwXml = await kwRes.text();
      expect(kwXml).toContain(
        `https://eolmande.pages.dev/hot/${encodeURIComponent("맥미니M4")}`
      );
      expect(kwXml.match(/<url>/g)?.length).toBe(EVERGREEN_KEYWORDS.length + 1);

      const dealPayload = JSON.stringify({
        deals: [
          makeDeal({ id: 9001, title: "유효한 핫딜 제목 10자 이상", price: 19900 }),
          makeDeal({ id: 9002, title: "종료된 딜 제외", price: 19900, is_closed: true }),
          makeDeal({ id: 9003, title: "폴백 딜 제외", price: 19900, is_search_fallback: true }),
          makeDeal({ id: 9004, title: "짧음", price: 19900 }),
          makeDeal({ id: 9005, title: "무료 배포 정식 게임 딜", price: 0, is_free: true }),
        ],
      });
      vi.stubGlobal(
        "fetch",
        vi.fn().mockImplementation(() =>
          Promise.resolve(new Response(dealPayload, { status: 200 }))
        )
      );
      const dealsRes = await onSitemapDealsGet(
        makeCtx("https://eolmande.pages.dev/sitemap-deals.xml")
      );
      expect(dealsRes.status).toBe(200);
      const dealsXml = await dealsRes.text();
      expect(dealsXml).toContain("https://eolmande.pages.dev/deal/9001");
      expect(dealsXml).toContain("https://eolmande.pages.dev/deal/9005");
      expect(dealsXml).not.toContain("/deal/9002");
      expect(dealsXml).not.toContain("/deal/9003");
      expect(dealsXml).not.toContain("/deal/9004");

      const rssRes = await onRssGet(makeCtx("https://eolmande.pages.dev/rss.xml"));
      expect(rssRes.status).toBe(200);
      expect(rssRes.headers.get("Content-Type")).toContain("application/rss+xml");
      const rssXml = await rssRes.text();
      expect(rssXml).toContain('<rss version="2.0"');
      expect(rssXml).toContain("https://eolmande.pages.dev/deal/9001");
      expect(rssXml).not.toContain("/deal/9002");

      // 타임아웃 시 200 폴백 + 30s 캐시 확인
      vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("timeout")));
      const kwTimeout = await onSitemapKeywordsGet(
        makeCtx("https://eolmande.pages.dev/sitemap-keywords.xml")
      );
      expect(kwTimeout.status).toBe(200);
      expect(kwTimeout.headers.get("Cache-Control")).toBe(
        "public, max-age=30, s-maxage=30"
      );
      expect((await kwTimeout.text()).match(/<url>/g)?.length).toBe(
        EVERGREEN_KEYWORDS.length
      );

      const dealsTimeout = await onSitemapDealsGet(
        makeCtx("https://eolmande.pages.dev/sitemap-deals.xml")
      );
      expect(dealsTimeout.status).toBe(200);
      expect(dealsTimeout.headers.get("Cache-Control")).toBe(
        "public, max-age=30, s-maxage=30"
      );
      expect(await dealsTimeout.text()).toContain("<urlset");

      const rssTimeout = await onRssGet(makeCtx("https://eolmande.pages.dev/rss.xml"));
      expect(rssTimeout.status).toBe(200);
      expect(rssTimeout.headers.get("Cache-Control")).toBe(
        "public, max-age=30, s-maxage=30"
      );
      expect(await rssTimeout.text()).toContain("<channel>");
    });
  });

  describe("SeoInternalLinksSection 웹/토스 이중 격리 검증", () => {
    it("일반 웹 환경에서는 /hot/, /category/, /rss.xml, /settings/notifications 링크만 렌더링하고 play.google.com 링크는 제외한다", () => {
      vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "false");
      expect(isTossMiniAppEnv()).toBe(false);

      render(React.createElement(SeoInternalLinksSection, { isTossMiniApp: false }));

      const links = screen.getAllByRole("link");
      const hrefs = links.map((el) => el.getAttribute("href") || "");
      expect(hrefs.some((h) => h.startsWith("/hot/"))).toBe(true);
      expect(hrefs.some((h) => h.startsWith("/category/"))).toBe(true);
      expect(hrefs.some((h) => h.includes("play.google.com"))).toBe(false);
      expect(hrefs.includes("/rss.xml")).toBe(true);
      expect(hrefs.includes("/settings/notifications")).toBe(true);
    });

    it("isTossMiniApp=true prop, isTossMiniAppEnv()===true, 또는 Toss 빌드 환경변수 설정 시 null을 반환한다", () => {
      vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "false");
      const { container: propCase } = render(
        React.createElement(SeoInternalLinksSection, { isTossMiniApp: true })
      );
      expect(propCase).toBeEmptyDOMElement();

      (window as { __appsInTossConstants?: unknown }).__appsInTossConstants = {
        appVersion: "1.0.0",
      };
      expect(isTossMiniAppEnv()).toBe(true);
      const { container: runtimeCase } = render(
        React.createElement(SeoInternalLinksSection, { isTossMiniApp: false })
      );
      expect(runtimeCase).toBeEmptyDOMElement();
      delete (window as { __appsInTossConstants?: unknown }).__appsInTossConstants;

      vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "true");
      const { container: buildEnvCase } = render(
        React.createElement(SeoInternalLinksSection, { isTossMiniApp: false })
      );
      expect(buildEnvCase).toBeEmptyDOMElement();
    });
  });

  describe("Google 사이트명('얼만데') SEO 시그널 통일 검증", () => {
    it("Edge SSR 문서와 layout.tsx 메타데이터가 모두 '얼만데' 사이트명을 일관되게 제공한다", async () => {
      const res = await onHotGet(makeCtx("https://eolmande.pages.dev/hot"));
      const html = await res.text();
      expect(html).toContain('<meta property="og:site_name" content="얼만데" />');
      expect(html).not.toContain('content="얼만데 (InsightDeal)"');

      const layoutPath = path.resolve(process.cwd(), "src/app/layout.tsx");
      const layoutSource = fs.readFileSync(layoutPath, "utf8");
      expect(layoutSource).toMatch(/applicationName:\s*"얼만데"/);
      expect(layoutSource).toMatch(/siteName:\s*"얼만데"/);
      expect(layoutSource).toMatch(/url:\s*"https:\/\/eolmande\.pages\.dev\/"/);
      expect(layoutSource).toContain('name: "얼만데"');
    });
  });
});
