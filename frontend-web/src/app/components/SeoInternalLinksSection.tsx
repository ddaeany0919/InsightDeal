"use client";

import { useSyncExternalStore } from "react";
import { isTossMiniAppEnv } from "../lib/tossBridge";

export interface SeoInternalLinksSectionProps {
  isTossMiniApp?: boolean;
}

const subscribeNoop = () => () => {};

function SeoInternalLinksContent() {
  const popularKeywords: readonly string[] = [
    "에어팟",
    "아이폰",
    "갤럭시",
    "아이패드",
    "맥북",
    "모니터",
    "SSD",
    "로봇청소기",
    "한우",
    "제로콜라",
    "생수",
    "삼다수",
    "커피",
    "닭가슴살",
    "햇반",
    "물티슈",
    "화장지",
    "캡슐세제",
    "영양제",
    "유산균",
    "유니클로",
    "지오다노",
    "무신사",
    "나이키",
    "네이버페이",
    "컬쳐랜드",
    "스타벅스",
    "스팀",
  ];

  const categories: ReadonlyArray<{ slug: string; label: string }> = [
    { slug: "food", label: "식품/건강" },
    { slug: "pc", label: "PC/하드웨어" },
    { slug: "appliances", label: "가전/TV" },
    { slug: "living", label: "생활용품" },
    { slug: "fashion", label: "의류/패션" },
    { slug: "beauty", label: "뷰티" },
    { slug: "game-sw", label: "SW/게임" },
    { slug: "mobile-gift", label: "모바일/기프티콘" },
    { slug: "voucher", label: "상품권" },
    { slug: "points", label: "적립/포인트" },
    { slug: "events", label: "이벤트" },
    { slug: "baby", label: "육아/유아용품" },
    { slug: "overseas", label: "해외직구" },
    { slug: "deal-collection", label: "핫딜모음" },
    { slug: "etc", label: "기타" },
  ];

  const chipStyle: React.CSSProperties = {
    display: "inline-flex",
    alignItems: "center",
    minHeight: "34px",
    padding: "5px 12px",
    borderRadius: "var(--radius-pill)",
    border: "1px solid var(--card-border)",
    background: "var(--surface-subtle)",
    color: "var(--text-main)",
    fontSize: "0.82rem",
    fontWeight: 600,
    textDecoration: "none",
    lineHeight: 1.3,
  };

  const utilityLinkStyle: React.CSSProperties = {
    display: "inline-flex",
    alignItems: "center",
    minHeight: "36px",
    padding: "6px 12px",
    borderRadius: "var(--radius-sm)",
    border: "1px solid var(--accent-soft-border)",
    background: "var(--accent-soft-bg)",
    color: "var(--accent)",
    fontSize: "0.82rem",
    fontWeight: 700,
    textDecoration: "none",
  };

  return (
    <section
      aria-label="인기 핫딜 키워드 및 카테고리 바로가기"
      style={{
        margin: "24px auto 20px",
        padding: "18px 20px",
        borderRadius: "var(--radius-md)",
        border: "1px solid var(--card-border)",
        background: "var(--card-bg)",
        display: "flex",
        flexDirection: "column",
        gap: "16px",
      }}
    >
      <div
        style={{
          display: "flex",
          flexDirection: "column",
          gap: "8px",
        }}
      >
        <h2
          style={{
            margin: 0,
            fontSize: "0.95rem",
            fontWeight: 800,
            color: "var(--text-main)",
          }}
        >
          인기 핫딜 키워드 모아보기
        </h2>
        <nav aria-label="인기 핫딜 키워드 링크">
          <ul
            style={{
              listStyle: "none",
              margin: 0,
              padding: 0,
              display: "flex",
              flexWrap: "wrap",
              gap: "8px",
            }}
          >
            {popularKeywords.map((kw) => {
              const normalized = kw.normalize("NFC");
              return (
                <li key={normalized}>
                  <a
                    href={`/hot/${encodeURIComponent(normalized)}`}
                    style={chipStyle}
                  >
                    #{normalized}
                  </a>
                </li>
              );
            })}
          </ul>
        </nav>
      </div>

      <div
        style={{
          display: "flex",
          flexDirection: "column",
          gap: "8px",
        }}
      >
        <h2
          style={{
            margin: 0,
            fontSize: "0.95rem",
            fontWeight: 800,
            color: "var(--text-main)",
          }}
        >
          카테고리별 실시간 특가
        </h2>
        <nav aria-label="카테고리 핫딜 링크">
          <ul
            style={{
              listStyle: "none",
              margin: 0,
              padding: 0,
              display: "flex",
              flexWrap: "wrap",
              gap: "8px",
            }}
          >
            {categories.map((cat) => (
              <li key={cat.slug}>
                <a href={`/category/${cat.slug}`} style={chipStyle}>
                  {cat.label}
                </a>
              </li>
            ))}
          </ul>
        </nav>
      </div>

      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          alignItems: "center",
          gap: "8px",
          paddingTop: "4px",
          borderTop: "1px solid var(--card-border)",
        }}
      >
        <a href="/settings/notifications" style={utilityLinkStyle}>
          웹 무료 키워드 알림 설정
        </a>
        <a
          href="https://play.google.com/apps/testing/com.ddaeany0919.insightdeal"
          target="_blank"
          rel="noopener noreferrer"
          style={utilityLinkStyle}
        >
          Android 앱 베타 테스트 참여
        </a>
        <a href="/rss.xml" style={utilityLinkStyle}>
          실시간 핫딜 RSS
        </a>
      </div>
    </section>
  );
}

function SeoInternalLinksRuntime({
  isTossMiniApp,
}: {
  isTossMiniApp: boolean;
}) {
  const isTossRuntime = useSyncExternalStore(
    subscribeNoop,
    () => isTossMiniAppEnv(),
    () => false
  );

  if (isTossMiniApp || isTossRuntime) {
    return null;
  }

  return <SeoInternalLinksContent />;
}

/**
 * 일반 웹 환경에서만 렌더링되는 SEO 내부 링크 허브 컴포넌트입니다.
 * 빌드타임(NEXT_PUBLIC_TOSS_MINIAPP) 및 런타임(isTossMiniApp) 이중 가드로
 * 앱인토스 번들(.ait) 내 웹 전용 URL 리터럴 잔존을 차단합니다.
 */
export default function SeoInternalLinksSection({
  isTossMiniApp = false,
}: SeoInternalLinksSectionProps) {
  if (process.env.NEXT_PUBLIC_TOSS_MINIAPP !== "true" && !isTossMiniApp) {
    return <SeoInternalLinksRuntime isTossMiniApp={isTossMiniApp} />;
  }
  return null;
}
