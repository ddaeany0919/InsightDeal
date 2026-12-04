import React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import DealDetailModal from "@/app/components/DealDetailModal";
import NotificationSettingsPage from "@/app/settings/notifications/page";
import type { Deal, RawDealApiResponse } from "@/app/lib/types";
import {
  extractPriceFromTitle,
  getFallbackProxyImageUrl,
  getProxyImageUrl,
  mapRawDealToDeal,
  polishDealBodyText,
  resolveOutboundUrl,
  tryApplyFallbackProxyImage,
} from "@/app/lib/utils";

vi.mock("next/link", () => ({
  default: ({
    href,
    children,
    prefetch,
    ...rest
  }: React.AnchorHTMLAttributes<HTMLAnchorElement> & {
    href: string;
    prefetch?: boolean;
  }) => (
    <a
      href={href}
      data-prefetch={prefetch !== undefined ? String(prefetch) : undefined}
      {...rest}
    >
      {children}
    </a>
  ),
}));

describe("DTO 1-RTT/이중 키/이미지 전 구간/DND 표준 카피 계약 검증", () => {
  it("mapRawDealToDeal은 1-RTT 요약 필, 이중 키 및 레거시 '여행.해외핫딜'->'해외직구' 매핑을 지원한다", () => {
    const raw: RawDealApiResponse = {
      id: 5001,
      title: "[알리] 미니 PC 특가",
      price: 0,
      is_free: true,
      category: "여행.해외핫딜",
      site_name: "알리뽐뿌",
      buyCount: 7,
      saveCount: 3,
      userVote: "buy",
      commentCount: 4,
      historyCount: 2,
      is_search_fallback: true,
      indexed_at: "2026-11-19T12:00:00Z",
    };

    const mapped = mapRawDealToDeal(raw);
    expect(mapped.category).toBe("해외직구");
    expect(mapped.isFree).toBe(true);
    expect(mapped.price).toBe("0");
    expect(mapped.buyCount).toBe(7);
    expect(mapped.passCount).toBe(3);
    expect(mapped.userVote).toBe("buy");
    expect(mapped.commentCount).toBe(4);
    expect(mapped.historyCount).toBe(2);
    expect(mapped.isSearchFallback).toBe(true);
  });

  it("getProxyImageUrl, polishDealBodyText, resolveOutboundUrl이 이미지 및 옥션/지마켓 HTTPS 보정을 정확히 수행한다", () => {
    expect(extractPriceFromTitle("[네이버] PS5 콜오브듀티 모던 워페어4 /88,900원/2500원")).toEqual({
      price: "88900",
      currency: "KRW",
    });
    expect(extractPriceFromTitle("[루리웹] PS5 콜오브듀티 모던 워페어4 85,900원 택배비 2,500원")).toEqual({
      price: "85900",
      currency: "KRW",
    });
    // 실제 핫링크 차단 도메인/http -> 백엔드 프록시 직행, 일반 HTTPS 커뮤니티·CDN -> 직접 로드
    expect(getProxyImageUrl("https://cdn.ppomppu.co.kr/img/a.jpg")).toBe(
      "https://cdn.ppomppu.co.kr/img/a.jpg"
    );
    expect(getProxyImageUrl("https://img.fmkorea.com/b.png")).toBe(
      "https://img.fmkorea.com/b.png"
    );
    expect(
      getProxyImageUrl("https://seorincomputer.co.kr/data/pimg/163/163082_600.jpg", {
        width: 400,
      })
    ).toBe(
      `/api/proxy-image?url=${encodeURIComponent("https://seorincomputer.co.kr/data/pimg/163/163082_600.jpg")}`
    );
    expect(
      getProxyImageUrl("https://www.seorincomputer.co.kr/data/pimg/163/163082_600.jpg")
    ).toBe(
      `/api/proxy-image?url=${encodeURIComponent("https://www.seorincomputer.co.kr/data/pimg/163/163082_600.jpg")}`
    );
    // 평문 http:// -> 백엔드 프록시 직행
    expect(getProxyImageUrl("http://shop.example.com/item.jpg")).toBe(
      `/api/proxy-image?url=${encodeURIComponent("http://shop.example.com/item.jpg")}`
    );
    // 일반 https:// -> 직접 HTTPS 로드 (onError 시에만 /api/proxy-image 폴백)
    expect(getProxyImageUrl("https://cdn.example.com/ok.png", { width: 400 })).toBe(
      "https://cdn.example.com/ok.png"
    );
    expect(getFallbackProxyImageUrl("https://cdn.example.com/ok.png")).toBe(
      `/api/proxy-image?url=${encodeURIComponent("https://cdn.example.com/ok.png")}`
    );

    // /api/proxy-image 실패 시 안전한 HTTPS 원본은 no-referrer 직접 HTTPS 1회 폴백 후 2차 실패 시 즉시 중단한다
    const arcaImg = document.createElement("img");
    const arcaOrig = "https://ac-o.arca.live/20261204sac/sample.png?expires=1796401839&key=abc";
    const arcaPrimary = getProxyImageUrl(arcaOrig, { width: 400 });
    expect(tryApplyFallbackProxyImage(arcaImg, arcaOrig, arcaPrimary)).toBe(true);
    expect(arcaImg.getAttribute("src")).toBe(arcaOrig);
    expect(arcaImg.referrerPolicy).toBe("no-referrer");
    expect(tryApplyFallbackProxyImage(arcaImg, arcaOrig, arcaPrimary)).toBe(false);

    // pre-proxied quasarzone URL 실패 시에도 내부 HTTPS 원본 1회 직접 폴백
    const qzImg = document.createElement("img");
    const qzOrig = "https://img2.quasarzone.com/editor/2026/12/05/test.webp";
    const qzPreProxied = `/api/proxy-image?url=${encodeURIComponent(qzOrig)}&w=400`;
    expect(tryApplyFallbackProxyImage(qzImg, qzPreProxied, qzPreProxied)).toBe(true);
    expect(qzImg.getAttribute("src")).toBe(qzOrig);

    // http:// 또는 프록시 전용 도메인(seorincomputer/bbasak)은 /api/proxy-image 실패 시 즉시 false 반환
    const seorinImg = document.createElement("img");
    const seorinOrig = "https://seorincomputer.co.kr/data/pimg/163/163082_600.jpg";
    expect(
      tryApplyFallbackProxyImage(seorinImg, seorinOrig, getProxyImageUrl(seorinOrig, { width: 400 }))
    ).toBe(false);
    const httpImg = document.createElement("img");
    const httpOrig = "http://shop.example.com/item.jpg";
    expect(
      tryApplyFallbackProxyImage(httpImg, httpOrig, getProxyImageUrl(httpOrig, { width: 400 }))
    ).toBe(false);

    // 옥션/지마켓 http:// -> https:// 업그레이드
    expect(
      resolveOutboundUrl("http://itempage3.auction.co.kr/DetailView.aspx?itemno=A123")
    ).toMatch(/^https:\/\//);
    expect(
      resolveOutboundUrl("http://mitem.auction.co.kr/vip?itemNo=A123")
    ).toMatch(/^https:\/\//);
    expect(
      resolveOutboundUrl("http://item.gmarket.co.kr/Item?goodscode=123456")
    ).toMatch(/^https:\/\//);
    expect(
      resolveOutboundUrl("http://mitem.gmarket.co.kr/vi/product/123456")
    ).toMatch(/^https:\/\//);

    // 본문 HTML 내 깨진 이미지 태그 및 아티팩트 정제
    const polished = polishDealBodyText(
      '<p>알찬 특가 본문입니다.</p><img src="https://bad.img/1.jpg" /><p>[상품이미지 : https://bad.img/2.jpg]</p><p>[첨부된 이미지 링크들]</p>'
    );
    expect(polished).toContain("알찬 특가 본문입니다.");
    expect(polished).not.toContain("<img");
    expect(polished).not.toContain("[상품이미지");
    expect(polished).not.toContain("[첨부된 이미지");

    // 알리익스프레스 모음전 할인 내역·영문 카드명 병합·오타 정제·구분선 통일 검증 (29909 패턴)
    const aliPolished = polishDealBodyText([
      "보기>>>로지텍 MX 마스터 4 무선 블루투스 마우스",
      "[옵션] blcak7569/ for Mac white7582",
      "앱사용가 $122.37",
      "코인할인 $2.44 장비구니>코인>최근본상품",
      "쿠폰할인 $13 KLBP13",
      "결제할인 $30",
      "Lotte Visa Card",
      "구매가 : $76.93",
      "보기>>>AULA F75 2.4G 무선 블루투스 유선 게임용 기계식 키보드",
      "앱사용가 $35.34",
      "쿠폰할인 $3 KLBP03",
      "코인할인 $0.35",
      "합계 $34.99",
    ].join("\n"));

    expect(aliPolished).not.toContain("장비구니");
    expect(aliPolished).toContain("• 옵션: blcak7569/ for Mac white7582");
    expect(aliPolished).toContain(
      "• 할인: 앱사용가 $122.37 → 코인 -$2.44 (장바구니>코인>최근본상품) · 쿠폰 -$13 (KLBP13) · 결제 -$30 (Lotte Visa Card)"
    );
    expect(aliPolished).toContain("• 최종가: $76.93");
    expect(aliPolished).toContain("────────────────────────");
    expect(aliPolished).toContain("• 최종가: $34.99");

    // 26818 패턴: 금액 선행 할인 줄 + (- 네이버페이) 대시 제거 + 최종가격 구분선 검증
    const airfryerPolished = polishDealBodyText([
      "아이닉 대용량16L 올스텐 에어프라이어 AO-16L",
      "앱사용가 150,500원",
      "17,000원 코드할인 - ZXYH13 , KLBB13",
      "결제할인 7,000원 - 네이버페이",
      "코인할인 16,555원",
      "최종가격 109,945원",
      "홈리아 16L 올스텐 에어프라이어",
      "앱사용가 89,820원",
      "11,000원 코드할인 - GHRE08",
      "코인할인 9,880원",
      "최종가격 68,940원",
    ].join("\n"));

    expect(airfryerPolished).not.toContain("(- 네이버페이)");
    expect(airfryerPolished).toContain(
      "• 할인: 앱사용가 150,500원 → 코드 -17,000원 (ZXYH13, KLBB13) · 결제 -7,000원 (네이버페이) · 코인 -16,555원"
    );
    expect(airfryerPolished).toContain("• 최종가: 109,945원");
    expect(airfryerPolished).toContain("────────────────────────");
    expect(airfryerPolished).toContain("• 최종가: 68,940원");

    // 10일치 감사 회귀: 빠삭 빈 껍데기 -> "", 빠삭 실제 내용+환율표 -> 내용만, 알리 링크오류/퀘이사존/첨부URL/펨코 중복 제거
    expect(
      polishDealBodyText(
        "상품정보\n상품명\n[4개택] 비비고 초사리 임자도 곱창김 [원산지:상세설명에 표시]\n제조사\n비비고\n가격\n19920\n내용",
        "[4개택] 비비고 초사리 임자도 곱창김"
      )
    ).toBe("");

    expect(
      polishDealBodyText(
        "상품정보\n상품명\nYZ 마그네틱 홀더\n제조사\nYZ\n가격\n15,625원\n내용\n송금(전신환)\n매매기준율\n보내실때\n받으실때\n4\n5\n6\n자석 힘이 강합니다."
      )
    ).toBe("자석 힘이 강합니다.");

    expect(
      polishDealBodyText(
        "링크오류 해결방법:\n갤럭시: 1) 링크 꾹 눌러 새 창에서 열기 -> 상단 알리익스프레스 앱으로 열기\n아이폰: 사파리에서 링크 꾹 누르고 -> 새로운 탭에서 열기 -> 상단에 앱 연결\n퀘이사존 https://quasarzone.com/\n카 톡 상 담\n상 품 바 로 가 기\n실사용 괜찮습니다.\n[첨부된 이미지 링크들]: https://cdn3.ppomppu.co.kr/a.jpg"
      )
    ).toBe("실사용 괜찮습니다.");

    expect(
      polishDealBodyText(
        '<p><img src="https://image.fmkorea.com/thumb.webp" alt="thumbnail" /></p><p><strong>위트빅스 통밀 시리얼 오리지널 1.2kg 2개 + 쏘굿 아몬드 ...</strong></p>',
        "[옥션] 위트빅스 통밀 시리얼 오리지널 1.2kg 2개 + 쏘굿 아몬드 브리즈 6개"
      )
    ).toBe("");
  });

  it("DealDetailModal은 1-RTT 단건만 호출하고 Summary Pill, 검색폴백 카피, 이미지 폴백, 아코디언 Lazy-fetch를 수행한다", async () => {
    localStorage.setItem("insightdeal_web_device_uuid", "web_dev_501");
    localStorage.setItem("insightdeal_web_device_token", "tok_dev_501");

    const fetchCalls: string[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
      fetchCalls.push(url);

      if (url.includes("/api/community/deals/501/comments")) {
        return new Response(
          JSON.stringify([
            {
              id: 11,
              userId: "web_dev_501",
              nickname: "찰떡테스터",
              content: "이중 키 댓글입니다",
              createdAt: "2026-11-19T12:30:00Z",
            },
          ]),
          { status: 200 }
        );
      }
      if (url.includes("/api/community/deals/501/votes")) {
        return new Response(
          JSON.stringify({
            buy_count: 5,
            pass_count: 2,
            user_vote: null,
          }),
          { status: 200 }
        );
      }
      return new Response(
        JSON.stringify({
          id: 501,
          title: "[쿠팡] 모달 테스트 상품",
          price: 29900,
          currency: "KRW",
          site_name: "뽐뿌",
          post_url: "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=501",
          ecommerce_url: "https://www.coupang.com/np/search?q=테스트",
          image_url: "https://cdn.example.com/modal-main.jpg",
          content_html: '<p>깨끗한 본문</p><img src="https://x.com/a.jpg" /><p>[상품이미지 : https://x.com/b.jpg]</p>',
          buy_count: 5,
          pass_count: 2,
          user_vote: null,
          comment_count: 4,
          history_count: 3,
          is_search_fallback: true,
          is_free: false,
          options_data: [
            {
              name: "옵션1",
              price: 29900,
              currency: "KRW",
              url: "https://shop.example.com/opt1",
              image_url: "https://cdn.example.com/opt-1.jpg",
            },
            {
              name: "옵션2",
              price: 39900,
              currency: "KRW",
              url: "https://shop.example.com/opt2",
              image_url: "https://cdn.ppomppu.co.kr/opt-2.jpg",
            },
          ],
        }),
        { status: 200 }
      );
    });

    const initialDeal: Deal = {
      id: 501,
      community_name: "뽐뿌",
      title: "[쿠팡] 모달 테스트 상품",
      price: "29900",
      image_url: "https://cdn.example.com/modal-main.jpg",
      scraped_at: "2026-11-19T12:00:00Z",
      post_link: "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu&no=501",
      ecommerce_url: "https://www.coupang.com/np/search?q=테스트",
      currency: "KRW",
      category: "생활용품",
      isClosed: false,
    };

    render(
      <DealDetailModal deal={initialDeal} onClose={vi.fn()} showToast={vi.fn()} />
    );

    await waitFor(() => {
      expect(screen.getByText("가격 추이 (3건)")).toBeInTheDocument();
      expect(screen.getByText("살까 5 / 말까 2")).toBeInTheDocument();
      expect(screen.getAllByText("의견 4개").length).toBeGreaterThanOrEqual(1);
    });

    // 1-RTT 단건만 호출 (아코디언 펼침 전에는 /votes, /comments 미호출)
    expect(fetchCalls).toHaveLength(1);
    expect(fetchCalls[0]).toContain("/api/community/deals/501");

    // 검색 폴백 표준 카피 및 CTA
    expect(
      screen.getByText("직접 링크 미제공 · 쇼핑몰 검색 결과로 이동해요")
    ).toBeInTheDocument();
    expect(screen.getByText("쇼핑몰 검색 결과 보기")).toBeInTheDocument();

    // 본문 정제 확인
    expect(screen.getByText("깨끗한 본문")).toBeInTheDocument();
    expect(screen.queryByText(/\[상품이미지/)).not.toBeInTheDocument();

    // 메인 썸네일 직접 HTTPS & onError 폴백 + 뽐뿌 직접 HTTPS 확인
    const optionImgs = screen.getAllByAltText("옵션1") as HTMLImageElement[];
    expect(optionImgs.length).toBeGreaterThanOrEqual(2);
    const mainImg = optionImgs[0];
    expect(mainImg.getAttribute("src")).toBe("https://cdn.example.com/opt-1.jpg");
    fireEvent.error(mainImg);
    expect(mainImg.getAttribute("src")).toBe(
      `/api/proxy-image?url=${encodeURIComponent("https://cdn.example.com/opt-1.jpg")}`
    );

    const opt2Img = screen.getByAltText("옵션2") as HTMLImageElement;
    expect(opt2Img.getAttribute("src")).toBe("https://cdn.ppomppu.co.kr/opt-2.jpg");

    // 의견 아코디언 펼침 -> Lazy-fetch로 /comments 호출
    const commentToggleBtn = screen.getByRole("button", { name: /한줄 의견/ });
    expect(commentToggleBtn).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(commentToggleBtn);

    await waitFor(() => {
      expect(screen.getByText("이중 키 댓글입니다")).toBeInTheDocument();
    });
    expect(fetchCalls.some((u) => u.includes("/api/community/deals/501/comments"))).toBe(
      true
    );
  });

  it("알림 설정 페이지는 표준 DND 카피를 표시하고 스위치 클릭 시 PATCH /api/push/dnd + X-Device-Token을 전송한다", async () => {
    localStorage.setItem("insightdeal_web_device_uuid", "web_dnd_uuid");
    localStorage.setItem("insightdeal_web_device_token", "web_dnd_token");

    const patchCalls: Array<{ url: string; headers: HeadersInit | undefined; body: string | undefined }> = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
      if (url.includes("/api/push/keywords")) {
        return new Response(
          JSON.stringify({
            keywords: [],
            detailed_keywords: [],
            dnd_enabled: false,
            dnd_start_time: "21:00",
            dnd_end_time: "08:00",
          }),
          { status: 200 }
        );
      }
      if (url.includes("/api/push/dnd")) {
        patchCalls.push({
          url,
          headers: init?.headers,
          body: typeof init?.body === "string" ? init.body : undefined,
        });
        return new Response(JSON.stringify({ status: "ok" }), { status: 200 });
      }
      if (url.includes("/api/push-public-key")) {
        return new Response(JSON.stringify({ public_key: "BRealKeyForTestOnly" }), {
          status: 200,
        });
      }
      return new Response(JSON.stringify({ status: "ok" }), { status: 200 });
    });

    render(<NotificationSettingsPage />);

    expect(
      await screen.findByText(
        "설정한 시간에는 푸시 알림을 보내지 않아요 (놓친 알림은 알림함에서 확인 가능)"
      )
    ).toBeInTheDocument();

    const dndSwitch = screen.getByRole("switch", { name: "방해금지 시간대 설정" });
    fireEvent.click(dndSwitch);

    await waitFor(() => {
      expect(patchCalls).toHaveLength(1);
    });
    expect(patchCalls[0].url).toContain("/api/push/dnd");
    const hdrs = new Headers(patchCalls[0].headers);
    expect(hdrs.get("X-Device-Token")).toBe("web_dnd_token");
  });

  it("다중 옵션 모음전에서는 AI 요약이 없어도 원문을 기본 접힘 처리하고 선택 옵션 코드 위주로 노출한다", async () => {
    const longMultiBody = [
      "아이닉 16L 올스텐 에어프라이어 AO-16L",
      "앱사용가 150,500원",
      "17,000원 코드할인 - ZXYH13, KLBB13, GONG13",
      "최종가격 109,945원",
      "홈리아 16L 올스텐 에어프라이어",
      "앱사용가 89,820원",
      "11,000원 코드할인 - GHRE08, KLBB08",
      "최종가격 68,940원",
    ].join("\n");

    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({
          id: 26818,
          title: "[특가] 아이닉 16L, 홈리아 16L 에어프라이어",
          price: 68940,
          currency: "KRW",
          site_name: "알리뽐뿌",
          post_url: "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu8&no=26818",
          ecommerce_url: "https://ko.aliexpress.com/item/1.html",
          image_url: "https://cdn.example.com/26818.jpg",
          content_html: longMultiBody,
          ai_summary_items: [],
          options_data: [
            { name: "아이닉 16L", price: 109945, currency: "KRW", url: "https://ko.aliexpress.com/item/1.html", code: "ZXYH13" },
            { name: "홈리아 16L", price: 68940, currency: "KRW", url: "https://ko.aliexpress.com/item/2.html", code: "GHRE08" },
          ],
        }),
        { status: 200 }
      )
    );

    const deal: Deal = {
      id: 26818,
      community_name: "알리뽐뿌",
      title: "[특가] 아이닉 16L, 홈리아 16L 에어프라이어",
      price: "68940",
      image_url: "https://cdn.example.com/26818.jpg",
      scraped_at: "2026-12-01T15:00:00Z",
      post_link: "https://www.ppomppu.co.kr/zboard/view.php?id=ppomppu8&no=26818",
      ecommerce_url: "https://ko.aliexpress.com/item/1.html",
      currency: "KRW",
      category: "가전",
      isClosed: false,
      contentHtml: longMultiBody,
      options_data: [
        { name: "아이닉 16L", price: 109945, currency: "KRW", url: "https://ko.aliexpress.com/item/1.html", code: "ZXYH13" },
        { name: "홈리아 16L", price: 68940, currency: "KRW", url: "https://ko.aliexpress.com/item/2.html", code: "GHRE08" },
      ],
    };

    render(<DealDetailModal deal={deal} onClose={vi.fn()} showToast={vi.fn()} />);

    const expandBodyBtn = await screen.findByRole("button", { name: "원문 전체 보기 ▾" });
    expect(expandBodyBtn).toHaveAttribute("aria-expanded", "false");

    const moreCodeBtn = screen.getByRole("button", { name: /^\+ 나머지 \d+개 코드$/ });
    expect(moreCodeBtn).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("button", { name: "KLBB08" })).not.toBeInTheDocument();

    fireEvent.click(moreCodeBtn);
    expect(screen.getByRole("button", { name: "코드 접기" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "KLBB08" })).toBeInTheDocument();
  });
});
