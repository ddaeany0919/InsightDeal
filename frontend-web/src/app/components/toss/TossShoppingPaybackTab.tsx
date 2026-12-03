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
  type TossPaybackDealItem,
} from "../../lib/tossBridge";
import {
  decodeHtmlEntities,
  formatDisplayShippingFee,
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

export default function TossShoppingPaybackTab({
  isTossMiniApp,
  tossMe: _tossMe,
  onRefreshMe,
  onLoginSuccess,
  onShowToast,
}: TossShoppingPaybackTabProps) {
  void _tossMe;
  const [deals, setDeals] = useState<TossPaybackDealItem[]>([]);
  const [dealsLoading, setDealsLoading] = useState<boolean>(true);
  const [dealsError, setDealsError] = useState<string | null>(null);
  const [pendingDealId, setPendingDealId] = useState<number | null>(null);
  const [failedThumbs, setFailedThumbs] = useState<Record<number, boolean>>({});

  const loadShoppingDeals = useCallback(async () => {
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
    setDealsLoading(false);
  }, [isTossMiniApp]);

  useEffect(() => {
    if (!isTossMiniApp) return;
    void loadShoppingDeals();
  }, [isTossMiniApp, loadShoppingDeals]);

  if (!isTossMiniApp) {
    return null;
  }

  const openUrlExternally = (url: string) => {
    const handled = openExternalUrlInToss(url);
    if (!handled && typeof window !== "undefined") {
      window.open(url, "_blank", "noopener,noreferrer");
    }
  };

  const ensureAuthenticatedSession = async (): Promise<string | null> => {
    const existing = getStoredTossSessionToken();
    if (existing) return existing;

    const loginRes = await requestTossAppLogin();
    if (!loginRes.ok || !loginRes.sessionToken) {
      return null;
    }
    onLoginSuccess?.(loginRes);
    if (!onLoginSuccess) {
      void onRefreshMe(loginRes.sessionToken);
    }
    return loginRes.sessionToken;
  };

  const openShoppingOutboundUrl = async (
    targetUrl: string,
    dealId?: number | null
  ): Promise<boolean> => {
    const hadStoredToken = Boolean(getStoredTossSessionToken());
    let token = await ensureAuthenticatedSession();
    let res = token
      ? await createTossPaybackLink(targetUrl, dealId ?? null, token)
      : null;

    if (token && !res && hadStoredToken && !getStoredTossSessionToken()) {
      const relogin = await requestTossAppLogin();
      if (relogin.ok && relogin.sessionToken) {
        token = relogin.sessionToken;
        onLoginSuccess?.(relogin);
        res = await createTossPaybackLink(targetUrl, dealId ?? null, token);
      }
    }

    if (res && res.ok && res.tracking_url) {
      logTossClick("toss_shopping_payback_outbound", {
        deal_id: dealId ?? 0,
        partner_ref_id: res.partner_ref_id || "",
      });
      openUrlExternally(res.tracking_url);
      if (token) {
        void onRefreshMe(token);
      }
      return true;
    }

    if (isValidTossShoppingUrl(targetUrl)) {
      logTossClick("toss_shopping_payback_outbound", {
        deal_id: dealId ?? 0,
        fallback_direct: true,
      });
      openUrlExternally(targetUrl);
      return true;
    }

    onShowToast?.(
      res?.message || "상품 링크를 열지 못했어요. 잠시 후 다시 시도해 주세요."
    );
    return false;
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
    if (pendingDealId !== null) return;
    setPendingDealId(deal.id);
    try {
      await openShoppingOutboundUrl(targetUrl, deal.id);
    } finally {
      setPendingDealId(null);
    }
  };

  return (
    <div
      className="toss-payback-view"
      data-testid="toss-shopping-payback-tab"
    >
      {/* 상단 핵심 안내 블록 */}
      <section className="toss-payback-banner" aria-label="토스쇼핑 특가 안내">
        <h2 className="toss-payback-banner__title">
          토스쇼핑 특가
        </h2>
        <p className="toss-payback-banner__sub">
          실시간 토스쇼핑 특가 모음
        </p>
      </section>

      {/* 진행 중인 토스쇼핑 특가 목록 */}
      <section className="toss-payback-card" aria-label="실시간 토스쇼핑 특가 목록">
        <div className="toss-payback-card__head">
          <h3 className="toss-payback-card__title">실시간 특가 상품</h3>
          <button
            type="button"
            onClick={() => void loadShoppingDeals()}
            disabled={dealsLoading}
            className="toss-payback-refresh-btn"
            aria-label="토스쇼핑 특가 새로고침"
          >
            <RefreshCw
              size={13}
              aria-hidden="true"
              className={dealsLoading ? "spin-animation" : ""}
            />
            <span>새로고침</span>
          </button>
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
              onClick={() => void loadShoppingDeals()}
              className="toss-payback-refresh-btn"
            >
              다시 시도
            </button>
          </div>
        ) : deals.length === 0 ? (
          <p className="toss-payback-empty-text">
            현재 등록된 토스쇼핑 특가 상품이 없어요. 잠시 후 다시 확인해 주세요.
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
                        {(() => {
                          const shippingText = formatDisplayShippingFee(deal.shipping_fee);
                          return shippingText ? (
                            <span className="toss-payback-deal-shipping">
                              {shippingText}
                            </span>
                          ) : null;
                        })()}
                      </div>
                      <button
                        type="button"
                        disabled={pendingDealId !== null}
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
