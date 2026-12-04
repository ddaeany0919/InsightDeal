"use client";

import React, { useEffect } from "react";
import { Bell, LineChart, Sparkles, X } from "lucide-react";

export interface TossLoginIntroModalProps {
  open: boolean;
  pendingKeyword?: string | null;
  busy?: boolean;
  onConfirmLogin: () => void;
  onDismiss: () => void;
}

export default function TossLoginIntroModal({
  open,
  pendingKeyword,
  busy = false,
  onConfirmLogin,
  onDismiss,
}: TossLoginIntroModalProps) {
  useEffect(() => {
    if (!open || typeof window === "undefined") return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !busy) {
        onDismiss();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [busy, onDismiss, open]);

  if (!open) {
    return null;
  }

  return (
    <div
      className="toss-intro-backdrop"
      data-testid="toss-login-intro-backdrop"
      onClick={() => {
        if (!busy) onDismiss();
      }}
    >
      <section
        className="toss-intro-sheet"
        role="dialog"
        aria-modal="true"
        aria-labelledby="toss-login-intro-title"
        data-testid="toss-login-intro-modal"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="toss-intro-top">
          <span className="toss-intro-badge">얼만데 서비스 안내</span>
          <button
            type="button"
            className="toss-intro-close"
            onClick={onDismiss}
            disabled={busy}
            aria-label="소개 창 닫기"
          >
            <X size={18} aria-hidden="true" />
          </button>
        </div>

        <h2 id="toss-login-intro-title" className="toss-intro-title">
          얼만데 — 실시간 핫딜·최저가 알림
        </h2>
        <p className="toss-intro-sub">
          국내외 주요 커뮤니티 14곳의 특가와 역대 최저가를 한눈에 비교하는 쇼핑
          알림 서비스예요. 토스 로그인은 알림 참여 및 혜택 연동이 필요할 때만
          선택해 연결할 수 있습니다.
        </p>

        {pendingKeyword && (
          <div className="toss-intro-context">
            <strong>&apos;{pendingKeyword}&apos;</strong> 키워드 알림 등록과
            첫 참여 리워드(5원) 확인을 위해 토스 계정 연결이 필요해요.
          </div>
        )}

        <ul className="toss-intro-list">
          <li className="toss-intro-list-item">
            <Sparkles size={16} className="toss-intro-list-icon" aria-hidden="true" />
            <div>
              <strong>실시간 핫딜 모아보기</strong>
              <p>커뮤니티 특가와 토스쇼핑 특가를 로그인 없이 바로 둘러보세요.</p>
            </div>
          </li>
          <li className="toss-intro-list-item">
            <LineChart size={16} className="toss-intro-list-icon" aria-hidden="true" />
            <div>
              <strong>역대 가격 추이 비교</strong>
              <p>과거 핫딜가와 평균가를 비교해 지금이 최저가인지 바로 확인해요.</p>
            </div>
          </li>
          <li className="toss-intro-list-item">
            <Bell size={16} className="toss-intro-list-icon" aria-hidden="true" />
            <div>
              <strong>관심 키워드 알림 · 토스 로그인 안내</strong>
              <p>토스 로그인 시 1인 1회 리워드 지급과 기기 간 알림 상태가 연동돼요.</p>
            </div>
          </li>
        </ul>

        <div className="toss-intro-actions">
          <button
            type="button"
            className="btn-primary bounce-click toss-intro-primary"
            data-testid="toss-intro-login-confirm"
            onClick={onConfirmLogin}
            disabled={busy}
          >
            {busy ? "토스 로그인 연결 중..." : "토스로 로그인하고 계속하기"}
          </button>
          <button
            type="button"
            className="toss-intro-secondary"
            data-testid="toss-intro-dismiss"
            onClick={onDismiss}
            disabled={busy}
          >
            로그인 없이 둘러보기
          </button>
        </div>
      </section>
    </div>
  );
}
