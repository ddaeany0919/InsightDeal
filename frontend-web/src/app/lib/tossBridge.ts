"use client";

type TossHostWindow = Window & {
  __appsInTossConstants?: Record<string, unknown>;
  __appsInToss?: {
    ads?: {
      initialize?: { isSupported?: () => boolean };
      attachBanner?: { isSupported?: () => boolean };
    };
  };
};

export type TossEventParams = Record<
  string,
  string | number | boolean | null | undefined
>;

export type TossSdkModule = typeof import("@apps-in-toss/web-framework");

let sdkPromise: Promise<TossSdkModule | null> | null = null;
let tossAdsInitPromise: Promise<TossSdkModule | null> | null = null;

const REVIEW_SESSION_KEY = "insightdeal_toss_review_prompted";
const REVIEW_COOLDOWN_KEY = "insightdeal_toss_review_prompted_at";
const REVIEW_COOLDOWN_MS = 7 * 24 * 60 * 60 * 1000;
const TOSS_ADS_INIT_TIMEOUT_MS = 8000;

export const TOSS_HOME_BANNER_AD_GROUP_ID = (
  process.env.NEXT_PUBLIC_TOSS_BANNER_AD_GROUP_ID ||
  "ait.v2.live.b3a879ee2cbd4df8"
).trim();

export const TOSS_DETAIL_BANNER_AD_GROUP_ID = (
  process.env.NEXT_PUBLIC_TOSS_DETAIL_BANNER_AD_GROUP_ID ||
  "ait.v2.live.3599842d107c48bd"
).trim();

export const TOSS_INTERSTITIAL_AD_GROUP_ID = (
  process.env.NEXT_PUBLIC_TOSS_INTERSTITIAL_AD_GROUP_ID ||
  "ait.v2.live.ac45d5b23fb94fc7"
).trim();

export const TOSS_PUSH_TEMPLATE_CODE = (
  process.env.NEXT_PUBLIC_TOSS_PUSH_TEMPLATE_CODE ||
  "insightdeal-keyword-post-v2"
).trim();

const INTERSTITIAL_DAILY_STORAGE_KEY = "insightdeal_toss_interstitial_daily";
const INTERSTITIAL_MAX_PER_DAY = 2;
const INTERSTITIAL_COOLDOWN_MS = 10 * 60 * 1000;
const INTERSTITIAL_MIN_DETAIL_VIEWS = 3;

const TOSS_ANON_SYNC_SESSION_KEY = "insightdeal_toss_anon_synced";
const TOSS_PUSH_AGREEMENT_TIMEOUT_MS = 15000;

let sessionDetailViews = 0;
let interstitialLoaded = false;
let interstitialLoading = false;
let interstitialShowing = false;
let interstitialLoadCleanup: (() => void) | null = null;

let cachedAnonKey: string | null = null;
let anonKeyPromise: Promise<string | null> | null = null;
let anonSyncPromise: Promise<boolean> | null = null;

/**
 * 실제 토스 앱(Apps in Toss 호스트 WebView) 브릿지가 주입된 런타임인지 판별합니다.
 * 일반 모바일/데스크톱 웹(insightdeal.vercel.app)에서는 항상 false를 반환하여
 * 불필요한 번들 로드나 브릿지 예외를 원천 차단합니다.
 */
export function hasTossBridge(): boolean {
  if (typeof window === "undefined") return false;
  return Boolean((window as TossHostWindow).__appsInTossConstants);
}

/**
 * 토스 인앱 광고(TossAds) 호스트 객체가 주입된 런타임인지 판별합니다.
 */
export function hasTossAdsHost(): boolean {
  if (typeof window === "undefined") return false;
  return Boolean((window as TossHostWindow).__appsInToss?.ads);
}

function isPublicWebHostname(hostname: string): boolean {
  return (
    hostname === "eolmande.pages.dev" ||
    hostname.endsWith(".eolmande.pages.dev") ||
    hostname === "insightdeal.vercel.app" ||
    hostname.endsWith(".vercel.app")
  );
}

/**
 * 토스 미니앱 빌드 또는 토스 앱 내 실행 환경인지 판별합니다.
 * (타 앱스토어 유도 버튼 숨김 등 미니앱 검수 정책 준수용)
 * 일반 웹 도메인(eolmande.pages.dev, *.vercel.app 등)에서는 토스 브릿지·TossApp UA·?toss=1 없이
 * NEXT_PUBLIC_TOSS_MINIAPP="true"가 번들에 혼입되더라도 항상 false를 반환합니다.
 */
export function isTossMiniAppEnv(): boolean {
  if (typeof window !== "undefined") {
    const hostname = (window.location?.hostname || "").toLowerCase();
    const ua = typeof navigator !== "undefined" ? navigator.userAgent || "" : "";
    let hasTossDebugQuery = false;
    try {
      hasTossDebugQuery =
        new URLSearchParams(window.location?.search || "").get("toss") === "1";
    } catch {
      hasTossDebugQuery = false;
    }

    if (
      isPublicWebHostname(hostname) &&
      !hasTossBridge() &&
      !ua.includes("TossApp") &&
      !hasTossDebugQuery
    ) {
      return false;
    }

    if (process.env.NEXT_PUBLIC_TOSS_MINIAPP === "true") return true;
    if (hasTossBridge()) return true;
    return (
      hasTossDebugQuery ||
      ua.includes("TossApp") ||
      hostname.includes("tossmini") ||
      hostname.includes("apps-in-toss")
    );
  }
  return process.env.NEXT_PUBLIC_TOSS_MINIAPP === "true";
}

function safeIsSupported(
  target: { isSupported?: () => boolean } | null | undefined,
  missingFallback = false
): boolean {
  if (!target) return false;
  if (typeof target.isSupported !== "function") {
    return missingFallback;
  }
  try {
    return Boolean(target.isSupported());
  } catch {
    return false;
  }
}

function loadTossSdk(): Promise<TossSdkModule | null> {
  if (!hasTossBridge() && !hasTossAdsHost()) return Promise.resolve(null);
  if (!sdkPromise) {
    sdkPromise = import("@apps-in-toss/web-framework").catch(() => {
      sdkPromise = null;
      return null;
    });
  }
  return sdkPromise;
}

/**
 * 토스 인앱 광고 SDK(TossAds)를 세션당 1회만 싱글톤으로 초기화합니다.
 * 미지원·실패·타임아웃 시 null을 반환하고 캐시를 비워 다음 시도에서 복구할 수 있게 합니다.
 */
export function ensureTossAdsInitialized(): Promise<TossSdkModule | null> {
  if (!hasTossAdsHost()) return Promise.resolve(null);
  if (tossAdsInitPromise) return tossAdsInitPromise;

  const pending = (async (): Promise<TossSdkModule | null> => {
    const sdk = await loadTossSdk();
    const ads = sdk?.TossAds;
    if (
      !ads ||
      !safeIsSupported(ads.initialize) ||
      !safeIsSupported(ads.attachBanner)
    ) {
      tossAdsInitPromise = null;
      return null;
    }

    return await new Promise<TossSdkModule | null>((resolve) => {
      let settled = false;
      const timerId = window.setTimeout(() => {
        if (settled) return;
        settled = true;
        tossAdsInitPromise = null;
        resolve(null);
      }, TOSS_ADS_INIT_TIMEOUT_MS);

      const finish = (result: TossSdkModule | null) => {
        if (settled) return;
        settled = true;
        window.clearTimeout(timerId);
        if (!result) {
          tossAdsInitPromise = null;
        }
        resolve(result);
      };

      try {
        ads.initialize({
          callbacks: {
            onInitialized: () => finish(sdk),
            onInitializationFailed: () => finish(null),
          },
        });
      } catch {
        finish(null);
      }
    });
  })();

  tossAdsInitPromise = pending;
  return pending;
}

/**
 * 테스트 격리를 위해 TossAds 초기화 싱글톤 캐시를 비웁니다.
 */
export function resetTossAdsInitState(): void {
  tossAdsInitPromise = null;
  sdkPromise = null;
}

function sanitizeLogParams(
  logName: string,
  params?: TossEventParams
): Record<string, string | number | boolean> {
  const cleaned: Record<string, string | number | boolean> = {
    log_name: logName.slice(0, 64),
  };
  if (!params) return cleaned;

  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null) continue;
    if (typeof value === "string") {
      cleaned[key] = value.slice(0, 64);
    } else if (typeof value === "number" && Number.isFinite(value)) {
      cleaned[key] = value;
    } else if (typeof value === "boolean") {
      cleaned[key] = value;
    }
  }
  return cleaned;
}

/**
 * 토스 콘솔 [분석 > 이벤트] 및 활성 지표 집계용 화면 진입 로그를 전송합니다.
 */
export function logTossScreen(
  logName: string,
  params?: TossEventParams
): void {
  if (!hasTossBridge()) return;
  const payload = sanitizeLogParams(logName, params);
  void loadTossSdk().then((sdk) => {
    if (!sdk) return;
    try {
      sdk.Analytics.screen(payload)?.catch?.(() => {});
    } catch {}
  });
}

/**
 * 토스 콘솔 [분석 > 핵심 지표] 전환 지표 집계용 클릭/액션 로그를 전송합니다.
 */
export function logTossClick(
  logName: string,
  params?: TossEventParams
): void {
  if (!hasTossBridge()) return;
  const payload = sanitizeLogParams(logName, params);
  void loadTossSdk().then((sdk) => {
    if (!sdk) return;
    try {
      sdk.Analytics.click(payload)?.catch?.(() => {});
    } catch {}
  });
}

/**
 * 사용자가 알림 설정·찜하기 등 긍정적인 인앱 핵심 액션을 완료한 직후에만
 * 세션당 최대 1회(7일 쿨다운) 비차단 방식으로 토스 미니앱 리뷰 시트를 호출합니다.
 */
export function maybeRequestTossReview(): void {
  if (!hasTossBridge() || typeof window === "undefined") return;
  try {
    if (sessionStorage.getItem(REVIEW_SESSION_KEY) === "1") return;
    const lastPrompted = Number(
      localStorage.getItem(REVIEW_COOLDOWN_KEY) || "0"
    );
    const now = Date.now();
    if (lastPrompted > 0 && now - lastPrompted < REVIEW_COOLDOWN_MS) return;

    sessionStorage.setItem(REVIEW_SESSION_KEY, "1");
    localStorage.setItem(REVIEW_COOLDOWN_KEY, String(now));
  } catch {
    return;
  }

  window.setTimeout(() => {
    void loadTossSdk().then((sdk) => {
      if (!sdk) return;
      try {
        if (safeIsSupported(sdk.Review?.request)) {
          sdk.Review.request().catch(() => {});
        }
      } catch {}
    });
  }, 650);
}

/**
 * 토스 미니앱 내부에서 외부 쇼핑몰/커뮤니티 링크를 클릭할 때
 * Device.openURL을 통해 기기 기본 브라우저나 쇼핑몰 네이티브 앱으로 자연스럽게 연결합니다.
 * 일반 웹 브라우저에서는 false를 반환하여 기본 <a target="_blank"> 동작을 유지합니다.
 */
export function openExternalUrlInToss(
  url: string | undefined | null,
  event?: { preventDefault: () => void }
): boolean {
  if (!url || url === "#" || !/^https?:\/\//i.test(url)) return false;
  if (!hasTossBridge()) return false;

  event?.preventDefault();
  void loadTossSdk().then((sdk) => {
    if (!sdk) {
      window.open(url, "_blank", "noopener");
      return;
    }
    try {
      sdk.Device.openURL(url).catch(() => {
        window.open(url, "_blank", "noopener");
      });
    } catch {
      window.open(url, "_blank", "noopener");
    }
  });
  return true;
}

/**
 * 토스 미니앱 클립보드 권한 브릿지(Clipboard.setText)와 표준 웹 Clipboard API를
 * 순차 폴백하여 프로모션 할인코드를 안전하게 복사합니다.
 */
export async function copyTextSafe(text: string): Promise<boolean> {
  if (!text || typeof window === "undefined") return false;
  if (hasTossBridge()) {
    const sdk = await loadTossSdk();
    if (sdk?.Clipboard?.setText) {
      try {
        await sdk.Clipboard.setText(text);
        return true;
      } catch {}
    }
  }
  if (typeof navigator !== "undefined" && navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch {}
  }
  return false;
}

export interface ShareDealInTossParams {
  dealId: number | string;
  title: string;
  priceText: string;
  unitPriceText?: string | null;
  shippingFee?: string | null;
  shopName?: string | null;
  ogImageUrl?: string | null;
}

export type TossShareOutcome = "shared" | "cancelled" | "unsupported" | "fallback";

type LegacyTossShareModule = TossSdkModule & {
  getTossShareLink?: (path: string, ogImageUrl?: string) => Promise<string>;
  share?: (params: { message: string }) => Promise<void>;
};

/**
 * 토스 미니앱 내부에서 Share.createLink(`intoss://insightdeal?dealId=...`)와
 * Share.sendMessage를 호출해 수신자가 토스 앱으로 즉시 진입할 수 있는 공유 시트를 엽니다.
 */
export async function shareDealInToss({
  dealId,
  title,
  priceText,
  unitPriceText,
  shippingFee,
  shopName,
  ogImageUrl,
}: ShareDealInTossParams): Promise<TossShareOutcome> {
  if (!hasTossBridge()) return "unsupported";
  const sdk = (await loadTossSdk()) as LegacyTossShareModule | null;
  if (!sdk) return "fallback";

  const createLinkFn = sdk.Share?.createLink
    ? (path: string, ogImg?: string) => sdk.Share.createLink({ path, ogImageUrl: ogImg })
    : sdk.getTossShareLink;
  const sendMessageFn = sdk.Share?.sendMessage
    ? (message: string) => sdk.Share.sendMessage({ message })
    : sdk.share
      ? (message: string) => sdk.share!({ message })
      : null;

  if (!createLinkFn || !sendMessageFn) return "fallback";

  try {
    const deepLink = `intoss://insightdeal?dealId=${encodeURIComponent(String(dealId))}`;
    const validOgImg =
      ogImageUrl && /^https?:\/\//i.test(ogImageUrl) ? ogImageUrl : undefined;
    const tossShareUrl = await createLinkFn(deepLink, validOgImg);
    if (!tossShareUrl) return "fallback";

    const metaParts = [
      priceText,
      unitPriceText?.trim(),
      shippingFee?.trim(),
      shopName?.trim(),
    ].filter(Boolean);
    const metaLine = metaParts.join(" · ");
    const message = [
      `🔥 ${title}`,
      metaLine ? `${metaLine}` : null,
      "토스 '얼만데'에서 가격 추이·품절 여부 바로 보기 👇",
      tossShareUrl,
    ]
      .filter(Boolean)
      .join("\n");

    await sendMessageFn(message);
    logTossClick("share_deal", {
      deal_id: Number(dealId) || 0,
      channel: "toss_native",
    });
    return "shared";
  } catch (err) {
    if (err instanceof Error && /abort|cancel/i.test(err.name + " " + err.message)) {
      return "cancelled";
    }
    return "fallback";
  }
}

/**
 * URL 파라미터 디버그 모드(`?toss=1`)로 접근한 경우 내부 라우트 이동 시에도 `?toss=1`을 유지합니다.
 */
export function appendTossDebugQuery(path: string): string {
  if (typeof window === "undefined") return path;
  try {
    const currentParams = new URLSearchParams(window.location.search);
    if (currentParams.get("toss") !== "1") return path;
    const [baseAndQuery, hash = ""] = path.split("#");
    const [pathname, search = ""] = baseAndQuery.split("?");
    const nextParams = new URLSearchParams(search);
    nextParams.set("toss", "1");
    const qs = nextParams.toString();
    return `${pathname}${qs ? `?${qs}` : ""}${hash ? `#${hash}` : ""}`;
  } catch {
    return path;
  }
}

interface InterstitialDailyState {
  date: string;
  count: number;
  lastShownAt: number;
}

function getKstDateKey(nowMs = Date.now()): string {
  return new Date(nowMs + 9 * 60 * 60 * 1000).toISOString().slice(0, 10);
}

function readInterstitialDailyState(nowMs = Date.now()): InterstitialDailyState {
  const today = getKstDateKey(nowMs);
  if (typeof window === "undefined") {
    return { date: today, count: 0, lastShownAt: 0 };
  }
  try {
    const raw = localStorage.getItem(INTERSTITIAL_DAILY_STORAGE_KEY);
    if (!raw) return { date: today, count: 0, lastShownAt: 0 };
    const parsed = JSON.parse(raw) as Partial<InterstitialDailyState>;
    const sameDay = parsed?.date === today;
    return {
      date: today,
      count: sameDay ? Math.max(0, Number(parsed?.count) || 0) : 0,
      lastShownAt: Math.max(0, Number(parsed?.lastShownAt) || 0),
    };
  } catch {
    return { date: today, count: 0, lastShownAt: 0 };
  }
}

function canShowInterstitialByQuota(nowMs = Date.now()): boolean {
  const st = readInterstitialDailyState(nowMs);
  if (st.count >= INTERSTITIAL_MAX_PER_DAY) return false;
  if (st.lastShownAt > 0 && nowMs - st.lastShownAt < INTERSTITIAL_COOLDOWN_MS) {
    return false;
  }
  return true;
}

function markInterstitialShown(nowMs = Date.now()): void {
  if (typeof window === "undefined") return;
  try {
    const st = readInterstitialDailyState(nowMs);
    const next: InterstitialDailyState = {
      date: getKstDateKey(nowMs),
      count: st.count + 1,
      lastShownAt: nowMs,
    };
    localStorage.setItem(INTERSTITIAL_DAILY_STORAGE_KEY, JSON.stringify(next));
  } catch {}
}

/**
 * 전면형 인앱 광고를 사전 로드합니다. (일일 상한·쿨다운 미충족 또는 미지원 환경에서는 호출하지 않음)
 */
export function preloadTossInterstitial(): void {
  if (typeof window === "undefined") return;
  if (!hasTossBridge() && !hasTossAdsHost()) return;
  if (!TOSS_INTERSTITIAL_AD_GROUP_ID) return;
  if (interstitialLoaded || interstitialLoading || interstitialShowing) return;
  if (!canShowInterstitialByQuota()) return;

  interstitialLoading = true;
  void loadTossSdk()
    .then((sdk) => {
      if (
        !sdk ||
        !safeIsSupported(sdk.loadFullScreenAd) ||
        !safeIsSupported(sdk.showFullScreenAd)
      ) {
        interstitialLoading = false;
        return;
      }
      let settled = false;
      let localCleanup: (() => void) | null = null;
      const timerId = window.setTimeout(() => {
        if (settled) return;
        settled = true;
        interstitialLoaded = false;
        interstitialLoading = false;
        const cleanup = localCleanup || interstitialLoadCleanup;
        localCleanup = null;
        interstitialLoadCleanup = null;
        cleanup?.();
      }, 10000);

      try {
        localCleanup = sdk.loadFullScreenAd({
          options: { adGroupId: TOSS_INTERSTITIAL_AD_GROUP_ID },
          onEvent: (event) => {
            if (event?.type === "loaded") {
              if (settled) return;
              settled = true;
              window.clearTimeout(timerId);
              interstitialLoaded = true;
              interstitialLoading = false;
              const cleanup = localCleanup || interstitialLoadCleanup;
              localCleanup = null;
              interstitialLoadCleanup = null;
              cleanup?.();
            }
          },
          onError: () => {
            if (settled) return;
            settled = true;
            window.clearTimeout(timerId);
            interstitialLoaded = false;
            interstitialLoading = false;
            const cleanup = localCleanup || interstitialLoadCleanup;
            localCleanup = null;
            interstitialLoadCleanup = null;
            cleanup?.();
          },
        });
        if (settled) {
          localCleanup?.();
          localCleanup = null;
          interstitialLoadCleanup = null;
        } else {
          interstitialLoadCleanup = localCleanup;
        }
      } catch {
        settled = true;
        window.clearTimeout(timerId);
        interstitialLoaded = false;
        interstitialLoading = false;
      }
    })
    .catch(() => {
      interstitialLoading = false;
    });
}

/**
 * 핫딜 상세 진입 횟수를 기록하고 2번째 상세 탐색 시점부터 전면 광고를 사전 로드합니다.
 */
export function recordDealDetailViewAndPreload(): void {
  if (typeof window === "undefined") return;
  if (!hasTossBridge() && !hasTossAdsHost()) return;
  sessionDetailViews += 1;
  if (sessionDetailViews >= INTERSTITIAL_MIN_DETAIL_VIEWS - 1) {
    preloadTossInterstitial();
  }
}

/**
 * 사용자가 상세 모달을 닫고 피드로 복귀하는 자연스러운 전환 시점에만
 * 소프트 전면형 광고(일 최대 2회 · 10분 쿨다운 · 3회 이상 탐색 후)를 노출합니다.
 */
export function maybeShowTossInterstitialOnDetailClose(): boolean {
  if (typeof window === "undefined") return false;
  if (!hasTossBridge() && !hasTossAdsHost()) return false;
  if (!TOSS_INTERSTITIAL_AD_GROUP_ID) return false;
  if (sessionDetailViews < INTERSTITIAL_MIN_DETAIL_VIEWS) return false;
  if (!interstitialLoaded || interstitialShowing) return false;
  if (!canShowInterstitialByQuota()) return false;

  interstitialShowing = true;
  interstitialLoaded = false;

  void loadTossSdk()
    .then((sdk) => {
      if (!sdk || !safeIsSupported(sdk.showFullScreenAd)) {
        interstitialShowing = false;
        return;
      }
      let settled = false;
      let recorded = false;
      let showCleanup: (() => void) | null = null;

      const recordShowOnce = () => {
        if (recorded) return;
        recorded = true;
        markInterstitialShown();
        logTossClick("interstitial_ad_show", {
          ad_group_id: TOSS_INTERSTITIAL_AD_GROUP_ID,
        });
      };

      const finish = () => {
        if (settled) return;
        settled = true;
        window.clearTimeout(timerId);
        interstitialShowing = false;
        const cleanup = showCleanup;
        showCleanup = null;
        cleanup?.();
      };

      const timerId = window.setTimeout(() => {
        finish();
      }, 60000);

      try {
        showCleanup = sdk.showFullScreenAd({
          options: { adGroupId: TOSS_INTERSTITIAL_AD_GROUP_ID },
          onEvent: (event) => {
            if (event?.type === "show" || event?.type === "impression") {
              recordShowOnce();
            } else if (event?.type === "dismissed") {
              recordShowOnce();
              finish();
            } else if (event?.type === "failedToShow") {
              finish();
            }
          },
          onError: () => {
            finish();
          },
        });
        if (settled) {
          showCleanup?.();
          showCleanup = null;
        }
      } catch {
        finish();
      }
    })
    .catch(() => {
      interstitialShowing = false;
    });

  return true;
}

/**
 * 테스트 격리를 위해 소프트 전면 광고 세션 상태를 초기화합니다.
 */
export function resetTossInterstitialState(): void {
  sessionDetailViews = 0;
  interstitialLoaded = false;
  interstitialLoading = false;
  interstitialShowing = false;
  interstitialLoadCleanup?.();
  interstitialLoadCleanup = null;
}

/**
 * 토스 로그인 없이 미니앱 사용자의 익명 푸시 식별 키(`x-anon-key`)를 조회합니다.
 */
export async function getTossAnonymousKey(): Promise<string | null> {
  if (typeof window === "undefined" || !hasTossBridge()) return null;
  if (cachedAnonKey) return cachedAnonKey;
  if (anonKeyPromise) return anonKeyPromise;

  anonKeyPromise = (async (): Promise<string | null> => {
    const sdk = (await loadTossSdk()) as (TossSdkModule & {
      getAnonymousKey?: (() => Promise<unknown>) & { isSupported?: () => boolean };
    }) | null;
    if (!sdk) return null;

    let fetcher: (() => Promise<unknown>) | null = null;
    try {
      if (safeIsSupported(sdk.User?.getAnonymousKey)) {
        fetcher = () => sdk.User.getAnonymousKey();
      } else if ("getAnonymousKey" in sdk && safeIsSupported(sdk.getAnonymousKey)) {
        fetcher = () => sdk.getAnonymousKey!();
      }
    } catch {
      fetcher = null;
    }

    if (!fetcher) return null;

    try {
      const timeoutPromise = new Promise<null>((resolve) => {
        window.setTimeout(() => resolve(null), 8000);
      });
      const res = (await Promise.race([fetcher(), timeoutPromise])) as
        | { type?: string; hash?: string }
        | undefined
        | null;
      if (res && typeof res === "object" && res.type === "HASH" && typeof res.hash === "string") {
        const clean = res.hash.trim();
        if (clean) {
          cachedAnonKey = clean;
          return clean;
        }
      }
    } catch {}
    return null;
  })().finally(() => {
    anonKeyPromise = null;
  });

  return anonKeyPromise;
}

export type TossPushAgreementResult = "agreed" | "rejected" | "unsupported" | "error";

/**
 * 기능성 푸시(`insightdeal-keyword-post-v2`) 수신 동의를 토스 앱 바텀시트로 요청합니다.
 */
export async function requestTossPushAgreement(options?: {
  force?: boolean;
}): Promise<TossPushAgreementResult> {
  if (typeof window === "undefined" || !hasTossBridge()) return "unsupported";
  if (!TOSS_PUSH_TEMPLATE_CODE) return "unsupported";

  const cacheKey = `insightdeal_toss_push_agreed_${TOSS_PUSH_TEMPLATE_CODE}`;
  if (!options?.force) {
    try {
      if (localStorage.getItem(cacheKey) === "1") {
        return "agreed";
      }
    } catch {}
  }

  const sdk = (await loadTossSdk()) as (TossSdkModule & {
    requestNotificationAgreement?: TossSdkModule["Notification"]["requestAgreement"];
  }) | null;
  if (!sdk) return "unsupported";

  let requestFn: TossSdkModule["Notification"]["requestAgreement"] | null = null;
  try {
    if (safeIsSupported(sdk.Notification?.requestAgreement)) {
      requestFn = sdk.Notification.requestAgreement;
    } else if (
      "requestNotificationAgreement" in sdk &&
      safeIsSupported(sdk.requestNotificationAgreement)
    ) {
      requestFn = sdk.requestNotificationAgreement!;
    }
  } catch {
    requestFn = null;
  }

  if (!requestFn) return "unsupported";

  return await new Promise<TossPushAgreementResult>((resolve) => {
    let settled = false;
    let cleanup: (() => void) | null = null;
    const timerId = window.setTimeout(() => {
      finish("error");
    }, TOSS_PUSH_AGREEMENT_TIMEOUT_MS);

    const finish = (outcome: TossPushAgreementResult) => {
      if (settled) return;
      settled = true;
      window.clearTimeout(timerId);
      const unsub = cleanup;
      cleanup = null;
      unsub?.();
      resolve(outcome);
    };

    try {
      cleanup = requestFn({
        options: { templateCode: TOSS_PUSH_TEMPLATE_CODE },
        onEvent: ({ type }) => {
          if (type === "newAgreement" || type === "alreadyAgreed") {
            try {
              localStorage.setItem(cacheKey, "1");
            } catch {}
            finish("agreed");
          } else if (type === "agreementRejected") {
            finish("rejected");
          }
        },
        onError: () => {
          finish("error");
        },
      });
      if (settled) {
        cleanup?.();
        cleanup = null;
      }
    } catch {
      finish("error");
    }
  });
}

/**
 * 토스 익명 푸시 키(`x-anon-key`)를 백엔드 `DeviceToken`에 동기화합니다.
 */
export async function syncTossAnonymousKeyToBackend(): Promise<boolean> {
  if (typeof window === "undefined" || !hasTossBridge()) return false;
  if (anonSyncPromise) return anonSyncPromise;

  anonSyncPromise = (async (): Promise<boolean> => {
    const anonKey = await getTossAnonymousKey();
    if (!anonKey) return false;

    const { ensureWebDeviceAuth, authFetch } = await import("./utils");
    const auth = await ensureWebDeviceAuth();
    let finalDeviceUuid = auth.deviceUuid;
    const initialPairKey = `${finalDeviceUuid}:${anonKey}`;
    try {
      if (sessionStorage.getItem(TOSS_ANON_SYNC_SESSION_KEY) === initialPairKey) {
        return true;
      }
    } catch {}

    const res = await authFetch((latestAuth) => {
      finalDeviceUuid = latestAuth.deviceUuid;
      return {
        pathOrUrl: "/api/push/device",
        init: {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            device_uuid: latestAuth.deviceUuid,
            toss_anon_key: anonKey,
          }),
        },
      };
    });
    if (!res.ok) return false;

    try {
      sessionStorage.setItem(
        TOSS_ANON_SYNC_SESSION_KEY,
        `${finalDeviceUuid}:${anonKey}`
      );
    } catch {}
    return true;
  })()
    .catch(() => false)
    .finally(() => {
      anonSyncPromise = null;
    });

  return anonSyncPromise;
}

/**
 * 테스트 격리를 위해 토스 익명 키/푸시 동기화 캐시를 초기화합니다.
 */
export function resetTossPushHelpersForTest(): void {
  cachedAnonKey = null;
  anonKeyPromise = null;
  anonSyncPromise = null;
  tossLoginPromise = null;
}

const TOSS_SESSION_TOKEN_KEY = "insightdeal_toss_session_token";
let tossLoginPromise: Promise<TossAppLoginResult> | null = null;

export interface TossPaybackSummary {
  pending_count?: number;
  paid_total_krw?: number;
  [key: string]: unknown;
}

export interface TossAuthLoginResponse {
  authenticated: boolean;
  user_key_masked?: string | null;
  session_token?: string | null;
  keyword_mission_claimed?: boolean;
  payback_summary?: TossPaybackSummary | null;
  detail?: string;
  message?: string;
}

export interface TossAppLoginResult {
  ok: boolean;
  authenticated: boolean;
  sessionToken: string | null;
  userKeyMasked?: string | null;
  keywordMissionClaimed?: boolean;
  paybackSummary?: TossPaybackSummary | null;
  reason?: "unsupported" | "cancelled" | "error";
  message?: string;
}

export interface TossPaybackClaimItem {
  id: number | string;
  claim_type: string;
  amount_krw: number;
  status: string;
  order_amount_krw?: number | null;
  created_at?: string | null;
  paid_at?: string | null;
}

export interface TossMeResponse {
  authenticated: boolean;
  keyword_mission_claimed: boolean;
  keyword_mission_reward_krw: number;
  payback_min_order_krw: number;
  payback_reward_krw: number;
  pending_count: number;
  paid_total_krw: number;
  claims: TossPaybackClaimItem[];
}

export interface TossKeywordMissionResponse {
  ok: boolean;
  keyword: string;
  rewarded: boolean;
  reward_status: string;
  amount_krw: number;
  message?: string;
  detail?: string;
}

export interface TossPaybackLinkResponse {
  ok: boolean;
  tracking_url: string;
  partner_ref_id?: string | null;
  min_order_krw: number;
  reward_krw: number;
  message?: string;
  detail?: string;
}

export interface TossPaybackDealItem {
  id: number;
  title: string;
  price?: string | number | null;
  currency?: string | null;
  shop_name?: string | null;
  image_url?: string | null;
  ecommerce_url?: string | null;
  ecommerce_link?: string | null;
  post_url?: string | null;
  post_link?: string | null;
  shipping_fee?: string | null;
  category?: string | null;
  min_order_krw?: number;
  reward_krw?: number;
  [key: string]: unknown;
}

export interface TossPaybackDealsResponse {
  deals: TossPaybackDealItem[];
  min_order_krw: number;
  reward_krw: number;
}

/**
 * 저장된 토스 미니앱 세션 토큰(`X-Toss-Session`)을 조회합니다.
 */
export function getStoredTossSessionToken(): string | null {
  if (typeof window === "undefined") return null;
  try {
    const fromLocal = (localStorage.getItem(TOSS_SESSION_TOKEN_KEY) || "").trim();
    if (fromLocal) return fromLocal;
  } catch {}
  try {
    const fromSession = (sessionStorage.getItem(TOSS_SESSION_TOKEN_KEY) || "").trim();
    if (fromSession) return fromSession;
  } catch {}
  return null;
}

function setStoredTossSessionToken(token: string): void {
  const clean = token.trim();
  if (!clean || typeof window === "undefined") return;
  try {
    localStorage.setItem(TOSS_SESSION_TOKEN_KEY, clean);
  } catch {}
  try {
    sessionStorage.setItem(TOSS_SESSION_TOKEN_KEY, clean);
  } catch {}
}

/**
 * 저장된 토스 미니앱 세션 토큰을 제거합니다.
 */
export function clearTossSessionToken(): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.removeItem(TOSS_SESSION_TOKEN_KEY);
  } catch {}
  try {
    sessionStorage.removeItem(TOSS_SESSION_TOKEN_KEY);
  } catch {}
}

/**
 * 토스쇼핑 공식 링크(`https://toss.shopping/...` 또는 `https://service.toss.im/shopping-discovery/...`)인지 검증합니다.
 */
export function isValidTossShoppingUrl(rawUrl: string): boolean {
  const trimmed = rawUrl.trim();
  if (!trimmed) return false;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== "https:") return false;
    const host = parsed.hostname.toLowerCase();
    if (host === "toss.shopping" || host === "www.toss.shopping") {
      return true;
    }
    if (
      host === "service.toss.im" &&
      (parsed.pathname === "/shopping-discovery" ||
        parsed.pathname.startsWith("/shopping-discovery/"))
    ) {
      return true;
    }
    return false;
  } catch {
    return false;
  }
}

async function loadTossLoginSdk(): Promise<TossSdkModule | null> {
  if (typeof window === "undefined" || !isTossMiniAppEnv()) return null;
  const loaded = await loadTossSdk();
  if (loaded) return loaded;
  if (!sdkPromise) {
    sdkPromise = import("@apps-in-toss/web-framework").catch(() => {
      sdkPromise = null;
      return null;
    });
  }
  return sdkPromise;
}

export interface TossDisconnectResult {
  ok: boolean;
  unlinkedOnServer: boolean;
  message?: string;
}

function extractApiErrorMessage(data: unknown, fallback: string): string {
  if (!data || typeof data !== "object") return fallback;
  const record = data as Record<string, unknown>;
  if (typeof record.detail === "string" && record.detail.trim()) {
    return record.detail.trim();
  }
  if (Array.isArray(record.detail) && record.detail.length > 0) {
    const first = record.detail[0] as { msg?: unknown } | undefined;
    if (first && typeof first.msg === "string" && first.msg.trim()) {
      return first.msg.trim();
    }
  }
  if (typeof record.message === "string" && record.message.trim()) {
    return record.message.trim();
  }
  return fallback;
}

/**
 * 토스 로그인 연동 여부를 안전하게 조회합니다. (자동 로그인을 강제하지 않음)
 */
export async function checkTossLoginIntegrated(): Promise<boolean | null> {
  if (typeof window === "undefined" || !isTossMiniAppEnv()) return null;
  try {
    const sdk = (await loadTossLoginSdk()) as (TossSdkModule & {
      getIsTossLoginIntegratedService?: (() => Promise<boolean | undefined>) & {
        isSupported?: () => boolean;
      };
    }) | null;
    if (!sdk) return null;

    const checker =
      typeof sdk.TossAuth?.isIntegrated === "function" &&
      safeIsSupported(sdk.TossAuth.isIntegrated, true)
        ? () => sdk.TossAuth.isIntegrated()
        : typeof sdk.getIsTossLoginIntegratedService === "function" &&
            safeIsSupported(sdk.getIsTossLoginIntegratedService, true)
          ? () => sdk.getIsTossLoginIntegratedService!()
          : null;

    if (!checker) return null;
    const integrated = await checker();
    return typeof integrated === "boolean" ? integrated : null;
  } catch {
    return null;
  }
}

/**
 * 사용자 명시적 액션 시에만 토스 로그인(`TossAuth.login` 우선, 구형 `appLogin` 폴백)을 호출해
 * `authorizationCode`를 백엔드 `/api/toss/auth/login`으로 교환하고 세션을 저장합니다.
 * 토스 미니앱 환경이 아니거나 SDK 로그인 함수가 없으면 예외 없이 실패 결과를 반환합니다.
 */
export async function requestTossAppLogin(): Promise<TossAppLoginResult> {
  if (typeof window === "undefined" || !isTossMiniAppEnv()) {
    return {
      ok: false,
      authenticated: false,
      sessionToken: null,
      reason: "unsupported",
      message: "토스 미니앱 환경에서만 토스 로그인을 이용할 수 있어요.",
    };
  }

  if (tossLoginPromise) return tossLoginPromise;

  tossLoginPromise = (async (): Promise<TossAppLoginResult> => {
    try {
      const sdk = await loadTossLoginSdk();
      const loginFn =
        typeof sdk?.TossAuth?.login === "function"
          ? () => sdk.TossAuth.login()
          : typeof sdk?.appLogin === "function"
            ? () => sdk.appLogin()
            : null;

      if (!loginFn) {
        return {
          ok: false,
          authenticated: false,
          sessionToken: null,
          reason: "unsupported",
          message: "현재 앱 버전에서는 토스 로그인을 지원하지 않아요.",
        };
      }

      let authResponse: { authorizationCode?: string; referrer?: string } | null = null;
      try {
        authResponse = await loginFn();
      } catch (err) {
        const isCancelled =
          err instanceof Error &&
          /abort|cancel|dismiss/i.test(`${err.name} ${err.message}`);
        return {
          ok: false,
          authenticated: false,
          sessionToken: null,
          reason: isCancelled ? "cancelled" : "error",
          message: isCancelled
            ? "토스 로그인이 취소되었어요."
            : "토스 로그인 인증에 실패했어요. 잠시 후 다시 시도해 주세요.",
        };
      }

      const authorizationCode = String(authResponse?.authorizationCode || "").trim();
      const referrer = String(authResponse?.referrer || "DEFAULT").trim() || "DEFAULT";
      if (!authorizationCode) {
        return {
          ok: false,
          authenticated: false,
          sessionToken: null,
          reason: "error",
          message: "토스 로그인 인증 코드를 받지 못했어요.",
        };
      }

      const { apiUrl, getOrCreateWebDeviceUuid } = await import("./utils");
      const res = await fetch(apiUrl("/api/toss/auth/login"), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          authorization_code: authorizationCode,
          referrer,
          device_uuid: getOrCreateWebDeviceUuid(),
        }),
      });

      let data: TossAuthLoginResponse | null = null;
      try {
        data = (await res.json()) as TossAuthLoginResponse;
      } catch {
        data = null;
      }

      if (!res.ok || !data?.authenticated || !data?.session_token) {
        return {
          ok: false,
          authenticated: false,
          sessionToken: null,
          reason: "error",
          message: extractApiErrorMessage(
            data,
            "토스 로그인 세션 확인에 실패했어요. 잠시 후 다시 시도해 주세요."
          ),
        };
      }

      setStoredTossSessionToken(data.session_token);
      return {
        ok: true,
        authenticated: true,
        sessionToken: data.session_token,
        userKeyMasked: data.user_key_masked ?? null,
        keywordMissionClaimed: Boolean(data.keyword_mission_claimed),
        paybackSummary: data.payback_summary ?? null,
      };
    } catch {
      return {
        ok: false,
        authenticated: false,
        sessionToken: null,
        reason: "error",
        message: "토스 로그인 처리 중 오류가 발생했어요.",
      };
    } finally {
      tossLoginPromise = null;
    }
  })();

  return tossLoginPromise;
}

/**
 * 토스 로그인 연결을 해제합니다. 백엔드 `/api/toss/unlink` 호출(best-effort) 후
 * 로컬에 저장된 세션 토큰을 항상 삭제합니다.
 */
export async function disconnectTossLogin(
  sessionToken?: string | null
): Promise<TossDisconnectResult> {
  if (typeof window === "undefined") {
    return { ok: false, unlinkedOnServer: false };
  }
  const token = (sessionToken ?? getStoredTossSessionToken() ?? "").trim();
  let unlinkedOnServer = false;

  try {
    if (token && isTossMiniAppEnv()) {
      const { apiUrl } = await import("./utils");
      const res = await fetch(apiUrl("/api/toss/unlink"), {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Toss-Session": token,
        },
        body: JSON.stringify({}),
      });
      unlinkedOnServer = res.ok;
    }
  } catch {
    unlinkedOnServer = false;
  } finally {
    clearTossSessionToken();
  }

  return {
    ok: true,
    unlinkedOnServer,
    message: "토스 로그인 연결을 해제했어요.",
  };
}

/**
 * 토스 로그인 세션 기준 사용자 상태 및 미션 참여 여부를 조회합니다.
 */
export async function fetchTossMe(
  sessionToken?: string | null
): Promise<TossMeResponse | null> {
  if (typeof window === "undefined" || !isTossMiniAppEnv()) return null;
  const token = (sessionToken ?? getStoredTossSessionToken() ?? "").trim();
  if (!token) return null;

  try {
    const { apiUrl } = await import("./utils");
    const res = await fetch(apiUrl("/api/toss/me"), {
      method: "GET",
      headers: { "X-Toss-Session": token },
    });
    if (res.status === 401) {
      clearTossSessionToken();
      return null;
    }
    if (!res.ok) return null;
    const data = (await res.json()) as TossMeResponse;
    if (!data || data.authenticated === false) {
      clearTossSessionToken();
      return null;
    }
    return data;
  } catch {
    return null;
  }
}

/**
 * 토스 미니앱 전용 첫 키워드 알림 등록(5원 리워드) API를 호출합니다.
 */
export async function claimTossKeywordMission(
  keyword: string,
  sessionToken?: string | null
): Promise<TossKeywordMissionResponse | null> {
  const cleanKeyword = keyword.trim();
  if (!cleanKeyword || typeof window === "undefined" || !isTossMiniAppEnv()) {
    return null;
  }
  const token = (sessionToken ?? getStoredTossSessionToken() ?? "").trim();
  if (!token) return null;

  try {
    const { apiUrl, getOrCreateWebDeviceUuid } = await import("./utils");
    const res = await fetch(apiUrl("/api/toss/missions/keyword-alert"), {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Toss-Session": token,
      },
      body: JSON.stringify({
        keyword: cleanKeyword,
        device_uuid: getOrCreateWebDeviceUuid(),
      }),
    });

    if (res.status === 401) {
      clearTossSessionToken();
      return null;
    }

    let data: TossKeywordMissionResponse | null = null;
    try {
      data = (await res.json()) as TossKeywordMissionResponse;
    } catch {
      data = null;
    }

    if (!res.ok) {
      return {
        ok: false,
        keyword: cleanKeyword,
        rewarded: false,
        reward_status: "failed",
        amount_krw: 0,
        message: extractApiErrorMessage(
          data,
          "키워드 알림 등록에 실패했어요. 잠시 후 다시 시도해 주세요."
        ),
      };
    }

    return (
      data ?? {
        ok: true,
        keyword: cleanKeyword,
        rewarded: false,
        reward_status: "pending",
        amount_krw: 5,
      }
    );
  } catch {
    return null;
  }
}

/**
 * 토스쇼핑 URL에 대한 제휴 아웃바운드(ShareLink) 추적 링크를 생성합니다.
 */
export async function createTossPaybackLink(
  url: string,
  dealId?: number | null,
  sessionToken?: string | null
): Promise<TossPaybackLinkResponse | null> {
  const cleanUrl = url.trim();
  if (!cleanUrl || typeof window === "undefined" || !isTossMiniAppEnv()) {
    return null;
  }
  const token = (sessionToken ?? getStoredTossSessionToken() ?? "").trim();
  if (!token) return null;

  try {
    const { apiUrl } = await import("./utils");
    const res = await fetch(apiUrl("/api/toss/payback/link"), {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Toss-Session": token,
      },
      body: JSON.stringify({
        url: cleanUrl,
        deal_id: dealId ?? null,
      }),
    });

    if (res.status === 401) {
      clearTossSessionToken();
      return null;
    }

    let data: TossPaybackLinkResponse | null = null;
    try {
      data = (await res.json()) as TossPaybackLinkResponse;
    } catch {
      data = null;
    }

    if (!res.ok) {
      return {
        ok: false,
        tracking_url: "",
        min_order_krw: 10000,
        reward_krw: 0,
        message: extractApiErrorMessage(
          data,
          "상품 링크를 열지 못했어요. 링크 주소를 다시 확인해 주세요."
        ),
      };
    }

    return data;
  } catch {
    return null;
  }
}

/**
 * 토스쇼핑 특가 핫딜 목록을 조회합니다.
 */
export async function fetchTossPaybackDeals(
  limit = 20
): Promise<TossPaybackDealsResponse | null> {
  if (typeof window === "undefined" || !isTossMiniAppEnv()) return null;
  try {
    const { apiUrl } = await import("./utils");
    const safeLimit = Math.min(50, Math.max(1, Math.floor(limit)));
    const res = await fetch(
      apiUrl(`/api/toss/payback/deals?limit=${encodeURIComponent(String(safeLimit))}`),
      { method: "GET" }
    );
    if (!res.ok) return null;
    return (await res.json()) as TossPaybackDealsResponse;
  } catch {
    return null;
  }
}
