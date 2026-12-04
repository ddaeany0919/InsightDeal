import type { Metadata, Viewport } from "next";
import "./globals.css";
import SwUpdateManager from "./components/SwUpdateManager";

const isTossMiniApp = process.env.NEXT_PUBLIC_TOSS_MINIAPP === "true";

const THEME_INIT_SCRIPT = `(function(){try{var t=localStorage.getItem('insightdeal_theme');var r=document.documentElement;if(t==='light'||t==='dark'||t==='amoled'){r.dataset.theme=t;r.style.colorScheme=(t==='light'?'light':'dark');}else{delete r.dataset.theme;r.style.colorScheme=window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';}}catch(e){}})();`;

const WEBSITE_JSON_LD = {
  "@context": "https://schema.org",
  "@type": "WebSite",
  name: "얼만데",
  alternateName: ["얼만데 핫딜", "InsightDeal", "eolmande"],
  url: "https://eolmande.pages.dev/",
  description: "주요 커뮤니티 14곳의 실시간 핫딜을 한눈에 모아보세요 — 얼만데",
  inLanguage: "ko-KR",
  potentialAction: {
    "@type": "SearchAction",
    target: "https://eolmande.pages.dev/hot/{search_term_string}",
    "query-input": "required name=search_term_string",
  },
};

export const metadata: Metadata = {
  metadataBase: new URL("https://eolmande.pages.dev"),
  alternates: {
    canonical: "https://eolmande.pages.dev/",
  },
  verification: {
    google: "WOTFxiduE4nBRXdLrl-9RMxbWKYRkylVkGnhffnwoFg",
    other: {
      "naver-site-verification": "bdf1fe9324c0500fc73c44722dc645d56595884d",
    },
  },
  title: "얼만데 - 실시간 핫딜 모아보기",
  applicationName: "얼만데",
  description: "주요 커뮤니티 14곳의 실시간 핫딜을 한눈에 모아보세요 — 얼만데",
  keywords: [
    "얼만데",
    "핫딜",
    "스마트쇼핑",
    "할인",
    "이벤트",
    "뽐뿌",
    "뽐뿌해외",
    "알리뽐뿌",
    "펨코",
    "루리웹",
    "퀘이사존",
    "클리앙",
    "빠삭",
    "딜바다",
    "어미새",
    "쿨엔조이",
    "아카라이브",
  ],
  icons: {
    icon: [
      { url: "/favicon.ico" },
      { url: "/favicon-96x96.png", sizes: "96x96", type: "image/png" },
    ],
    shortcut: "/favicon.ico",
    apple: "/apple-touch-icon.png",
  },
  appleWebApp: {
    title: "얼만데",
    statusBarStyle: "default",
  },
  openGraph: {
    siteName: "얼만데",
    url: "https://eolmande.pages.dev/",
    title: "얼만데 - 실시간 핫딜 모아보기",
    description: "주요 커뮤니티 14곳의 실시간 핫딜을 한눈에 모아보세요 — 얼만데",
    type: "website",
    locale: "ko_KR",
    images: [
      {
        url: "/icon-512x512.png",
        width: 512,
        height: 512,
        alt: "얼만데 - 실시간 핫딜 모아보기",
      },
    ],
  },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  ...(isTossMiniApp ? { maximumScale: 2 } : {}),
  viewportFit: "cover",
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#F2F4F6" },
    { media: "(prefers-color-scheme: dark)", color: "#101318" },
  ],
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="ko" suppressHydrationWarning>
      <head>
        <link
          rel="alternate"
          type="application/rss+xml"
          title="얼만데 실시간 핫딜 RSS"
          href="https://eolmande.pages.dev/rss.xml"
        />
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(WEBSITE_JSON_LD) }}
        />
      </head>
      <body>
        {children}
        <SwUpdateManager />
      </body>
    </html>
  );
}
