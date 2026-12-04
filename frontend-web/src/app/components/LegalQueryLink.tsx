"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { isTossMiniAppEnv } from "../lib/tossBridge";

interface LegalQueryLinkProps {
  href: string;
  className?: string;
  children: React.ReactNode;
  tossChildren?: React.ReactNode;
}

/**
 * 정적 /terms · /privacy 페이지 내 내비게이션 시 ?toss=1 컨텍스트가 유실되지 않도록 유지합니다.
 * 토스 미니앱 호스트에서는 네이티브 뒤로가기 버튼과 중복 인상을 줄 수 있는 라벨을 tossChildren으로 완화합니다.
 */
export default function LegalQueryLink({
  href,
  className,
  children,
  tossChildren,
}: LegalQueryLinkProps) {
  const [resolvedHref, setResolvedHref] = useState(href);
  const [isTossContext, setIsTossContext] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    const inToss = params.get("toss") === "1" || isTossMiniAppEnv();
    if (inToss) {
      const sep = href.includes("?") ? "&" : "?";
      const nextHref = `${href}${sep}toss=1`;
      if (nextHref !== resolvedHref || !isTossContext) {
        const timer = window.setTimeout(() => {
          setResolvedHref(nextHref);
          setIsTossContext(true);
        }, 0);
        return () => window.clearTimeout(timer);
      }
    }
  }, [href, resolvedHref, isTossContext]);

  return (
    <Link href={resolvedHref} prefetch={false} className={className}>
      {isTossContext && tossChildren !== undefined ? tossChildren : children}
    </Link>
  );
}
