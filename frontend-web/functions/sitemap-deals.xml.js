import { CANONICAL_ORIGIN } from "../edge-seo/catalog.js";
import {
  escapeXml,
  fetchBackendJson,
  filterNonFallbackDeals,
  getBackendOrigin,
  toIsoDateTimeOrNull,
  withEdgeCache,
} from "../edge-seo/utils.js";

export async function onRequestGet(context) {
  const backendOrigin = getBackendOrigin(context.env);

  return withEdgeCache(context, "/sitemap-deals.xml", async () => {
    const res = await fetchBackendJson(
      `${backendOrigin}/api/community/hot-deals?limit=100&sort=latest&hide_closed=true`
    );

    const eligibleDeals = res.ok
      ? filterNonFallbackDeals(res.data?.deals)
          .filter((d) => {
            if (!/^\d+$/.test(String(d.id || ""))) return false;
            if (d.is_closed) return false;
            if (String(d.title || "").trim().length < 8) return false;
            const priceNum = Number(d.price);
            return (Number.isFinite(priceNum) && priceNum > 0) || Boolean(d.is_free);
          })
          .slice(0, 100)
      : [];

    const fallbackDate = new Date().toISOString();
    const entries = eligibleDeals
      .map((deal) => {
        const lastmod =
          toIsoDateTimeOrNull(deal.created_at || deal.indexed_at) ||
          fallbackDate;
        return `  <url>
    <loc>${escapeXml(`${CANONICAL_ORIGIN}/deal/${deal.id}`)}</loc>
    <lastmod>${escapeXml(lastmod)}</lastmod>
    <changefreq>daily</changefreq>
    <priority>0.7</priority>
  </url>`;
      })
      .join("\n");

    const xml = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${entries ? `${entries}\n` : ""}</urlset>`;

    return {
      status: 200,
      contentType: "application/xml; charset=utf-8",
      cacheable: res.ok,
      body: xml,
    };
  });
}

export const onRequestHead = onRequestGet;
