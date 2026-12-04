import {
  renderDealDetailPage,
  renderErrorPage,
} from "../../edge-seo/templates.js";
import {
  buildCanonicalRedirect,
  buildSecurityHeaders,
  fetchBackendJson,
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
    return buildCanonicalRedirect(reqUrl, "/");
  }

  if (segments.length > 1) {
    const html = renderErrorPage({
      title: "핫딜을 찾을 수 없습니다",
      message: "요청하신 핫딜 경로가 올바르지 않습니다.",
    });
    return new Response(isHead ? null : html, {
      status: 404,
      headers: buildSecurityHeaders(reqUrl, {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "public, max-age=30, s-maxage=30",
      }),
    });
  }

  let rawId = "";
  try {
    rawId = decodeURIComponent(String(segments[0] || "")).trim();
  } catch {
    rawId = "";
  }

  if (!/^\d+$/.test(rawId)) {
    const html = renderErrorPage({
      title: "유효하지 않은 핫딜 번호입니다",
      message: "숫자 형태의 올바른 핫딜 주소를 확인해 주세요.",
    });
    return new Response(isHead ? null : html, {
      status: 404,
      headers: buildSecurityHeaders(reqUrl, {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "public, max-age=30, s-maxage=30",
      }),
    });
  }

  const canonicalPath = `/deal/${rawId}`;
  if (hasTrailingSlash(reqUrl)) {
    return buildCanonicalRedirect(reqUrl, canonicalPath);
  }

  const backendOrigin = getBackendOrigin(env);
  return withEdgeCache(context, canonicalPath, async () => {
    const res = await fetchBackendJson(
      `${backendOrigin}/api/community/deals/${encodeURIComponent(rawId)}`
    );

    if (res.status === 404) {
      return {
        status: 404,
        contentType: "text/html; charset=utf-8",
        cacheable: false,
        body: renderDealDetailPage({
          dealId: rawId,
          deal: null,
          backendOrigin,
        }),
      };
    }

    const deal =
      res.ok && res.data && typeof res.data === "object" && res.data.title
        ? res.data
        : null;

    return {
      status: 200,
      contentType: "text/html; charset=utf-8",
      cacheable: Boolean(deal),
      body: renderDealDetailPage({
        dealId: rawId,
        deal,
        backendOrigin,
      }),
    };
  });
}

export const onRequestHead = onRequestGet;
