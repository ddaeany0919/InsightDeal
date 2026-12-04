import { CANONICAL_ORIGIN, CATEGORIES } from "../edge-seo/catalog.js";
import { escapeXml, withEdgeCache } from "../edge-seo/utils.js";

export async function onRequestGet(context) {
  return withEdgeCache(context, "/sitemap-categories.xml", async () => {
    const lastmod = new Date().toISOString();
    const entries = CATEGORIES.map(
      (cat) => `  <url>
    <loc>${escapeXml(`${CANONICAL_ORIGIN}/category/${cat.slug}`)}</loc>
    <lastmod>${escapeXml(lastmod)}</lastmod>
    <changefreq>hourly</changefreq>
    <priority>0.9</priority>
  </url>`
    ).join("\n");

    const xml = `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${entries}
</urlset>`;

    return {
      status: 200,
      contentType: "application/xml; charset=utf-8",
      cacheable: true,
      body: xml,
    };
  });
}

export const onRequestHead = onRequestGet;
