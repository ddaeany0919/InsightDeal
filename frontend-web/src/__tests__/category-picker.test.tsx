import fs from "node:fs";
import path from "node:path";
import React from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import CategoryPickerBar from "@/app/components/CategoryPickerBar";
import type { CategoryMetaItem } from "@/app/lib/types";

const SAMPLE_CATEGORIES: CategoryMetaItem[] = [
  { key: "전체", label: "전체" },
  { key: "PC용품", label: "PC/하드웨어" },
  { key: "가전제품", label: "가전/TV" },
  { key: "생활용품", label: "생활용품" },
  { key: "음식", label: "식품/건강" },
  { key: "기타", label: "기타" },
];

describe("CategoryPickerBar", () => {
  afterEach(() => {
    cleanup();
  });

  it("선택 수(0개 / 1개 / 2개+)에 따라 트리거 라벨과 활성 상태를 올바르게 표시한다", () => {
    const onToggle = vi.fn();
    const { rerender } = render(
      <CategoryPickerBar
        categories={SAMPLE_CATEGORIES}
        selectedCategories={[]}
        onToggleCategory={onToggle}
      />
    );

    const trigger = screen.getByTestId("category-picker-trigger");
    expect(trigger).toHaveTextContent("카테고리");
    expect(trigger).not.toHaveClass("is-category-active");
    expect(trigger).toHaveAttribute("aria-expanded", "false");

    rerender(
      <CategoryPickerBar
        categories={SAMPLE_CATEGORIES}
        selectedCategories={["PC용품"]}
        onToggleCategory={onToggle}
      />
    );
    expect(trigger).toHaveTextContent("PC/하드웨어");
    expect(trigger).toHaveClass("is-category-active");

    rerender(
      <CategoryPickerBar
        categories={SAMPLE_CATEGORIES}
        selectedCategories={["PC용품", "가전제품"]}
        onToggleCategory={onToggle}
      />
    );
    expect(trigger).toHaveTextContent("카테고리 · 2");
    expect(trigger).toHaveClass("is-category-active");
  });

  it("클릭 시 다이얼로그가 열리고 다중 선택, 전체 보기 초기화, Escape 및 외부 클릭 닫기가 동작한다", () => {
    const onToggle = vi.fn();
    render(
      <div>
        <CategoryPickerBar
          categories={SAMPLE_CATEGORIES}
          selectedCategories={["가전제품"]}
          onToggleCategory={onToggle}
        />
        <button type="button">외부 영역</button>
      </div>
    );

    const trigger = screen.getByTestId("category-picker-trigger");
    fireEvent.click(trigger);

    expect(trigger).toHaveAttribute("aria-expanded", "true");
    const dialog = screen.getByRole("dialog", { name: "카테고리 선택" });
    expect(dialog).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "PC/하드웨어" }));
    expect(onToggle).toHaveBeenCalledWith("PC용품");

    fireEvent.click(screen.getByRole("button", { name: "전체 보기" }));
    expect(onToggle).toHaveBeenCalledWith("전체");

    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "카테고리 선택" })).not.toBeInTheDocument();
    expect(trigger).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(trigger);
    expect(screen.getByRole("dialog", { name: "카테고리 선택" })).toBeInTheDocument();
    fireEvent.mouseDown(screen.getByRole("button", { name: "외부 영역" }));
    expect(screen.queryByRole("dialog", { name: "카테고리 선택" })).not.toBeInTheDocument();
  });

  it("globals.css의 .category-action-bar는 우측 정렬(flex-end)이고 데스크톱 .category-picker-panel은 right: 0; left: auto로 우측 이탈을 방지한다", () => {
    const cssPath = path.resolve(process.cwd(), "src/app/globals.css");
    const css = fs.readFileSync(cssPath, "utf8");

    const actionBarMatch = css.match(/\.category-action-bar\s*\{[^}]*\}/);
    expect(actionBarMatch).not.toBeNull();
    expect(actionBarMatch![0]).toMatch(/justify-content:\s*flex-end;/);

    const desktopPanelMatch = css.match(/\.category-picker-panel\s*\{[^}]*\}/);
    expect(desktopPanelMatch).not.toBeNull();
    expect(desktopPanelMatch![0]).toMatch(/right:\s*0;/);
    expect(desktopPanelMatch![0]).toMatch(/left:\s*auto;/);
  });
});
