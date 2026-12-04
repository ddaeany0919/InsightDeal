"use client";

import React, { useEffect, useId, useMemo, useRef, useState } from "react";
import { Check, ChevronDown, LayoutGrid, X } from "lucide-react";
import type { CategoryMetaItem } from "../lib/types";

export interface CategoryPickerBarProps {
  categories: CategoryMetaItem[];
  selectedCategories: string[];
  onToggleCategory: (categoryKey: string) => void;
  isTossMiniApp?: boolean;
}

/**
 * 상단 카테고리 피커 (안 A):
 * - 1버튼 트리거(`[카테고리 ▾]`)로 선택 개수/단일 카테고리명을 직관적으로 표시
 * - 데스크톱(>768px)에서는 다열 팝오버, 모바일/토스(<=768px)에서는 바텀시트로 전환
 */
export default function CategoryPickerBar({
  categories,
  selectedCategories,
  onToggleCategory,
  isTossMiniApp = false,
}: CategoryPickerBarProps) {
  const [isOpen, setIsOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const panelId = useId();

  const triggerLabel = useMemo(() => {
    if (selectedCategories.length === 0) return "카테고리";
    if (selectedCategories.length === 1) {
      const targetKey = selectedCategories[0];
      const matched = categories.find((c) => c.key === targetKey);
      return matched?.label || targetKey;
    }
    return `카테고리 · ${selectedCategories.length}`;
  }, [categories, selectedCategories]);

  useEffect(() => {
    if (!isOpen) return;

    const handlePointerDown = (e: MouseEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setIsOpen(false);
      }
    };

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        setIsOpen(false);
        triggerRef.current?.focus();
      }
    };

    document.addEventListener("mousedown", handlePointerDown);
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [isOpen]);

  const hasSelection = selectedCategories.length > 0;

  return (
    <div
      ref={wrapRef}
      className={`category-picker-wrap${isTossMiniApp ? " is-toss" : ""}`}
    >
      <button
        ref={triggerRef}
        type="button"
        data-testid="category-picker-trigger"
        aria-expanded={isOpen}
        aria-haspopup="dialog"
        aria-controls={panelId}
        onClick={() => setIsOpen((prev) => !prev)}
        className={`category-action-pill category-picker-trigger bounce-click${
          hasSelection ? " is-category-active" : ""
        }${isOpen ? " is-open" : ""}`}
      >
        <LayoutGrid size={14} aria-hidden="true" />
        <span className="category-picker-trigger-label">{triggerLabel}</span>
        <ChevronDown
          size={14}
          aria-hidden="true"
          className={`category-picker-chevron${isOpen ? " is-rotated" : ""}`}
        />
      </button>

      {isOpen && (
        <>
          <div
            className="category-picker-backdrop"
            aria-hidden="true"
            onClick={() => setIsOpen(false)}
          />
          <div
            id={panelId}
            role="dialog"
            aria-label="카테고리 선택"
            className="category-picker-panel"
          >
            <div className="category-picker-header">
              <div className="category-picker-title-row">
                <h2 className="category-picker-title">카테고리 선택</h2>
                {hasSelection && (
                  <span className="category-picker-count-badge">
                    {selectedCategories.length}개 선택
                  </span>
                )}
              </div>
              <div className="category-picker-header-actions">
                <button
                  type="button"
                  className="category-picker-reset-btn"
                  disabled={!hasSelection}
                  onClick={() => onToggleCategory("전체")}
                >
                  전체 보기
                </button>
                <button
                  type="button"
                  className="category-picker-close-btn"
                  aria-label="카테고리 선택 닫기"
                  onClick={() => {
                    setIsOpen(false);
                    triggerRef.current?.focus();
                  }}
                >
                  <X size={16} aria-hidden="true" />
                </button>
              </div>
            </div>

            <div
              className="category-picker-grid"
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
                    className={`category-picker-option${isCatActive ? " active" : ""}`}
                    onClick={() => onToggleCategory(cat.key)}
                  >
                    <span className="category-picker-option-label">{cat.label}</span>
                    {isCatActive && (
                      <Check
                        size={14}
                        strokeWidth={2.6}
                        aria-hidden="true"
                        className="category-picker-option-check"
                      />
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
