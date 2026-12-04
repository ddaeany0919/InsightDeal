import { CANONICAL_ORIGIN, CORE_SITEMAP_ROUTES } from "../edge-seo/catalog.js";
import { escapeXml, withEdgeCache } from "../edge-seo/utils.js";

export async function onRequestGet(context) {
  return withEdgeCache(context, "/sitemap-core.xml", async () => {
    const lastmod = new Date().toISOString();
    const entries = CORE_SITEMAP_ROUTES.map(
      (route) => `  <url>
    <loc>${escapeXml(`${CANONICAL_ORIGIN}${route.path}`)}</loc>
    <lastmod>${escapeXml(lastmod)}</lastmod>
    <changefreq>${escapeXml(route.changefreq)}</changefreq>
    <priority>${escapeXml(route.priority)}</priority>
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
