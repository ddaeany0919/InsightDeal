import React from "react";
import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import CategoryTabSlider from "@/app/components/CategoryTabSlider";
import type { CategoryMetaItem } from "@/app/lib/types";

const SAMPLE_CATEGORIES: CategoryMetaItem[] = [
  { key: "전체", label: "전체" },
  { key: "컴퓨터", label: "PC/하드웨어" },
  { key: "가전제품", label: "가전/TV" },
  { key: "생활용품", label: "생활용품" },
  { key: "의류/패션", label: "의류/패션" },
  { key: "화장품/뷰티", label: "뷰티" },
  { key: "모바일/기프티콘", label: "모바일/기프티콘" },
  { key: "상품권", label: "상품권" },
  { key: "적립", label: "적립/포인트" },
  { key: "이벤트", label: "이벤트" },
  { key: "육아", label: "육아/유아용품" },
  { key: "해외직구", label: "해외직구" },
  { key: "식품/음료", label: "식품/음료" },
  { key: "디지털/게임", label: "디지털/게임" },
  { key: "알리/모음", label: "핫딜모음" },
  { key: "기타", label: "기타" },
];

function setupScrollMetrics(
  tabsEl: HTMLElement,
  {
    clientWidth,
    scrollWidth,
    initialScrollLeft = 0,
  }: { clientWidth: number; scrollWidth: number; initialScrollLeft?: number }
) {
  let scrollLeftValue = initialScrollLeft;
  Object.defineProperties(tabsEl, {
    clientWidth: { configurable: true, get: () => clientWidth },
    scrollWidth: { configurable: true, get: () => scrollWidth },
    scrollLeft: {
      configurable: true,
      get: () => scrollLeftValue,
      set: (val: number) => {
        scrollLeftValue = val;
      },
    },
  });
  return () => scrollLeftValue;
}

describe("CategoryTabSlider", () => {
  afterEach(() => {
    cleanup();
  });

  it("16개 카테고리를 렌더링하고 클릭 시 선택 토글 콜백을 호출한다", () => {
    const onToggle = vi.fn();
    render(
      <CategoryTabSlider
        categories={SAMPLE_CATEGORIES}
        selectedCategories={["이벤트", "육아"]}
        onToggleCategory={onToggle}
      />
    );

    const tabs = screen
      .getByRole("group", { name: "카테고리 필터" })
      .querySelectorAll(".category-underline-tab");
    expect(tabs.length).toBe(16);

    const eventBtn = screen.getByRole("button", { name: "이벤트" });
    expect(eventBtn).toHaveAttribute("aria-pressed", "true");
    expect(eventBtn).toHaveClass("active");

    fireEvent.click(screen.getByRole("button", { name: "PC/하드웨어" }));
    expect(onToggle).toHaveBeenCalledWith("컴퓨터");
  });

  it("가로 오버플로우 시 슬라이더 레일과 우측 화살표가 표시되고 클릭으로 좌우 이동한다", () => {
    const onToggle = vi.fn();
    const { container } = render(
      <CategoryTabSlider
        categories={SAMPLE_CATEGORIES}
        selectedCategories={[]}
        onToggleCategory={onToggle}
      />
    );

    const tabsEl = container.querySelector(".category-underline-tabs") as HTMLElement;
    const getScrollLeft = setupScrollMetrics(tabsEl, {
      clientWidth: 400,
      scrollWidth: 1000,
      initialScrollLeft: 0,
    });

    fireEvent(window, new Event("resize"));

    const rail = screen.getByTestId("category-slider-rail");
    expect(rail).toBeInTheDocument();

    const nextBtn = screen.getByRole("button", { name: "다음 카테고리 보기" });
    expect(nextBtn).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "이전 카테고리 보기" })
    ).not.toBeInTheDocument();

    // 우측 화살표 클릭 시 앞으로 이동하고 좌측 화살표가 나타난다
    fireEvent.click(nextBtn);
    expect(getScrollLeft()).toBeGreaterThan(0);

    const prevBtn = screen.getByRole("button", { name: "이전 카테고리 보기" });
    expect(prevBtn).toBeInTheDocument();

    // 슬라이더 레일 클릭 시 해당 비율 위치로 스크롤 이동 (jsdom PointerEvent 미지원 대응으로 MouseEvent 기반 pointerdown 전달)
    vi.spyOn(rail, "getBoundingClientRect").mockReturnValue({
      left: 0,
      right: 400,
      top: 0,
      bottom: 10,
      width: 400,
      height: 10,
      x: 0,
      y: 0,
      toJSON: () => ({}),
    });
    const pointerDownEvt = new MouseEvent("pointerdown", {
      bubbles: true,
      cancelable: true,
      clientX: 300,
      button: 0,
    });
    fireEvent(rail, pointerDownEvt);
    expect(getScrollLeft()).toBe(450); // 0.75 * (1000 - 400)
  });

  it("앱인토스 환경에서는 화살표 버튼을 숨기고 하단 슬라이더 레일만 노출한다", () => {
    const onToggle = vi.fn();
    const { container } = render(
      <CategoryTabSlider
        categories={SAMPLE_CATEGORIES}
        selectedCategories={[]}
        onToggleCategory={onToggle}
        isTossMiniApp={true}
      />
    );

    const tabsEl = container.querySelector(".category-underline-tabs") as HTMLElement;
    setupScrollMetrics(tabsEl, {
      clientWidth: 320,
      scrollWidth: 960,
      initialScrollLeft: 120,
    });

    fireEvent(window, new Event("resize"));

    expect(screen.getByTestId("category-slider-rail")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "다음 카테고리 보기" })
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "이전 카테고리 보기" })
    ).not.toBeInTheDocument();
  });
});
