import fs from "node:fs";
import path from "node:path";
import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import Home from "@/app/page";
import NotificationSettingsPage from "@/app/settings/notifications/page";
import NotificationsAliasPage from "@/app/notifications/page";
import LegalQueryLink from "@/app/components/LegalQueryLink";
import manifest from "@/app/manifest";
import { isTossMiniAppEnv } from "@/app/lib/tossBridge";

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

function mockNotificationAndHomeApis() {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
    const url =
      typeof input === "string"
        ? input
        : input instanceof URL
          ? input.toString()
          : input.url;

    if (url.includes("/api/push/device")) {
      return new Response(
        JSON.stringify({
          status: "ok",
          device_uuid: "web_toss_nav_uuid",
          device_token: "tok_toss_nav_token",
        }),
        { status: 200 }
      );
    }
    if (url.includes("/api/push/keywords")) {
      return new Response(
        JSON.stringify({
          keywords: [],
          detailed_keywords: [],
          dnd_enabled: false,
          dnd_start_time: "21:00",
          dnd_end_time: "08:00",
        }),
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
    if (url.includes("/api/users/notifications") || url.includes("/api/wishlist/")) {
      return new Response(JSON.stringify([]), { status: 200 });
    }
    if (url.includes("/api/community/hot-deals")) {
      return new Response(
        JSON.stringify({
          deals: [
            {
              id: 901,
              title: "[쿠팡] 토스 내비게이션 검증 테스트 상품",
              price: 15900,
              currency: "KRW",
              site_name: "뽐뿌",
              shop_name: "쿠팡",
              post_url: "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=901",
              ecommerce_url: "https://www.coupang.com/vp/products/901",
              image_url: "https://cdn.example.com/toss-nav-901.jpg",
              category: "생활용품",
              honey_score: 100,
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

describe("앱인토스 20261124-3 내비게이션 중복 헤더·뒤로가기 제거 회귀 검증", () => {
  afterEach(() => {
    delete (window as unknown as { __appsInTossConstants?: unknown })
      .__appsInTossConstants;
    vi.unstubAllGlobals();
    vi.unstubAllEnvs();
    Object.defineProperty(window.navigator, "userAgent", {
      configurable: true,
      value: ORIGINAL_USER_AGENT,
    });
    vi.restoreAllMocks();
    localStorage.clear();
    sessionStorage.clear();
    try {
      window.history.replaceState(null, "", "/");
    } catch {}
  });

  it("일반 웹 환경에서는 NotificationSettingsPage와 /notifications re-export 모두에 ← 홈으로 돌아가기 링크가 노출된다", async () => {
    mockNotificationAndHomeApis();

    const settingsView = render(<NotificationSettingsPage />);

    await waitFor(() => {
      const backLink = screen.getByRole("link", { name: /홈으로 돌아가기/ });
      expect(backLink).toBeInTheDocument();
      expect(backLink).toHaveAttribute("href", "/");
      expect(backLink).toHaveAttribute("data-prefetch", "false");
    });

    settingsView.unmount();

    render(<NotificationsAliasPage />);
    await waitFor(() => {
      const aliasBackLink = screen.getByRole("link", { name: /홈으로 돌아가기/ });
      expect(aliasBackLink).toBeInTheDocument();
      expect(aliasBackLink).toHaveAttribute("href", "/");
      expect(aliasBackLink).toHaveAttribute("data-prefetch", "false");
    });
  });

  it("토스 미니앱 환경(__appsInTossConstants 및 NEXT_PUBLIC_TOSS_MINIAPP=true)에서는 NotificationSettingsPage에 ← 홈으로 돌아가기 링크가 미노출된다", async () => {
    (window as unknown as { __appsInTossConstants?: Record<string, unknown> })
      .__appsInTossConstants = {};
    vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "true");
    mockNotificationAndHomeApis();

    const settingsView = render(<NotificationSettingsPage />);

    await waitFor(() => {
      expect(
        screen.getByRole("heading", { level: 1, name: "알림 · 키워드" })
      ).toBeInTheDocument();
    });
    expect(
      screen.queryByRole("link", { name: /홈으로 돌아가기/ })
    ).not.toBeInTheDocument();

    settingsView.unmount();

    // 런타임 브릿지만 주입되고 env는 일반 웹인 경우에도 useEffect 후 미노출 보장
    vi.unstubAllEnvs();
    render(<NotificationsAliasPage />);
    await waitFor(() => {
      expect(
        screen.queryByRole("link", { name: /홈으로 돌아가기/ })
      ).not.toBeInTheDocument();
    });
  });

  it("일반 웹 환경에서는 Home의 header.navbar에 .nav-logo가 노출되고 .navbar--toss가 미적용된다", async () => {
    mockNotificationAndHomeApis();

    const { container } = render(<Home />);

    await waitFor(() => {
      expect(
        screen.getByText("토스 내비게이션 검증 테스트 상품")
      ).toBeInTheDocument();
    });

    const navbar = container.querySelector("header.navbar");
    expect(navbar).not.toBeNull();
    expect(navbar).not.toHaveClass("navbar--toss");

    const navLogo = container.querySelector("header.navbar .nav-logo");
    expect(navLogo).not.toBeNull();
    expect(navLogo).toHaveTextContent("얼만데");

    const searchInput = screen.getByRole("combobox", {
      name: "핫딜 검색어 입력",
    });
    expect(searchInput).toHaveAttribute(
      "placeholder",
      "주요 커뮤니티 14곳 핫딜 검색 (예: 생수, 맥북)"
    );

    fireEvent.click(screen.getByRole("button", { name: "더보기 메뉴" }));
    expect(
      screen.queryByRole("button", { name: /토스 로그인/ })
    ).not.toBeInTheDocument();
  });

  it("토스 미니앱 환경(__appsInTossConstants 주입)에서는 Home의 header.navbar에 .navbar--toss가 적용되고 .nav-logo는 미노출되며 검색·찜·알림·더보기(앱 설치 제외)가 유지된다", async () => {
    (window as unknown as { __appsInTossConstants?: Record<string, unknown> })
      .__appsInTossConstants = {};
    mockNotificationAndHomeApis();

    const { container } = render(<Home />);

    await waitFor(() => {
      const navbar = container.querySelector("header.navbar");
      expect(navbar).not.toBeNull();
      expect(navbar).toHaveClass("navbar--toss");
    });

    expect(container.querySelector("header.navbar .nav-logo")).toBeNull();

    // 핵심 상단 컨트롤 및 통일된 간결 검색 플레이스홀더 확인
    const searchInput = screen.getByRole("combobox", { name: "핫딜 검색어 입력" });
    expect(searchInput).toBeInTheDocument();
    expect(searchInput).toHaveAttribute(
      "placeholder",
      "핫딜 검색 (예: 생수, 콜라)"
    );
    expect(
      screen.getByRole("button", { name: "내 찜 목록 열기" })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "알림 내역 열기" })
    ).toBeInTheDocument();

    const moreBtn = screen.getByRole("button", { name: "더보기 메뉴" });
    expect(moreBtn).toBeInTheDocument();
    fireEvent.click(moreBtn);

    const moreRegion = screen.getByRole("region", { name: "더보기 메뉴" });
    expect(moreRegion).toBeInTheDocument();
    const moreSettingsLink = screen.getByRole("link", { name: "키워드 알림 설정" });
    expect(moreSettingsLink).toBeInTheDocument();
    expect(moreSettingsLink).toHaveAttribute("href", "/settings/notifications");
    expect(moreSettingsLink).toHaveAttribute("data-prefetch", "false");
    expect(
      screen.getByRole("button", { name: "기기 동기화 및 계정 연결" })
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "토스 로그인 연결" })
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "앱 설치" })
    ).not.toBeInTheDocument();
  });

  it("globals.css의 .navbar.navbar--toss는 모바일(<=768px, <=480px)에서 1줄(single-row) 검색 바 및 뷰포트 이탈 방지 팝오버 규칙을 유지한다", () => {
    const cssPath = path.resolve(process.cwd(), "src/app/globals.css");
    const css = fs.readFileSync(cssPath, "utf8");

    const max480Start = css.indexOf("@media (max-width: 480px)");
    const max420Start = css.indexOf("@media (max-width: 420px)");
    expect(max480Start).toBeGreaterThan(-1);
    expect(max420Start).toBeGreaterThan(max480Start);

    const max480Block = css.slice(max480Start, max420Start);
    expect(max480Block).toContain(".navbar.navbar--toss");
    expect(max480Block).toContain("flex-wrap: nowrap");
    expect(max480Block).toContain("order: 0");
    expect(max480Block).toContain("max-width: calc(100vw - 20px)");
    expect(max480Block).not.toContain("flex-wrap: wrap");
    expect(max480Block).not.toContain("order: 3");

    expect(css).toContain(".navbar.navbar--toss .counter-label");
  });

  it("일반 웹 도메인(eolmande.pages.dev, *.vercel.app)에서는 NEXT_PUBLIC_TOSS_MINIAPP=true가 혼입돼도 토스 브릿지·TossApp UA·?toss=1 없이는 isTossMiniAppEnv()가 false를 반환한다", () => {
    vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "true");
    Object.defineProperty(window.navigator, "userAgent", {
      configurable: true,
      value: "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36",
    });

    for (const host of [
      "eolmande.pages.dev",
      "preview.eolmande.pages.dev",
      "insightdeal.vercel.app",
      "insightdeal-git-main.vercel.app",
    ]) {
      vi.stubGlobal("location", {
        ...window.location,
        hostname: host,
        search: "",
      });
      expect(isTossMiniAppEnv()).toBe(false);
    }

    // ?toss=1 디버그 쿼리가 있거나 TossApp UA가 있으면 정상적으로 true 반환
    vi.stubGlobal("location", {
      ...window.location,
      hostname: "eolmande.pages.dev",
      search: "?toss=1",
    });
    expect(isTossMiniAppEnv()).toBe(true);

    vi.stubGlobal("location", {
      ...window.location,
      hostname: "eolmande.pages.dev",
      search: "",
    });
    Object.defineProperty(window.navigator, "userAgent", {
      configurable: true,
      value: "Mozilla/5.0 TossApp/5.0",
    });
    expect(isTossMiniAppEnv()).toBe(true);

    // localhost(jsdom 기본 호스트)에서는 NEXT_PUBLIC_TOSS_MINIAPP=true 시 true 유지
    Object.defineProperty(window.navigator, "userAgent", {
      configurable: true,
      value: ORIGINAL_USER_AGENT,
    });
    vi.stubGlobal("location", {
      ...window.location,
      hostname: "localhost",
      search: "",
    });
    expect(isTossMiniAppEnv()).toBe(true);
  });

  it("NEXT_PUBLIC_TOSS_MINIAPP이 false/미설정인 일반 웹 빌드에서도 eolmande.pages.dev/는 false, ?toss=1 프리뷰는 true를 반환한다", () => {
    vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "false");
    Object.defineProperty(window.navigator, "userAgent", {
      configurable: true,
      value: "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36",
    });

    vi.stubGlobal("location", {
      ...window.location,
      hostname: "eolmande.pages.dev",
      search: "",
    });
    expect(isTossMiniAppEnv()).toBe(false);

    vi.stubGlobal("location", {
      ...window.location,
      hostname: "eolmande.pages.dev",
      search: "?toss=1",
    });
    expect(isTossMiniAppEnv()).toBe(true);
  });

  it("v16 폴리싱: LegalQueryLink 토스 라벨 완화, 360px 이하 간결 검색 placeholder, manifest 14곳·WCAG 24px 규칙을 보장한다", async () => {
    // 1. manifest 14곳 통일 검증
    expect(manifest().description).toContain("주요 커뮤니티 14곳");

    // 2. LegalQueryLink: 일반 웹은 ← 유지, 토스 환경은 화살표 제거 + ?toss=1 유지
    const webLinkView = render(
      <LegalQueryLink href="/" className="legal-back-link" tossChildren="얼만데 홈">
        ← 얼만데 홈으로
      </LegalQueryLink>
    );
    expect(screen.getByRole("link", { name: "← 얼만데 홈으로" })).toHaveAttribute(
      "href",
      "/"
    );
    webLinkView.unmount();

    (window as unknown as { __appsInTossConstants?: Record<string, unknown> })
      .__appsInTossConstants = {};
    const tossLinkView = render(
      <LegalQueryLink href="/" className="legal-back-link" tossChildren="얼만데 홈">
        ← 얼만데 홈으로
      </LegalQueryLink>
    );
    await waitFor(() => {
      const link = screen.getByRole("link", { name: "얼만데 홈" });
      expect(link).toHaveAttribute("href", "/?toss=1");
    });
    tossLinkView.unmount();

    // 3. 360px 좁은 화면(Z Fold 320px / Galaxy S24 360px)에서는 잘림 없는 "핫딜 검색" placeholder 사용
    const origWidth = window.innerWidth;
    Object.defineProperty(window, "innerWidth", {
      configurable: true,
      writable: true,
      value: 360,
    });
    mockNotificationAndHomeApis();
    try {
      render(<Home />);
      await waitFor(() => {
        const searchInput = screen.getByRole("combobox", { name: "핫딜 검색어 입력" });
        expect(searchInput).toHaveAttribute("placeholder", "핫딜 검색");
      });
    } finally {
      Object.defineProperty(window, "innerWidth", {
        configurable: true,
        writable: true,
        value: origWidth,
      });
    }

    // 4. WCAG 2.2 SC 2.5.8 24px 터치 타겟 CSS 및 토스 상단 safe-area 중복 제거 가드
    const cssPath = path.resolve(process.cwd(), "src/app/globals.css");
    const css = fs.readFileSync(cssPath, "utf8");
    expect(css).toMatch(/\.recent-deals-remove-btn\s*\{[^}]*width:\s*24px;[^}]*height:\s*24px;/);
    expect(css).toMatch(/\.legal-section-card a\s*\{[^}]*min-height:\s*24px;/);
    expect(css).toMatch(/\.navbar\.navbar--toss\s*\{[^}]*top:\s*4px;[^}]*margin-top:\s*4px;/);
    expect(css).toMatch(/\.toss-mode-tabs\s*\{[^}]*max-width:\s*none;/);
  });
});
