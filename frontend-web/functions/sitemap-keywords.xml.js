import { CANONICAL_ORIGIN, EVERGREEN_KEYWORDS } from "../edge-seo/catalog.js";
import {
  decodeAndNormalizeKeyword,
  escapeXml,
  fetchBackendJson,
  getBackendOrigin,
  withEdgeCache,
} from "../edge-seo/utils.js";

export async function onRequestGet(context) {
  const backendOrigin = getBackendOrigin(context.env);

  return withEdgeCache(context, "/sitemap-keywords.xml", async () => {
    const merged = [];
    const seen = new Set();

    for (const item of EVERGREEN_KEYWORDS) {
      const nfc = item.keyword.normalize("NFC").trim();
      const key = nfc.toLowerCase();
      if (!seen.has(key)) {
        seen.add(key);
        merged.push(nfc);
      }
    }

    const res = await fetchBackendJson(
      `${backendOrigin}/api/community/popular-keywords?limit=10`
    );

    if (res.ok && Array.isArray(res.data?.keywords)) {
      for (const rawKw of res.data.keywords) {
        if (merged.length >= 62) break;
        const norm = decodeAndNormalizeKeyword(String(rawKw || ""));
        if (!norm.ok) continue;
        if ([...norm.keyword].length < 2) continue;
        const key = norm.keyword.toLowerCase();
        if (!seen.has(key)) {
          seen.add(key);
          merged.push(norm.keyword);
        }
      }
    }

    const lastmod = new Date().toISOString();
    const entries = merged
      .slice(0, 62)
      .map(
        (kw) => `  <url>
    <loc>${escapeXml(`${CANONICAL_ORIGIN}/hot/${encodeURIComponent(kw)}`)}</loc>
    <lastmod>${escapeXml(lastmod)}</lastmod>
    <changefreq>hourly</changefreq>
    <priority>0.85</priority>
  </url>`
      )
      .join("\n");

    const xml = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${entries}
</urlset>`;

    return {
      status: 200,
      contentType: "application/xml; charset=utf-8",
      cacheable: res.ok,
      body: xml,
    };
  });
}

export const onRequestHead = onRequestGet;
