import React from "react";
import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import NotificationDrawer from "@/app/components/NotificationDrawer";
import Home from "@/app/page";
import NotificationSettingsPage from "@/app/settings/notifications/page";
import DealCard from "@/app/components/DealCard";
import DealDetailModal from "@/app/components/DealDetailModal";
import type { Deal } from "@/app/lib/types";
import {
  TOSS_DETAIL_BANNER_AD_GROUP_ID,
  TOSS_INTERSTITIAL_AD_GROUP_ID,
  TOSS_PUSH_TEMPLATE_CODE,
  getTossAnonymousKey,
  maybeShowTossInterstitialOnDetailClose,
  recordDealDetailViewAndPreload,
  requestTossPushAgreement,
  resetTossAdsInitState,
  resetTossInterstitialState,
  resetTossPushHelpersForTest,
  syncTossAnonymousKeyToBackend,
} from "@/app/lib/tossBridge";

const sdkMocks = vi.hoisted(() => ({
  loadSupported: true,
  showSupported: true,
  anonSupported: true,
  agreementSupported: true,
  throwOnIsSupported: false,
  loadFullScreenAd: vi.fn(),
  showFullScreenAd: vi.fn(),
  getAnonymousKey: vi.fn(),
  requestAgreement: vi.fn(),
  tossAuthLogin: vi.fn(),
  analyticsClick: vi.fn(() => Promise.resolve()),
  analyticsScreen: vi.fn(() => Promise.resolve()),
  ensureWebDeviceAuth: vi.fn(
    (async () => ({
      deviceUuid: "test-device-uuid-123",
      deviceToken: "v1.test-token",
    })) as (options?: { forceRefresh?: boolean }) => Promise<{
      deviceUuid: string;
      deviceToken: string;
    }>
  ),
  authFetch: vi.fn(
    (async () => ({
      ok: true,
      json: async () => ({ keywords: [], detailed_keywords: [] }),
    })) as (
      input?: unknown,
      init?: RequestInit
    ) => Promise<{ ok: boolean; json: () => Promise<Record<string, unknown>> }>
  ),
}));

vi.mock("@apps-in-toss/web-framework", () => ({
  loadFullScreenAd: Object.assign(sdkMocks.loadFullScreenAd, {
    isSupported: () => sdkMocks.loadSupported,
  }),
  showFullScreenAd: Object.assign(sdkMocks.showFullScreenAd, {
    isSupported: () => sdkMocks.showSupported,
  }),
  User: {
    getAnonymousKey: Object.assign(sdkMocks.getAnonymousKey, {
      isSupported: () => {
        if (sdkMocks.throwOnIsSupported) {
          throw new TypeError('Invalid version. Must be a string. Got type "undefined".');
        }
        return sdkMocks.anonSupported;
      },
    }),
  },
  Notification: {
    requestAgreement: Object.assign(sdkMocks.requestAgreement, {
      isSupported: () => {
        if (sdkMocks.throwOnIsSupported) {
          throw new TypeError('Invalid version. Must be a string. Got type "undefined".');
        }
        return sdkMocks.agreementSupported;
      },
    }),
  },
  TossAuth: {
    login: sdkMocks.tossAuthLogin,
  },
  Analytics: {
    click: sdkMocks.analyticsClick,
    screen: sdkMocks.analyticsScreen,
  },
  TossAds: {
    initialize: Object.assign(vi.fn(), { isSupported: () => true }),
    attachBanner: Object.assign(vi.fn(() => ({ destroy: vi.fn() })), {
      isSupported: () => true,
    }),
  },
}));

vi.mock("next/link", () => ({
  default: ({
    href,
    children,
    ...rest
  }: {
    href: string;
    children: React.ReactNode;
  }) => (
    <a href={href} {...rest}>
      {children}
    </a>
  ),
}));

vi.mock("@/app/lib/utils", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/app/lib/utils")>();
  return {
    ...actual,
    ensureWebDeviceAuth: ((...args: Parameters<typeof actual.ensureWebDeviceAuth>) =>
      sdkMocks.ensureWebDeviceAuth(...args)) as typeof actual.ensureWebDeviceAuth,
    authFetch: ((...args: Parameters<typeof actual.authFetch>) =>
      sdkMocks.authFetch(...args)) as typeof actual.authFetch,
  };
});

function installTossBridgeAndAdsHost(): void {
  Object.defineProperty(window, "__appsInTossConstants", {
    configurable: true,
    writable: true,
    value: { appName: "insightdeal" },
  });
  Object.defineProperty(window, "__appsInToss", {
    configurable: true,
    writable: true,
    value: {
      ads: {
        initialize: { isSupported: () => true },
        attachBanner: { isSupported: () => true },
      },
    },
  });
}

function clearTossHost(): void {
  delete (window as unknown as { __appsInTossConstants?: unknown }).__appsInTossConstants;
  delete (window as unknown as { __appsInToss?: unknown }).__appsInToss;
}

describe("토스 수익화 확장 · 소프트 전면형 · 무료 푸시(anonKey) · 웹 텔레그램 CTA", () => {
  beforeEach(() => {
    clearTossHost();
    localStorage.clear();
    sessionStorage.clear();
    resetTossAdsInitState();
    resetTossInterstitialState();
    resetTossPushHelpersForTest();

    sdkMocks.loadSupported = true;
    sdkMocks.showSupported = true;
    sdkMocks.anonSupported = true;
    sdkMocks.agreementSupported = true;
    sdkMocks.throwOnIsSupported = false;
    sdkMocks.loadFullScreenAd.mockReset();
    sdkMocks.showFullScreenAd.mockReset();
    sdkMocks.getAnonymousKey.mockReset();
    sdkMocks.requestAgreement.mockReset();
    sdkMocks.tossAuthLogin.mockReset();
    sdkMocks.analyticsClick.mockClear();
    sdkMocks.analyticsScreen.mockClear();
    sdkMocks.ensureWebDeviceAuth.mockClear();
    sdkMocks.authFetch.mockReset();
    sdkMocks.authFetch.mockResolvedValue({
      ok: true,
      json: async () => ({ keywords: [], detailed_keywords: [] }),
    });
  });

  afterEach(() => {
    vi.useRealTimers();
    clearTossHost();
    resetTossAdsInitState();
    resetTossInterstitialState();
    resetTossPushHelpersForTest();
  });

  it("콘솔 신규 광고 그룹 ID 및 푸시 템플릿 코드 상수가 정확히 매핑된다", () => {
    expect(TOSS_DETAIL_BANNER_AD_GROUP_ID).toBe("ait.v2.live.3599842d107c48bd");
    expect(TOSS_INTERSTITIAL_AD_GROUP_ID).toBe("ait.v2.live.ac45d5b23fb94fc7");
    expect(TOSS_PUSH_TEMPLATE_CODE).toBe("insightdeal-keyword-post-v2");
  });

  it("소프트 전면형 광고는 일반 웹에서 동작하지 않으며, 토스에서는 3회 탐색 후·10분 쿨다운·일 2회 상한을 지킨다", async () => {
    expect(maybeShowTossInterstitialOnDetailClose()).toBe(false);
    expect(sdkMocks.loadFullScreenAd).not.toHaveBeenCalled();

    vi.useFakeTimers();
    vi.setSystemTime(new Date("2026-11-26T03:00:00Z")); // 12:00 KST
    installTossBridgeAndAdsHost();

    const loadCleanup = vi.fn();
    const showCleanup = vi.fn();
    sdkMocks.loadFullScreenAd.mockImplementation(({ onEvent }) => {
      Promise.resolve().then(() => onEvent({ type: "loaded" }));
      return loadCleanup;
    });
    sdkMocks.showFullScreenAd.mockImplementation(({ onEvent }) => {
      Promise.resolve().then(() => {
        onEvent({ type: "show" });
        onEvent({ type: "dismissed" });
      });
      return showCleanup;
    });

    // 1번째 진입: 아직 프리로드도 안 함
    recordDealDetailViewAndPreload();
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(sdkMocks.loadFullScreenAd).not.toHaveBeenCalled();
    expect(maybeShowTossInterstitialOnDetailClose()).toBe(false);

    // 2번째 진입: 프리로드만 수행 (노출 0회)
    recordDealDetailViewAndPreload();
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(sdkMocks.loadFullScreenAd).toHaveBeenCalledTimes(1);
    expect(sdkMocks.loadFullScreenAd.mock.calls[0][0].options.adGroupId).toBe(
      TOSS_INTERSTITIAL_AD_GROUP_ID
    );
    expect(maybeShowTossInterstitialOnDetailClose()).toBe(false);

    // 3번째 진입 후 닫기: 1차 노출 성공
    recordDealDetailViewAndPreload();
    expect(maybeShowTossInterstitialOnDetailClose()).toBe(true);
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(sdkMocks.showFullScreenAd).toHaveBeenCalledTimes(1);
    expect(showCleanup).toHaveBeenCalledTimes(1);

    // 10분 쿨다운 이내 재시도 차단
    vi.setSystemTime(new Date("2026-11-26T03:05:00Z"));
    recordDealDetailViewAndPreload();
    expect(maybeShowTossInterstitialOnDetailClose()).toBe(false);
    expect(sdkMocks.loadFullScreenAd).toHaveBeenCalledTimes(1);

    // 11분 경과 후 4번째(프리로드) -> 5번째 닫기: 2차 노출 성공
    vi.setSystemTime(new Date("2026-11-26T03:11:00Z"));
    recordDealDetailViewAndPreload();
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(sdkMocks.loadFullScreenAd).toHaveBeenCalledTimes(2);
    expect(maybeShowTossInterstitialOnDetailClose()).toBe(true);
    await act(async () => {
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(sdkMocks.showFullScreenAd).toHaveBeenCalledTimes(2);

    // 1시간 후 일일 상한(2회) 도달로 3차 노출 차단
    vi.setSystemTime(new Date("2026-11-26T04:30:00Z"));
    recordDealDetailViewAndPreload();
    expect(maybeShowTossInterstitialOnDetailClose()).toBe(false);
    expect(sdkMocks.loadFullScreenAd).toHaveBeenCalledTimes(2);
    expect(sdkMocks.showFullScreenAd).toHaveBeenCalledTimes(2);
  });

  it("User.getAnonymousKey · Notification.requestAgreement · 백엔드 동기화가 정상 동작한다", async () => {
    installTossBridgeAndAdsHost();
    sdkMocks.getAnonymousKey.mockResolvedValue({
      type: "HASH",
      hash: "toss-anon-hash-999",
    });
    sdkMocks.requestAgreement.mockImplementation(({ onEvent }) => {
      onEvent({ type: "newAgreement" });
      return vi.fn();
    });
    sdkMocks.authFetch.mockResolvedValue({
      ok: true,
      json: async () => ({ status: "ok" }),
    });

    const agreementOutcome = await requestTossPushAgreement();
    expect(agreementOutcome).toBe("agreed");
    expect(sdkMocks.requestAgreement).toHaveBeenCalledTimes(1);
    expect(sdkMocks.requestAgreement.mock.calls[0][0].options.templateCode).toBe(
      "insightdeal-keyword-post-v2"
    );

    // 캐시된 동의 결과는 재호출 시 시트를 다시 띄우지 않음
    expect(await requestTossPushAgreement()).toBe("agreed");
    expect(sdkMocks.requestAgreement).toHaveBeenCalledTimes(1);

    expect(await getTossAnonymousKey()).toBe("toss-anon-hash-999");
    expect(await syncTossAnonymousKeyToBackend()).toBe(true);
    expect(sdkMocks.authFetch).toHaveBeenCalledTimes(1);

    const builder = sdkMocks.authFetch.mock.calls[0][0] as (auth: {
      deviceUuid: string;
      deviceToken: string;
    }) => { pathOrUrl: string; init?: { body?: string } };
    const built = builder({ deviceUuid: "dev-uuid-1", deviceToken: "tok" });
    expect(built.pathOrUrl).toBe("/api/push/device");
    expect(JSON.parse(built.init?.body || "{}")).toEqual({
      device_uuid: "dev-uuid-1",
      toss_anon_key: "toss-anon-hash-999",
    });

    // 동일 세션 내 중복 동기화 방지
    expect(await syncTossAnonymousKeyToBackend()).toBe(true);
    expect(sdkMocks.authFetch).toHaveBeenCalledTimes(1);
  });

  it("SDK isSupported()가 appVersion 누락 등으로 예외를 던져도 getTossAnonymousKey·requestTossPushAgreement가 안전하게 폴백한다", async () => {
    installTossBridgeAndAdsHost();
    sdkMocks.throwOnIsSupported = true;

    await expect(getTossAnonymousKey()).resolves.toBeNull();
    await expect(requestTossPushAgreement()).resolves.toBe("unsupported");
    expect(sdkMocks.getAnonymousKey).not.toHaveBeenCalled();
    expect(sdkMocks.requestAgreement).not.toHaveBeenCalled();
  });

  it("텔레그램 채널 CTA는 일반 웹에서만 노출되고 토스 미니앱에서는 완전히 숨겨진다", async () => {
    clearTossHost();
    const drawerWeb = render(
      <NotificationDrawer
        isOpen={true}
        onClose={vi.fn()}
        deals={[]}
        onSelectDeal={vi.fn()}
      />
    );
    const webCta = await screen.findByTestId("telegram-channel-cta");
    expect(webCta).toHaveAttribute("href", "https://t.me/eolmande_hotdeal");
    drawerWeb.unmount();

    const settingsWeb = render(<NotificationSettingsPage />);
    const settingsCta = await screen.findByTestId("telegram-channel-cta");
    expect(settingsCta.querySelector("a")).toHaveAttribute(
      "href",
      "https://t.me/eolmande_hotdeal"
    );
    settingsWeb.unmount();

    // 토스 미니앱 호스트 환경에서는 외부 메신저(텔레그램) CTA를 철저히 숨겨 검수 정책 준수
    installTossBridgeAndAdsHost();
    const drawerToss = render(
      <NotificationDrawer
        isOpen={true}
        onClose={vi.fn()}
        deals={[]}
        onSelectDeal={vi.fn()}
      />
    );
    await waitFor(() => {
      expect(screen.queryByTestId("telegram-channel-cta")).toBeNull();
    });
    drawerToss.unmount();

    const settingsToss = render(<NotificationSettingsPage />);
    await waitFor(() => {
      expect(screen.queryByTestId("telegram-channel-cta")).toBeNull();
      expect(screen.getByText("토스 알림 켜기")).toBeInTheDocument();
    });
    settingsToss.unmount();
  });

  it("동의 거부(rejected) 시 백엔드 토스 키 동기화 및 연동 완료 오표시를 하지 않는다", async () => {
    installTossBridgeAndAdsHost();
    sdkMocks.getAnonymousKey
      .mockResolvedValueOnce(null)
      .mockResolvedValue({
        type: "HASH",
        hash: "toss-anon-hash-reject",
      });
    sdkMocks.requestAgreement.mockImplementation(({ onEvent }) => {
      onEvent({ type: "agreementRejected" });
      return vi.fn();
    });

    render(<NotificationSettingsPage />);
    const btn = await screen.findByText("토스 알림 켜기");
    await waitFor(() => {
      expect(sdkMocks.getAnonymousKey).toHaveBeenCalledTimes(1);
    });
    sdkMocks.authFetch.mockClear();
    fireEvent.click(btn);

    await waitFor(() => {
      expect(screen.getByText(/동의가 거부되었어요/)).toBeInTheDocument();
    });
    expect(sdkMocks.authFetch).not.toHaveBeenCalled();
    expect(screen.queryByText("알림 켜짐")).toBeNull();
  });

  it("토스 미니앱에서는 웹 푸시·예시 키워드를 숨기고 토스 앱 알림·토스 로그인·접이식 상세 조건을 제공한다", async () => {
    installTossBridgeAndAdsHost();
    sdkMocks.getAnonymousKey.mockResolvedValue(null);
    sdkMocks.tossAuthLogin.mockResolvedValue({
      authorizationCode: "auth-code-notif-1",
      referrer: "DEFAULT",
    });
    const fetchMock = vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/toss/auth/login")) {
        return new Response(
          JSON.stringify({
            authenticated: true,
            session_token: "toss-session-token-new",
            user_key_masked: "u***1",
          }),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify({ ok: true }), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    try {
      render(<NotificationSettingsPage />);

      // 웹 푸시 UI 및 장황한 보조 문구 숨김 확인
      expect(await screen.findByRole("heading", { name: "알림 · 키워드" })).toBeInTheDocument();
      expect(screen.getByText("토스 앱 알림")).toBeInTheDocument();
      expect(screen.getByText("알림 꺼짐(동의 필요)")).toBeInTheDocument();
      expect(screen.getByText("토스 알림 켜기")).toBeInTheDocument();
      expect(screen.queryByText("브라우저 푸시 알림")).toBeNull();
      expect(screen.queryByText("테스트 알림 보내기")).toBeNull();
      expect(screen.queryByText("현재 브라우저 미지원")).toBeNull();
      expect(screen.queryByText("예시 키워드")).toBeNull();
      expect(
        screen.queryByText("키워드를 누르면 일시정지, 수정 버튼으로 조건을 바로 고칠 수 있어요")
      ).toBeNull();
      expect(
        screen.getByText("설정한 시간에는 알림을 멈추고 해제 시 요약해 드려요")
      ).toBeInTheDocument();

      // 상세 조건(5개 필터 + 팁)은 토스 미니앱에서 기본 접힘 상태
      const toggleBtn = screen.getByRole("button", { name: /상세 조건 \(제외어·가격·쇼핑몰\)/ });
      expect(toggleBtn).toHaveAttribute("aria-expanded", "false");
      expect(screen.queryByLabelText("제외 키워드 입력")).toBeNull();
      expect(screen.queryByLabelText("최소 가격 입력")).toBeNull();
      expect(screen.queryByLabelText("상한 가격 입력")).toBeNull();
      expect(screen.queryByLabelText("쇼핑몰 필터 입력")).toBeNull();
      expect(screen.queryByRole("button", { name: /인기 딜만 받기/ })).toBeNull();
      expect(screen.queryByText("조건 검색 팁:")).toBeNull();

      // 토글 클릭 시 상세 조건 펼침
      fireEvent.click(toggleBtn);
      expect(toggleBtn).toHaveAttribute("aria-expanded", "true");
      expect(screen.getByLabelText("제외 키워드 입력")).toBeInTheDocument();
      expect(screen.getByLabelText("최소 가격 입력")).toBeInTheDocument();
      expect(screen.getByLabelText("상한 가격 입력")).toBeInTheDocument();
      expect(screen.getByLabelText("쇼핑몰 필터 입력")).toBeInTheDocument();
      const hotToggleBtn = screen.getByRole("button", { name: /인기 딜만 받기/ });
      expect(hotToggleBtn).toHaveTextContent("인기 딜만 받기");
      expect(hotToggleBtn).not.toHaveTextContent("🔥");
      expect(screen.getByTestId("toss-app-notification-card")).not.toHaveClass("glass-panel");
      expect(screen.queryByText("조건 검색 팁:")).toBeNull();

      // 토스 로그인 연결 버튼 클릭 시 인트로 모달 선노출 후 확인 클릭 시 requestTossAppLogin() 호출 및 연결됨 배지 전환
      const loginBtn = screen.getByRole("button", { name: "토스 로그인 연결" });
      fireEvent.click(loginBtn);
      await screen.findByTestId("toss-login-intro-modal");
      expect(sdkMocks.tossAuthLogin).not.toHaveBeenCalled();
      fireEvent.click(screen.getByTestId("toss-intro-login-confirm"));

      await waitFor(() => {
        expect(sdkMocks.tossAuthLogin).toHaveBeenCalledTimes(1);
        expect(screen.getByText("토스 로그인 연결됨")).toBeInTheDocument();
      });
      const statusMessages = screen.getAllByText("토스 로그인이 연결되었어요.");
      expect(statusMessages.some((el) => !el.classList.contains("sr-only"))).toBe(true);
      expect(screen.queryByRole("button", { name: "토스 로그인 연결" })).toBeNull();
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("토스 미니앱에서 기존 세션 토큰이 있으면 마운트 시 fetchTossMe로 연결 상태를 복원한다", async () => {
    installTossBridgeAndAdsHost();
    localStorage.setItem("insightdeal_toss_session_token", "stored-toss-token-99");
    sdkMocks.getAnonymousKey.mockResolvedValue(null);

    const fetchMock = vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/toss/me")) {
        return new Response(
          JSON.stringify({
            authenticated: true,
            keyword_mission_claimed: false,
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
      return new Response(JSON.stringify({ ok: true }), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    try {
      render(<NotificationSettingsPage />);
      await waitFor(() => {
        expect(screen.getByText("토스 로그인 연결됨")).toBeInTheDocument();
      });
      expect(screen.queryByRole("button", { name: "토스 로그인 연결" })).toBeNull();
      expect(fetchMock).toHaveBeenCalledWith(
        expect.stringContaining("/api/toss/me"),
        expect.objectContaining({
          method: "GET",
          headers: { "X-Toss-Session": "stored-toss-token-99" },
        })
      );
    } finally {
      vi.unstubAllGlobals();
    }
  });

  it("유료 딜의 0원 옵션은 무료로 오표시되지 않으며 빈 옵션 응답은 허위 배지를 노출하지 않는다", async () => {
    clearTossHost();
    const baseDeal: Deal = {
      id: 77701,
      title: "[지마켓] 9800X3D RX9070XT 완본체",
      price: "3349900",
      shipping_fee: "무료배송",
      currency: "KRW",
      shop_name: "지마켓",
      community_name: "퀘이사존",
      scraped_at: new Date().toISOString(),
      post_link: "https://quasarzone.com/bbs/qb_saleinfo/views/77701",
      ecommerce_url: "https://item.gmarket.co.kr/Item?goodscode=77701",
      image_url: null,
      category: "PC/하드웨어",
      isClosed: false,
      has_options: true,
      options_data: [],
      sources: [
        {
          site_name: "옵션 A 가격미상",
          price: 0,
          currency: "KRW",
          post_url: "https://quasarzone.com/bbs/qb_saleinfo/views/77701",
          ecommerce_url: "https://item.gmarket.co.kr/Item?goodscode=77701",
        },
        {
          site_name: "옵션 B 본품",
          price: 3349900,
          currency: "KRW",
          post_url: "https://quasarzone.com/bbs/qb_saleinfo/views/77701",
          ecommerce_url: "https://item.gmarket.co.kr/Item?goodscode=77701",
        },
      ],
      isFree: false,
    };

    const cardView = render(
      <DealCard
        deal={baseDeal}
        appliedSearch=""
        isMounted={true}
        currentTime={Date.now()}
        isWishlisted={false}
        isAlertSet={false}
        onSelectDeal={vi.fn()}
        onToggleAlert={vi.fn()}
        onToggleWishlist={vi.fn()}
        onShowToast={vi.fn()}
      />
    );
    expect(screen.queryByText("2종 옵션")).toBeNull();
    cardView.unmount();

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        ...baseDeal,
        options_data: [],
        sources: baseDeal.sources,
      }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const modalView = render(
      <DealDetailModal
        deal={{
          ...baseDeal,
          options_data: [
            {
              name: "오염 옵션",
              price: 100000,
              currency: "KRW",
              url: "https://item.gmarket.co.kr/Item?goodscode=77701",
            },
          ],
        }}
        onClose={vi.fn()}
        showToast={vi.fn()}
      />
    );

    await waitFor(() => {
      expect(fetchMock).toHaveBeenCalled();
    });
    expect(screen.queryByText(/0원 \(무료\)/)).toBeNull();
    expect(screen.queryByText(/오염 옵션/)).toBeNull();
    modalView.unmount();
    vi.unstubAllGlobals();
  });

  it("일반 웹 호스트(eolmande.pages.dev)에서는 NEXT_PUBLIC_TOSS_MINIAPP=true가 주입돼도 Home과 알림 설정 모두 일반 웹 UI를 유지한다", async () => {
    clearTossHost();
    vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "true");
    vi.stubGlobal("location", {
      ...window.location,
      hostname: "eolmande.pages.dev",
      search: "",
    });
    const fetchMock = vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/api/meta/categories")) {
        return new Response(JSON.stringify({ categories: [] }), { status: 200 });
      }
      if (url.includes("/api/community/popular-keywords")) {
        return new Response(JSON.stringify({ keywords: [], rankings: [] }), { status: 200 });
      }
      if (url.includes("/api/community/hot-deals")) {
        return new Response(JSON.stringify({ deals: [], has_more: false, next_cursor: null }), {
          status: 200,
        });
      }
      if (url.includes("/api/users/notifications") || url.includes("/api/wishlist/")) {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.includes("/api/push/keywords")) {
        return new Response(JSON.stringify({ keywords: [], detailed_keywords: [] }), {
          status: 200,
        });
      }
      return new Response(JSON.stringify({ ok: true }), { status: 200 });
    });
    vi.stubGlobal("fetch", fetchMock);

    try {
      const settingsView = render(<NotificationSettingsPage />);
      expect(await screen.findByText("브라우저 푸시 알림")).toBeInTheDocument();
      fireEvent.click(screen.getByRole("button", { name: /상세 조건 \(제외어·가격·쇼핑몰\)/ }));
      expect(screen.getByRole("button", { name: /인기 딜만 받기/ })).toHaveTextContent(
        "🔥 인기 딜만 받기"
      );
      expect(screen.queryByTestId("telegram-channel-cta")).toBeNull();
      expect(screen.queryByText("토스 앱 알림")).toBeNull();
      expect(screen.queryByTestId("toss-app-notification-card")).toBeNull();
      settingsView.unmount();

      vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "false");
      const webSettingsView = render(<NotificationSettingsPage />);
      expect(await screen.findByTestId("telegram-channel-cta")).toBeInTheDocument();
      webSettingsView.unmount();
      vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "true");

      const homeView = render(<Home />);
      await waitFor(() => {
        expect(homeView.container.querySelector("header.navbar .nav-logo")).not.toBeNull();
      });
      expect(homeView.container.querySelector("header.navbar")).not.toHaveClass("navbar--toss");
      expect(screen.queryByRole("tab", { name: /토스쇼핑 특가/ })).toBeNull();
      expect(screen.queryByRole("tab", { name: /토스쇼핑 300원/ })).toBeNull();
      expect(screen.queryByTestId("toss-keyword-mission-card")).toBeNull();
      homeView.unmount();
    } finally {
      vi.unstubAllEnvs();
      vi.unstubAllGlobals();
    }
  });

  it("/settings/notifications?keyword=에어팟 진입 시 키워드 입력창에 NFC 정규화된 키워드가 자동 프리필된다", async () => {
    clearTossHost();
    vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "false");
    const nfdKeyword = "에어팟".normalize("NFD");
    vi.stubGlobal("location", {
      ...window.location,
      hostname: "eolmande.pages.dev",
      pathname: "/settings/notifications",
      search: `?keyword=${encodeURIComponent(`  ${nfdKeyword}  `)}`,
    });
    vi.stubGlobal(
      "fetch",
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = typeof input === "string" ? input : input.toString();
        if (url.includes("/api/push/keywords")) {
          return new Response(JSON.stringify({ keywords: [], detailed_keywords: [] }), {
            status: 200,
          });
        }
        return new Response(JSON.stringify({ ok: true }), { status: 200 });
      })
    );

    try {
      const view = render(<NotificationSettingsPage />);
      const input = (await screen.findByLabelText("알림 키워드 입력")) as HTMLInputElement;
      await waitFor(() => {
        expect(input.value).toBe("에어팟");
      });
      view.unmount();
    } finally {
      vi.unstubAllEnvs();
      vi.unstubAllGlobals();
    }
  });
});
