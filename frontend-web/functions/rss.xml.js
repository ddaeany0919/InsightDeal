import { CANONICAL_ORIGIN, SITE_NAME } from "../edge-seo/catalog.js";
import {
  cleanDisplayShippingFee,
  escapeXml,
  fetchBackendJson,
  filterNonFallbackDeals,
  formatDealPriceText,
  getBackendOrigin,
  stripHtmlToText,
  toIsoDateTimeOrNull,
  withEdgeCache,
} from "../edge-seo/utils.js";

export async function onRequestGet(context) {
  const backendOrigin = getBackendOrigin(context.env);

  return withEdgeCache(context, "/rss.xml", async () => {
    const res = await fetchBackendJson(
      `${backendOrigin}/api/community/hot-deals?limit=50&sort=latest&hide_closed=true`
    );

    const deals = res.ok
      ? filterNonFallbackDeals(res.data?.deals)
          .filter((d) => /^\d+$/.test(String(d.id || "")) && !d.is_closed)
          .slice(0, 50)
      : [];

    const buildDate = new Date().toUTCString();
    const itemsXml = deals
      .map((deal) => {
        const cleanTitle = String(deal.title || "핫딜")
          .replace(/\s+/g, " ")
          .trim();
        const priceText = formatDealPriceText(
          deal.price,
          deal.currency,
          Boolean(deal.is_free)
        );
        const shipText = cleanDisplayShippingFee(deal.shipping_fee);
        const dealUrl = `${CANONICAL_ORIGIN}/deal/${deal.id}`;
        const pubIso = toIsoDateTimeOrNull(deal.created_at || deal.indexed_at);
        const pubDate = pubIso ? new Date(pubIso).toUTCString() : buildDate;
        const summaryParts = [
          `가격: ${priceText}`,
          shipText ? `배송: ${shipText}` : "",
          deal.shop_name ? `쇼핑몰: ${String(deal.shop_name).trim()}` : "",
          deal.site_name ? `출처: ${String(deal.site_name).trim()}` : "",
          stripHtmlToText(deal.ai_summary || deal.content_html, 260),
        ].filter(Boolean);

        return `  <item>
    <title>${escapeXml(`${cleanTitle} — ${priceText}`)}</title>
    <link>${escapeXml(dealUrl)}</link>
    <guid isPermaLink="true">${escapeXml(dealUrl)}</guid>
    <pubDate>${escapeXml(pubDate)}</pubDate>
    ${deal.category ? `<category>${escapeXml(String(deal.category).trim())}</category>` : ""}
    <description>${escapeXml(summaryParts.join(" | "))}</description>
  </item>`;
      })
      .join("\n");

    const xml = `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>${escapeXml(`${SITE_NAME} 실시간 핫딜 RSS`)}</title>
  <link>${escapeXml(`${CANONICAL_ORIGIN}/`)}</link>
  <atom:link href="${escapeXml(`${CANONICAL_ORIGIN}/rss.xml`)}" rel="self" type="application/rss+xml" />
  <description>뽐뿌, 에펨코리아, 루리웹, 퀘이사존, 클리앙 등 14개 커뮤니티 실시간 핫딜 TOP 50</description>
  <language>ko</language>
  <lastBuildDate>${escapeXml(buildDate)}</lastBuildDate>
${itemsXml ? `${itemsXml}\n` : ""}</channel>
</rss>`;

    return {
      status: 200,
      contentType: "application/rss+xml; charset=utf-8",
      cacheable: res.ok,
      body: xml,
    };
  });
}

export const onRequestHead = onRequestGet;
