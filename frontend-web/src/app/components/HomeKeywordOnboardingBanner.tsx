"use client";

import React, { useState } from "react";
import { X } from "lucide-react";
import PopularKeywordPresets from "./PopularKeywordPresets";

export const HOME_KEYWORD_ONBOARDING_DISMISSED_KEY =
  "insightdeal_kw_onboarding_dismissed";

export interface HomeKeywordOnboardingBannerProps {
  activeKeywords: string[];
  onToggleKeyword: (
    keyword: string,
    nextEnabled: boolean
  ) => Promise<boolean> | void;
  isTossMiniApp?: boolean;
}

/**
 * 첫 방문 사용자에게 홈 피드 중간에서 원탭 인기 키워드 알림 구독을 안내하는 리텐션 스트립입니다.
 * 이미 키워드를 구독 중이거나 닫기 버튼을 누른 사용자에게는 다시 표시하지 않습니다.
 */
export default function HomeKeywordOnboardingBanner({
  activeKeywords,
  onToggleKeyword,
  isTossMiniApp = false,
}: HomeKeywordOnboardingBannerProps) {
  const [hadInitialKeywords] = useState(() => activeKeywords.length > 0);
  const [dismissed, setDismissed] = useState<boolean>(() => {
    if (typeof window === "undefined") return false;
    try {
      return (
        window.localStorage.getItem(HOME_KEYWORD_ONBOARDING_DISMISSED_KEY) ===
        "1"
      );
    } catch {
      return false;
    }
  });

  if (dismissed || hadInitialKeywords) {
    return null;
  }

  const handleDismiss = () => {
    setDismissed(true);
    if (typeof window !== "undefined") {
      try {
        window.localStorage.setItem(HOME_KEYWORD_ONBOARDING_DISMISSED_KEY, "1");
      } catch {}
    }
  };

  return (
    <section
      className="home-keyword-onboarding-strip"
      data-testid="home-keyword-onboarding-banner"
      aria-label="인기 키워드 알림 추천"
    >
      <div className="home-keyword-onboarding-head">
        <div className="home-keyword-onboarding-copy">
          <strong className="home-keyword-onboarding-title">
            원하는 상품 뜰 때만 알림 받기
          </strong>
          <span className="home-keyword-onboarding-sub">
            {isTossMiniApp
              ? "토스 알림으로 바로 보내드려요"
              : "터치 1번으로 인기 특가 구독"}
          </span>
        </div>
        <button
          type="button"
          className="home-keyword-onboarding-close bounce-click"
          aria-label="키워드 알림 추천 닫기"
          onClick={handleDismiss}
        >
          <X size={16} aria-hidden="true" />
        </button>
      </div>

      <PopularKeywordPresets
        compact
        activeKeywords={activeKeywords}
        onToggleKeyword={onToggleKeyword}
      />
    </section>
  );
}
