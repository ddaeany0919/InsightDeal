import { findCategoryBySlug, findEvergreenKeyword } from "../../edge-seo/catalog.js";
import {
  renderErrorPage,
  renderHotHubPage,
  renderHotKeywordPage,
} from "../../edge-seo/templates.js";
import {
  buildCanonicalRedirect,
  buildSecurityHeaders,
  decodeAndNormalizeKeyword,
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
      return buildCanonicalRedirect(reqUrl, "/hot");
    }
    return withEdgeCache(context, "/hot", async () => ({
      status: 200,
      contentType: "text/html; charset=utf-8",
      cacheable: true,
      body: renderHotHubPage(),
    }));
  }

  if (segments.length > 1) {
    const html = renderErrorPage({
      title: "페이지를 찾을 수 없습니다",
      message: "요청하신 키워드 경로가 올바르지 않습니다.",
    });
    return new Response(isHead ? null : html, {
      status: 404,
      headers: buildSecurityHeaders(reqUrl, {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "public, max-age=30, s-maxage=30",
      }),
    });
  }

  const norm = decodeAndNormalizeKeyword(segments[0]);
  if (!norm.ok) {
    const status = norm.status || 400;
    const html = renderErrorPage({
      title: status === 404 ? "키워드를 찾을 수 없습니다" : "올바르지 않은 키워드입니다",
      message:
        "키워드는 1~40자 이내의 정상적인 문자열이어야 합니다. 인기 키워드 목록에서 다시 선택해 주세요.",
    });
    return new Response(isHead ? null : html, {
      status,
      headers: buildSecurityHeaders(reqUrl, {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "public, max-age=30, s-maxage=30",
      }),
    });
  }

  const canonicalPath = `/hot/${encodeURIComponent(norm.keyword)}`;
  if (hasTrailingSlash(reqUrl) || norm.needsCanonicalRedirect) {
    return buildCanonicalRedirect(reqUrl, canonicalPath);
  }

  const backendOrigin = getBackendOrigin(env);
  const curated = findEvergreenKeyword(norm.keyword);
  const curatedCategory = curated
    ? findCategoryBySlug(curated.categorySlug)
    : null;

  return withEdgeCache(context, canonicalPath, async () => {
    const primaryRes = await fetchBackendJson(
      `${backendOrigin}/api/community/hot-deals?limit=20&keyword=${encodeURIComponent(norm.keyword)}`
    );
    const primaryDeals = primaryRes.ok
      ? filterNonFallbackDeals(primaryRes.data?.deals)
      : [];

    let popularDeals = [];
    if (primaryDeals.length < 3) {
      const popRes = await fetchBackendJson(
        `${backendOrigin}/api/community/hot-deals?limit=12&sort=popular&hide_closed=true`
      );
      if (popRes.ok) {
        popularDeals = filterNonFallbackDeals(popRes.data?.deals);
      }
    }

    const body = renderHotKeywordPage({
      keyword: norm.keyword,
      isCurated: Boolean(curated),
      curatedCategory,
      primaryDeals,
      popularDeals,
      backendOrigin,
      backendOk: primaryRes.ok,
    });

    return {
      status: 200,
      contentType: "text/html; charset=utf-8",
      cacheable: primaryRes.ok,
      body,
    };
  });
}

export const onRequestHead = onRequestGet;
