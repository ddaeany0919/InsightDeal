import type { Metadata } from "next";
import LegalQueryLink from "../components/LegalQueryLink";

export const metadata: Metadata = {
  title: "개인정보 처리방침 - 얼만데",
  description:
    "얼만데(InsightDeal, 운영자 꼼태상점) 개인정보 처리방침 — 토스 로그인 연동 정보, 수집 항목, 보유 기간 및 GCP us-central1(미국) 국외 이전 고지",
};

export default function PrivacyPage() {
  return (
    <main className="legal-page-shell">
      <div className="legal-page-card">
        <header className="legal-page-header">
          <div className="legal-page-nav">
            <LegalQueryLink
              href="/"
              className="legal-back-link"
              tossChildren="얼만데 홈"
            >
              ← 얼만데 홈으로
            </LegalQueryLink>
            <LegalQueryLink href="/terms" className="legal-cross-link">
              서비스 이용약관 보기
            </LegalQueryLink>
          </div>
          <h1 className="legal-page-title">개인정보 처리방침</h1>
          <p className="legal-page-meta">
            시행일: 2026년 12월 3일 · 운영자: <strong>꼼태상점</strong> · 서비스명:
            얼만데(InsightDeal)
          </p>
        </header>

        <div className="legal-section-list">
          <section className="legal-section-card">
            <h2>1. 수집하는 개인정보 항목 및 이용 목적</h2>
            <ul>
              <li>
                <strong>게스트 이용 및 푸시 알림:</strong> 무작위 기기 식별자(
                <code>device_uuid</code>), 푸시 수신 토큰(Web Push 구독 정보,
                Android FCM 토큰, 토스 미니앱 익명 푸시 식별 키), 키워드·목표가
                알림 및 방해금지 시간대 설정을 수집하여 실시간 핫딜 알림 발송,
                다기기 동기화, 중복 제보 및 어뷰징 방지에 이용합니다.
              </li>
              <li>
                <strong>토스 로그인 연동(토스 미니앱 선택 이용):</strong> 토스
                미니앱에서 키워드 알림 첫 등록 혜택(5원) 기능을 이용하기 위해
                토스 로그인을 진행하는 경우, 토스 인증 서버로부터 전달받은{" "}
                <strong>이용자 식별 키(<code>userKey</code>)</strong> 및 세션
                토큰을 수집합니다. 해당 정보는 본인 식별, 중복 참여 방지(1인
                1회 참여 검증), 토스포인트 적립 및 참여 내역 확인 목적으로만
                이용하며, 주민등록번호·전화번호·결제카드 정보 등 불필요한
                민감정보는 수집하지 않습니다.
              </li>
              <li>
                <strong>선택형 계정 연결(웹·앱):</strong> 이용자가 직접 계정
                연동을 선택한 경우에 한해 아이디, 닉네임, 비밀번호(
                <code>PBKDF2-HMAC-SHA256</code> 솔트 단방향 해시 저장)를 수집하여
                기기 간 찜·키워드·알림 설정 연동 및 계정 복구에 이용합니다.
              </li>
              <li>
                <strong>자동 수집 로그 및 비식별 통계:</strong> 접속 IP(일시적
                요청 제한 및 보안 로그), 브라우저·OS 정보(User-Agent), 요청
                시각·오류 로그, 비식별 쇼핑몰 아웃링크 클릭 통계를 수집하여 서비스
                안정성 확보와 부정 이용 차단에 이용합니다.
              </li>
              <li>
                <strong>기기 내 로컬 저장(<code>localStorage</code>/<code>sessionStorage</code>):</strong>{" "}
                화면 테마, 보기 모드, 최근 본 핫딜·검색어, 숨김 딜·뮤트 키워드,
                알림 읽음 상태 및 토스 세션 토큰은 이용자 기기 내에 저장됩니다.
              </li>
            </ul>
          </section>

          <section className="legal-section-card">
            <h2>2. 개인정보 보유 및 이용기간과 파기 방법</h2>
            <ul>
              <li>
                알림 설정 및 푸시 구독 정보는 알림 해제 또는 브라우저·앱 알림 권한
                철회 시 지체 없이 삭제합니다.
              </li>
              <li>
                토스 로그인 연동 정보(<code>userKey</code> 및 세션 토큰)는 토스
                미니앱 연결 해제(철회) 또는 서비스 탈퇴 요청 시 지체 없이 파기하며,
                이미 지급된 포인트 정산 및 부정 참여 검증이 필요한 항목만 법령상
                보존 의무 범위 내에서 최소 분리 보관 후 파기합니다.
              </li>
              <li>
                관계 법령에 따라 보존이 필요한 경우 해당 기간 동안 분리 보관 후
                복구 불가능한 방법으로 파기합니다(「통신비밀보호법」 접속 로그
                3개월, 「전자상거래 등에서의 소비자보호에 관한 법률」 소비자
                불만·분쟁 처리 기록 3년 등 해당 사유 발생 시).
              </li>
            </ul>
          </section>

          <section className="legal-section-card">
            <h2>3. 개인정보 처리위탁 및 국외 이전 고지</h2>
            <p>
              얼만데는 안정적인 백엔드 API 운영 및 실시간 데이터베이스 처리를 위해
              클라우드 인프라를 이용하며, 아래와 같이 개인정보가 국외 서버에
              전송·저장될 수 있습니다.
            </p>
            <ul>
              <li>
                <strong>이전받는 자:</strong> Google LLC (Google Cloud Platform)
              </li>
              <li>
                <strong>이전되는 국가 및 서버 위치:</strong>{" "}
                <strong>미국 (GCP us-central1 리전)</strong>
              </li>
              <li>
                <strong>이전되는 개인정보 항목:</strong> 기기 식별자(
                <code>device_uuid</code>), 키워드·목표가 알림 설정, 푸시 토큰,
                토스 로그인 식별자(<code>userKey</code>) 및 키워드 알림 혜택 참여
                이력, 접속 보안 로그
              </li>
              <li>
                <strong>이전 일시 및 방법:</strong> 서비스 이용 및 API 요청 시
                HTTPS 암호화 통신을 통해 실시간 전송·저장
              </li>
              <li>
                <strong>이전 목적 및 보유·이용기간:</strong> 백엔드 API 연산 및
                데이터베이스 호스팅 운영(목적 달성 또는 연동 해제·탈퇴 시까지,
                법정 보존기간이 있는 경우 해당 기간 종료 시까지)
              </li>
              <li>
                <strong>국외 이전 거부 방법 및 불이익:</strong> 이용자는{" "}
                <a href="mailto:support@insightdeal.com">support@insightdeal.com</a>{" "}
                또는 토스 앱 내 미니앱 연결 해제를 통해 국외 이전을 거부하고 정보
                삭제를 요청할 수 있으며, 이 경우 미국 리전 서버 연동이 필요한
                실시간 알림 및 포인트 적립 서비스 이용이 제한될 수 있습니다.
              </li>
            </ul>
            <p style={{ marginTop: "8px" }}>
              그 외 웹 호스팅·메시징 연동 파트너는 다음과 같습니다.
            </p>
            <ul>
              <li>
                <strong>Cloudflare Inc. / Vercel Inc.:</strong> 정적 웹 프론트엔드
                호스팅 및 콘텐츠 전송 네트워크(CDN)
              </li>
              <li>
                <strong>Google Firebase Cloud Messaging (FCM):</strong> 모바일 앱
                및 Web Push 알림 전송
              </li>
              <li>
                <strong>주식회사 비바리퍼블리카(앱인토스):</strong> 토스 미니앱
                실행 환경, 토스 로그인 인증 및 토스포인트 지급 연동
              </li>
            </ul>
          </section>

          <section className="legal-section-card">
            <h2>4. 제휴 마케팅 및 외부 사이트 이동 안내</h2>
            <p>
              일부 쇼핑몰 이동 링크에는 쿠팡 파트너스, 링크프라이스, 토스쇼핑
              어필리에이트 등 제휴 식별 파라미터가 포함될 수 있으나, 비식별 주문
              매칭 및 통계 목적으로만 활용되며 이용자의 개인식별정보를 외부 판매처에
              임의로 제공하지 않습니다. 외부 쇼핑몰 또는 커뮤니티로 이동한 이후의
              개인정보 처리는 각 외부 사업자의 개인정보 처리방침을 따릅니다.
            </p>
          </section>

          <section className="legal-section-card">
            <h2>5. 정보주체의 권리, 개인정보 보호책임자 및 구제기관</h2>
            <ul>
              <li>
                이용자는 언제든지 알림 설정 해제, 찜·키워드 삭제, 토스 로그인 연결
                해제 및 계정 탈퇴를 통해 개인정보 열람·정정·삭제·처리정지를 요청할
                수 있습니다.
              </li>
              <li>
                <strong>운영자 및 개인정보 보호책임자:</strong> 꼼태상점 (얼만데
                서비스 운영팀) ·{" "}
                <a href="mailto:support@insightdeal.com">support@insightdeal.com</a>
              </li>
              <li>
                <strong>권익침해 구제기관:</strong> 개인정보분쟁조정위원회(
                www.kopico.go.kr, 1833-6972), 개인정보침해신고센터(
                privacy.kisa.or.kr, 국번없이 118), 대검찰청(www.spo.go.kr, 1301),
                경찰청(ecrm.police.go.kr, 182)
              </li>
            </ul>
          </section>
        </div>
      </div>
    </main>
  );
}
