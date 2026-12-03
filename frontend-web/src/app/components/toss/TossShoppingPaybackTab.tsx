"use client";

import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import {
  createTossPaybackLink,
  fetchTossPaybackDeals,
  getStoredTossSessionToken,
  isValidTossShoppingUrl,
  logTossClick,
  openExternalUrlInToss,
  requestTossAppLogin,
  type TossAppLoginResult,
  type TossMeResponse,
  type TossPaybackClaimItem,
  type TossPaybackDealItem,
} from "../../lib/tossBridge";
import {
  decodeHtmlEntities,
  formatPrice,
  getProxyImageUrl,
  tryApplyFallbackProxyImage,
} from "../../lib/utils";
import BrandImagePlaceholder from "../BrandImagePlaceholder";

export interface TossShoppingPaybackTabProps {
  isTossMiniApp: boolean;
  tossMe: TossMeResponse | null;
  onRefreshMe: (sessionTokenOverride?: string | null) => Promise<TossMeResponse | null>;
  onLoginSuccess?: (loginRes: TossAppLoginResult) => void;
  onShowToast?: (message: string) => void;
}

function getClaimTypeLabel(claimType: string): string {
  const norm = String(claimType || "").toLowerCase();
  if (norm === "keyword_mission") return "키워드 알림 첫 등록";
  if (norm === "shopping_payback") return "토스쇼핑 1만원↑ 구매 적립";
  return claimType || "포인트 적립";
}

function getClaimStatusMeta(status: string): {
  label: "대기" | "지급 완료" | "거절";
  tone: "pending" | "paid" | "rejected";
} {
  const norm = String(status || "").toLowerCase();
  if (norm === "paid" || norm === "completed" || norm === "success") {
    return { label: "지급 완료", tone: "paid" };
  }
  if (
    norm === "rejected" ||
    norm === "failed" ||
    norm === "cancelled" ||
    norm === "canceled"
  ) {
    return { label: "거절", tone: "rejected" };
  }
  return { label: "대기", tone: "pending" };
}

function formatClaimDate(iso?: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return `${d.getMonth() + 1}.${d.getDate()} ${String(d.getHours()).padStart(2, "0")}:${String(
    d.getMinutes()
  ).padStart(2, "0")}`;
}

export default function TossShoppingPaybackTab({
  isTossMiniApp,
  tossMe,
  onRefreshMe,
  onLoginSuccess,
  onShowToast,
}: TossShoppingPaybackTabProps) {
  const [linkInput, setLinkInput] = useState("");
  const [linkError, setLinkError] = useState<string | null>(null);
  const [isCreatingLink, setIsCreatingLink] = useState(false);

  const [deals, setDeals] = useState<TossPaybackDealItem[]>([]);
  const [minOrderKrw, setMinOrderKrw] = useState<number>(10000);
  const [rewardKrw, setRewardKrw] = useState<number>(300);
  const [dealsLoading, setDealsLoading] = useState<boolean>(true);
  const [dealsError, setDealsError] = useState<string | null>(null);
  const [pendingDealId, setPendingDealId] = useState<number | null>(null);
  const [failedThumbs, setFailedThumbs] = useState<Record<number, boolean>>({});
  const [isRefreshingMe, setIsRefreshingMe] = useState(false);
  const [isLoggingIn, setIsLoggingIn] = useState(false);

  const loadPaybackDeals = useCallback(async () => {
    if (!isTossMiniApp) return;
    setDealsLoading(true);
    setDealsError(null);
    const data = await fetchTossPaybackDeals(20);
    if (!data) {
      setDealsError("토스쇼핑 특가 목록을 불러오지 못했어요.");
      setDealsLoading(false);
      return;
    }
    setDeals(Array.isArray(data.deals) ? data.deals : []);
    if (typeof data.min_order_krw === "number" && data.min_order_krw > 0) {
      setMinOrderKrw(data.min_order_krw);
    }
    if (typeof data.reward_krw === "number" && data.reward_krw > 0) {
      setRewardKrw(data.reward_krw);
    }
    setDealsLoading(false);
  }, [isTossMiniApp]);

  useEffect(() => {
    if (!isTossMiniApp) return;
    void loadPaybackDeals();
  }, [isTossMiniApp, loadPaybackDeals]);

  if (!isTossMiniApp) {
    return null;
  }

  const ensureAuthenticatedSession = async (): Promise<string | null> => {
    const existing = getStoredTossSessionToken();
    if (existing) return existing;

    const loginRes = await requestTossAppLogin();
    if (!loginRes.ok || !loginRes.sessionToken) {
      const msg =
        loginRes.message || "토스 로그인 연결 후 적립 링크를 생성할 수 있어요.";
      onShowToast?.(msg);
      return null;
    }
    onLoginSuccess?.(loginRes);
    if (!onLoginSuccess) {
      void onRefreshMe(loginRes.sessionToken);
    }
    return loginRes.sessionToken;
  };

  const handleManualLogin = async () => {
    if (isLoggingIn || isCreatingLink || pendingDealId !== null) return;
    setIsLoggingIn(true);
    try {
      const loginRes = await requestTossAppLogin();
      if (!loginRes.ok || !loginRes.sessionToken) {
        onShowToast?.(
          loginRes.message || "토스 로그인 연결을 완료하지 못했어요."
        );
        return;
      }
      onLoginSuccess?.(loginRes);
      await onRefreshMe(loginRes.sessionToken);
      onShowToast?.("토스 로그인이 연결되었어요!");
    } finally {
      setIsLoggingIn(false);
    }
  };

  const openPaybackTrackingUrl = async (
    targetUrl: string,
    dealId?: number | null
  ): Promise<boolean> => {
    const hadStoredToken = Boolean(getStoredTossSessionToken());
    let token = await ensureAuthenticatedSession();
    if (!token) return false;

    let res = await createTossPaybackLink(targetUrl, dealId ?? null, token);
    if (!res && hadStoredToken && !getStoredTossSessionToken()) {
      const relogin = await requestTossAppLogin();
      if (!relogin.ok || !relogin.sessionToken) {
        const reloginErr =
          relogin.message ||
          "토스 로그인 세션이 만료되어 다시 연결이 필요해요.";
        onShowToast?.(reloginErr);
        if (!dealId) setLinkError(reloginErr);
        return false;
      }
      token = relogin.sessionToken;
      onLoginSuccess?.(relogin);
      res = await createTossPaybackLink(targetUrl, dealId ?? null, token);
    }

    if (!res || !res.ok || !res.tracking_url) {
      const errMsg =
        res?.message ||
        (!res
          ? "네트워크 오류로 적립 링크를 생성하지 못했어요. 잠시 후 다시 시도해 주세요."
          : "적립 링크를 생성하지 못했어요. 토스쇼핑 상품 링크인지 확인해 주세요.");
      onShowToast?.(errMsg);
      if (!dealId) {
        setLinkError(errMsg);
      }
      return false;
    }

    setLinkError(null);
    logTossClick("toss_shopping_payback_outbound", {
      deal_id: dealId ?? 0,
      partner_ref_id: res.partner_ref_id || "",
    });

    const handled = openExternalUrlInToss(res.tracking_url);
    if (!handled && typeof window !== "undefined") {
      window.open(res.tracking_url, "_blank", "noopener,noreferrer");
    }

    onShowToast?.(
      "토스쇼핑 적립 링크로 이동해요 (1만 원 이상 구매확정 시 300원 적립)"
    );
    void onRefreshMe(token);
    return true;
  };

  const handleLinkSubmit = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const trimmed = linkInput.trim();
    if (!isValidTossShoppingUrl(trimmed)) {
      setLinkError(
        "https://toss.shopping/... 또는 https://service.toss.im/shopping-discovery/... 링크만 사용할 수 있어요."
      );
      return;
    }
    if (isCreatingLink || isLoggingIn || pendingDealId !== null) return;
    setLinkError(null);
    setIsCreatingLink(true);
    try {
      const ok = await openPaybackTrackingUrl(trimmed, null);
      if (ok) {
        setLinkInput("");
      }
    } finally {
      setIsCreatingLink(false);
    }
  };

  const handleDealBuyClick = async (deal: TossPaybackDealItem) => {
    const targetUrl = String(
      deal.ecommerce_url ||
        deal.ecommerce_link ||
        deal.post_url ||
        deal.post_link ||
        ""
    ).trim();
    if (!targetUrl) {
      onShowToast?.("구매 링크가 없는 상품이에요.");
      return;
    }
    if (pendingDealId !== null || isLoggingIn || isCreatingLink) return;
    setPendingDealId(deal.id);
    try {
      await openPaybackTrackingUrl(targetUrl, deal.id);
    } finally {
      setPendingDealId(null);
    }
  };

  const handleRefreshStatus = async () => {
    if (isRefreshingMe) return;
    const hadToken = Boolean(getStoredTossSessionToken());
    setIsRefreshingMe(true);
    try {
      const me = await onRefreshMe();
      if (hadToken && !me && !getStoredTossSessionToken()) {
        onShowToast?.("토스 로그인 세션이 만료되어 다시 연결이 필요해요.");
      }
    } finally {
      setIsRefreshingMe(false);
    }
  };

  const effectiveMinOrder = tossMe?.payback_min_order_krw ?? minOrderKrw;
  const effectiveReward = tossMe?.payback_reward_krw ?? rewardKrw;
  const minOrderLabel =
    effectiveMinOrder === 10000
      ? "1만 원"
      : `${effectiveMinOrder.toLocaleString("ko-KR")}원`;
  const rewardLabel = `${effectiveReward.toLocaleString("ko-KR")}원`;
  const isAuthenticated = Boolean(
    tossMe?.authenticated || getStoredTossSessionToken()
  );
  const claims: TossPaybackClaimItem[] = Array.isArray(tossMe?.claims)
    ? tossMe.claims
    : [];

  return (
    <div
      className="toss-payback-view"
      data-testid="toss-shopping-payback-tab"
    >
      {/* 상단 핵심 안내 블록 */}
      <section className="toss-payback-banner" aria-label="토스쇼핑 300원 페이백 안내">
        <h2 className="toss-payback-banner__title">
          토스쇼핑 {minOrderLabel} 이상 구매 시 {rewardLabel}
        </h2>
        <p className="toss-payback-banner__sub">
          링크를 붙여넣거나 아래 상품에서 구매확정하면 적립돼요
        </p>
      </section>

      {/* 링크 붙여넣기 변환 박스 */}
      <section className="toss-payback-card" aria-label="토스쇼핑 링크 적립 변환">
        <div className="toss-payback-card__head">
          <h3 className="toss-payback-card__title">
            토스쇼핑 상품 링크 붙여넣기
          </h3>
        </div>
        <form onSubmit={handleLinkSubmit} className="toss-payback-link-form">
          <input
            type="url"
            value={linkInput}
            onChange={(e) => {
              setLinkInput(e.target.value);
              if (linkError) setLinkError(null);
            }}
            placeholder="https://toss.shopping/... 링크 붙여넣기"
            aria-label="토스쇼핑 상품 링크"
            disabled={isCreatingLink}
            className="toss-payback-link-input"
          />
          <button
            type="submit"
            disabled={isCreatingLink || isLoggingIn || pendingDealId !== null || !linkInput.trim()}
            className="toss-payback-link-submit"
          >
            {isCreatingLink ? "링크 생성 중..." : "적립 링크 열기"}
          </button>
        </form>
        {linkError && (
          <p role="alert" className="toss-payback-error">
            {linkError}
          </p>
        )}
      </section>

      {/* 내 적립 현황 */}
      <section className="toss-payback-card" aria-label="내 적립 현황">
        <div className="toss-payback-card__head">
          <h3 className="toss-payback-card__title">내 적립 현황</h3>
          <button
            type="button"
            onClick={() => void handleRefreshStatus()}
            disabled={isRefreshingMe}
            className="toss-payback-refresh-btn"
            aria-label="적립 현황 새로고침"
          >
            <RefreshCw
              size={13}
              aria-hidden="true"
              className={isRefreshingMe ? "spin-animation" : ""}
            />
            <span>새로고침</span>
          </button>
        </div>

        <div className="toss-payback-stats">
          <div className="toss-payback-stat">
            <span className="toss-payback-stat__label">대기 중</span>
            <strong className="toss-payback-stat__value">
              {tossMe?.pending_count ?? 0}건
            </strong>
          </div>
          <div className="toss-payback-stat">
            <span className="toss-payback-stat__label">지급 완료</span>
            <strong className="toss-payback-stat__value is-accent">
              {(tossMe?.paid_total_krw ?? 0).toLocaleString("ko-KR")}원
            </strong>
          </div>
        </div>

        {!isAuthenticated ? (
          <div className="toss-payback-login-prompt">
            <p className="toss-payback-empty-text">
              토스 로그인을 연결하면 내 적립 현황을 확인할 수 있어요.
            </p>
            <button
              type="button"
              onClick={() => void handleManualLogin()}
              disabled={isLoggingIn || isCreatingLink || pendingDealId !== null}
              className="toss-payback-login-btn"
            >
              {isLoggingIn ? "연결 중..." : "토스 로그인 연결하기"}
            </button>
          </div>
        ) : claims.length === 0 ? (
          <p className="toss-payback-empty-text">
            아직 적립 내역이 없어요.
          </p>
        ) : (
          <ul className="toss-payback-claims" data-testid="toss-payback-claims-list">
            {claims.map((claim) => {
              const statusMeta = getClaimStatusMeta(claim.status);
              const dateLabel = formatClaimDate(claim.paid_at || claim.created_at);
              return (
                <li key={String(claim.id)} className="toss-payback-claim-item">
                  <div className="toss-payback-claim-item__info">
                    <strong className="toss-payback-claim-item__type">
                      {getClaimTypeLabel(claim.claim_type)}
                    </strong>
                    <span className="toss-payback-claim-item__meta">
                      {typeof claim.order_amount_krw === "number" &&
                      claim.order_amount_krw > 0
                        ? `주문 ${claim.order_amount_krw.toLocaleString("ko-KR")}원`
                        : "이벤트 적립"}
                      {dateLabel ? ` · ${dateLabel}` : ""}
                    </span>
                  </div>
                  <div className="toss-payback-claim-item__right">
                    <span className="toss-payback-claim-item__amount">
                      +{Number(claim.amount_krw || 0).toLocaleString("ko-KR")}원
                    </span>
                    <span
                      className={`toss-payback-status-badge is-${statusMeta.tone}`}
                    >
                      {statusMeta.label}
                    </span>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      {/* 진행 중인 토스쇼핑 핫딜 목록 */}
      <section className="toss-payback-card" aria-label="토스쇼핑 적립 가능 특가">
        <div className="toss-payback-card__head">
          <h3 className="toss-payback-card__title">적립 가능한 상품</h3>
        </div>

        {dealsLoading ? (
          <p className="toss-payback-empty-text">
            상품을 불러오는 중이에요...
          </p>
        ) : dealsError ? (
          <div className="toss-payback-login-prompt">
            <p className="toss-payback-error">{dealsError}</p>
            <button
              type="button"
              onClick={() => void loadPaybackDeals()}
              className="toss-payback-refresh-btn"
            >
              다시 시도
            </button>
          </div>
        ) : deals.length === 0 ? (
          <p className="toss-payback-empty-text">
            현재 등록된 토스쇼핑 상품이 없어요. 위 입력창에 상품 링크를 붙여넣어 보세요.
          </p>
        ) : (
          <ul className="toss-payback-deals" data-testid="toss-payback-deals-list">
            {deals.map((deal) => {
              const titleText = decodeHtmlEntities(deal.title || "토스쇼핑 특가");
              const priceText = formatPrice(
                deal.price ?? "",
                deal.currency || "KRW",
                titleText
              );
              const thumbUrl = deal.image_url
                ? getProxyImageUrl(deal.image_url)
                : "";
              const isThumbFailed = Boolean(failedThumbs[deal.id]);
              const isBusy = pendingDealId === deal.id;

              return (
                <li key={deal.id} className="toss-payback-deal-item">
                  {thumbUrl && !isThumbFailed ? (
                    /* eslint-disable-next-line @next/next/no-img-element */
                    <img
                      src={thumbUrl}
                      alt=""
                      aria-hidden="true"
                      loading="lazy"
                      decoding="async"
                      referrerPolicy="no-referrer"
                      onError={(e) => {
                        if (
                          !tryApplyFallbackProxyImage(
                            e.currentTarget,
                            deal.image_url,
                            thumbUrl
                          )
                        ) {
                          setFailedThumbs((prev) => ({
                            ...prev,
                            [deal.id]: true,
                          }));
                        }
                      }}
                      className="toss-payback-deal-thumb"
                    />
                  ) : (
                    <div
                      className="toss-payback-deal-thumb is-placeholder"
                      aria-hidden="true"
                    >
                      <BrandImagePlaceholder
                        compact
                        shopName={deal.shop_name || "토스쇼핑"}
                        category={deal.category}
                      />
                    </div>
                  )}

                  <div className="toss-payback-deal-body">
                    <p className="toss-payback-deal-title">{titleText}</p>
                    <div className="toss-payback-deal-footer">
                      <div className="toss-payback-deal-price-wrap">
                        <strong className="toss-payback-deal-price">
                          {priceText || "가격 확인"}
                        </strong>
                        <span className="toss-payback-deal-reward">
                          {rewardLabel} 적립
                        </span>
                      </div>
                      <button
                        type="button"
                        disabled={pendingDealId !== null || isLoggingIn || isCreatingLink}
                        onClick={() => void handleDealBuyClick(deal)}
                        className="toss-payback-deal-buy"
                      >
                        {isBusy ? "이동 중..." : "구매하기"}
                      </button>
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
