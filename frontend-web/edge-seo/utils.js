import {
  CANONICAL_ORIGIN,
  DEFAULT_BACKEND_ORIGIN,
  findCategoryByDbKey,
} from "./catalog.js";

const CONTROL_CHAR_RE = /[\u0000-\u001F\u007F]/;

const UNKNOWN_SHIPPING_VALUES = new Set([
  "정보없음",
  "확인필요",
  "배송비확인",
  "가격확인",
  "미정",
  "없음",
  "null",
  "undefined",
  "none",
  "n/a",
  "-",
  "--",
]);

/**
 * 백엔드 API Origin 해석
 * @param {Record<string, unknown> | undefined} env
 */
export function getBackendOrigin(env) {
  return String(
    env?.BACKEND_URL || env?.BACKEND_API_URL || DEFAULT_BACKEND_ORIGIN
  )
    .trim()
    .replace(/\/+$/, "");
}

/**
 * HTML 본문/속성 XSS 이스케이프
 * @param {unknown} value
 */
export function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/**
 * XML 텍스트/속성 이스케이프
 * @param {unknown} value
 */
export function escapeXml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&apos;");
}

/**
 * JSON-LD <script> 인젝션 방어 직렬화
 * @param {unknown} data
 */
export function safeJsonLd(data) {
  return JSON.stringify(data)
    .replace(/</g, "\\u003c")
    .replace(/>/g, "\\u003e")
    .replace(/&/g, "\\u0026")
    .replace(/\u2028/g, "\\u2028")
    .replace(/\u2029/g, "\\u2029");
}

/**
 * 외부 URL 스킴 화이트리스트 검증 (https?:// 만 허용)
 * @param {unknown} rawUrl
 */
export function safeExternalUrl(rawUrl) {
  const trimmed = String(rawUrl ?? "").trim();
  if (!/^https?:\/\//i.test(trimmed)) return null;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return null;
    }
    return parsed.toString();
  } catch {
    return null;
  }
}

/**
 * URL 경로 세그먼트 디코딩 + NFC 정규화 + 길이/제어문자 검증
 * @param {string} raw
 */
export function decodeAndNormalizeKeyword(raw) {
  let decoded = "";
  try {
    decoded = decodeURIComponent(String(raw ?? ""));
  } catch {
    return { ok: false, reason: "malformed_encoding", status: 400 };
  }

  if (CONTROL_CHAR_RE.test(decoded)) {
    return { ok: false, reason: "control_chars", status: 400 };
  }

  const normalized = decoded.normalize("NFC").replace(/\s+/g, " ").trim();
  if (!normalized) {
    return { ok: false, reason: "empty", status: 404 };
  }
  if (CONTROL_CHAR_RE.test(normalized)) {
    return { ok: false, reason: "control_chars", status: 400 };
  }
  if ([...normalized].length > 40) {
    return { ok: false, reason: "too_long", status: 400 };
  }

  return {
    ok: true,
    rawDecoded: decoded,
    keyword: normalized,
    needsCanonicalRedirect: decoded !== normalized,
  };
}

/**
 * 보안 및 프리뷰 도메인 X-Robots-Tag 헤더 생성
 * @param {URL} reqUrl
 * @param {Record<string, string>} extraHeaders
 */
export function buildSecurityHeaders(reqUrl, extraHeaders = {}) {
  const headers = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    ...extraHeaders,
  };
  if (reqUrl?.hostname && reqUrl.hostname !== "eolmande.pages.dev") {
    headers["X-Robots-Tag"] = "noindex, nofollow";
  }
  return headers;
}

/**
 * Trailing slash 제거 및 정규 경로 301 Redirect 응답 생성 (쿼리스트링 유지)
 * @param {URL} reqUrl
 * @param {string} canonicalPath
 */
export function buildCanonicalRedirect(reqUrl, canonicalPath) {
  const target = new URL(reqUrl.toString());
  target.pathname = canonicalPath;
  return new Response(null, {
    status: 301,
    headers: buildSecurityHeaders(reqUrl, {
      Location: target.toString(),
      "Cache-Control": "public, max-age=300, s-maxage=300",
    }),
  });
}

/**
 * Trailing slash 여부 확인 (루트 `/` 제외)
 * @param {URL} reqUrl
 */
export function hasTrailingSlash(reqUrl) {
  return reqUrl.pathname.length > 1 && reqUrl.pathname.endsWith("/");
}

/**
 * Cloudflare Pages Edge Cache (caches.default) 래퍼
 * - Vitest 등 caches.default 미존재 환경 가드
 * - Cache Key에서 쿼리스트링 제거 (${CANONICAL_ORIGIN}${canonicalPath})
 * - 정상 응답(cacheable=true)만 300s 캐시 저장, 실패 폴백(cacheable=false)은 30s TTL + put 생략
 * @param {any} context
 * @param {string} canonicalPath
 * @param {() => Promise<{ status?: number, body: string, contentType: string, cacheable: boolean }>} producer
 */
export async function withEdgeCache(context, canonicalPath, producer) {
  const { request } = context;
  const reqUrl = new URL(request.url);
  const isHead = request.method === "HEAD";
  const cache =
    typeof caches !== "undefined" && caches?.default ? caches.default : null;
  const cacheKeyUrl = `${CANONICAL_ORIGIN}${canonicalPath}`;
  const cacheKey = new Request(cacheKeyUrl, { method: "GET" });

  if (cache) {
    try {
      const cached = await cache.match(cacheKey);
      if (cached) {
        const headers = new Headers(cached.headers);
        const secHeaders = buildSecurityHeaders(reqUrl);
        for (const [k, v] of Object.entries(secHeaders)) {
          headers.set(k, v);
        }
        return new Response(isHead ? null : cached.body, {
          status: cached.status,
          headers,
        });
      }
    } catch {
      // 캐시 조회 실패 시 원본 생성으로 안전 폴백
    }
  }

  const result = await producer();
  const status = result.status ?? 200;
  const cacheControl = result.cacheable
    ? "public, s-maxage=300, stale-while-revalidate=600"
    : "public, max-age=30, s-maxage=30";

  const baseHeaders = {
    "Content-Type": result.contentType,
    "Cache-Control": cacheControl,
  };

  if (cache && result.cacheable && status === 200) {
    const cacheResponse = new Response(result.body, {
      status,
      headers: {
        ...baseHeaders,
        "X-Content-Type-Options": "nosniff",
        "Referrer-Policy": "strict-origin-when-cross-origin",
      },
    });
    try {
      const putPromise = cache.put(cacheKey, cacheResponse);
      if (typeof context?.waitUntil === "function") {
        context.waitUntil(putPromise);
      } else {
        await putPromise;
      }
    } catch {
      // waitUntil / cache.put 실패 무시
    }
  }

  return new Response(isHead ? null : result.body, {
    status,
    headers: buildSecurityHeaders(reqUrl, baseHeaders),
  });
}

/**
 * 백엔드 JSON Fetch (AbortSignal.timeout(3500) 타임아웃 방어)
 * @param {string} url
 */
export async function fetchBackendJson(url) {
  try {
    const init = {
      headers: {
        Accept: "application/json",
        "User-Agent": "InsightDeal-Edge-SEO/1.0",
      },
    };
    if (
      typeof AbortSignal !== "undefined" &&
      typeof AbortSignal.timeout === "function"
    ) {
      init.signal = AbortSignal.timeout(3500);
    }
    const res = await fetch(url, init);
    if (!res.ok) {
      return { ok: false, status: res.status, data: null };
    }
    const data = await res.json();
    return { ok: true, status: res.status, data };
  } catch {
    return { ok: false, status: 0, data: null };
  }
}

/**
 * 펨코 저화질 썸네일 방어 및 이미지 프록시 URL 해석 (functions/s/[id].js 규격 준수)
 * @param {string | null | undefined} imageUrl
 * @param {string} backendOrigin
 * @param {string} siteOrigin
 */
export function resolveProxyImage(
  imageUrl,
  backendOrigin,
  siteOrigin = CANONICAL_ORIGIN
) {
  const raw = String(imageUrl || "").trim();
  const low = raw.toLowerCase();
  if (
    !/^https?:\/\//i.test(raw) ||
    (low.includes("fmkorea.com") &&
      (low.includes("_70x50") ||
        low.includes("crop.webp") ||
        low.includes("filesn/cache/thumb") ||
        low.includes("modules/document/thumb.php")))
  ) {
    return `${siteOrigin}/brand-logo.png`;
  }
  if (raw.startsWith("https://") && /quasarzone\.com/i.test(raw)) {
    return raw;
  }
  return `${backendOrigin}/api/proxy-image?url=${encodeURIComponent(raw)}`;
}

/**
 * 딜 가격 텍스트 포맷팅
 * @param {number | string | null | undefined} price
 * @param {string | null | undefined} currency
 * @param {boolean} isFree
 */
export function formatDealPriceText(price, currency, isFree) {
  const num = Number(price);
  const normCurr = String(currency || "KRW")
    .trim()
    .toUpperCase();
  if (!Number.isFinite(num) || num <= 0) {
    return isFree ? "0원 (무료)" : "가격 확인";
  }
  if (normCurr === "USD") {
    const rawStr = String(price).trim();
    const dollars = rawStr.includes(".") ? num : num / 100;
    return `$${dollars.toFixed(2).replace(/\.00$/, "")}`;
  }
  if (normCurr === "EUR") {
    const rawStr = String(price).trim();
    const euros = rawStr.includes(".") ? num : num / 100;
    return `€${euros.toFixed(2).replace(/\.00$/, "")}`;
  }
  if (normCurr === "GBP") {
    const rawStr = String(price).trim();
    const pounds = rawStr.includes(".") ? num : num / 100;
    return `£${pounds.toFixed(2).replace(/\.00$/, "")}`;
  }
  if (normCurr === "CNY") {
    const rawStr = String(price).trim();
    const yuan = rawStr.includes(".") ? num : num / 100;
    return `¥${yuan.toFixed(2).replace(/\.00$/, "")}`;
  }
  if (normCurr === "JPY") {
    return `¥${Math.round(num).toLocaleString("en-US")}`;
  }
  return `${Math.round(num).toLocaleString("en-US")}원`;
}

/**
 * JSON-LD Offer 용 숫자 가격 및 통화 추출 (유효 가격만 반환)
 * @param {Record<string, any>} deal
 */
export function getOfferPriceData(deal) {
  if (!deal || typeof deal !== "object") return null;
  const num = Number(deal.price);
  const curr = String(deal.currency || "KRW")
    .trim()
    .toUpperCase();
  if (deal.is_free && (!Number.isFinite(num) || num <= 0)) {
    return { price: "0", priceCurrency: "KRW" };
  }
  if (!Number.isFinite(num) || num <= 0) return null;
  if (curr === "USD" || curr === "EUR" || curr === "GBP" || curr === "CNY") {
    const rawStr = String(deal.price).trim();
    const major = rawStr.includes(".") ? num : num / 100;
    return {
      price: major.toFixed(2).replace(/\.00$/, ""),
      priceCurrency: curr,
    };
  }
  if (curr === "JPY") {
    return { price: String(Math.round(num)), priceCurrency: "JPY" };
  }
  return { price: String(Math.round(num)), priceCurrency: "KRW" };
}

/**
 * 배송비 문자열 정제
 * @param {unknown} raw
 */
export function cleanDisplayShippingFee(raw) {
  const s = String(raw ?? "").trim();
  const compact = s.replace(/\s+/g, "").toLowerCase();
  if (!s || UNKNOWN_SHIPPING_VALUES.has(compact)) return "";
  return s;
}

/**
 * 무료배송 여부 판단
 * @param {unknown} raw
 */
export function isFreeShippingFee(raw) {
  const s = cleanDisplayShippingFee(raw);
  return /무료|무배|0원/i.test(s);
}

/**
 * KST(Asia/Seoul) 기준 표시 시각 포맷팅
 * @param {string | number | Date | null | undefined} input
 */
export function formatKstDateTime(input) {
  const date = input ? new Date(input) : new Date();
  if (Number.isNaN(date.getTime())) {
    return formatKstDateTime(new Date());
  }
  try {
    const parts = new Intl.DateTimeFormat("ko-KR", {
      timeZone: "Asia/Seoul",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hour12: false,
    }).formatToParts(date);
    const get = (type) => parts.find((p) => p.type === type)?.value || "";
    return `${get("year")}-${get("month")}-${get("day")} ${get("hour")}:${get("minute")} KST`;
  } catch {
    return date.toISOString();
  }
}

/**
 * HTML 태그 제거 후 안전한 평문 요약 생성
 * @param {unknown} htmlOrText
 * @param {number} maxLen
 */
export function stripHtmlToText(htmlOrText, maxLen = 600) {
  const plain = String(htmlOrText ?? "")
    .replace(/<br\s*\/?>/gi, "\n")
    .replace(/<\/p>/gi, "\n")
    .replace(/<[^>]*>/g, " ")
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&quot;/gi, '"')
    .replace(/&#0?39;|&apos;/gi, "'")
    .replace(/[ \t]+/g, " ")
    .replace(/\n\s*\n+/g, "\n")
    .trim();
  if (!plain) return "";
  if (plain.length <= maxLen) return plain;
  return `${plain.slice(0, maxLen).trim()}…`;
}

/**
 * 비폴백 딜 필터링 (is_search_fallback !== true)
 * @param {any[]} deals
 */
export function filterNonFallbackDeals(deals) {
  if (!Array.isArray(deals)) return [];
  return deals.filter(
    (d) =>
      d &&
      typeof d === "object" &&
      d.is_search_fallback !== true &&
      d.isSearchFallback !== true
  );
}

const FOREIGN_CURRENCY_SYMBOLS = {
  USD: "$",
  EUR: "€",
  GBP: "£",
  CNY: "¥",
  JPY: "¥",
};
const FOREIGN_CURRENCY_PRIORITY = ["USD", "JPY", "EUR", "GBP", "CNY"];

function normalizeForeignUnitAmount(rawPrice, currency) {
  const num = Number(rawPrice);
  if (!Number.isFinite(num) || num <= 0) return null;
  if (currency === "JPY") return Math.round(num);
  const rawStr = String(rawPrice).trim();
  return rawStr.includes(".") ? num : num / 100;
}

function formatForeignSummaryAmount(amount, currency) {
  const sym = FOREIGN_CURRENCY_SYMBOLS[currency] || `${currency} `;
  if (currency === "JPY") {
    return `${sym}${Math.round(amount).toLocaleString("en-US")}`;
  }
  return `${sym}${amount.toFixed(2).replace(/\.00$/, "")}`;
}

/**
 * 자체 DB 수집 딜 기반 가격·쇼핑몰 요약 산출 (외부 가격비교 API 배제)
 * @param {any[]} deals
 */
export function computeDbPriceSummary(deals) {
  const list = Array.isArray(deals) ? deals : [];
  const activeDeals = list.filter((d) => !d.is_closed);
  const priceSource = activeDeals.length > 0 ? activeDeals : list;

  const krwPrices = [];
  /** @type {Map<string, number[]>} */
  const foreignByCurrency = new Map();

  for (const d of priceSource) {
    const curr = String(d.currency || "KRW")
      .trim()
      .toUpperCase();
    const p = Number(d.price);
    if (!Number.isFinite(p) || p <= 0) continue;
    if (curr === "KRW") {
      krwPrices.push(Math.round(p));
    } else if (FOREIGN_CURRENCY_SYMBOLS[curr]) {
      const unitAmt = normalizeForeignUnitAmount(d.price, curr);
      if (unitAmt !== null && unitAmt > 0) {
        const arr = foreignByCurrency.get(curr) || [];
        arr.push(unitAmt);
        foreignByCurrency.set(curr, arr);
      }
    }
  }

  const minPriceKrw = krwPrices.length > 0 ? Math.min(...krwPrices) : null;
  const avgPriceKrw =
    krwPrices.length > 0
      ? Math.round(krwPrices.reduce((a, b) => a + b, 0) / krwPrices.length)
      : null;

  let minPriceText =
    minPriceKrw !== null
      ? `${minPriceKrw.toLocaleString("en-US")}원`
      : list.some((d) => d.is_free)
        ? "0원 (무료)"
        : "집계 중";
  let avgPriceText =
    avgPriceKrw !== null
      ? `${avgPriceKrw.toLocaleString("en-US")}원`
      : "집계 중";

  if (minPriceKrw === null && foreignByCurrency.size > 0) {
    const [domCurr, domPrices] = [...foreignByCurrency.entries()].sort((a, b) => {
      if (b[1].length !== a[1].length) return b[1].length - a[1].length;
      const ai = FOREIGN_CURRENCY_PRIORITY.indexOf(a[0]);
      const bi = FOREIGN_CURRENCY_PRIORITY.indexOf(b[0]);
      return (ai === -1 ? 99 : ai) - (bi === -1 ? 99 : bi);
    })[0];
    const minForeign = Math.min(...domPrices);
    const avgForeign = domPrices.reduce((a, b) => a + b, 0) / domPrices.length;
    minPriceText = formatForeignSummaryAmount(minForeign, domCurr);
    avgPriceText = formatForeignSummaryAmount(avgForeign, domCurr);
  }

  const freeShippingCount = list.filter((d) =>
    isFreeShippingFee(d.shipping_fee)
  ).length;
  const freeShippingRatio =
    list.length > 0 ? Math.round((freeShippingCount / list.length) * 100) : 0;

  const shopCounts = new Map();
  const siteCounts = new Map();
  const catCounts = new Map();

  for (const d of list) {
    const shop = String(d.shop_name || "").trim();
    if (shop) {
      shopCounts.set(shop, (shopCounts.get(shop) || 0) + 1);
    }
    const site = String(d.site_name || "").split(",")[0].trim();
    if (site) {
      siteCounts.set(site, (siteCounts.get(site) || 0) + 1);
    }
    const cat = String(d.category || "").trim();
    if (cat) {
      catCounts.set(cat, (catCounts.get(cat) || 0) + 1);
    }
  }

  const topShops = [...shopCounts.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3)
    .map(([name]) => name);

  const topSites = [...siteCounts.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3)
    .map(([name]) => name);

  const topCategoryKey =
    [...catCounts.entries()].sort((a, b) => b[1] - a[1])[0]?.[0] || "";
  const dominantCategory = topCategoryKey
    ? findCategoryByDbKey(topCategoryKey)
    : null;

  return {
    totalCount: list.length,
    activeCount: activeDeals.length,
    minPriceKrw,
    avgPriceKrw,
    minPriceText,
    avgPriceText,
    freeShippingRatio,
    topShops,
    topSites,
    dominantCategory,
  };
}

/**
 * ISO-8601 타임스탬프 안전 변환 (sitemap lastmod용)
 * @param {unknown} value
 */
export function toIsoDateTimeOrNull(value) {
  if (!value) return null;
  const d = new Date(String(value));
  if (Number.isNaN(d.getTime())) return null;
  return d.toISOString();
}
