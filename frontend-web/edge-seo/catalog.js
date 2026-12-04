export const CANONICAL_ORIGIN = "https://eolmande.pages.dev";
export const DEFAULT_BACKEND_ORIGIN = "https://34.59.208.14.sslip.io";
export const SITE_NAME = "얼만데";
export const SITE_ALT_NAME = "InsightDeal";
export const TOSS_MINIAPP_BASE_URL = "intoss://insightdeal/";
export const PLAY_TESTING_URL =
  "https://play.google.com/apps/testing/com.ddaeany0919.insightdeal";

/**
 * 15개 표준 카테고리 매핑 (영문 slug <-> DB category key)
 */
export const CATEGORIES = [
  {
    slug: "food",
    dbKey: "음식",
    label: "식품/건강",
    description:
      "한우, 생수, 제로콜라, 커피, 라면, 영양제 등 실시간 식품·음료 특가 모음",
  },
  {
    slug: "pc",
    dbKey: "PC용품",
    label: "PC/하드웨어",
    description:
      "모니터, SSD, 그래픽카드, 노트북, 키보드, 마우스 등 PC 하드웨어 핫딜",
  },
  {
    slug: "appliances",
    dbKey: "가전제품",
    label: "가전/TV",
    description:
      "TV, 로봇청소기, 커피머신, 가습기, 공기청정기 등 생활가전 할인 정보",
  },
  {
    slug: "living",
    dbKey: "생활용품",
    label: "생활용품",
    description:
      "화장지, 캡슐세제, 치약, 주방·생활필수품 최저가 커뮤니티 핫딜",
  },
  {
    slug: "fashion",
    dbKey: "패션",
    label: "의류/패션",
    description:
      "유니클로, 지오다노, 무신사, 나이키, 아디다스 등 의류·신발 특가 모음",
  },
  {
    slug: "beauty",
    dbKey: "뷰티",
    label: "뷰티",
    description:
      "올리브영, 샴푸, 바디로션, 스킨케어, 선크림 등 뷰티·화장품 핫딜",
  },
  {
    slug: "game-sw",
    dbKey: "SW/게임",
    label: "SW/게임",
    description:
      "스팀, 무료게임, 에픽게임즈, 닌텐도, 소프트웨어 할인·무료배포 정보",
  },
  {
    slug: "mobile-gift",
    dbKey: "모바일/기프티콘",
    label: "모바일/기프티콘",
    description:
      "아이폰, 갤럭시, 에어팟, 스타벅스·배달의민족 기프티콘 실시간 특가",
  },
  {
    slug: "voucher",
    dbKey: "상품권",
    label: "상품권",
    description:
      "컬쳐랜드, 문화상품권, 온라인 상품권 및 구독·요금제 할인 정보",
  },
  {
    slug: "points",
    dbKey: "적립",
    label: "적립/포인트",
    description:
      "네이버페이 포인트 적립, 페이백, 캐시백 이벤트 실시간 모음",
  },
  {
    slug: "events",
    dbKey: "이벤트",
    label: "이벤트",
    description:
      "커뮤니티 무료나눔, 응모, 추첨, 체험단 등 혜택 이벤트 모음",
  },
  {
    slug: "baby",
    dbKey: "육아/유아용품",
    label: "육아/유아용품",
    description:
      "물티슈, 기저귀, 분유, 레고, 유모차 등 육아·유아용품 최저가 특가",
  },
  {
    slug: "overseas",
    dbKey: "해외직구",
    label: "해외직구",
    description:
      "아마존, 알리익스프레스, 아이허브 등 해외직구 관세포함·직배 핫딜",
  },
  {
    slug: "deal-collection",
    dbKey: "핫딜모음",
    label: "핫딜모음",
    description:
      "브랜드데이, 타임특가, 주요 쇼핑몰 기획전 핫딜 총정리 모음",
  },
  {
    slug: "etc",
    dbKey: "기타",
    label: "기타",
    description:
      "에버랜드, 테마파크 티켓, 여행 및 기타 알뜰 할인 정보 모음",
  },
];

export const CATEGORY_BY_SLUG = new Map(
  CATEGORIES.map((cat) => [cat.slug, cat])
);

export const CATEGORY_BY_DB_KEY = new Map(
  CATEGORIES.map((cat) => [cat.dbKey, cat])
);

/**
 * slug로 카테고리 메타 조회 (대소문자 무시, NFC 정규화)
 * @param {string} slug
 */
export function findCategoryBySlug(slug) {
  const clean = String(slug || "")
    .normalize("NFC")
    .trim()
    .toLowerCase();
  return CATEGORY_BY_SLUG.get(clean) || null;
}

/**
 * DB category 문자열로 카테고리 메타 조회
 * @param {string} dbKey
 */
export function findCategoryByDbKey(dbKey) {
  const clean = String(dbKey || "").normalize("NFC").trim();
  if (CATEGORY_BY_DB_KEY.has(clean)) {
    return CATEGORY_BY_DB_KEY.get(clean);
  }
  const byLabel = CATEGORIES.find((c) => c.label === clean);
  return byLabel || CATEGORY_BY_SLUG.get("etc") || null;
}

/**
 * 에버그린 핫딜 키워드 52개 (테크 12 + 식품 12 + 생활뷰티육아 10 + 의류패션 10 + 상품권게임 8)
 */
export const EVERGREEN_KEYWORDS = [
  // 테크·PC·가전 (12)
  { keyword: "에어팟", categorySlug: "mobile-gift", group: "테크·PC·가전" },
  { keyword: "아이폰", categorySlug: "mobile-gift", group: "테크·PC·가전" },
  { keyword: "갤럭시", categorySlug: "mobile-gift", group: "테크·PC·가전" },
  { keyword: "아이패드", categorySlug: "mobile-gift", group: "테크·PC·가전" },
  { keyword: "맥북", categorySlug: "pc", group: "테크·PC·가전" },
  { keyword: "모니터", categorySlug: "pc", group: "테크·PC·가전" },
  { keyword: "SSD", categorySlug: "pc", group: "테크·PC·가전" },
  { keyword: "키보드", categorySlug: "pc", group: "테크·PC·가전" },
  { keyword: "마우스", categorySlug: "pc", group: "테크·PC·가전" },
  { keyword: "노트북", categorySlug: "pc", group: "테크·PC·가전" },
  { keyword: "로봇청소기", categorySlug: "appliances", group: "테크·PC·가전" },
  { keyword: "그래픽카드", categorySlug: "pc", group: "테크·PC·가전" },

  // 식품·음료·건강식 (12)
  { keyword: "한우", categorySlug: "food", group: "식품·음료·건강식" },
  { keyword: "제로콜라", categorySlug: "food", group: "식품·음료·건강식" },
  { keyword: "생수", categorySlug: "food", group: "식품·음료·건강식" },
  { keyword: "삼다수", categorySlug: "food", group: "식품·음료·건강식" },
  { keyword: "커피", categorySlug: "food", group: "식품·음료·건강식" },
  { keyword: "커피머신", categorySlug: "appliances", group: "식품·음료·건강식" },
  { keyword: "닭가슴살", categorySlug: "food", group: "식품·음료·건강식" },
  { keyword: "햇반", categorySlug: "food", group: "식품·음료·건강식" },
  { keyword: "라면", categorySlug: "food", group: "식품·음료·건강식" },
  { keyword: "참치", categorySlug: "food", group: "식품·음료·건강식" },
  { keyword: "감귤", categorySlug: "food", group: "식품·음료·건강식" },
  { keyword: "사과", categorySlug: "food", group: "식품·음료·건강식" },

  // 생활·뷰티·육아·영양제 (10)
  { keyword: "물티슈", categorySlug: "baby", group: "생활·뷰티·육아" },
  { keyword: "화장지", categorySlug: "living", group: "생활·뷰티·육아" },
  { keyword: "캡슐세제", categorySlug: "living", group: "생활·뷰티·육아" },
  { keyword: "샴푸", categorySlug: "beauty", group: "생활·뷰티·육아" },
  { keyword: "바디로션", categorySlug: "beauty", group: "생활·뷰티·육아" },
  { keyword: "올리브영", categorySlug: "beauty", group: "생활·뷰티·육아" },
  { keyword: "영양제", categorySlug: "food", group: "생활·뷰티·육아" },
  { keyword: "비타민", categorySlug: "food", group: "생활·뷰티·육아" },
  { keyword: "유산균", categorySlug: "food", group: "생활·뷰티·육아" },
  { keyword: "기저귀", categorySlug: "baby", group: "생활·뷰티·육아" },

  // 의류·패션·잡화 (10)
  { keyword: "유니클로", categorySlug: "fashion", group: "의류·패션·잡화" },
  { keyword: "지오다노", categorySlug: "fashion", group: "의류·패션·잡화" },
  { keyword: "무신사", categorySlug: "fashion", group: "의류·패션·잡화" },
  { keyword: "패딩", categorySlug: "fashion", group: "의류·패션·잡화" },
  { keyword: "후드", categorySlug: "fashion", group: "의류·패션·잡화" },
  { keyword: "맨투맨", categorySlug: "fashion", group: "의류·패션·잡화" },
  { keyword: "자켓", categorySlug: "fashion", group: "의류·패션·잡화" },
  { keyword: "팬츠", categorySlug: "fashion", group: "의류·패션·잡화" },
  { keyword: "나이키", categorySlug: "fashion", group: "의류·패션·잡화" },
  { keyword: "아디다스", categorySlug: "fashion", group: "의류·패션·잡화" },

  // 상품권·게임·기프티콘·페이백 (8)
  { keyword: "네이버페이", categorySlug: "points", group: "상품권·게임·페이백" },
  { keyword: "컬쳐랜드", categorySlug: "voucher", group: "상품권·게임·페이백" },
  { keyword: "상품권", categorySlug: "voucher", group: "상품권·게임·페이백" },
  { keyword: "스타벅스", categorySlug: "mobile-gift", group: "상품권·게임·페이백" },
  { keyword: "배달의민족", categorySlug: "mobile-gift", group: "상품권·게임·페이백" },
  { keyword: "무료게임", categorySlug: "game-sw", group: "상품권·게임·페이백" },
  { keyword: "스팀", categorySlug: "game-sw", group: "상품권·게임·페이백" },
  { keyword: "에버랜드", categorySlug: "etc", group: "상품권·게임·페이백" },
];

export const EVERGREEN_KEYWORD_MAP = new Map(
  EVERGREEN_KEYWORDS.map((item) => [
    item.keyword.normalize("NFC").toLowerCase(),
    item,
  ])
);

/**
 * 큐레이션 에버그린 키워드 여부 확인
 * @param {string} keyword
 */
export function findEvergreenKeyword(keyword) {
  const key = String(keyword || "").normalize("NFC").trim().toLowerCase();
  return EVERGREEN_KEYWORD_MAP.get(key) || null;
}

/**
 * 관련 에버그린 키워드 추천 목록 반환
 * @param {string} currentKeyword
 * @param {string} categorySlug
 * @param {number} limit
 */
export function getRelatedKeywords(currentKeyword = "", categorySlug = "", limit = 10) {
  const curNorm = String(currentKeyword || "").normalize("NFC").trim().toLowerCase();
  const sameCat = [];
  const others = [];
  for (const item of EVERGREEN_KEYWORDS) {
    if (item.keyword.normalize("NFC").toLowerCase() === curNorm) continue;
    if (categorySlug && item.categorySlug === categorySlug) {
      sameCat.push(item);
    } else {
      others.push(item);
    }
  }
  return [...sameCat, ...others].slice(0, limit);
}

/**
 * 코어 Sitemap 정적 경로 (/notifications, /settings/notifications 제외)
 */
export const CORE_SITEMAP_ROUTES = [
  { path: "/", changefreq: "always", priority: "1.0" },
  { path: "/hot", changefreq: "hourly", priority: "0.9" },
  { path: "/category", changefreq: "hourly", priority: "0.9" },
  { path: "/terms", changefreq: "monthly", priority: "0.3" },
  { path: "/privacy", changefreq: "monthly", priority: "0.3" },
];
