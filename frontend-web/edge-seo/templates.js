import {
  CANONICAL_ORIGIN,
  CATEGORIES,
  EVERGREEN_KEYWORDS,
  SITE_NAME,
  findCategoryByDbKey,
  getRelatedKeywords,
} from "./catalog.js";
import {
  cleanDisplayShippingFee,
  computeDbPriceSummary,
  escapeHtml,
  formatDealPriceText,
  formatKstDateTime,
  getOfferPriceData,
  resolveProxyImage,
  safeExternalUrl,
  safeJsonLd,
  stripHtmlToText,
  toIsoDateTimeOrNull,
} from "./utils.js";

const INLINE_SHARE_SCRIPT = `(function(){document.addEventListener("click",function(e){var b=e.target&&e.target.closest?e.target.closest("[data-share-btn]"):null;if(!b)return;var t=b.getAttribute("data-share-title")||document.title;var x=b.getAttribute("data-share-text")||t;var u=b.getAttribute("data-share-url")||location.href;var s=b.parentElement?b.parentElement.querySelector("[data-share-status]"):null;function ok(m){if(s)s.textContent=m;}if(navigator.share){navigator.share({title:t,text:x,url:u}).then(function(){ok("공유 완료");}).catch(function(){});return;}var full=x+" "+u;if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(full).then(function(){ok("링크를 복사했어요");}).catch(function(){ok("주소를 직접 복사해 주세요");});return;}try{var a=document.createElement("textarea");a.value=full;a.style.position="fixed";a.style.opacity="0";document.body.appendChild(a);a.select();document.execCommand("copy");document.body.removeChild(a);ok("링크를 복사했어요");}catch(_){ok("주소를 직접 복사해 주세요");}});})();`;

const BASE_CSS = `
:root{--bg:#f2f4f6;--card:#ffffff;--subtle:#f9fafb;--text:#191f28;--sub:#4e5968;--muted:#6b7684;--border:#e5e8eb;--accent:#006b47;--accent-bg:rgba(0,184,122,.12);--blue:#1b64da;--blue-bg:#edf4ff;--btn-blue:#1b64da;--btn-accent:#006b47;--orange:#c2410c;--orange-bg:#fff7ed;--danger:#c81e1e;--danger-bg:#fef2f2}
@media(prefers-contrast:more){:root{--sub:#111827;--muted:#374151;--border:#9ca3af}}
@media(prefers-color-scheme:dark){:root{--bg:#0b0e14;--card:#141821;--subtle:#1b202b;--text:#f2f4f6;--sub:#b8c0cc;--muted:#949ea9;--border:#2c333f;--accent:#34d399;--accent-bg:rgba(52,211,153,.14);--blue:#60a5fa;--blue-bg:rgba(96,165,250,.14);--btn-blue:#1d4ed8;--btn-accent:#047857;--orange:#fb923c;--orange-bg:rgba(251,146,60,.14);--danger:#f87171;--danger-bg:rgba(248,113,113,.14)}}
@media(prefers-color-scheme:dark) and (prefers-contrast:more){:root{--bg:#000000;--card:#0c0f14;--subtle:#161b24;--sub:#e5e7eb;--muted:#cbd5e1;--border:#4b5563}}
*{box-sizing:border-box}
html,body{margin:0;padding:0;background:var(--bg);color:var(--text);font-family:-apple-system,BlinkMacSystemFont,"Pretendard","Apple SD Gothic Neo","Noto Sans KR",sans-serif;line-height:1.5;-webkit-font-smoothing:antialiased}
a{color:inherit;text-decoration:none}
.ribbon-wrap{min-height:44px;background:var(--card);border-bottom:1px solid var(--border);overflow:hidden}
.ribbon-inner{max-width:1040px;margin:0 auto;min-height:44px;padding:0 12px;display:flex;align-items:center;justify-content:center;gap:6px;overflow-x:auto;scrollbar-width:none;white-space:nowrap}
.ribbon-inner::-webkit-scrollbar{display:none}
.ribbon-link{min-height:44px;display:inline-flex;align-items:center;padding:0 8px;font-size:.75rem;font-weight:600;color:var(--sub);flex-shrink:0}
.ribbon-link strong{color:var(--blue)}
.topbar{background:var(--card);border-bottom:1px solid var(--border)}
.topbar-inner{max-width:1040px;margin:0 auto;padding:10px 16px;display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:nowrap}
.brand{font-size:1.125rem;font-weight:800;letter-spacing:-.02em;color:var(--accent);min-height:44px;display:inline-flex;align-items:center;flex-shrink:0;white-space:nowrap}
.nav-links{display:flex;align-items:center;gap:6px;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;-webkit-overflow-scrolling:touch;min-width:0;max-width:100%}
.nav-links::-webkit-scrollbar{display:none}
.nav-pill{min-height:44px;padding:0 12px;border-radius:999px;background:var(--subtle);border:1px solid var(--border);font-size:.8125rem;font-weight:600;display:inline-flex;align-items:center;flex-shrink:0;white-space:nowrap}
.container{max-width:1040px;margin:0 auto;padding:16px}
.breadcrumb{font-size:.8125rem;color:var(--muted);margin:0 0 10px;display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.breadcrumb a:hover{text-decoration:underline}
.hero{background:var(--card);border:1px solid var(--border);border-radius:16px;padding:18px;margin-bottom:14px}
.hero-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;flex-wrap:wrap}
h1{margin:0 0 6px;font-size:1.375rem;line-height:1.3;letter-spacing:-.02em;overflow-wrap:anywhere}
.hero-sub{margin:0;font-size:.875rem;color:var(--sub)}
.meta-row{margin-top:10px;display:flex;align-items:center;gap:10px;flex-wrap:wrap;font-size:.75rem;color:var(--muted)}
.share-box{display:inline-flex;align-items:center;gap:8px;flex-wrap:wrap}
.share-btn{min-height:44px;padding:0 14px;border-radius:10px;border:1px solid var(--border);background:var(--subtle);color:var(--text);font-size:.8125rem;font-weight:600;cursor:pointer;display:inline-flex;align-items:center;gap:6px}
.share-status{font-size:.75rem;color:var(--accent);font-weight:600}
.summary-grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-bottom:14px}
.summary-card{background:var(--card);border:1px solid var(--border);border-radius:14px;padding:12px 14px;min-width:0}
.summary-label{font-size:.75rem;color:var(--muted);margin-bottom:4px}
.summary-val{font-size:1rem;font-weight:700;overflow-wrap:anywhere;word-break:break-word}
.notice-banner{background:var(--danger-bg);border:1px solid var(--border);color:var(--danger);border-radius:14px;padding:14px 16px;margin-bottom:14px;font-size:.875rem;font-weight:600}
.cta-card{background:var(--blue-bg);border:1px solid var(--border);border-radius:16px;padding:16px;margin:14px 0;display:flex;flex-direction:column;gap:10px}
.cta-title{margin:0;font-size:1rem;font-weight:700;color:var(--text)}
.cta-desc{margin:0;font-size:.8125rem;color:var(--sub)}
.cta-actions{display:flex;flex-direction:column;gap:8px}
.cta-actions .btn-primary{width:100%}
.cta-note{margin:0;font-size:.75rem;color:var(--sub);line-height:1.45}
.btn-primary{min-height:44px;padding:0 16px;border-radius:10px;background:var(--btn-blue);color:#fff;font-size:.875rem;font-weight:700;display:inline-flex;align-items:center;justify-content:center}
.btn-secondary{min-height:44px;padding:0 14px;border-radius:10px;background:var(--card);border:1px solid var(--border);color:var(--text);font-size:.8125rem;font-weight:600;display:inline-flex;align-items:center;justify-content:center}
.btn-accent{min-height:44px;padding:0 16px;border-radius:10px;background:var(--btn-accent);color:#fff;font-size:.875rem;font-weight:700;display:inline-flex;align-items:center;justify-content:center}
.deal-list{display:flex;flex-direction:column;gap:12px}
.deal-card{background:var(--card);border:1px solid var(--border);border-radius:16px;padding:14px;display:flex;flex-direction:column;gap:12px}
.deal-top{display:flex;gap:12px;align-items:flex-start;min-width:0}
.deal-thumb{width:84px;height:84px;border-radius:12px;object-fit:cover;background:var(--subtle);border:1px solid var(--border);flex-shrink:0;aspect-ratio:1/1}
.deal-body{flex:1;min-width:0}
.detail-hero .deal-body{width:100%;min-width:0}
.deal-badges{display:flex;align-items:center;gap:6px;flex-wrap:wrap;margin-bottom:6px}
.badge{font-size:.75rem;font-weight:700;padding:2px 8px;border-radius:999px;background:var(--subtle);color:var(--sub);border:1px solid var(--border)}
.badge-closed{background:var(--danger-bg);color:var(--danger)}
.badge-free{background:var(--accent-bg);color:var(--accent)}
.deal-title{margin:0 0 6px;font-size:1rem;font-weight:700;line-height:1.35;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere;word-break:break-word}
.deal-title a:hover{text-decoration:underline}
.deal-price-row{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap;margin-bottom:6px}
.deal-price{font-size:1.125rem;font-weight:800;color:var(--orange)}
.deal-ship{font-size:.75rem;color:var(--sub);font-weight:600}
.deal-meta{font-size:.75rem;color:var(--muted);display:flex;gap:8px;flex-wrap:wrap}
.detail-hero .deal-meta{margin-bottom:12px}
.deal-actions{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;width:100%}
.deal-actions--single{grid-template-columns:minmax(0,1fr)}
.deal-actions > :last-child:nth-child(odd){grid-column:1 / -1}
.deal-link{min-height:44px;padding:0 12px;border-radius:10px;border:1px solid var(--border);background:var(--subtle);font-size:.8125rem;font-weight:600;display:inline-flex;align-items:center;justify-content:center}
.deal-link-buy{min-height:44px;padding:0 14px;border-radius:10px;background:var(--btn-accent);color:#fff;font-size:.8125rem;font-weight:700;display:inline-flex;align-items:center;justify-content:center}
.deal-actions .deal-link,.deal-actions .deal-link-buy{width:100%;text-align:center;white-space:nowrap;padding:0 10px}
.deal-actions .share-box{display:flex;flex-direction:column;align-items:stretch;gap:4px;width:100%}
.deal-actions .share-btn{width:100%;justify-content:center;padding:0 10px;white-space:nowrap}
.share-status:empty{display:none}
.section-box{background:var(--card);border:1px solid var(--border);border-radius:16px;padding:18px;margin-top:16px}
.section-title{margin:0 0 12px;font-size:1.0625rem;font-weight:700}
.chip-grid{display:flex;flex-wrap:wrap;gap:8px}
.chip{min-height:44px;padding:0 14px;border-radius:999px;background:var(--subtle);border:1px solid var(--border);font-size:.8125rem;font-weight:600;display:inline-flex;align-items:center}
.chip:hover{border-color:var(--accent);color:var(--accent)}
.faq-item{border-top:1px solid var(--border);padding:12px 0}
.faq-item:first-of-type{border-top:none;padding-top:0}
.faq-q{margin:0 0 4px;font-size:.9375rem;font-weight:700}
.faq-a{margin:0;font-size:.875rem;color:var(--sub)}
.detail-hero{background:var(--card);border:1px solid var(--border);border-radius:16px;padding:18px;margin-bottom:14px;display:flex;gap:18px;align-items:flex-start}
.detail-img{width:144px;height:144px;border-radius:14px;object-fit:cover;background:var(--subtle);border:1px solid var(--border);flex-shrink:0;aspect-ratio:1/1}
.ai-list{margin:10px 0 0;padding-left:18px;font-size:.875rem;color:var(--sub)}
.content-pre{white-space:pre-line;font-size:.875rem;color:var(--sub);margin:0;word-break:break-word}
.footer{max-width:1040px;margin:20px auto 32px;padding:0 16px;font-size:.75rem;color:var(--muted);display:flex;flex-wrap:wrap;gap:10px;justify-content:space-between;align-items:center}
.footer a{min-height:44px;display:inline-flex;align-items:center;padding:0 4px}
@media(max-width:768px){
  .summary-grid{grid-template-columns:repeat(2,minmax(0,1fr))}
  .detail-hero{flex-direction:column}
  .detail-img{width:120px;height:120px}
}
@media(max-width:480px){
  .ribbon-inner{justify-content:flex-start}
  .topbar-inner{padding:8px 12px;gap:8px}
  .brand{font-size:1.0625rem}
  .nav-links{padding-right:16px;-webkit-mask-image:linear-gradient(to right,#000 calc(100% - 16px),transparent);mask-image:linear-gradient(to right,#000 calc(100% - 16px),transparent)}
  .nav-pill{padding:0 10px;font-size:.75rem}
}
@media(max-width:420px){
  .container{padding:12px}
  h1{font-size:1.1875rem}
  .deal-card{gap:10px;padding:12px}
  .deal-top{gap:10px}
  .deal-thumb{width:76px;height:76px}
  .deal-actions .deal-link,.deal-actions .deal-link-buy,.deal-actions .share-btn{font-size:.75rem;padding:0 8px}
}
`;

function renderTopSlimRibbon({ pageType, keyword = "" }) {
  const notifHref = keyword
    ? `/settings/notifications?keyword=${encodeURIComponent(keyword)}`
    : "/settings/notifications";
  const labelHtml = keyword
    ? `🔔 <strong>'${escapeHtml(keyword)}' 웹 무료 알림 받기 →</strong>`
    : `🔔 <strong>실시간 핫딜 웹 무료 알림 설정 →</strong>`;

  return `<div class="ribbon-wrap" role="region" aria-label="무료 키워드 알림 안내" data-page-type="${escapeHtml(pageType)}">
  <div class="ribbon-inner">
    <a class="ribbon-link" href="${escapeHtml(notifHref)}">${labelHtml}</a>
  </div>
</div>`;
}

function renderTopBar() {
  return `<header class="topbar">
  <div class="topbar-inner">
    <a class="brand" href="/">얼만데</a>
    <nav class="nav-links" aria-label="주요 메뉴">
      <a class="nav-pill" href="/">실시간 피드</a>
      <a class="nav-pill" href="/hot">인기 키워드</a>
      <a class="nav-pill" href="/category">카테고리</a>
      <a class="nav-pill" href="/settings/notifications">키워드 알림</a>
    </nav>
  </div>
</header>`;
}

function renderShareButton({ title, text, url }) {
  return `<div class="share-box">
  <button type="button" class="share-btn" data-share-btn="1" data-share-title="${escapeHtml(title)}" data-share-text="${escapeHtml(text)}" data-share-url="${escapeHtml(url)}">
    <span>공유하기</span>
  </button>
  <span class="share-status" data-share-status="1" aria-live="polite"></span>
</div>`;
}

function renderInlineConversionCard({
  pageType,
  label,
  keyword = "",
}) {
  const notifHref = keyword
    ? `/settings/notifications?keyword=${encodeURIComponent(keyword)}`
    : "/settings/notifications";
  const headline = keyword
    ? `'${keyword}' 새 특가 뜰 때 무료 알림 받기`
    : `'${label}' 새 특가 무료 알림 받기`;

  return `<aside class="cta-card" aria-label="키워드 알림 안내" data-page-type="${escapeHtml(pageType)}">
  <p class="cta-title">${escapeHtml(headline)}</p>
  <p class="cta-desc">14개 커뮤니티 실시간 핫딜 중 원하는 조건의 상품만 골라 웹으로 바로 받아보세요.</p>
  <div class="cta-actions">
    <a class="btn-primary" href="${escapeHtml(notifHref)}">웹 무료 키워드 알림 설정</a>
    <p class="cta-note">브라우저 알림 허용만 켜두면 새 핫딜 등록 시 바로 받아볼 수 있어요.</p>
  </div>
</aside>`;
}

function renderDealCard(deal, index, backendOrigin) {
  const id = String(deal.id || "");
  const title = String(deal.title || "제목 없음")
    .replace(/\s+/g, " ")
    .trim();
  const priceText = formatDealPriceText(
    deal.price,
    deal.currency,
    Boolean(deal.is_free)
  );
  const shipText = cleanDisplayShippingFee(deal.shipping_fee);
  const shopName = String(deal.shop_name || "").trim();
  const siteName = String(deal.site_name || "").trim();
  const catMeta = deal.category ? findCategoryByDbKey(deal.category) : null;
  const imgSrc = resolveProxyImage(deal.image_url, backendOrigin, CANONICAL_ORIGIN);
  const buyUrl = safeExternalUrl(deal.ecommerce_url);
  const createdIso = toIsoDateTimeOrNull(deal.created_at || deal.indexed_at);
  const createdKst = createdIso ? formatKstDateTime(createdIso) : "";
  const isClosed = Boolean(deal.is_closed);

  return `<article class="deal-card">
  <div class="deal-top">
    <a href="/deal/${escapeHtml(id)}" aria-label="${escapeHtml(title)} 상세 보기">
      <img class="deal-thumb" src="${escapeHtml(imgSrc)}" alt="${escapeHtml(title)}" width="84" height="84" loading="${index < 2 ? "eager" : "lazy"}" decoding="async" onerror="this.onerror=null;this.src='/brand-logo.png'" />
    </a>
    <div class="deal-body">
      <div class="deal-badges">
        ${isClosed ? '<span class="badge badge-closed">종료</span>' : '<span class="badge badge-free">진행중</span>'}
        ${catMeta ? `<a class="badge" href="/category/${escapeHtml(catMeta.slug)}">${escapeHtml(catMeta.label)}</a>` : ""}
        ${shopName ? `<span class="badge">${escapeHtml(shopName)}</span>` : ""}
      </div>
      <h2 class="deal-title"><a href="/deal/${escapeHtml(id)}">${escapeHtml(title)}</a></h2>
      <div class="deal-price-row">
        <span class="deal-price">${escapeHtml(priceText)}</span>
        ${shipText ? `<span class="deal-ship">${escapeHtml(shipText)}</span>` : ""}
      </div>
      <div class="deal-meta">
        ${siteName ? `<span>출처: ${escapeHtml(siteName)}</span>` : ""}
        ${createdIso ? `<time datetime="${escapeHtml(createdIso)}">${escapeHtml(createdKst)}</time>` : ""}
      </div>
    </div>
  </div>
  <div class="deal-actions${buyUrl ? "" : " deal-actions--single"}">
    <a class="deal-link" href="/?dealId=${escapeHtml(id)}">가격 추이 보기</a>
    ${buyUrl ? `<a class="deal-link-buy" href="${escapeHtml(buyUrl)}" target="_blank" rel="nofollow sponsored noopener noreferrer">구매처 이동</a>` : ""}
  </div>
</article>`;
}

function renderFaqSection(faqs) {
  const items = faqs
    .map(
      (f) => `<div class="faq-item">
  <h3 class="faq-q">${escapeHtml(f.question)}</h3>
  <p class="faq-a">${escapeHtml(f.answer)}</p>
</div>`
    )
    .join("\n");

  return `<section class="section-box" aria-label="자주 묻는 질문">
  <h2 class="section-title">자주 묻는 질문 (FAQ)</h2>
  ${items}
</section>`;
}

function renderRelatedCluster({ currentKeyword = "", categorySlug = "" }) {
  const relatedKws = getRelatedKeywords(currentKeyword, categorySlug, 10);
  return `<section class="section-box" aria-label="관련 키워드 및 카테고리">
  <h2 class="section-title">관련 인기 키워드</h2>
  <div class="chip-grid" style="margin-bottom:16px">
    ${relatedKws
      .map(
        (item) =>
          `<a class="chip" href="/hot/${encodeURIComponent(item.keyword)}">${escapeHtml(item.keyword)}</a>`
      )
      .join("")}
  </div>
  <h2 class="section-title">전체 카테고리 탐색</h2>
  <div class="chip-grid">
    ${CATEGORIES.map(
      (cat) =>
        `<a class="chip" href="/category/${escapeHtml(cat.slug)}">${escapeHtml(cat.label)}</a>`
    ).join("")}
  </div>
</section>`;
}

function renderBaseDocument({
  title,
  description,
  canonicalUrl,
  ogImage = `${CANONICAL_ORIGIN}/brand-logo.png`,
  robots = "index, follow",
  jsonLdGraph = [],
  pageType = "hot",
  keyword = "",
  bodyHtml = "",
}) {
  const jsonLdScript =
    jsonLdGraph.length > 0
      ? `<script type="application/ld+json">${safeJsonLd({
          "@context": "https://schema.org",
          "@graph": jsonLdGraph,
        })}</script>`
      : "";

  return `<!DOCTYPE html>
<html lang="ko">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>${escapeHtml(title)}</title>
  <meta name="description" content="${escapeHtml(description)}" />
  <meta name="robots" content="${escapeHtml(robots)}" />
  <link rel="canonical" href="${escapeHtml(canonicalUrl)}" />
  <link rel="icon" href="/favicon.ico" />
  <link rel="apple-touch-icon" href="/apple-touch-icon.png" />
  <meta property="og:type" content="website" />
  <meta property="og:locale" content="ko_KR" />
  <meta property="og:site_name" content="${SITE_NAME} (InsightDeal)" />
  <meta property="og:title" content="${escapeHtml(title)}" />
  <meta property="og:description" content="${escapeHtml(description)}" />
  <meta property="og:image" content="${escapeHtml(ogImage)}" />
  <meta property="og:url" content="${escapeHtml(canonicalUrl)}" />
  <meta name="twitter:card" content="summary_large_image" />
  <meta name="twitter:title" content="${escapeHtml(title)}" />
  <meta name="twitter:description" content="${escapeHtml(description)}" />
  <meta name="twitter:image" content="${escapeHtml(ogImage)}" />
  <style>${BASE_CSS}</style>
  ${jsonLdScript}
</head>
<body>
  ${renderTopSlimRibbon({ pageType, keyword })}
  ${renderTopBar()}
  <main class="container">
    ${bodyHtml}
  </main>
  <footer class="footer">
    <span>© ${SITE_NAME} — 14개 커뮤니티 실시간 핫딜 모음</span>
    <div>
      <a href="/hot">키워드 디렉토리</a>
      <a href="/category">카테고리</a>
      <a href="/rss.xml">RSS</a>
      <a href="/terms">이용약관</a>
      <a href="/privacy">개인정보처리방침</a>
    </div>
  </footer>
  <script>${INLINE_SHARE_SCRIPT}</script>
</body>
</html>`;
}

function buildItemListElement(deals) {
  return deals.slice(0, 10).map((deal, idx) => {
    const dealUrl = `${CANONICAL_ORIGIN}/deal/${deal.id}`;
    const offer = getOfferPriceData(deal);
    const title = String(deal.title || "핫딜").replace(/\s+/g, " ").trim();
    if (!offer) {
      return {
        "@type": "ListItem",
        position: idx + 1,
        url: dealUrl,
        name: title,
      };
    }
    const offerObj = {
      "@type": "Offer",
      price: offer.price,
      priceCurrency: offer.priceCurrency,
      availability: deal.is_closed
        ? "https://schema.org/OutOfStock"
        : "https://schema.org/InStock",
      url: dealUrl,
    };
    if (deal.shop_name) {
      offerObj.seller = {
        "@type": "Organization",
        name: String(deal.shop_name).trim(),
      };
    }
    return {
      "@type": "ListItem",
      position: idx + 1,
      item: {
        "@type": "Product",
        name: title,
        url: dealUrl,
        offers: offerObj,
      },
    };
  });
}

function buildCollectionFaqs(topicName, isCategory = false) {
  return [
    {
      question: `${topicName} 핫딜은 얼마나 자주 업데이트되나요?`,
      answer: `얼만데는 뽐뿌, 에펨코리아, 루리웹, 퀘이사존, 클리앙 등 주요 14개 커뮤니티의 ${topicName} 특가 게시글을 실시간으로 수집하며, 캐시 주기에 따라 최신 상태로 갱신됩니다.`,
    },
    {
      question: `${topicName} 특가 알림을 무료로 받을 수 있나요?`,
      answer: isCategory
        ? `웹 무료 키워드 알림 설정 페이지에서 원하는 상품 키워드를 등록하면 새 핫딜 등록 시 바로 알림을 받을 수 있습니다.`
        : `상단 또는 인라인 알림 설정 링크에서 '${topicName}' 키워드를 등록하면 무료 웹 푸시 알림으로 새 특가를 바로 받아볼 수 있습니다.`,
    },
    {
      question: `품절되거나 종료된 핫딜은 어떻게 구분하나요?`,
      answer: `각 딜 카드 상단의 '진행중' 또는 '종료' 배지로 현재 구매 가능 여부를 표시하며, 종료가 감지된 게시글은 자동으로 구분해 안내합니다.`,
    },
    {
      question: `표시된 가격과 최저가는 어떤 기준으로 집계되나요?`,
      answer: `외부 가격비교 연동 없이 얼만데 자체 데이터베이스에 수집된 커뮤니티 핫딜 목록만을 기준으로 최저가, 평균가, 무료배송 비율을 산출합니다.`,
    },
  ];
}

/**
 * /hot/[keyword] Edge SSR 렌더링
 */
export function renderHotKeywordPage({
  keyword,
  isCurated,
  curatedCategory,
  primaryDeals,
  popularDeals = [],
  backendOrigin,
  backendOk = true,
  now = new Date(),
}) {
  const encodedKw = encodeURIComponent(keyword);
  const canonicalUrl = `${CANONICAL_ORIGIN}/hot/${encodedKw}`;
  const summary = computeDbPriceSummary(primaryDeals);
  const categoryMeta =
    curatedCategory ||
    summary.dominantCategory ||
    findCategoryByDbKey("기타");

  const isThinNonCurated = !isCurated && primaryDeals.length < 3;
  const robots =
    !backendOk && primaryDeals.length === 0
      ? "noindex, follow"
      : isThinNonCurated
        ? "noindex, follow"
        : "index, follow";

  const countLabel = primaryDeals.length;
  const title = `${keyword} 핫딜 실시간 최저가 모음 (${countLabel}건) | ${SITE_NAME}`;
  const description =
    primaryDeals.length > 0
      ? `뽐뿌·에펨코리아·루리웹 등 14개 커뮤니티의 ${keyword} 실시간 핫딜 ${countLabel}건을 확인하세요. 자체 집계 최저 ${summary.minPriceText} — ${SITE_NAME}`
      : `뽐뿌·에펨코리아·루리웹 등 14개 커뮤니티의 ${keyword} 실시간 핫딜과 인기 특가 모음을 확인하세요 — ${SITE_NAME}`;

  const kstIso = now.toISOString();
  const kstText = formatKstDateTime(now);
  const ogImage =
    primaryDeals[0]?.image_url
      ? resolveProxyImage(primaryDeals[0].image_url, backendOrigin, CANONICAL_ORIGIN)
      : `${CANONICAL_ORIGIN}/brand-logo.png`;

  const faqs = buildCollectionFaqs(keyword, false);
  const jsonLdGraph = [
    {
      "@type": "BreadcrumbList",
      itemListElement: [
        {
          "@type": "ListItem",
          position: 1,
          name: "홈",
          item: `${CANONICAL_ORIGIN}/`,
        },
        ...(categoryMeta
          ? [
              {
                "@type": "ListItem",
                position: 2,
                name: categoryMeta.label,
                item: `${CANONICAL_ORIGIN}/category/${categoryMeta.slug}`,
              },
              {
                "@type": "ListItem",
                position: 3,
                name: keyword,
                item: canonicalUrl,
              },
            ]
          : [
              {
                "@type": "ListItem",
                position: 2,
                name: keyword,
                item: canonicalUrl,
              },
            ]),
      ],
    },
    {
      "@type": "CollectionPage",
      name: `${keyword} 실시간 핫딜 모음`,
      url: canonicalUrl,
      description,
      inLanguage: "ko-KR",
      ...(primaryDeals.length > 0
        ? {
            mainEntity: {
              "@type": "ItemList",
              numberOfItems: Math.min(primaryDeals.length, 10),
              itemListElement: buildItemListElement(primaryDeals),
            },
          }
        : {}),
    },
    {
      "@type": "FAQPage",
      mainEntity: faqs.map((f) => ({
        "@type": "Question",
        name: f.question,
        acceptedAnswer: {
          "@type": "Answer",
          text: f.answer,
        },
      })),
    },
  ];

  const displayDeals = primaryDeals.slice(0, 20);
  const shareText = `🔥 지금 '${keyword}' 핫딜 ${countLabel}건 (최저 ${summary.minPriceText}) — 커뮤니티 14곳 특가 한눈에 보기`;

  const cardsBeforeCta = displayDeals
    .slice(0, 3)
    .map((d, i) => renderDealCard(d, i, backendOrigin))
    .join("\n");
  const cardsAfterCta = displayDeals
    .slice(3)
    .map((d, i) => renderDealCard(d, i + 3, backendOrigin))
    .join("\n");

  const popularSection =
    primaryDeals.length < 3 && popularDeals.length > 0
      ? `<section class="section-box" aria-label="지금 인기 있는 실시간 핫딜">
  <h2 class="section-title">지금 인기 있는 실시간 핫딜</h2>
  <p class="hero-sub" style="margin-bottom:12px">'${escapeHtml(keyword)}' 검색 결과가 적어 현재 커뮤니티에서 주목받는 인기 핫딜을 함께 안내해 드려요.</p>
  <div class="deal-list">
    ${popularDeals
      .slice(0, 8)
      .map((d, i) => renderDealCard(d, i + 3, backendOrigin))
      .join("\n")}
  </div>
</section>`
      : "";

  const bodyHtml = `
<nav class="breadcrumb" aria-label="브레드크럼">
  <a href="/">홈</a>
  <span aria-hidden="true">›</span>
  ${categoryMeta ? `<a href="/category/${escapeHtml(categoryMeta.slug)}">${escapeHtml(categoryMeta.label)}</a><span aria-hidden="true">›</span>` : ""}
  <span aria-current="page">${escapeHtml(keyword)}</span>
</nav>

<section class="hero">
  <div class="hero-head">
    <div>
      <h1>${escapeHtml(keyword)} 실시간 핫딜 모음</h1>
      <p class="hero-sub">뽐뿌·에펨코리아·루리웹·퀘이사존·클리앙 등 14개 커뮤니티에서 수집된 '${escapeHtml(keyword)}' 특가 정보입니다.</p>
    </div>
    ${renderShareButton({
      title: `${keyword} 실시간 핫딜 모음`,
      text: shareText,
      url: canonicalUrl,
    })}
  </div>
  <div class="meta-row">
    <span>업데이트: <time datetime="${escapeHtml(kstIso)}">${escapeHtml(kstText)}</time></span>
    <span>수집 건수: ${countLabel}건 (진행중 ${summary.activeCount}건)</span>
    ${!backendOk ? "<span>일시 지연으로 기본 안내 화면을 표시 중입니다</span>" : ""}
  </div>
</section>

<section class="summary-grid" aria-label="자체 DB 가격 요약">
  <div class="summary-card">
    <div class="summary-label">진행중 핫딜</div>
    <div class="summary-val">${summary.activeCount}건</div>
  </div>
  <div class="summary-card">
    <div class="summary-label">자체 DB 최저가</div>
    <div class="summary-val">${escapeHtml(summary.minPriceText)}</div>
  </div>
  <div class="summary-card">
    <div class="summary-label">평균가 · 무배율</div>
    <div class="summary-val">${escapeHtml(summary.avgPriceText)} · ${summary.freeShippingRatio}%</div>
  </div>
  <div class="summary-card">
    <div class="summary-label">주요 쇼핑몰</div>
    <div class="summary-val">${escapeHtml(summary.topShops.join(", ") || "집계 중")}</div>
  </div>
</section>

${
  displayDeals.length > 0
    ? `<section aria-label="${escapeHtml(keyword)} 핫딜 목록">
  <div class="deal-list">
    ${cardsBeforeCta}
  </div>
  ${renderInlineConversionCard({ pageType: "hot", label: keyword, keyword })}
  ${cardsAfterCta ? `<div class="deal-list">${cardsAfterCta}</div>` : ""}
</section>`
    : `<section class="section-box" aria-label="검색 결과 안내">
  <h2 class="section-title">'${escapeHtml(keyword)}' 진행중 핫딜이 아직 없어요</h2>
  <p class="hero-sub">키워드 알림을 등록해 두면 새 특가가 올라오는 즉시 알림을 받을 수 있어요.</p>
  ${renderInlineConversionCard({ pageType: "hot", label: keyword, keyword })}
</section>`
}

${popularSection}
${renderFaqSection(faqs)}
${renderRelatedCluster({
  currentKeyword: keyword,
  categorySlug: categoryMeta?.slug || "",
})}`;

  return renderBaseDocument({
    title,
    description,
    canonicalUrl,
    ogImage,
    robots,
    jsonLdGraph,
    pageType: "hot",
    keyword,
    bodyHtml,
  });
}

/**
 * /hot 루트 허브 디렉토리 페이지 (Soft 404 방지)
 */
export function renderHotHubPage(now = new Date()) {
  const canonicalUrl = `${CANONICAL_ORIGIN}/hot`;
  const title = `인기 키워드별 실시간 핫딜 디렉토리 | ${SITE_NAME}`;
  const description =
    "에어팟, 아이폰, 한우, 생수, 물티슈, 유니클로, 네이버페이 등 52개 인기 키워드별 실시간 핫딜 모음을 바로 확인하세요.";

  const groups = new Map();
  for (const item of EVERGREEN_KEYWORDS) {
    if (!groups.has(item.group)) groups.set(item.group, []);
    groups.get(item.group).push(item);
  }

  const groupSections = [...groups.entries()]
    .map(
      ([groupName, items]) => `<section class="section-box">
  <h2 class="section-title">${escapeHtml(groupName)}</h2>
  <div class="chip-grid">
    ${items
      .map(
        (item) =>
          `<a class="chip" href="/hot/${encodeURIComponent(item.keyword)}">${escapeHtml(item.keyword)} 핫딜</a>`
      )
      .join("")}
  </div>
</section>`
    )
    .join("\n");

  const jsonLdGraph = [
    {
      "@type": "BreadcrumbList",
      itemListElement: [
        { "@type": "ListItem", position: 1, name: "홈", item: `${CANONICAL_ORIGIN}/` },
        { "@type": "ListItem", position: 2, name: "인기 키워드", item: canonicalUrl },
      ],
    },
    {
      "@type": "CollectionPage",
      name: "인기 키워드별 실시간 핫딜 디렉토리",
      url: canonicalUrl,
      description,
      inLanguage: "ko-KR",
    },
  ];

  const bodyHtml = `
<nav class="breadcrumb" aria-label="브레드크럼">
  <a href="/">홈</a>
  <span aria-hidden="true">›</span>
  <span aria-current="page">인기 키워드</span>
</nav>
<section class="hero">
  <div class="hero-head">
    <div>
      <h1>인기 키워드별 실시간 핫딜 디렉토리</h1>
      <p class="hero-sub">14개 커뮤니티에서 가장 많이 찾는 핵심 키워드 52개별 실시간 특가와 자체 DB 가격 요약을 탐색해 보세요.</p>
    </div>
    ${renderShareButton({
      title,
      text: "얼만데 인기 키워드별 실시간 핫딜 모음",
      url: canonicalUrl,
    })}
  </div>
  <div class="meta-row">
    <span>기준 시각: <time datetime="${escapeHtml(now.toISOString())}">${escapeHtml(formatKstDateTime(now))}</time></span>
  </div>
</section>
${renderInlineConversionCard({ pageType: "hot", label: "인기 핫딜", keyword: "" })}
${groupSections}
${renderRelatedCluster({})}`;

  return renderBaseDocument({
    title,
    description,
    canonicalUrl,
    robots: "index, follow",
    jsonLdGraph,
    pageType: "hot",
    bodyHtml,
  });
}

/**
 * /category/[slug] Edge SSR 렌더링
 */
export function renderCategoryPage({
  category,
  deals,
  backendOrigin,
  backendOk = true,
  now = new Date(),
}) {
  const canonicalUrl = `${CANONICAL_ORIGIN}/category/${category.slug}`;
  const summary = computeDbPriceSummary(deals);
  const displayDeals = deals.slice(0, 20);
  const robots =
    !backendOk && displayDeals.length === 0 ? "noindex, follow" : "index, follow";

  const title = `${category.label} 실시간 핫딜 모음 (${displayDeals.length}건) | ${SITE_NAME}`;
  const description = `${category.description} 현재 진행중 ${summary.activeCount}건 · 자체 집계 최저 ${summary.minPriceText} — ${SITE_NAME}`;
  const ogImage =
    displayDeals[0]?.image_url
      ? resolveProxyImage(displayDeals[0].image_url, backendOrigin, CANONICAL_ORIGIN)
      : `${CANONICAL_ORIGIN}/brand-logo.png`;

  const faqs = buildCollectionFaqs(category.label, true);
  const jsonLdGraph = [
    {
      "@type": "BreadcrumbList",
      itemListElement: [
        { "@type": "ListItem", position: 1, name: "홈", item: `${CANONICAL_ORIGIN}/` },
        {
          "@type": "ListItem",
          position: 2,
          name: "카테고리",
          item: `${CANONICAL_ORIGIN}/category`,
        },
        {
          "@type": "ListItem",
          position: 3,
          name: category.label,
          item: canonicalUrl,
        },
      ],
    },
    {
      "@type": "CollectionPage",
      name: `${category.label} 실시간 핫딜 모음`,
      url: canonicalUrl,
      description,
      inLanguage: "ko-KR",
      ...(displayDeals.length > 0
        ? {
            mainEntity: {
              "@type": "ItemList",
              numberOfItems: Math.min(displayDeals.length, 10),
              itemListElement: buildItemListElement(displayDeals),
            },
          }
        : {}),
    },
    {
      "@type": "FAQPage",
      mainEntity: faqs.map((f) => ({
        "@type": "Question",
        name: f.question,
        acceptedAnswer: { "@type": "Answer", text: f.answer },
      })),
    },
  ];

  const cardsBeforeCta = displayDeals
    .slice(0, 3)
    .map((d, i) => renderDealCard(d, i, backendOrigin))
    .join("\n");
  const cardsAfterCta = displayDeals
    .slice(3)
    .map((d, i) => renderDealCard(d, i + 3, backendOrigin))
    .join("\n");

  const bodyHtml = `
<nav class="breadcrumb" aria-label="브레드크럼">
  <a href="/">홈</a>
  <span aria-hidden="true">›</span>
  <a href="/category">카테고리</a>
  <span aria-hidden="true">›</span>
  <span aria-current="page">${escapeHtml(category.label)}</span>
</nav>

<section class="hero">
  <div class="hero-head">
    <div>
      <h1>${escapeHtml(category.label)} 실시간 핫딜 모음</h1>
      <p class="hero-sub">${escapeHtml(category.description)}</p>
    </div>
    ${renderShareButton({
      title: `${category.label} 실시간 핫딜 모음`,
      text: `🔥 ${category.label} 실시간 핫딜 ${displayDeals.length}건 (최저 ${summary.minPriceText})`,
      url: canonicalUrl,
    })}
  </div>
  <div class="meta-row">
    <span>업데이트: <time datetime="${escapeHtml(now.toISOString())}">${escapeHtml(formatKstDateTime(now))}</time></span>
    <span>수집 건수: ${displayDeals.length}건 (진행중 ${summary.activeCount}건)</span>
  </div>
</section>

<section class="summary-grid" aria-label="자체 DB 가격 요약">
  <div class="summary-card">
    <div class="summary-label">진행중 핫딜</div>
    <div class="summary-val">${summary.activeCount}건</div>
  </div>
  <div class="summary-card">
    <div class="summary-label">자체 DB 최저가</div>
    <div class="summary-val">${escapeHtml(summary.minPriceText)}</div>
  </div>
  <div class="summary-card">
    <div class="summary-label">평균가 · 무배율</div>
    <div class="summary-val">${escapeHtml(summary.avgPriceText)} · ${summary.freeShippingRatio}%</div>
  </div>
  <div class="summary-card">
    <div class="summary-label">주요 쇼핑몰</div>
    <div class="summary-val">${escapeHtml(summary.topShops.join(", ") || "집계 중")}</div>
  </div>
</section>

${
  displayDeals.length > 0
    ? `<section aria-label="${escapeHtml(category.label)} 핫딜 목록">
  <div class="deal-list">${cardsBeforeCta}</div>
  ${renderInlineConversionCard({ pageType: "category", label: category.label })}
  ${cardsAfterCta ? `<div class="deal-list">${cardsAfterCta}</div>` : ""}
</section>`
    : `<section class="section-box">
  <h2 class="section-title">현재 불러온 ${escapeHtml(category.label)} 딜이 없습니다</h2>
  <p class="hero-sub">잠시 후 다시 확인하거나 전체 실시간 피드에서 최신 딜을 확인해 주세요.</p>
  ${renderInlineConversionCard({ pageType: "category", label: category.label })}
</section>`
}

${renderFaqSection(faqs)}
${renderRelatedCluster({ categorySlug: category.slug })}`;

  return renderBaseDocument({
    title,
    description,
    canonicalUrl,
    ogImage,
    robots,
    jsonLdGraph,
    pageType: "category",
    bodyHtml,
  });
}

/**
 * /category 루트 허브 디렉토리 페이지 (Soft 404 방지)
 */
export function renderCategoryHubPage(now = new Date()) {
  const canonicalUrl = `${CANONICAL_ORIGIN}/category`;
  const title = `카테고리별 실시간 핫딜 디렉토리 | ${SITE_NAME}`;
  const description =
    "식품/건강, PC/하드웨어, 가전/TV, 생활용품, 의류/패션, 뷰티, SW/게임 등 15개 카테고리별 실시간 핫딜을 확인하세요.";

  const catCards = CATEGORIES.map(
    (cat) => `<article class="deal-card">
  <div class="deal-body">
    <h2 class="deal-title"><a href="/category/${escapeHtml(cat.slug)}">${escapeHtml(cat.label)}</a></h2>
    <p class="hero-sub" style="margin-bottom:10px">${escapeHtml(cat.description)}</p>
    <a class="deal-link" href="/category/${escapeHtml(cat.slug)}">${escapeHtml(cat.label)} 핫딜 보기</a>
  </div>
</article>`
  ).join("\n");

  const jsonLdGraph = [
    {
      "@type": "BreadcrumbList",
      itemListElement: [
        { "@type": "ListItem", position: 1, name: "홈", item: `${CANONICAL_ORIGIN}/` },
        { "@type": "ListItem", position: 2, name: "카테고리", item: canonicalUrl },
      ],
    },
    {
      "@type": "CollectionPage",
      name: "카테고리별 실시간 핫딜 디렉토리",
      url: canonicalUrl,
      description,
      inLanguage: "ko-KR",
    },
  ];

  const bodyHtml = `
<nav class="breadcrumb" aria-label="브레드크럼">
  <a href="/">홈</a>
  <span aria-hidden="true">›</span>
  <span aria-current="page">카테고리</span>
</nav>
<section class="hero">
  <div class="hero-head">
    <div>
      <h1>카테고리별 실시간 핫딜 디렉토리</h1>
      <p class="hero-sub">15개 표준 카테고리별로 정리된 커뮤니티 실시간 핫딜과 자체 가격 요약을 빠르게 살펴보세요.</p>
    </div>
    ${renderShareButton({
      title,
      text: "얼만데 15개 카테고리별 실시간 핫딜 모음",
      url: canonicalUrl,
    })}
  </div>
  <div class="meta-row">
    <span>기준 시각: <time datetime="${escapeHtml(now.toISOString())}">${escapeHtml(formatKstDateTime(now))}</time></span>
  </div>
</section>
${renderInlineConversionCard({ pageType: "category", label: "카테고리별 핫딜" })}
<section class="deal-list" aria-label="전체 카테고리 목록">
  ${catCards}
</section>
${renderRelatedCluster({})}`;

  return renderBaseDocument({
    title,
    description,
    canonicalUrl,
    robots: "index, follow",
    jsonLdGraph,
    pageType: "category",
    bodyHtml,
  });
}

/**
 * /deal/[id] Edge SSR 상세 페이지 (meta refresh 절대 금지)
 */
export function renderDealDetailPage({
  dealId,
  deal,
  backendOrigin,
  now = new Date(),
}) {
  const canonicalUrl = `${CANONICAL_ORIGIN}/deal/${dealId}`;

  if (!deal || typeof deal !== "object" || !deal.title) {
    const fallbackHtml = `
<nav class="breadcrumb" aria-label="브레드크럼">
  <a href="/">홈</a>
  <span aria-hidden="true">›</span>
  <span aria-current="page">핫딜 #${escapeHtml(dealId)}</span>
</nav>
<section class="hero">
  <h1>요청하신 핫딜 정보를 일시적으로 불러오지 못했어요</h1>
  <p class="hero-sub">잠시 후 다시 시도하시거나 아래 실시간 키워드·카테고리 허브에서 최신 핫딜을 확인해 주세요.</p>
  <div class="cta-actions" style="margin-top:12px">
    <a class="btn-accent" href="/?dealId=${escapeHtml(dealId)}">실시간 피드에서 보기</a>
    <a class="btn-secondary" href="/hot">인기 키워드 보기</a>
    <a class="btn-secondary" href="/category">카테고리 보기</a>
  </div>
</section>
${renderRelatedCluster({})}`;

    return renderBaseDocument({
      title: `핫딜 정보 안내 | ${SITE_NAME}`,
      description: `얼만데에서 14개 커뮤니티 실시간 핫딜과 최저가 정보를 확인하세요.`,
      canonicalUrl,
      robots: "noindex, follow",
      pageType: "deal",
      bodyHtml: fallbackHtml,
    });
  }

  const cleanTitle = String(deal.title).replace(/\s+/g, " ").trim();
  const priceText = formatDealPriceText(
    deal.price,
    deal.currency,
    Boolean(deal.is_free)
  );
  const shipText = cleanDisplayShippingFee(deal.shipping_fee);
  const shopName = String(deal.shop_name || "").trim();
  const siteName = String(deal.site_name || "").trim();
  const categoryMeta = findCategoryByDbKey(deal.category);
  const imgSrc = resolveProxyImage(deal.image_url, backendOrigin, CANONICAL_ORIGIN);
  const buyUrl = safeExternalUrl(deal.ecommerce_url);
  const postUrl = safeExternalUrl(deal.post_url);
  const createdIso = toIsoDateTimeOrNull(deal.created_at || deal.indexed_at) || now.toISOString();
  const createdKst = formatKstDateTime(createdIso);
  const offer = getOfferPriceData(deal);
  const isClosed = Boolean(deal.is_closed);
  const isFallback =
    deal.is_search_fallback === true || deal.isSearchFallback === true;
  const isIndexable = !isClosed && !isFallback && offer !== null;
  const robots = isIndexable ? "index, follow" : "noindex, follow";

  const titlePrefix = isClosed ? "[종료] " : "";
  const pageTitle = `${titlePrefix}${cleanTitle} — ${priceText} | ${SITE_NAME}`;
  const contentExcerpt = stripHtmlToText(deal.content_html, 800);
  const aiItems = Array.isArray(deal.ai_summary_items)
    ? deal.ai_summary_items.filter((x) => x && x.k && x.v)
    : [];
  const metaParts = [shopName, shipText, siteName].filter(Boolean);
  const description = metaParts.length
    ? `${cleanTitle} (${priceText}) · ${metaParts.join(" · ")} | ${SITE_NAME}에서 본문 요약과 가격 추이를 확인하세요.`
    : `${cleanTitle} (${priceText}) | ${SITE_NAME}에서 본문 요약과 가격 추이를 확인하세요.`;

  const faqs = [
    {
      question: "이 핫딜의 실제 구매는 어디서 진행되나요?",
      answer: shopName
        ? `본 상품은 ${shopName} 판매처 링크를 통해 이동하여 구매할 수 있으며, 원글은 ${siteName || "커뮤니티"}에 게시된 정보입니다.`
        : `본문 내 '구매처 바로가기' 링크를 통해 외부 판매 페이지로 이동할 수 있습니다.`,
    },
    {
      question: "가격 추이와 커뮤니티 댓글은 어디서 볼 수 있나요?",
      answer: `'가격 추이 보기' 버튼을 누르면 얼만데 실시간 피드에서 동일 상품의 역대 가격 변화와 상세 정보를 확인할 수 있습니다.`,
    },
    {
      question: "품절 또는 종료된 딜인지 어떻게 확인하나요?",
      answer: isClosed
        ? `현재 이 핫딜은 커뮤니티 기준 종료 상태로 감지되었습니다. 하단 관련 카테고리 및 키워드 링크에서 진행중인 대체 특가를 확인해 보세요.`
        : `현재 진행중 상태로 표시되어 있으나, 쇼핑몰 사정에 따라 조기 품절될 수 있으므로 구매처 페이지에서 최종 가격과 재고를 확인해 주세요.`,
    },
  ];

  const jsonLdGraph = [
    {
      "@type": "BreadcrumbList",
      itemListElement: [
        { "@type": "ListItem", position: 1, name: "홈", item: `${CANONICAL_ORIGIN}/` },
        ...(categoryMeta
          ? [
              {
                "@type": "ListItem",
                position: 2,
                name: categoryMeta.label,
                item: `${CANONICAL_ORIGIN}/category/${categoryMeta.slug}`,
              },
              {
                "@type": "ListItem",
                position: 3,
                name: cleanTitle,
                item: canonicalUrl,
              },
            ]
          : [
              {
                "@type": "ListItem",
                position: 2,
                name: cleanTitle,
                item: canonicalUrl,
              },
            ]),
      ],
    },
    offer
      ? {
          "@type": "Product",
          name: cleanTitle,
          description,
          image: [imgSrc],
          url: canonicalUrl,
          offers: {
            "@type": "Offer",
            price: offer.price,
            priceCurrency: offer.priceCurrency,
            availability: isClosed
              ? "https://schema.org/OutOfStock"
              : "https://schema.org/InStock",
            url: canonicalUrl,
            ...(shopName
              ? { seller: { "@type": "Organization", name: shopName } }
              : {}),
          },
        }
      : {
          "@type": "WebPage",
          name: cleanTitle,
          description,
          url: canonicalUrl,
          inLanguage: "ko-KR",
        },
    {
      "@type": "FAQPage",
      mainEntity: faqs.map((f) => ({
        "@type": "Question",
        name: f.question,
        acceptedAnswer: { "@type": "Answer", text: f.answer },
      })),
    },
  ];

  const bodyHtml = `
<nav class="breadcrumb" aria-label="브레드크럼">
  <a href="/">홈</a>
  <span aria-hidden="true">›</span>
  ${categoryMeta ? `<a href="/category/${escapeHtml(categoryMeta.slug)}">${escapeHtml(categoryMeta.label)}</a><span aria-hidden="true">›</span>` : ""}
  <span aria-current="page">핫딜 #${escapeHtml(dealId)}</span>
</nav>

${
  isClosed
    ? `<div class="notice-banner" role="status">이 핫딜은 종료(품절)된 것으로 감지되었습니다. 아래 관련 카테고리와 인기 키워드에서 진행중인 특가를 확인해 보세요.</div>`
    : ""
}

<article class="detail-hero">
  <img class="detail-img" src="${escapeHtml(imgSrc)}" alt="${escapeHtml(cleanTitle)}" width="144" height="144" loading="eager" decoding="async" onerror="this.onerror=null;this.src='/brand-logo.png'" />
  <div class="deal-body">
    <div class="deal-badges">
      ${isClosed ? '<span class="badge badge-closed">종료</span>' : '<span class="badge badge-free">진행중</span>'}
      ${categoryMeta ? `<a class="badge" href="/category/${escapeHtml(categoryMeta.slug)}">${escapeHtml(categoryMeta.label)}</a>` : ""}
      ${shopName ? `<span class="badge">${escapeHtml(shopName)}</span>` : ""}
      ${siteName ? `<span class="badge">${escapeHtml(siteName)}</span>` : ""}
    </div>
    <h1>${escapeHtml(cleanTitle)}</h1>
    <div class="deal-price-row">
      <span class="deal-price">${escapeHtml(priceText)}</span>
      ${shipText ? `<span class="deal-ship">${escapeHtml(shipText)}</span>` : ""}
    </div>
    <div class="deal-meta">
      <span>수집 시각: <time datetime="${escapeHtml(createdIso)}">${escapeHtml(createdKst)}</time></span>
    </div>
    <div class="deal-actions">
      ${buyUrl ? `<a class="deal-link-buy" href="${escapeHtml(buyUrl)}" target="_blank" rel="nofollow sponsored noopener noreferrer">구매처 바로가기</a>` : ""}
      ${postUrl ? `<a class="deal-link" href="${escapeHtml(postUrl)}" target="_blank" rel="nofollow noopener noreferrer">원본 커뮤니티 글</a>` : ""}
      <a class="deal-link" href="/?dealId=${escapeHtml(dealId)}">가격 추이 보기</a>
      ${renderShareButton({
        title: cleanTitle,
        text: `${cleanTitle} (${priceText})`,
        url: canonicalUrl,
      })}
    </div>
  </div>
</article>

${
  aiItems.length > 0 || deal.ai_summary
    ? `<section class="section-box" aria-label="AI 핵심 요약">
  <h2 class="section-title">핵심 구매 정보 요약</h2>
  ${
    aiItems.length > 0
      ? `<ul class="ai-list">${aiItems
          .map(
            (item) =>
              `<li><strong>${escapeHtml(item.k)}</strong>: ${escapeHtml(item.v)}</li>`
          )
          .join("")}</ul>`
      : `<p class="content-pre">${escapeHtml(deal.ai_summary)}</p>`
  }
</section>`
    : ""
}

${
  contentExcerpt
    ? `<section class="section-box" aria-label="본문 내용">
  <h2 class="section-title">핫딜 상세 내용</h2>
  <p class="content-pre">${escapeHtml(contentExcerpt)}</p>
</section>`
    : ""
}

${renderInlineConversionCard({
  pageType: "deal",
  label: categoryMeta?.label || "실시간 핫딜",
  dealId,
})}
${renderFaqSection(faqs)}
${renderRelatedCluster({ categorySlug: categoryMeta?.slug || "" })}`;

  return renderBaseDocument({
    title: pageTitle,
    description,
    canonicalUrl,
    ogImage: imgSrc,
    robots,
    jsonLdGraph,
    pageType: "deal",
    bodyHtml,
  });
}

/**
 * 400 / 404 안전 HTML 에러 페이지
 */
export function renderErrorPage({
  title,
  message,
  canonicalUrl = `${CANONICAL_ORIGIN}/hot`,
}) {
  const bodyHtml = `
<section class="hero">
  <h1>${escapeHtml(title)}</h1>
  <p class="hero-sub">${escapeHtml(message)}</p>
  <div class="cta-actions" style="margin-top:12px">
    <a class="btn-accent" href="/">실시간 핫딜 홈</a>
    <a class="btn-secondary" href="/hot">인기 키워드 디렉토리</a>
    <a class="btn-secondary" href="/category">카테고리 디렉토리</a>
  </div>
</section>
${renderRelatedCluster({})}`;

  return renderBaseDocument({
    title: `${title} | ${SITE_NAME}`,
    description: message,
    canonicalUrl,
    robots: "noindex, follow",
    pageType: "hot",
    bodyHtml,
  });
}
