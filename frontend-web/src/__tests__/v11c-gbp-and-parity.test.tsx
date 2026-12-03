import React from "react";
import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import DeviceSyncModal from "@/app/components/DeviceSyncModal";
import EulaModal from "@/app/components/EulaModal";
import PrivacyModal from "@/app/components/PrivacyModal";
import {
  estimateKrwFromForeign,
  extractPriceFromTitle,
  formatPrice,
  getFallbackProxyImageUrl,
  getProxyImageUrl,
  isLowresFmkoreaThumbUrl,
} from "@/app/lib/utils";

describe("v1.1c GBP 파운드, 법적 모달 2026-12-03 동기화 및 토스 문구 분기", () => {
  afterEach(() => {
    delete (window as unknown as { __appsInTossConstants?: unknown })
      .__appsInTossConstants;
    vi.unstubAllEnvs();
  });

  it("GBP 파운드(£/GBP/파운드) 추출, 포맷 및 원화 추정 환산을 지원한다", () => {
    expect(extractPriceFromTitle("[Tiltify] jingle jam 2026 35£")).toEqual({
      price: "3500",
      currency: "GBP",
    });
    expect(formatPrice("3500", "GBP")).toBe("£35");
    expect(formatPrice("3599", "GBP")).toBe("£35.99");
    expect(estimateKrwFromForeign("3500", "GBP")).toEqual({
      krw: 62300,
      formatted: "약 62,300원",
    });
  });

  it("EulaModal과 PrivacyModal이 2026-12-03 꼼태상점·GCP us-central1·Cloudflare·userKey 기준을 반영한다", () => {
    const { unmount } = render(<EulaModal isOpen={true} onClose={vi.fn()} />);
    const eula = screen.getByRole("dialog", { name: "서비스 이용약관" });
    expect(eula).toHaveTextContent(/2026년 12월 3일/);
    expect(eula).toHaveTextContent(/꼼태상점/);
    expect(eula).toHaveTextContent(/userKey/);
    expect(eula).toHaveTextContent(/5원/);
    unmount();

    render(<PrivacyModal isOpen={true} onClose={vi.fn()} />);
    const privacy = screen.getByRole("dialog", { name: "개인정보 처리방침" });
    expect(privacy).toHaveTextContent(/2026년 12월 3일/);
    expect(privacy).toHaveTextContent(/꼼태상점/);
    expect(privacy).toHaveTextContent(/Cloudflare Inc\./);
    expect(privacy).toHaveTextContent(/GCP us-central1 리전/);
    expect(privacy).toHaveTextContent(/userKey/);
  });

  it("DeviceSyncModal은 토스 미니앱 환경에서 안드로이드 앱 등 타 플랫폼 언급을 숨긴다", () => {
    Object.defineProperty(window, "__appsInTossConstants", {
      configurable: true,
      writable: true,
      value: { appName: "insightdeal" },
    });
    vi.stubEnv("NEXT_PUBLIC_TOSS_MINIAPP", "true");

    render(<DeviceSyncModal isOpen={true} onClose={vi.fn()} />);
    const dialog = screen.getByRole("dialog");
    expect(dialog).toHaveTextContent(/백업하고 복원하세요/);
    expect(dialog).not.toHaveTextContent(/안드로이드 앱/);
  });

  it("펨코 _70x50.crop.webp 초저화질 썸네일은 빈 문자열로 반환해 브랜드 플레이스홀더를 표시하고 고화질 URL은 유지한다", () => {
    const lowres =
      "https://image.fmkorea.com/filesn/cache/thumb/20261203/10621452216_70x50.crop.webp?c=202612";
    const hd =
      "https://image.fmkorea.com/files/attach/new5/20261201/10612871171_hd.jpg.webp";

    expect(isLowresFmkoreaThumbUrl(lowres)).toBe(true);
    expect(getProxyImageUrl(lowres)).toBe("");
    expect(getFallbackProxyImageUrl(lowres)).toBe("");

    expect(isLowresFmkoreaThumbUrl(hd)).toBe(false);
    expect(getProxyImageUrl(hd)).toContain("10612871171_hd.jpg.webp");
  });
});
