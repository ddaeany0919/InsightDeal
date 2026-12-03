import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "얼만데 서비스 이용약관",
  description:
    "얼만데(InsightDeal) 서비스 이용약관 — 운영자 꼼태상점, 정보 큐레이션 지위, 제휴 마케팅 고지 및 토스 미니앱 리워드 운영 기준",
};

export default function TermsPage() {
  return (
    <main className="legal-page-shell">
      <div className="legal-page-card">
        <header className="legal-page-header">
          <div className="legal-page-nav">
            <Link href="/" prefetch={false} className="legal-back-link">
              ← 얼만데 홈으로
            </Link>
            <Link href="/privacy" prefetch={false} className="legal-cross-link">
              개인정보 처리방침 보기
            </Link>
          </div>
          <h1 className="legal-page-title">얼만데 서비스 이용약관</h1>
          <p className="legal-page-meta">
            시행일: 2026년 12월 3일 · 운영자: <strong>꼼태상점</strong> · 서비스명:
            얼만데(InsightDeal)
          </p>
        </header>

        <div className="legal-section-list">
          <section className="legal-section-card">
            <h2>제1조 (목적 및 서비스 성격·당사자 지위)</h2>
            <p>
              본 약관은 <strong>꼼태상점</strong>(이하 &ldquo;운영자&rdquo;)이
              제공하는 &ldquo;얼만데(InsightDeal)&rdquo; 웹·모바일 앱 및 토스
              미니앱 서비스(이하 &ldquo;서비스&rdquo;)의 이용 조건과 절차, 운영자와
              이용자 간의 권리·의무를 규정함을 목적으로 합니다.
            </p>
            <p>
              얼만데는 국내외 주요 커뮤니티 및 쇼핑몰에 공개된 특가·할인 정보와
              가격 추이를 모아 보여주는 <strong>정보 큐레이션 및 알림 서비스</strong>
              입니다. 운영자는 통신판매중개자나 상품의 판매 당사자가 아니며, 실제
              상품의 품질·결제·배송·청약철회·환불 및 A/S에 관한 모든 책임은 각
              외부 쇼핑몰과 판매자에게 있습니다.
            </p>
          </section>

          <section className="legal-section-card">
            <h2>제2조 (가격·재고·할인 조건 변동 안내)</h2>
            <p>
              서비스에 게시된 가격과 할인 정보는 수집 시점의 원본 게시글 또는
              쇼핑몰 공개 정보를 기준으로 제공됩니다. 판매처 사정, 재고 소진(품절),
              카드사·멤버십·쿠폰 조건 변경 또는 환율 변동에 따라 실제 판매처의 최종
              결제 금액과 구매 가능 여부가 달라질 수 있으므로, 구매 전 판매처
              페이지에서 최종 조건을 반드시 확인해 주세요.
            </p>
          </section>

          <section className="legal-section-card">
            <h2>제3조 (제휴 마케팅 대가성 고지)</h2>
            <p>
              본 서비스에서 제공하는 일부 쇼핑몰 아웃링크는{" "}
              <strong>
                쿠팡 파트너스, 링크프라이스, 토스쇼핑 어필리에이트 등 제휴 마케팅
                활동의 일환으로 이에 따른 일정액의 수수료를 제공받을 수 있습니다.
              </strong>{" "}
              제휴 수수료 수취 여부는 이용자의 실제 구매 가격에 어떠한 추가 부담도
              주지 않습니다.
            </p>
          </section>

          <section className="legal-section-card">
            <h2>제4조 (토스 미니앱 포인트 리워드 및 페이백 운영 기준)</h2>
            <ul>
              <li>
                <strong>키워드 알림 첫 등록 리워드(15원):</strong> 토스 로그인을
                연동한 이용자가 최초로 관심 키워드 알림을 등록할 때 1인(토스{" "}
                <code>userKey</code>)당 1회에 한하여 토스포인트 15원이
                적립됩니다.
              </li>
              <li>
                <strong>토스쇼핑 페이백(300원):</strong> 서비스 내 전용 적립
                링크를 통해 토스쇼핑으로 이동하여 1회 주문 기준{" "}
                <strong>10,000원 이상 구매확정</strong>이 확인된 건에 한해
                토스포인트 300원이 적립됩니다. 주문 취소·반품·환불 또는 구매금액
                미달 시 적립이 거절되거나 회수될 수 있으며, 1인당 일일 적립 한도
                및 어뷰징 방지 기준이 적용됩니다.
              </li>
              <li>
                리워드 지급 정책, 금액 및 대상 기간은 제휴사 또는 앱인토스 운영
                정책에 따라 사전 공지 후 변경·조기 종료될 수 있습니다.
              </li>
            </ul>
          </section>

          <section className="legal-section-card">
            <h2>제5조 (외부 링크·커뮤니티 게시물 면책 및 권리 보호)</h2>
            <p>
              서비스가 연결하는 원본 커뮤니티 게시글과 외부 쇼핑몰 페이지의
              내용·정확성·적법성은 각 작성자 및 외부 운영 주체의 책임이며,
              운영자는 고의 또는 중과실이 없는 한 외부 사이트 거래 및 이용으로
              발생한 손해에 대해 책임을 지지 않습니다. 잘못된 정보·품절 또는 권리
              침해 신고는 서비스 내 품절 제보 또는{" "}
              <a href="mailto:support@insightdeal.com">support@insightdeal.com</a>
              으로 요청하시면 신속히 확인 후 조치합니다.
            </p>
          </section>

          <section className="legal-section-card">
            <h2>제6조 (비정상 이용 제한)</h2>
            <p>
              비정상적인 자동화 수집(크롤링·매크로), 과도한 트래픽 유발, 타인의
              계정·토스 세션·기기 도용, 허위 주문 또는 자전거래 등을 통한 리워드
              부정 수급, 투표·제보 기능 악용, 스팸·불법 정보 게시 행위가 확인될
              경우 사전 안내 없이 서비스 이용 및 리워드 지급이 제한될 수
              있습니다.
            </p>
          </section>

          <section className="legal-section-card">
            <h2>제7조 (서비스 변경·중단, 약관 개정 및 운영자 정보)</h2>
            <p>
              운영자는 운영·기술상 필요에 따라 서비스 일부를 변경하거나 점검·중단할
              수 있으며, 중요한 약관 변경이 있는 경우 서비스 화면 내 공지를 통해
              사전에 안내합니다.
            </p>
            <ul>
              <li>
                <strong>운영자:</strong> 꼼태상점
              </li>
              <li>
                <strong>서비스명:</strong> 얼만데 (InsightDeal)
              </li>
              <li>
                <strong>문의 및 권리침해 신고:</strong>{" "}
                <a href="mailto:support@insightdeal.com">support@insightdeal.com</a>
              </li>
            </ul>
          </section>
        </div>
      </div>
    </main>
  );
}
