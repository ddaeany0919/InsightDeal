"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import type { CategoryMetaItem } from "../lib/types";

export interface CategoryTabSliderProps {
  categories: CategoryMetaItem[];
  selectedCategories: string[];
  onToggleCategory: (categoryKey: string) => void;
  isTossMiniApp?: boolean;
}

interface ScrollMetrics {
  canScrollLeft: boolean;
  canScrollRight: boolean;
  isOverflowing: boolean;
  thumbWidthPct: number;
  thumbOffsetPct: number;
}

const DEFAULT_METRICS: ScrollMetrics = {
  canScrollLeft: false,
  canScrollRight: false,
  isOverflowing: false,
  thumbWidthPct: 100,
  thumbOffsetPct: 0,
};

function measureScrollMetrics(el: HTMLDivElement): ScrollMetrics {
  const scrollWidth = el.scrollWidth;
  const clientWidth = el.clientWidth;
  const scrollLeft = el.scrollLeft;
  const maxScroll = Math.max(0, scrollWidth - clientWidth);

  if (maxScroll <= 2 || scrollWidth <= 0 || clientWidth <= 0) {
    return DEFAULT_METRICS;
  }

  const thumbWidthPct = Math.min(
    100,
    Math.max(14, (clientWidth / scrollWidth) * 100)
  );
  const progress = Math.min(1, Math.max(0, scrollLeft / maxScroll));
  const thumbOffsetPct = progress * (100 - thumbWidthPct);

  return {
    canScrollLeft: scrollLeft > 2,
    canScrollRight: scrollLeft < maxScroll - 2,
    isOverflowing: true,
    thumbWidthPct,
    thumbOffsetPct,
  };
}

/**
 * 상단 카테고리 가로 탭 + 양방향 페이드 + 데스크톱 화살표/휠/하단 인터랙티브 슬라이더 레일
 */
export default function CategoryTabSlider({
  categories,
  selectedCategories,
  onToggleCategory,
  isTossMiniApp = false,
}: CategoryTabSliderProps) {
  const tabsRef = useRef<HTMLDivElement | null>(null);
  const railRef = useRef<HTMLDivElement | null>(null);
  const [metrics, setMetrics] = useState<ScrollMetrics>(DEFAULT_METRICS);
  const [isDraggingRail, setIsDraggingRail] = useState(false);

  const syncScrollMetrics = useCallback(() => {
    const el = tabsRef.current;
    if (!el) return;
    const next = measureScrollMetrics(el);
    setMetrics((prev) =>
      prev.canScrollLeft === next.canScrollLeft &&
      prev.canScrollRight === next.canScrollRight &&
      prev.isOverflowing === next.isOverflowing &&
      Math.abs(prev.thumbWidthPct - next.thumbWidthPct) < 0.2 &&
      Math.abs(prev.thumbOffsetPct - next.thumbOffsetPct) < 0.2
        ? prev
        : next
    );
  }, []);

  useEffect(() => {
    const el = tabsRef.current;
    if (!el) return;

    syncScrollMetrics();

    const handleScroll = () => syncScrollMetrics();
    const handleResize = () => syncScrollMetrics();

    el.addEventListener("scroll", handleScroll, { passive: true });
    window.addEventListener("resize", handleResize);

    let observer: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined") {
      observer = new ResizeObserver(() => syncScrollMetrics());
      observer.observe(el);
    }

    return () => {
      el.removeEventListener("scroll", handleScroll);
      window.removeEventListener("resize", handleResize);
      observer?.disconnect();
    };
  }, [categories, syncScrollMetrics]);

  // 데스크톱에서 카테고리 영역 위 세로 마우스 휠을 가로 스크롤로 전환 (양 끝에서는 페이지 스크롤 양보)
  useEffect(() => {
    const el = tabsRef.current;
    if (!el) return;

    const handleWheel = (e: WheelEvent) => {
      if (e.ctrlKey) return;
      const maxScroll = Math.max(0, el.scrollWidth - el.clientWidth);
      if (maxScroll <= 2) return;
      if (Math.abs(e.deltaY) <= Math.abs(e.deltaX) || e.deltaY === 0) return;

      const canMoveForward = e.deltaY > 0 && el.scrollLeft < maxScroll - 1;
      const canMoveBackward = e.deltaY < 0 && el.scrollLeft > 1;
      if (!canMoveForward && !canMoveBackward) return;

      e.preventDefault();
      el.scrollLeft = Math.max(0, Math.min(maxScroll, el.scrollLeft + e.deltaY));
      syncScrollMetrics();
    };

    el.addEventListener("wheel", handleWheel, { passive: false });
    return () => {
      el.removeEventListener("wheel", handleWheel);
    };
  }, [syncScrollMetrics]);

  const scrollByStep = useCallback(
    (direction: -1 | 1) => {
      const el = tabsRef.current;
      if (!el) return;
      const maxScroll = Math.max(0, el.scrollWidth - el.clientWidth);
      if (maxScroll <= 0) return;

      const step = Math.max(180, Math.round((el.clientWidth || 280) * 0.65));
      const delta = direction * step;

      if (typeof el.scrollBy === "function") {
        el.scrollBy({ left: delta, behavior: "smooth" });
      } else {
        el.scrollLeft = Math.max(0, Math.min(maxScroll, el.scrollLeft + delta));
        syncScrollMetrics();
      }
    },
    [syncScrollMetrics]
  );

  const scrubToClientX = useCallback(
    (clientX: number) => {
      if (!Number.isFinite(clientX)) return;
      const el = tabsRef.current;
      const rail = railRef.current;
      if (!el || !rail) return;

      const rect = rail.getBoundingClientRect();
      if (rect.width <= 0) return;

      const maxScroll = Math.max(0, el.scrollWidth - el.clientWidth);
      if (maxScroll <= 0) return;

      const ratio = Math.min(1, Math.max(0, (clientX - rect.left) / rect.width));
      el.scrollLeft = ratio * maxScroll;
      syncScrollMetrics();
    },
    [syncScrollMetrics]
  );

  useEffect(() => {
    if (!isDraggingRail) return;

    const handlePointerMove = (e: PointerEvent) => {
      scrubToClientX(e.clientX);
    };
    const handlePointerEnd = () => {
      setIsDraggingRail(false);
    };

    window.addEventListener("pointermove", handlePointerMove);
    window.addEventListener("pointerup", handlePointerEnd);
    window.addEventListener("pointercancel", handlePointerEnd);

    return () => {
      window.removeEventListener("pointermove", handlePointerMove);
      window.removeEventListener("pointerup", handlePointerEnd);
      window.removeEventListener("pointercancel", handlePointerEnd);
    };
  }, [isDraggingRail, scrubToClientX]);

  const handleRailPointerDown = useCallback(
    (e: React.PointerEvent<HTMLDivElement>) => {
      if (e.button !== 0 && e.pointerType === "mouse") return;
      e.preventDefault();
      setIsDraggingRail(true);
      scrubToClientX(e.clientX);
    },
    [scrubToClientX]
  );

  return (
    <div className="category-slider-shell">
      <div className="category-slider-track-wrap">
        <div
          ref={tabsRef}
          className={`category-underline-tabs${isDraggingRail ? " is-dragging" : ""}`}
          role="group"
          aria-label="카테고리 필터"
        >
          {categories.map((cat) => {
            const isCatActive =
              cat.key === "전체"
                ? selectedCategories.length === 0
                : selectedCategories.includes(cat.key);
            return (
              <button
                key={cat.key}
                type="button"
                aria-pressed={isCatActive}
                className={`category-underline-tab ${isCatActive ? "active" : ""}`}
                onClick={() => onToggleCategory(cat.key)}
              >
                <span>{cat.label}</span>
              </button>
            );
          })}
        </div>

        <div
          className={`category-slider-fade is-left${metrics.canScrollLeft ? " is-visible" : ""}`}
          aria-hidden="true"
        />
        <div
          className={`category-slider-fade is-right${metrics.canScrollRight ? " is-visible" : ""}`}
          aria-hidden="true"
        />

        {!isTossMiniApp && metrics.canScrollLeft && (
          <button
            type="button"
            className="category-slider-arrow is-left"
            aria-label="이전 카테고리 보기"
            onClick={() => scrollByStep(-1)}
          >
            <ChevronLeft size={14} aria-hidden="true" />
          </button>
        )}

        {!isTossMiniApp && metrics.canScrollRight && (
          <button
            type="button"
            className="category-slider-arrow is-right"
            aria-label="다음 카테고리 보기"
            onClick={() => scrollByStep(1)}
          >
            <ChevronRight size={14} aria-hidden="true" />
          </button>
        )}
      </div>

      {metrics.isOverflowing && (
        <div
          ref={railRef}
          className={`category-slider-rail${isDraggingRail ? " is-dragging" : ""}`}
          data-testid="category-slider-rail"
          aria-hidden="true"
          onPointerDown={handleRailPointerDown}
        >
          <div className="category-slider-track">
            <div
              className="category-slider-thumb"
              style={{
                width: `${metrics.thumbWidthPct}%`,
                left: `${metrics.thumbOffsetPct}%`,
              }}
            />
          </div>
        </div>
      )}
    </div>
  );
}
