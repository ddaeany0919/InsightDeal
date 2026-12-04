import { CANONICAL_ORIGIN } from "../edge-seo/catalog.js";
import { escapeXml, withEdgeCache } from "../edge-seo/utils.js";

const CHILD_SITEMAPS = [
  "/sitemap-core.xml",
  "/sitemap-categories.xml",
  "/sitemap-keywords.xml",
  "/sitemap-deals.xml",
];

export async function onRequestGet(context) {
  return withEdgeCache(context, "/sitemap.xml", async () => {
    const lastmod = new Date().toISOString();
    const entries = CHILD_SITEMAPS.map(
      (path) => `  <sitemap>
    <loc>${escapeXml(`${CANONICAL_ORIGIN}${path}`)}</loc>
    <lastmod>${escapeXml(lastmod)}</lastmod>
  </sitemap>`
    ).join("\n");

    const xml = `<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${entries}
</sitemapindex>`;

    return {
      status: 200,
      contentType: "application/xml; charset=utf-8",
      cacheable: true,
      body: xml,
    };
  });
}

export const onRequestHead = onRequestGet;
