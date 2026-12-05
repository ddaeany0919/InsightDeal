import React from "react";
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Home from "@/app/page";
import NotificationSettingsPage from "@/app/settings/notifications/page";
import TermsPage from "@/app/terms/page";
import PrivacyPage from "@/app/privacy/page";
import HeaderMoreMenu from "@/app/components/HeaderMoreMenu";
import {
  formatDisplayShippingFee,
  getProxyImageUrl,
} from "@/app/lib/utils";
import {
  checkTossLoginIntegrated,
  clearTossSessionToken,
  disconnectTossLogin,
  fetchTossMe,
  getStoredTossSessionToken,
  isValidTossShoppingUrl,
  requestTossAppLogin,
  resetTossAdsInitState,
  resetTossInterstitialState,
  resetTossPushHelpersForTest,
} from "@/app/lib/tossBridge";

const sdkMocks = vi.hoisted(() => ({
  includeTossAuthLogin: true,
  includeAppLogin: true,
  tossAuthLogin: vi.fn(),
  appLogin: vi.fn(),
  tossAuthIsIntegrated: vi.fn(),
  openURL: vi.fn(() => Promise.resolve()),
  requestAgreement: vi.fn(),
  getAnonymousKey: vi.fn(),
  analyticsClick: vi.fn(() => Promise.resolve()),
  analyticsScreen: vi.fn(() => Promise.resolve()),
  reviewRequest: vi.fn(() => Promise.resolve()),
}));

vi.mock("@apps-in-toss/web-framework", () => {
  const baseModule = {
    get appLogin() {
      return sdkMocks.includeAppLogin ? sdkMocks.appLogin : undefined;
    },
    get TossAuth() {
      return {
        ...(sdkMocks.includeTossAuthLogin
          ? { login: sdkMocks.tossAuthLogin }
          : {}),
        isIntegrated: Object.assign(sdkMocks.tossAuthIsIntegrated, {
          isSupported: () => true,
        }),
      };
    },
    Device: {
      openURL: sdkMocks.openURL,
    },
    User: {
      getAnonymousKey: Object.assign(sdkMocks.getAnonymousKey, {
        isSupported: () => true,
      }),
    },
    Notification: {
      requestAgreement: Object.assign(sdkMocks.requestAgreement, {
        isSupported: () => true,
      }),
    },
    Analytics: {
      click: sdkMocks.analyticsClick,
      screen: sdkMocks.analyticsScreen,
    },
    Review: {
      request: Object.assign(sdkMocks.reviewRequest, {
        isSupported: () => false,
      }),
    },
    TossAds: {
      initialize: Object.assign(vi.fn(), { isSupported: () => false }),
      attachBanner: Object.assign(vi.fn(() => ({ destroy: vi.fn() })), {
        isSupported: () => false,
      }),
    },
  };
  return baseModule;
});

vi.mock("next/link", () => ({
  default: ({
    href,
    children,
    prefetch,
    ...rest
  }: React.AnchorHTMLAttributes<HTMLAnchorElement> & {
    href: string;
    prefetch?: boolean;
  }) => (
    <a
      href={href}
      data-prefetch={prefetch !== undefined ? String(prefetch) : undefined}
      {...rest}
    >
      {children}
    </a>
  ),
}));

const ORIGINAL_USER_AGENT = navigator.userAgent;

function installTossHost(): void {
  Object.defineProperty(window, "__appsInTossConstants", {
    configurable: true,
    writable: true,
    value: { appName: "insightdeal" },
  });
}

function clearTossHost(): void {
  delete (window as unknown as { __appsInTossConstants?: unknown })
    .__appsInTossConstants;
  delete (window as unknown as { __appsInToss?: unknown }).__appsInToss;
}

interface MockFetchOptions {
  keywordMissionClaimed?: boolean;
  claims?: Array<{
    id: number;
    claim_type: string;
    amount_krw: number;
    status: string;
    order_amount_krw?: number | null;
    created_at?: string | null;
    paid_at?: string | null;
  }>;
}

function installHomeAndTossFetchMock(options: MockFetchOptions = {}) {
  let claimed = Boolean(options.keywordMissionClaimed);
  const claims = options.claims ? [...options.claims] : [];

  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const url =
      typeof input === "string"
        ? input
        : input instanceof URL
          ? input.toString()
          : input.url;
    const method = (init?.method || "GET").toUpperCase();
    const headers = new Headers(init?.headers);

    if (url.includes("/api/toss/auth/login") && method === "POST") {
      return new Response(
        JSON.stringify({
          authenticated: true,
          user_key_masked: "user_***123",
          session_token: "toss_sess_token_abc",
          keyword_mission_claimed: claimed,
          payback_summary: { pending_count: 1, paid_total_krw: 300 },
        }),
        { status: 200 }
      );
    }

    if (url.includes("/api/toss/me") && method === "GET") {
      expect(headers.get("X-Toss-Session")).toBeTruthy();
      return new Response(
        JSON.stringify({
          authenticated: true,
          keyword_mission_claimed: claimed,
          keyword_mission_reward_krw: 5,
          payback_min_order_krw: 10000,
          payback_reward_krw: 300,
          pending_count: claims.filter((c) => c.status === "pending").length,
          paid_total_krw: claims
            .filter((c) => c.status === "paid")
            .reduce((acc, c) => acc + c.amount_krw, 0),
          claims,
        }),
        { status: 200 }
      );
    }

    if (url.includes("/api/toss/missions/keyword-alert") && method === "POST") {
      const body = JSON.parse(String(init?.body || "{}")) as {
        keyword?: string;
        device_uuid?: string;
      };
      claimed = true;
      claims.unshift({
        id: 501,
        claim_type: "keyword_mission",
        amount_krw: 5,
        status: "paid",
        order_amount_krw: null,
        created_at: "2026-12-03T03:00:00Z",
        paid_at: "2026-12-03T03:00:05Z",
      });
      return new Response(
        JSON.stringify({
          ok: true,
          keyword: body.keyword || "생수",
          rewarded: true,
          reward_status: "paid",
          amount_krw: 5,
          message: "5원 지급 완료",
        }),
        { status: 200 }
      );
    }

    if (url.includes("/api/toss/payback/link") && method === "POST") {
      const body = JSON.parse(String(init?.body || "{}")) as {
        url?: string;
        deal_id?: number | null;
      };
      return new Response(
        JSON.stringify({
          ok: true,
          tracking_url: `https://toss.shopping/track?ref=ref_999&target=${encodeURIComponent(body.url || "")}`,
          partner_ref_id: "ref_999",
          min_order_krw: 10000,
          reward_krw: 300,
        }),
        { status: 200 }
      );
    }

    if (url.includes("/api/toss/payback/deals")) {
      return new Response(
        JSON.stringify({
          deals: [
            {
              id: 8801,
              title: "[토스쇼핑] 삼다수 2L 24병",
              price: 14900,
              currency: "KRW",
              shop_name: "토스쇼핑",
              image_url: "https://cdn.example.com/water.jpg",
              ecommerce_url: "https://toss.shopping/products/8801",
            },
            {
              id: 8802,
              title: "[토스쇼핑] 햇반 210g 24입",
              price: 21900,
              currency: "KRW",
              shop_name: "토스쇼핑",
              image_url: null,
              ecommerce_link: "https://service.toss.im/shopping-discovery/item/8802",
              post_link: "https://toss.shopping/products/8802",
            },
          ],
          min_order_krw: 10000,
          reward_krw: 300,
        }),
        { status: 200 }
      );
    }

    if (url.includes("/api/toss/unlink") && method === "POST") {
      return new Response(
        JSON.stringify({ ok: true, unlinked: true }),
        { status: 200 }
      );
    }

    if (url.includes("/api/push/device")) {
      return new Response(
        JSON.stringify({
          status: "ok",
          device_uuid: "web_toss_v12_uuid",
          device_token: "tok_toss_v12_token",
        }),
        { status: 200 }
      );
    }
    if (url.includes("/api/push/keywords")) {
      return new Response(
        JSON.stringify({ keywords: [], detailed_keywords: [] }),
        { status: 200 }
      );
    }
    if (url.includes("/api/meta/categories")) {
      return new Response(JSON.stringify({ categories: [] }), { status: 200 });
    }
    if (url.includes("/api/community/popular-keywords")) {
      return new Response(
        JSON.stringify({ keywords: [], rankings: [], updated_at: "" }),
        { status: 200 }
      );
    }
    if (
      url.includes("/api/users/notifications") ||
      url.includes("/api/wishlist/")
    ) {
      return new Response(JSON.stringify([]), { status: 200 });
    }
    if (url.includes("/api/community/hot-deals")) {
      return new Response(
        JSON.stringify({
          deals: [
            {
              id: 1001,
              title: "[쿠팡] 테스트 핫딜 상품",
              price: 12900,
              currency: "KRW",
              site_name: "뽐뿌",
              shop_name: "쿠팡",
              post_url: "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=1001",
              ecommerce_url: "https://www.coupang.com/vp/products/1001",
              image_url: "https://cdn.example.com/1001.jpg",
              category: "생활용품",
              honey_score: 120,
              is_closed: false,
            },
          ],
          has_more: false,
          next_cursor: null,
        }),
        { status: 200 }
      );
    }

    return new Response(JSON.stringify({ ok: true }), { status: 200 });
  });
}

describe("토스 미니앱 v12 로그인 · 5원 키워드 미션 · 토스쇼핑 특가 탭 · 정적 약관", () => {
  beforeEach(() => {
    clearTossHost();
    clearTossSessionToken();
    localStorage.clear();
    sessionStorage.clear();
    resetTossAdsInitState();
    resetTossInterstitialState();
    resetTossPushHelpersForTest();
    sdkMocks.includeTossAuthLogin = true;
    sdkMocks.includeAppLogin = true;
    sdkMocks.tossAuthLogin.mockReset();
    sdkMocks.tossAuthLogin.mockResolvedValue({
      authorizationCode: "auth_code_xyz",
      referrer: "DEFAULT",
    });
    sdkMocks.appLogin.mockReset();
    sdkMocks.appLogin.mockResolvedValue({
      authorizationCode: "auth_code_legacy",
      referrer: "DEFAULT",
    });
    sdkMocks.tossAuthIsIntegrated.mockReset();
    sdkMocks.tossAuthIsIntegrated.mockResolvedValue(false);
    sdkMocks.openURL.mockClear();
    sdkMocks.requestAgreement.mockReset();
    sdkMocks.requestAgreement.mockImplementation(({ onEvent }) => {
      onEvent({ type: "newAgreement" });
      return vi.fn();
    });
    sdkMocks.getAnonymousKey.mockReset();
    sdkMocks.getAnonymousKey.mockResolvedValue({
      type: "HASH",
      hash: "anon_hash_v12",
    });
  });

  afterEach(() => {
    clearTossHost();
    clearTossSessionToken();
    vi.unstubAllEnvs();
    Object.defineProperty(window.navigator, "userAgent", {
      configurable: true,
      value: ORIGINAL_USER_AGENT,
    });
    vi.restoreAllMocks();
    try {
      window.history.replaceState(null, "", "/");
    } catch {}
  });

  it("일반 웹(isTossMiniApp=false)에서는 토스 미션 카드·토스쇼핑 특가 탭을 숨기고 requestTossAppLogin은 예외 없이 실패한다", async () => {
    const fetchSpy = installHomeAndTossFetchMock();
    render(<Home />);

    await waitFor(() => {
      expect(screen.getByText(/테스트 핫딜 상품/)).toBeInTheDocument();
    });

    expect(screen.queryByTestId("toss-keyword-mission-card")).toBeNull();
    expect(screen.queryByRole("tab", { name: /토스쇼핑 특가/ })).toBeNull();
    expect(screen.queryByRole("tab", { name: /토스쇼핑 300원/ })).toBeNull();
    expect(screen.queryByTestId("toss-shopping-payback-tab")).toBeNull();

    const calledUrls = fetchSpy.mock.calls.map(([input]) => String(input));
    expect(calledUrls.some((u) => u.includes("/api/toss/"))).toBe(false);

    const loginRes = await requestTossAppLogin();
    expect(loginRes.ok).toBe(false);
    expect(loginRes.reason).toBe("unsupported");
    expect(sdkMocks.tossAuthLogin).not.toHaveBeenCalled();
    expect(sdkMocks.appLogin).not.toHaveBeenCalled();
  });

  it("토스 환경이어도 SDK TossAuth.login·appLogin이 모두 없으면 예외 없이 안전하게 실패한다", async () => {
    installTossHost();
    sdkMocks.includeTossAuthLogin = false;
    sdkMocks.includeAppLogin = false;

    const loginRes = await requestTossAppLogin();
    expect(loginRes.ok).toBe(false);
    expect(loginRes.authenticated).toBe(false);
    expect(loginRes.reason).toBe("unsupported");
    expect(getStoredTossSessionToken()).toBeNull();
  });

  it("requestTossAppLogin은 TossAuth.login을 우선 호출하고 미지원 시 구형 appLogin으로 폴백하며, disconnectTossLogin은 /api/toss/unlink 후 토큰을 정리한다", async () => {
    installTossHost();
    const fetchSpy = installHomeAndTossFetchMock();

    // 1. TossAuth.login 우선 호출 (appLogin 미호출)
    const primaryRes = await requestTossAppLogin();
    expect(primaryRes.ok).toBe(true);
    expect(sdkMocks.tossAuthLogin).toHaveBeenCalledTimes(1);
    expect(sdkMocks.appLogin).not.toHaveBeenCalled();
    expect(getStoredTossSessionToken()).toBe("toss_sess_token_abc");

    // 2. isIntegrated 안전 조회 (자동 로그인 강제 금지)
    sdkMocks.tossAuthIsIntegrated.mockResolvedValueOnce(true);
    await expect(checkTossLoginIntegrated()).resolves.toBe(true);
    expect(sdkMocks.tossAuthLogin).toHaveBeenCalledTimes(1);

    // 3. disconnectTossLogin: POST /api/toss/unlink + X-Toss-Session 후 로컬 토큰 삭제
    const disconnectRes = await disconnectTossLogin();
    expect(disconnectRes.ok).toBe(true);
    expect(disconnectRes.unlinkedOnServer).toBe(true);
    expect(getStoredTossSessionToken()).toBeNull();

    const unlinkCall = fetchSpy.mock.calls.find(([u]) =>
      String(u).includes("/api/toss/unlink")
    );
    expect(unlinkCall).toBeTruthy();
    expect(new Headers(unlinkCall?.[1]?.headers).get("X-Toss-Session")).toBe(
      "toss_sess_token_abc"
    );

    // 4. TossAuth.login이 없는 환경에서는 appLogin으로 안전 폴백
    sdkMocks.includeTossAuthLogin = false;
    sdkMocks.includeAppLogin = true;
    const fallbackRes = await requestTossAppLogin();
    expect(fallbackRes.ok).toBe(true);
    expect(sdkMocks.appLogin).toHaveBeenCalledTimes(1);
    expect(getStoredTossSessionToken()).toBe("toss_sess_token_abc");

    // 5. fetchTossMe 401 응답 시 저장된 만료 토큰 자동 정리
    fetchSpy.mockImplementationOnce(
      async () => new Response(JSON.stringify({ detail: "expired" }), { status: 401 })
    );
    await expect(fetchTossMe()).resolves.toBeNull();
    expect(getStoredTossSessionToken()).toBeNull();
  });

  it("HeaderMoreMenu의 토스 로그인 연결/해제 항목은 isTossMiniApp=true에서만 노출되고 일반 웹에서는 완전히 격리된다", () => {
    const onTossLogin = vi.fn();
    const onTossLogout = vi.fn();

    const { rerender } = render(
      <HeaderMoreMenu
        isTossMiniApp={false}
        isTossLoggedIn={false}
        onTossLogin={onTossLogin}
        onTossLogout={onTossLogout}
        onOpenSyncModal={vi.fn()}
        onInstallApp={vi.fn()}
      />
    );

    fireEvent.click(screen.getByRole("button", { name: "더보기 메뉴" }));
    expect(screen.queryByRole("button", { name: /토스 로그인/ })).toBeNull();

    rerender(
      <HeaderMoreMenu
        isTossMiniApp={true}
        isTossLoggedIn={false}
        onTossLogin={onTossLogin}
        onTossLogout={onTossLogout}
        onOpenSyncModal={vi.fn()}
        onInstallApp={vi.fn()}
      />
    );
    const loginBtn = screen.getByRole("button", { name: "토스 로그인 연결" });
    fireEvent.click(loginBtn);
    expect(onTossLogin).toHaveBeenCalledTimes(1);

    rerender(
      <HeaderMoreMenu
        isTossMiniApp={true}
        isTossLoggedIn={true}
        onTossLogin={onTossLogin}
        onTossLogout={onTossLogout}
        onOpenSyncModal={vi.fn()}
        onInstallApp={vi.fn()}
      />
    );
    fireEvent.click(screen.getByRole("button", { name: "더보기 메뉴" }));
    const logoutBtn = screen.getByRole("button", {
      name: "토스 로그인 연결됨 · 해제",
    });
    fireEvent.click(logoutBtn);
    expect(onTossLogout).toHaveBeenCalledTimes(1);
  });

  it("토스 미니앱(isTossMiniApp=true)에서 1탭 칩 클릭 시 토스 로그인·푸시 동의·5원 미션 적립 후 카드를 숨긴다", async () => {
    installTossHost();
    vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "true");
    const fetchSpy = installHomeAndTossFetchMock();

    render(<Home />);

    const card = await screen.findByTestId("toss-keyword-mission-card");
    expect(card).toHaveTextContent("관심 키워드 등록하고 5원 받기");
    expect(card).toHaveTextContent("최저가가 올라오면 토스 알림으로 알려드려요");
    expect(card).not.toHaveTextContent("🔔");
    expect(card).not.toHaveTextContent("첫 알림 이벤트");

    for (const chip of ["생수", "햇반", "화장지", "커피", "치킨", "영양제"]) {
      const chipEl = screen.getByTestId(`toss-mission-chip-${chip}`);
      expect(chipEl).toBeInTheDocument();
      expect(chipEl).toHaveTextContent(chip);
      expect(chipEl).not.toHaveTextContent("+5원");
    }

    // + 직접 입력 토글 동작 확인
    fireEvent.click(screen.getByTestId("toss-mission-custom-toggle"));
    expect(screen.getByTestId("toss-mission-custom-form")).toBeInTheDocument();

    // 마운트 시 자동 로그인(강제 로그인) 호출 금지 검증
    expect(sdkMocks.tossAuthLogin).not.toHaveBeenCalled();
    expect(sdkMocks.appLogin).not.toHaveBeenCalled();

    // '생수' 칩 원탭 (미로그인 상태) -> 즉시 로그인 호출하지 않고 서비스 소개 인트로 모달을 먼저 노출
    fireEvent.click(screen.getByTestId("toss-mission-chip-생수"));
    const introModal = await screen.findByTestId("toss-login-intro-modal");
    expect(introModal).toHaveTextContent("얼만데 — 실시간 핫딜·최저가 알림");
    expect(introModal).toHaveTextContent("생수");
    expect(sdkMocks.tossAuthLogin).not.toHaveBeenCalled();
    expect(sdkMocks.appLogin).not.toHaveBeenCalled();

    // '로그인 없이 둘러보기' 선택 시 로그인 없이 닫히며 탐색 유지
    fireEvent.click(screen.getByTestId("toss-intro-dismiss"));
    expect(screen.queryByTestId("toss-login-intro-modal")).toBeNull();
    expect(sdkMocks.tossAuthLogin).not.toHaveBeenCalled();

    // 다시 '생수' 선택 후 인트로 모달에서 '토스로 로그인하고 계속하기' 확인 시 실제 로그인·푸시동의·5원 미션 실행
    fireEvent.click(screen.getByTestId("toss-mission-chip-생수"));
    await screen.findByTestId("toss-login-intro-modal");
    await act(async () => {
      fireEvent.click(screen.getByTestId("toss-intro-login-confirm"));
    });

    await waitFor(() => {
      expect(screen.queryByTestId("toss-keyword-mission-card")).toBeNull();
      expect(screen.getByTestId("toss-keyword-mission-completed-bar")).toHaveTextContent(
        "5원 적립 완료 · 관심 키워드 더 추가하기"
      );
    });

    expect(sdkMocks.tossAuthLogin).toHaveBeenCalledTimes(1);
    expect(sdkMocks.appLogin).not.toHaveBeenCalled();
    expect(sdkMocks.requestAgreement).toHaveBeenCalledTimes(1);
    expect(getStoredTossSessionToken()).toBe("toss_sess_token_abc");

    const callUrls = fetchSpy.mock.calls.map(([input]) => String(input));
    const anonSyncIdx = fetchSpy.mock.calls.findIndex(
      ([input, init]) =>
        String(input).includes("/api/push/device") &&
        String(init?.body || "").includes("anon_hash_v12")
    );
    const missionIdx = callUrls.findIndex((u) =>
      u.includes("/api/toss/missions/keyword-alert")
    );
    expect(anonSyncIdx).toBeGreaterThanOrEqual(0);
    expect(missionIdx).toBeGreaterThan(anonSyncIdx);

    const missionCall = fetchSpy.mock.calls.find(([input]) =>
      String(input).includes("/api/toss/missions/keyword-alert")
    );
    expect(missionCall).toBeTruthy();
    const missionInit = missionCall?.[1];
    expect(new Headers(missionInit?.headers).get("X-Toss-Session")).toBe(
      "toss_sess_token_abc"
    );
    expect(JSON.parse(String(missionInit?.body || "{}"))).toMatchObject({
      keyword: "생수",
    });

    expect(screen.getByText(/'생수' 키워드 알림 등록 완료!/)).toBeInTheDocument();
  });

  it("토스쇼핑 특가 탭에서 대가성 문구 없이 큐레이션 딜 목록, 이미지 폴백 및 ShareLink 아웃바운드 오픈을 렌더링한다", async () => {
    installTossHost();
    vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "true");
    localStorage.setItem("insightdeal_toss_session_token", "existing_sess_token");

    const fetchSpy = installHomeAndTossFetchMock({
      keywordMissionClaimed: true,
    });

    expect(isValidTossShoppingUrl("https://toss.shopping/products/123")).toBe(true);
    expect(
      isValidTossShoppingUrl(
        "https://service.toss.im/shopping-discovery/item?id=1"
      )
    ).toBe(true);
    expect(isValidTossShoppingUrl("https://toss.shopping.evil.com/p/1")).toBe(
      false
    );
    expect(isValidTossShoppingUrl("http://toss.shopping/products/123")).toBe(
      false
    );

    render(<Home />);

    // 이미 미션 완료(keyword_mission_claimed=true) 상태에서는 미션 카드가 숨겨지고 초슬림 1줄 키워드 추가 바만 표시됨
    await waitFor(() => {
      expect(screen.queryByTestId("toss-keyword-mission-card")).toBeNull();
      const completedBar = screen.getByTestId("toss-keyword-mission-completed-bar");
      expect(completedBar).toHaveTextContent("5원 적립 완료 · 관심 키워드 더 추가하기");
      expect(completedBar).toHaveAttribute("href", "/settings/notifications");
    });

    const shoppingTabBtn = screen.getByRole("tab", { name: /토스쇼핑 특가/ });
    expect(screen.queryByRole("tab", { name: /300원/ })).toBeNull();
    fireEvent.click(shoppingTabBtn);

    const shoppingView = await screen.findByTestId("toss-shopping-payback-tab");
    expect(shoppingView).toHaveTextContent("토스쇼핑 특가");
    expect(shoppingView).toHaveTextContent("실시간 토스쇼핑 특가 모음");
    expect(shoppingView).toHaveTextContent("실시간 특가 상품");
    expect(shoppingView).not.toHaveTextContent("300원");
    expect(shoppingView).not.toHaveTextContent("페이백");
    expect(shoppingView).not.toHaveTextContent("구매 리워드");
    expect(shoppingView).not.toHaveTextContent("캐시백");
    expect(shoppingView).not.toHaveTextContent("리워드 지급");
    expect(shoppingView).not.toHaveTextContent("적립");
    expect(shoppingView).not.toHaveTextContent("🔔");
    expect(shoppingView).not.toHaveTextContent("첫 알림 이벤트");
    expect(shoppingView).not.toHaveTextContent("1만원↑ +300원");

    // 딜 목록 렌더링 및 300원 적립 문구 미노출 확인
    await waitFor(() => {
      expect(screen.getByText("[토스쇼핑] 삼다수 2L 24병")).toBeInTheDocument();
      expect(screen.getByText("[토스쇼핑] 햇반 210g 24입")).toBeInTheDocument();
      expect(screen.queryByText(/300원/)).toBeNull();
    });

    // 딜 썸네일: referrerPolicy="no-referrer" 및 이미지 없을 때 BrandImagePlaceholder 확인
    const dealsList = screen.getByTestId("toss-payback-deals-list");
    const firstThumb = dealsList.querySelector("img.toss-payback-deal-thumb") as HTMLImageElement | null;
    expect(firstThumb).not.toBeNull();
    expect(firstThumb).toHaveAttribute("referrerpolicy", "no-referrer");
    expect(firstThumb).toHaveAttribute("loading", "lazy");
    expect(firstThumb).toHaveAttribute("decoding", "async");
    expect(firstThumb?.getAttribute("src")).toBe("https://cdn.example.com/water.jpg");

    // 8802는 image_url이 null이므로 즉시 BrandImagePlaceholder(토스쇼핑) 표시
    expect(dealsList.querySelectorAll('[data-brand="토스쇼핑"]')).toHaveLength(1);

    // 8801 썸네일 1차 로드 실패 시 /api/proxy-image 폴백 → 2차 실패 시 BrandImagePlaceholder 전환
    fireEvent.error(firstThumb!);
    expect(firstThumb?.getAttribute("src")).toContain("/api/proxy-image?url=");
    expect(firstThumb?.dataset.fallbackTried).toBe("1");

    fireEvent.error(firstThumb!);
    await waitFor(() => {
      expect(dealsList.querySelector("img.toss-payback-deal-thumb")).toBeNull();
      expect(dealsList.querySelectorAll('[data-brand="토스쇼핑"]')).toHaveLength(2);
    });

    // 딜 구매 버튼 클릭 시 ShareLink 아웃바운드(/api/toss/payback/link) 호출 + Device.openURL 오픈 + 클릭 로깅
    // (ecommerce_url 및 ecommerce_link/post_link 양쪽 호환 검증)
    const buyButtons = screen.getAllByRole("button", { name: "구매하기" });
    await act(async () => {
      fireEvent.click(buyButtons[0]);
    });
    await waitFor(() => {
      expect(sdkMocks.openURL).toHaveBeenCalledWith(
        expect.stringContaining("https://toss.shopping/track?ref=ref_999")
      );
    });
    expect(sdkMocks.analyticsClick).toHaveBeenCalledWith(
      expect.objectContaining({
        log_name: "toss_shopping_payback_outbound",
      })
    );
    sdkMocks.openURL.mockClear();

    await act(async () => {
      fireEvent.click(buyButtons[1]);
    });
    await waitFor(() => {
      expect(sdkMocks.openURL).toHaveBeenCalledWith(
        expect.stringContaining(
          encodeURIComponent("https://service.toss.im/shopping-discovery/item/8802")
        )
      );
    });
    const shareLinkCalls = fetchSpy.mock.calls.filter(([u]) =>
      String(u).includes("/api/toss/payback/link")
    );
    expect(shareLinkCalls).toHaveLength(2);
    // 이미 유효한 세션이 있으므로 로그인 SDK는 호출되지 않아야 함
    expect(sdkMocks.tossAuthLogin).not.toHaveBeenCalled();
    expect(sdkMocks.appLogin).not.toHaveBeenCalled();
  });

  it("정적 /terms 및 /privacy 페이지가 운영자 꼼태상점 및 GCP us-central1 국외 이전 고지를 포함하고 폐기된 300원 페이백 문구를 노출하지 않는다", () => {
    const termsView = render(<TermsPage />);
    expect(screen.getByRole("heading", { name: "얼만데 서비스 이용약관" })).toBeInTheDocument();
    expect(screen.getAllByText(/꼼태상점/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/300원/)).toBeNull();
    expect(screen.queryByText(/페이백/)).toBeNull();
    termsView.unmount();

    const privacyView = render(<PrivacyPage />);
    expect(screen.getByRole("heading", { name: "개인정보 처리방침" })).toBeInTheDocument();
    expect(screen.getByText(/GCP us-central1 리전/)).toBeInTheDocument();
    expect(screen.getAllByText(/국외 이전/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/꼼태상점/).length).toBeGreaterThan(0);
    expect(screen.queryByText(/300원/)).toBeNull();
    expect(screen.queryByText(/페이백/)).toBeNull();
    privacyView.unmount();
  });

  it("bbasak.com 썸네일은 백엔드 이미지 프록시로 직행하고 '정보 없음'/'확인 필요' 배송비 문자열은 숨긴다", async () => {
    installTossHost();
    vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "true");
    localStorage.setItem("insightdeal_toss_session_token", "existing_sess_token");
    expect(
      getProxyImageUrl("https://bbasak.com/data_new/file/bbasak1/sample.jpg")
    ).toContain("/api/proxy-image?url=https%3A%2F%2Fbbasak.com");
    expect(formatDisplayShippingFee("정보 없음")).toBeNull();
    expect(formatDisplayShippingFee("확인 필요")).toBeNull();
    expect(formatDisplayShippingFee("무료배송")).toBe("무료배송");

    installHomeAndTossFetchMock({ keywordMissionClaimed: true });
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof Request ? input.url : String(input);
      if (url.includes("/api/toss/me")) {
        return new Response(
          JSON.stringify({
            authenticated: true,
            keyword_mission_claimed: true,
            keyword_mission_reward_krw: 5,
            payback_min_order_krw: 10000,
            payback_reward_krw: 300,
            pending_count: 0,
            paid_total_krw: 0,
            claims: [],
          }),
          { status: 200 }
        );
      }
      if (url.includes("/api/toss/payback/deals")) {
        return new Response(
          JSON.stringify({
            deals: [
              {
                id: 9901,
                title: "[빠삭] 애슐리 볶음밥 3종 세트",
                price: 21800,
                currency: "KRW",
                shop_name: "지마켓",
                shipping_fee: "정보 없음",
                image_url: "https://bbasak.com/data_new/file/bbasak1/9901.jpg",
                ecommerce_url: "https://item.gmarket.co.kr/Item?goodscode=9901",
              },
              {
                id: 9902,
                title: "[빠삭] 삼다수 2L",
                price: 12000,
                currency: "KRW",
                shop_name: "쿠팡",
                shipping_fee: "무료배송",
                image_url: "https://cdn.example.com/ok.jpg",
                ecommerce_url: "https://www.coupang.com/vp/products/9902",
              },
            ],
            min_order_krw: 10000,
            reward_krw: 300,
          }),
          { status: 200 }
        );
      }
      if (url.includes("/api/community/hot-deals") || url.includes("/api/deals")) {
        return new Response(JSON.stringify({ deals: [], total_count: 0, has_more: false }), { status: 200 });
      }
      if (url.includes("/api/user/sync")) {
        return new Response(JSON.stringify({ ok: true, wishlists: [], alerts: [] }), { status: 200 });
      }
      return new Response(JSON.stringify({ ok: true }), { status: 200 });
    });

    render(<Home />);
    const shoppingTabBtn = await screen.findByRole("tab", { name: /토스쇼핑 특가/ });
    fireEvent.click(shoppingTabBtn);

    const dealsList = await screen.findByTestId("toss-payback-deals-list");
    await waitFor(() => {
      expect(screen.getByText("[빠삭] 애슐리 볶음밥 3종 세트")).toBeInTheDocument();
    });

    const imgs = dealsList.querySelectorAll("img.toss-payback-deal-thumb");
    expect(imgs).toHaveLength(2);
    expect(imgs[0].getAttribute("src")).toContain(
      "/api/proxy-image?url=https%3A%2F%2Fbbasak.com%2Fdata_new%2Ffile%2Fbbasak1%2F9901.jpg"
    );
    expect(dealsList).not.toHaveTextContent("정보 없음");
    expect(dealsList).toHaveTextContent("무료배송");
  });

  it("미로그인 상태에서 토스쇼핑 특가 구매하기 클릭 시 토스 로그인을 유도하지 않고 즉시 상품 링크를 연다", async () => {
    installTossHost();
    vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "true");
    clearTossSessionToken();

    const fetchSpy = installHomeAndTossFetchMock({ keywordMissionClaimed: false });
    render(<Home />);

    const shoppingTabBtn = await screen.findByRole("tab", { name: /토스쇼핑 특가/ });
    fireEvent.click(shoppingTabBtn);

    await waitFor(() => {
      expect(screen.getByText("[토스쇼핑] 삼다수 2L 24병")).toBeInTheDocument();
    });

    const buyButtons = screen.getAllByRole("button", { name: "구매하기" });
    await act(async () => {
      fireEvent.click(buyButtons[0]);
    });

    await waitFor(() => {
      expect(sdkMocks.openURL).toHaveBeenCalledWith(
        "https://toss.shopping/products/8801"
      );
    });
    expect(sdkMocks.tossAuthLogin).not.toHaveBeenCalled();
    expect(sdkMocks.appLogin).not.toHaveBeenCalled();
    expect(screen.queryByTestId("toss-login-intro-modal")).toBeNull();
    const shareLinkCalls = fetchSpy.mock.calls.filter(([u]) =>
      String(u).includes("/api/toss/payback/link")
    );
    expect(shareLinkCalls).toHaveLength(0);
  });

  it("더보기 메뉴의 토스 로그인 연결 클릭 시 인트로 페이지를 먼저 표시하고 확인 후에만 로그인을 호출한다", async () => {
    installTossHost();
    vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "true");
    clearTossSessionToken();
    installHomeAndTossFetchMock({ keywordMissionClaimed: false });

    render(<Home />);
    await screen.findByTestId("toss-keyword-mission-card");

    fireEvent.click(screen.getByRole("button", { name: "더보기 메뉴" }));
    fireEvent.click(screen.getByRole("button", { name: "토스 로그인 연결" }));

    const introModal = await screen.findByTestId("toss-login-intro-modal");
    expect(introModal).toHaveTextContent("실시간 핫딜·최저가 알림");
    expect(sdkMocks.tossAuthLogin).not.toHaveBeenCalled();

    await act(async () => {
      fireEvent.click(screen.getByTestId("toss-intro-login-confirm"));
    });

    await waitFor(() => {
      expect(sdkMocks.tossAuthLogin).toHaveBeenCalledTimes(1);
    });
    expect(getStoredTossSessionToken()).toBe("toss_sess_token_abc");
  });

  it("알림·키워드 설정(/settings/notifications)의 토스 로그인 연결 버튼도 인트로 페이지를 먼저 표시한 뒤 확인 시에만 로그인을 호출한다", async () => {
    installTossHost();
    vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "true");
    clearTossSessionToken();
    installHomeAndTossFetchMock({ keywordMissionClaimed: false });

    render(<NotificationSettingsPage />);

    const connectBtn = await screen.findByRole("button", {
      name: "토스 로그인 연결",
    });
    fireEvent.click(connectBtn);

    const introModal = await screen.findByTestId("toss-login-intro-modal");
    expect(introModal).toHaveTextContent("얼만데 — 실시간 핫딜·최저가 알림");
    expect(sdkMocks.tossAuthLogin).not.toHaveBeenCalled();

    fireEvent.click(screen.getByTestId("toss-intro-dismiss"));
    expect(screen.queryByTestId("toss-login-intro-modal")).toBeNull();
    expect(sdkMocks.tossAuthLogin).not.toHaveBeenCalled();

    fireEvent.click(connectBtn);
    await screen.findByTestId("toss-login-intro-modal");
    await act(async () => {
      fireEvent.click(screen.getByTestId("toss-intro-login-confirm"));
    });

    await waitFor(() => {
      expect(sdkMocks.tossAuthLogin).toHaveBeenCalledTimes(1);
    });
    expect(getStoredTossSessionToken()).toBe("toss_sess_token_abc");
  });
});
