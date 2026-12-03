"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { isTossMiniAppEnv } from "../lib/tossBridge";

interface LegalQueryLinkProps {
  href: string;
  className?: string;
  children: React.ReactNode;
}

/**
 * 정적 /terms · /privacy 페이지 내 내비게이션 시 ?toss=1 컨텍스트가 유실되지 않도록 유지합니다.
 */
export default function LegalQueryLink({
  href,
  className,
  children,
}: LegalQueryLinkProps) {
  const [resolvedHref, setResolvedHref] = useState(href);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const params = new URLSearchParams(window.location.search);
    if (params.get("toss") === "1" || isTossMiniAppEnv()) {
      const sep = href.includes("?") ? "&" : "?";
      const next = `${href}${sep}toss=1`;
      if (next !== resolvedHref) {
        const timer = window.setTimeout(() => setResolvedHref(next), 0);
        return () => window.clearTimeout(timer);
      }
    }
  }, [href, resolvedHref]);

  return (
    <Link href={resolvedHref} prefetch={false} className={className}>
      {children}
    </Link>
  );
}
