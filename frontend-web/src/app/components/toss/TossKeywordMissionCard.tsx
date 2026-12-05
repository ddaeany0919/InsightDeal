"use client";

import React, { useState } from "react";
import Link from "next/link";
import { Check, ChevronRight, Plus, X } from "lucide-react";
import {
  claimTossKeywordMission,
  getStoredTossSessionToken,
  logTossClick,
  maybeRequestTossReview,
  requestTossAppLogin,
  requestTossPushAgreement,
  syncTossAnonymousKeyToBackend,
  type TossAppLoginResult,
  type TossKeywordMissionResponse,
} from "../../lib/tossBridge";

export const TOSS_KEYWORD_MISSION_CHIPS = [
  "생수",
  "햇반",
  "화장지",
  "커피",
  "치킨",
  "영양제",
] as const;

export interface TossKeywordMissionCardProps {
  isTossMiniApp: boolean;
  missionClaimed: boolean;
  onLoginSuccess?: (loginRes: TossAppLoginResult) => void;
  onRequireLoginIntro?: (
    keyword: string,
    proceedLoginAndClaim: () => Promise<void>
  ) => void;
  onMissionClaimed?: (
    keyword: string,
    res: TossKeywordMissionResponse
  ) => void;
  onKeywordRegistered?: (keyword: string) => void;
  onShowToast?: (message: string) => void;
}

function formatMissionToast(
  keyword: string,
  res: TossKeywordMissionResponse
): string {
  const amount = res.amount_krw || 5;
  const status = String(res.reward_status || "").toLowerCase();
  if (status === "paid" || status === "completed" || status === "success") {
    return `'${keyword}' 키워드 알림 등록 완료! 토스포인트 ${amount}원 적립 완료`;
  }
  if (status === "pending" || status === "queued" || status === "processing") {
    return `'${keyword}' 키워드 알림 등록 완료! ${amount}원 적립 처리 중이에요`;
  }
  if (status === "already_claimed" || status === "duplicate") {
    return `'${keyword}' 키워드 알림 등록 완료! (5원 미션은 이미 참여했어요)`;
  }
  if (res.rewarded) {
    return `'${keyword}' 키워드 알림 등록 완료! ${amount}원 적립 완료`;
  }
  if (res.message) {
    return `'${keyword}' 키워드 알림 등록 완료! ${res.message}`;
  }
  return `'${keyword}' 키워드 알림 등록 완료!`;
}

export default function TossKeywordMissionCard({
  isTossMiniApp,
  missionClaimed,
  onLoginSuccess,
  onRequireLoginIntro,
  onMissionClaimed,
  onKeywordRegistered,
  onShowToast,
}: TossKeywordMissionCardProps) {
  const [locallyClaimed, setLocallyClaimed] = useState(false);
  const [showCustomInput, setShowCustomInput] = useState(false);
  const [customKeyword, setCustomKeyword] = useState("");
  const [submittingKeyword, setSubmittingKeyword] = useState<string | null>(
    null
  );
  const [inlineError, setInlineError] = useState<string | null>(null);

  if (!isTossMiniApp) {
    return null;
  }

  if (missionClaimed || locallyClaimed) {
    return (
      <Link
        href="/settings/notifications"
        prefetch={false}
        data-testid="toss-keyword-mission-completed-bar"
        className="toss-mission-completed-bar bounce-click"
      >
        <span className="toss-mission-completed-bar__left">
          <Check
            size={14}
            aria-hidden="true"
            className="toss-mission-completed-bar__check"
          />
          <span>5원 적립 완료 · 관심 키워드 더 추가하기</span>
        </span>
        <ChevronRight
          size={16}
          aria-hidden="true"
          className="toss-mission-completed-bar__chevron"
        />
      </Link>
    );
  }

  const executeClaimKeyword = async (cleanKeyword: string) => {
    if (submittingKeyword !== null) return;

    setInlineError(null);
    setSubmittingKeyword(cleanKeyword);

    try {
      let token = getStoredTossSessionToken();
      let hadStoredToken = Boolean(token);
      if (!token) {
        const loginRes = await requestTossAppLogin();
        if (!loginRes.ok || !loginRes.sessionToken) {
          const msg =
            loginRes.message || "토스 로그인 후 5원 리워드를 받을 수 있어요.";
          setInlineError(msg);
          onShowToast?.(msg);
          return;
        }
        token = loginRes.sessionToken;
        onLoginSuccess?.(loginRes);
      }

      const pushAgreement = await requestTossPushAgreement();
      if (pushAgreement === "agreed") {
        await syncTossAnonymousKeyToBackend();
      }

      let res = await claimTossKeywordMission(cleanKeyword, token);
      if (!res && hadStoredToken && !getStoredTossSessionToken()) {
        // 기존 세션 토큰이 만료(401)된 경우 1회 재로그인 후 재시도
        hadStoredToken = false;
        const reloginRes = await requestTossAppLogin();
        if (!reloginRes.ok || !reloginRes.sessionToken) {
          const reloginErr =
            reloginRes.message ||
            "토스 로그인 세션이 만료되어 다시 연결이 필요해요.";
          setInlineError(reloginErr);
          onShowToast?.(reloginErr);
          return;
        }
        onLoginSuccess?.(reloginRes);
        res = await claimTossKeywordMission(
          cleanKeyword,
          reloginRes.sessionToken
        );
      }

      if (!res || !res.ok) {
        const errMsg =
          res?.message ||
          "키워드 알림 등록에 실패했어요. 잠시 후 다시 시도해 주세요.";
        setInlineError(errMsg);
        onShowToast?.(errMsg);
        return;
      }

      onKeywordRegistered?.(cleanKeyword);
      onShowToast?.(formatMissionToast(cleanKeyword, res));
      logTossClick("toss_keyword_mission_claim", {
        keyword: cleanKeyword,
        rewarded: res.rewarded,
        reward_status: res.reward_status,
      });
      maybeRequestTossReview();

      setLocallyClaimed(true);
      setCustomKeyword("");
      setShowCustomInput(false);
      onMissionClaimed?.(cleanKeyword, res);
    } catch {
      const errMsg =
        "네트워크 오류로 등록하지 못했어요. 잠시 후 다시 시도해 주세요.";
      setInlineError(errMsg);
      onShowToast?.(errMsg);
    } finally {
      setSubmittingKeyword(null);
    }
  };

  const handleClaimKeyword = async (rawKeyword: string) => {
    const cleanKeyword = rawKeyword.trim();
    if (!cleanKeyword) {
      setInlineError("관심 상품 키워드를 입력해 주세요.");
      return;
    }
    if (submittingKeyword !== null) return;

    // 미로그인 상태에서는 바로 로그인 창을 띄우지 않고 서비스 소개 인트로 화면을 먼저 노출한다.
    if (!getStoredTossSessionToken() && onRequireLoginIntro) {
      setInlineError(null);
      onRequireLoginIntro(cleanKeyword, () => executeClaimKeyword(cleanKeyword));
      return;
    }

    await executeClaimKeyword(cleanKeyword);
  };

  const handleCustomSubmit = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    void handleClaimKeyword(customKeyword);
  };

  return (
    <section
      className="toss-mission-card"
      data-testid="toss-keyword-mission-card"
      aria-label="관심 상품 5원 미션"
    >
      <div className="toss-mission-card__head">
        <div className="toss-mission-card__title-wrap">
          <h2 className="toss-mission-card__title">
            관심 키워드 등록하고 5원 받기
          </h2>
          <p className="toss-mission-card__sub">
            최저가가 올라오면 토스 알림으로 알려드려요
          </p>
        </div>
      </div>

      <div className="toss-mission-card__chips" role="group" aria-label="추천 관심 상품">
        {TOSS_KEYWORD_MISSION_CHIPS.map((chip) => {
          const isBusy = submittingKeyword === chip;
          return (
            <button
              key={chip}
              type="button"
              disabled={submittingKeyword !== null}
              onClick={() => void handleClaimKeyword(chip)}
              className={`toss-mission-chip${isBusy ? " is-busy" : ""}`}
              data-testid={`toss-mission-chip-${chip}`}
            >
              <span>{isBusy ? "등록 중..." : chip}</span>
            </button>
          );
        })}

        <button
          type="button"
          disabled={submittingKeyword !== null}
          aria-expanded={showCustomInput}
          onClick={() => {
            setInlineError(null);
            setShowCustomInput((prev) => !prev);
          }}
          className={`toss-mission-chip toss-mission-chip--custom${showCustomInput ? " is-open" : ""}`}
          data-testid="toss-mission-custom-toggle"
        >
          {showCustomInput ? (
            <>
              <X size={13} aria-hidden="true" />
              <span>닫기</span>
            </>
          ) : (
            <>
              <Plus size={13} aria-hidden="true" />
              <span>직접 입력</span>
            </>
          )}
        </button>
      </div>

      {showCustomInput && (
        <form
          onSubmit={handleCustomSubmit}
          className="toss-mission-card__form"
          data-testid="toss-mission-custom-form"
        >
          <input
            type="text"
            value={customKeyword}
            onChange={(e) => {
              setCustomKeyword(e.target.value);
              if (inlineError) setInlineError(null);
            }}
            maxLength={30}
            placeholder="원하는 상품명 입력 (예: 에어팟, 프로틴)"
            aria-label="직접 입력할 관심 상품 키워드"
            disabled={submittingKeyword !== null}
            className="toss-mission-card__input"
          />
          <button
            type="submit"
            disabled={submittingKeyword !== null || !customKeyword.trim()}
            className="btn-primary bounce-click toss-mission-card__submit"
          >
            <Check size={14} aria-hidden="true" />
            <span>{submittingKeyword ? "등록 중..." : "등록"}</span>
          </button>
        </form>
      )}

      {inlineError && (
        <p role="alert" className="toss-mission-card__error">
          {inlineError}
        </p>
      )}
    </section>
  );
}
