import { findCategoryBySlug } from "../../edge-seo/catalog.js";
import {
  renderCategoryHubPage,
  renderCategoryPage,
  renderErrorPage,
} from "../../edge-seo/templates.js";
import {
  buildCanonicalRedirect,
  buildSecurityHeaders,
  fetchBackendJson,
  filterNonFallbackDeals,
  getBackendOrigin,
  hasTrailingSlash,
  withEdgeCache,
} from "../../edge-seo/utils.js";

function extractSegments(params) {
  if (Array.isArray(params?.path)) {
    return params.path.filter((s) => String(s || "").length > 0);
  }
  if (params?.path) {
    return [String(params.path)];
  }
  return [];
}

export async function onRequestGet(context) {
  const { request, params, env } = context;
  const reqUrl = new URL(request.url);
  const segments = extractSegments(params);
  const isHead = request.method === "HEAD";

  if (segments.length === 0) {
    if (hasTrailingSlash(reqUrl)) {
      return buildCanonicalRedirect(reqUrl, "/category");
    }
    return withEdgeCache(context, "/category", async () => ({
      status: 200,
      contentType: "text/html; charset=utf-8",
      cacheable: true,
      body: renderCategoryHubPage(),
    }));
  }

  if (segments.length > 1) {
    const html = renderErrorPage({
      title: "카테고리를 찾을 수 없습니다",
      message: "요청하신 카테고리 경로가 올바르지 않습니다.",
    });
    return new Response(isHead ? null : html, {
      status: 404,
      headers: buildSecurityHeaders(reqUrl, {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "public, max-age=30, s-maxage=30",
      }),
    });
  }

  let decodedSlug = "";
  try {
    decodedSlug = decodeURIComponent(String(segments[0] || ""));
  } catch {
    const html = renderErrorPage({
      title: "잘못된 카테고리 요청입니다",
      message: "올바른 카테고리 주소인지 확인해 주세요.",
    });
    return new Response(isHead ? null : html, {
      status: 400,
      headers: buildSecurityHeaders(reqUrl, {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "public, max-age=30, s-maxage=30",
      }),
    });
  }

  const category = findCategoryBySlug(decodedSlug);
  if (!category) {
    const html = renderErrorPage({
      title: "존재하지 않는 카테고리입니다",
      message: "얼만데가 제공하는 15개 카테고리 목록에서 원하는 항목을 선택해 주세요.",
    });
    return new Response(isHead ? null : html, {
      status: 404,
      headers: buildSecurityHeaders(reqUrl, {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "public, max-age=30, s-maxage=30",
      }),
    });
  }

  const canonicalPath = `/category/${category.slug}`;
  if (hasTrailingSlash(reqUrl) || decodedSlug !== category.slug) {
    return buildCanonicalRedirect(reqUrl, canonicalPath);
  }

  const backendOrigin = getBackendOrigin(env);
  return withEdgeCache(context, canonicalPath, async () => {
    const res = await fetchBackendJson(
      `${backendOrigin}/api/community/hot-deals?limit=20&category=${encodeURIComponent(category.dbKey)}`
    );
    const deals = res.ok ? filterNonFallbackDeals(res.data?.deals) : [];

    return {
      status: 200,
      contentType: "text/html; charset=utf-8",
      cacheable: res.ok,
      body: renderCategoryPage({
        category,
        deals,
        backendOrigin,
        backendOk: res.ok,
      }),
    };
  });
}

export const onRequestHead = onRequestGet;
