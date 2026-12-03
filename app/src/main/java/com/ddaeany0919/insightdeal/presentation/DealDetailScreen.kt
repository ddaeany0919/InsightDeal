package com.ddaeany0919.insightdeal.presentation

import com.ddaeany0919.insightdeal.presentation.formatPrice
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.*
import androidx.compose.animation.expandVertically
import androidx.compose.animation.shrinkVertically
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.calculatePan
import androidx.compose.foundation.gestures.calculateZoom
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.*
import com.ddaeany0919.insightdeal.presentation.home.BrandPlaceholder
import com.ddaeany0919.insightdeal.presentation.theme.LocalInsightDealColors
import com.ddaeany0919.insightdeal.presentation.theme.LocalIsDarkTheme
import com.ddaeany0919.insightdeal.presentation.theme.PriceTextStyle
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.automirrored.filled.ArrowForward
import androidx.compose.material.icons.automirrored.filled.ShowChart
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.filled.Bookmark
import androidx.compose.material.icons.filled.BookmarkBorder
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.ContentCopy
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material.icons.filled.ExpandLess
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material.icons.filled.Flag
import androidx.compose.material.icons.filled.Forum
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.Poll
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.ShoppingCart
import androidx.compose.material.icons.filled.Star
import androidx.compose.material.icons.filled.ThumbDown
import androidx.compose.material.icons.filled.ThumbUp
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ColorFilter
import androidx.compose.ui.graphics.ColorMatrix
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Dialog
import androidx.compose.ui.window.DialogProperties
import coil.compose.AsyncImage
import coil.request.ImageRequest
import com.ddaeany0919.insightdeal.models.AiSummaryItem
import com.ddaeany0919.insightdeal.models.DealItem
import com.ddaeany0919.insightdeal.models.DealSource
import com.ddaeany0919.insightdeal.models.MallPrice
import com.ddaeany0919.insightdeal.models.PriceHistoryPoint
import com.ddaeany0919.insightdeal.network.ApiDealComment
import com.ddaeany0919.insightdeal.network.ApiDealVotes
import com.ddaeany0919.insightdeal.presentation.wishlist.WishlistUiState
import com.ddaeany0919.insightdeal.presentation.wishlist.WishlistViewModel
import com.ddaeany0919.insightdeal.utils.CustomTabLauncher
import java.util.Locale
import kotlin.math.roundToInt

// [jetpack-compose-performance] 정규식, 날짜 포매터 및 정적 컬렉션 파일 레벨 호이스팅
private val DIGITAL_CATEGORIES = setOf("적립", "이벤트", "모바일/기프티콘", "상품권", "패키지/이용권")
private val SHIPPING_ZERO_SLASH_REGEX = Regex("^0(원)?\\s*(/|\\+).*")
private val SHIPPING_ZERO_PREFIX_REGEX = Regex("^0(원)?\\s*")
private val SHIPPING_NUMERIC_REGEX = Regex("^[0-9,]+$")
private val PRESET_DISCOUNT_PERCENTS = listOf(5, 10, 15)
internal val PERIOD_OPTIONS = listOf(
    "7d" to "7일",
    "1m" to "1개월",
    "3m" to "3개월",
    "6m" to "6개월",
    "1y" to "1년",
    "all" to "전체"
)
// 백엔드 backend/core/deal_normalizer.py CURRENCY_KRW_RATES 정합 (저장 단위 기준 원화 환산 계수)
internal val DETAIL_CURRENCY_KRW_RATES: Map<String, Double> = mapOf(
    "KRW" to 1.0,
    "USD" to 14.0,
    "EUR" to 15.2,
    "GBP" to 17.8,
    "CNY" to 1.95,
    "JPY" to 9.3
)

internal fun estimateKrwEquivalent(price: Long, currency: String?): Long? {
    if (price <= 0L) return null
    val norm = currency?.trim()?.uppercase(Locale.US).orEmpty()
    if (norm.isEmpty() || norm == "KRW") return null
    val rate = DETAIL_CURRENCY_KRW_RATES[norm] ?: return null
    return kotlin.math.round(price * rate).toLong().takeIf { it > 0L }
}

internal fun formatCurrencyUnitLabel(currency: String?): String =
    when (currency?.trim()?.uppercase(Locale.US)) {
        "USD" -> "USD ($)"
        "EUR" -> "EUR (€)"
        "GBP" -> "GBP (£)"
        "CNY" -> "CNY (¥)"
        "JPY" -> "JPY (¥)"
        else -> "원"
    }

internal fun formatPriceDeltaAmount(diffVal: Long, currency: String?): String {
    val absDiff = kotlin.math.abs(diffVal)
    return if (absDiff == 0L) {
        when (currency?.trim()?.uppercase(Locale.US)) {
            "USD" -> "$0"
            "EUR" -> "€0"
            "GBP" -> "£0"
            "CNY", "JPY" -> "¥0"
            else -> "0원"
        }
    } else {
        formatPrice(absDiff, currency)
    }
}

internal fun buildTwoPointDeltaHeadline(
    prevPrice: Int,
    currentPrice: Int,
    currency: String?
): String {
    val diff = currentPrice - prevPrice
    if (diff == 0) return "직전 핫딜과 같은 가격이에요"
    val diffPct = if (prevPrice > 0) {
        ((kotlin.math.abs(diff).toFloat() / prevPrice.toFloat()) * 100f).roundToInt()
    } else {
        0
    }
    val formattedDiff = formatPriceDeltaAmount(diff.toLong(), currency)
    return if (diff < 0) {
        "직전 핫딜보다 ${formattedDiff}(-${diffPct}%) 저렴해요"
    } else {
        "직전 핫딜보다 ${formattedDiff}(+${diffPct}%) 높아요"
    }
}

internal fun buildMultiPointSummaryLine(
    count: Int,
    latestPrice: Int,
    minPrice: Int,
    maxPrice: Int,
    avgPrice: Int
): String {
    if (maxPrice <= minPrice) {
        return "최근 ${count}건 모두 동일가 유지"
    }
    val vsAvgPct = if (avgPrice > 0) {
        (((latestPrice - avgPrice).toFloat() / avgPrice.toFloat()) * 100f).roundToInt()
    } else {
        0
    }
    return when {
        latestPrice <= minPrice -> {
            if (vsAvgPct < 0) "과거 핫딜 ${count}건 중 최저가예요 · 평균보다 ${-vsAvgPct}% 저렴"
            else "과거 핫딜 ${count}건 중 최저가예요"
        }
        vsAvgPct < 0 -> "과거 핫딜 ${count}건 중 평균보다 ${-vsAvgPct}% 저렴해요"
        vsAvgPct > 0 -> "과거 핫딜 ${count}건 중 평균보다 ${vsAvgPct}% 높아요"
        else -> "과거 핫딜 ${count}건의 평균가 수준이에요"
    }
}
private val DETAIL_DATE_FORMATTER: java.time.format.DateTimeFormatter =
    java.time.format.DateTimeFormatter.ofPattern("yyyy.MM.dd HH:mm", Locale.getDefault())
private val DETAIL_CLOSED_COLOR_FILTER by lazy {
    ColorFilter.colorMatrix(ColorMatrix().apply { setToSaturation(0f) })
}

// [현안 4] 옵션명 다중 중첩 접두사("알리검색 - ", "네이버검색 - ", "옵션 - " 등) 정제용 정규식
private val OPTION_PREFIX_REGEX = Regex(
    "^(?:옵션|알리검색|네이버검색|다나와검색|쿠팡검색|알리뽐뿌|뽐뿌해외|뽐뿌|클리앙|루리웹|퀘이사존|에펨코리아|빠삭|딜바다|어미새|쿨엔조이|아카라이브|알리|네이버)\\s*[-:·]\\s*",
    RegexOption.IGNORE_CASE
)
private val OPTION_LEADING_NUM_REGEX = Regex("^(?:\\d{1,2}\\s*[.)](?!\\d)\\s+|[\\u2460-\\u2473]\\s*)")
private val OPTION_LEADING_DISCOUNT_REGEX = Regex("^\\d{1,2}(?:\\.\\d+)?%\\s*[/·\\-|]\\s*")
private val OPTION_UNMATCHED_PREFIX_REGEX = Regex("^[^\\[\\]()]{1,14}[\\])]\\s*")
private val OPTION_TRAILING_UNCLOSED_REGEX = Regex("\\s*[(\\[][^)\\]]*$")

fun cleanOptionTitle(rawName: String): String {
    if (rawName.isBlank()) return ""
    val decoded = decodeHtmlEntities(rawName)
    var name = decoded.replace('\u00A0', ' ').let {
        if (it.contains(" - ")) it.substringAfter(" - ").trim() else it.trim()
    }
    while (OPTION_PREFIX_REGEX.containsMatchIn(name)) {
        name = name.replaceFirst(OPTION_PREFIX_REGEX, "").trim()
    }
    name = name.replaceFirst(OPTION_LEADING_NUM_REGEX, "").trim()
    name = name.replaceFirst(OPTION_LEADING_DISCOUNT_REGEX, "").trim()
    name = name.replaceFirst(OPTION_UNMATCHED_PREFIX_REGEX, "").trim()
    name = name.replaceFirst(OPTION_TRAILING_UNCLOSED_REGEX, "").trim()
    return name.ifBlank { decoded.trim() }
}

internal fun formatEditableTargetInput(minorPrice: Int, isSubunitCurrency: Boolean): String {
    if (minorPrice <= 0) return ""
    return if (isSubunitCurrency) {
        if (minorPrice % 100 == 0) {
            (minorPrice / 100).toString()
        } else {
            String.format(Locale.US, "%.2f", minorPrice / 100.0).trimEnd('0').trimEnd('.')
        }
    } else {
        minorPrice.toString()
    }
}

internal fun parseEditableTargetInput(input: String, isSubunitCurrency: Boolean): Int {
    val trimmed = input.trim()
    if (trimmed.isEmpty()) return 0
    return if (isSubunitCurrency) {
        val major = trimmed.toDoubleOrNull() ?: return 0
        kotlin.math.round(major * 100.0).toInt().coerceAtLeast(0)
    } else {
        trimmed.toIntOrNull()?.coerceAtLeast(0) ?: 0
    }
}

private val AI_SUMMARY_STUB_BADGE_REGEX = Regex("\\[(?:커뮤니티\\s*인증\\s*핫딜|커뮤니티\\s*인기)\\]")
private val AI_SUMMARY_KV_LINE_REGEX = Regex("^[✅•\\-*▪]?\\s*([^:\\n]{1,12})\\s*:\\s*(.+)$")

internal fun resolveEffectiveAiSummaryItems(deal: DealItem): List<AiSummaryItem> {
    val safeItems = (deal.aiSummaryItems as List<AiSummaryItem>?) ?: emptyList()
    val structured = safeItems.mapNotNull { item ->
        val k = item.k.trim()
        val v = item.v.trim()
        if (k.isNotEmpty() && v.isNotEmpty()) AiSummaryItem(k = k, v = v) else null
    }
    if (structured.isNotEmpty()) return structured

    val raw = deal.aiSummary?.trim().orEmpty()
    if (raw.isEmpty()) return emptyList()
    val cleaned = raw
        .replace(Regex("[🔥✨🤖💡⚡🎉📦]+"), "")
        .replace(AI_SUMMARY_STUB_BADGE_REGEX, "")
        .trim()
    if (cleaned.isEmpty() || cleaned.contains("[구성 상품")) return emptyList()

    val parsed = mutableListOf<AiSummaryItem>()
    for (line in cleaned.lines()) {
        val m = AI_SUMMARY_KV_LINE_REGEX.find(line.trim()) ?: continue
        val k = m.groupValues[1].trim()
        val v = m.groupValues[2].trim()
        if (k.isNotEmpty() && v.isNotEmpty()) {
            parsed.add(AiSummaryItem(k = k, v = v))
        }
    }
    if (parsed.isNotEmpty()) return parsed
    if (cleaned.length >= 6) {
        return listOf(AiSummaryItem(k = "핵심", v = cleaned))
    }
    return emptyList()
}

internal fun shouldShowFallbackSummary(
    cleanedBodyText: String,
    effectiveAiItems: List<AiSummaryItem>
): Boolean = cleanedBodyText.trim().length < 15 && effectiveAiItems.isEmpty()

// [현안 4] 핫딜 본문/제목 내 할인 프로모션 코드 추출 헬퍼
private val PROMO_BLACKLIST = setOf(
    "HTTP", "HTTPS", "HTML", "UTF8", "ALLDOCUBE", "BIGME", "VIOFO", "VIOFEO",
    "JONR", "UWANT", "SHOKZ", "IPLAY", "MINI", "PRO", "MAX", "PLUS", "ULTRA",
    "WIFI", "LTE", "NVME", "DDR4", "DDR5", "HDMI", "USBC", "TYPEC", "PD100W",
    "PAW3395", "5000IU", "10000MAH", "20000MAH", "PD20W", "IN1200T", "CB3000",
    "11STREET", "27U411B", "27G411B", "LS32FG810", "S32FG500", "S32FG50", "32U701SB"
)
private val PROMO_CODE_REGEX = Regex("\\b[A-Z0-9]{5,14}\\b")
private val PROMO_UNIT_REGEX = Regex("^[0-9]+(?:GB|TB|MB|MAH|W|HZ|INCH|PACK|P|G|ML|KG|IU)$", RegexOption.IGNORE_CASE)
private val PROMO_MODEL_REGEX = Regex("^(?:[0-9]{2}[A-Z]{1,3}[0-9]{3,4}[A-Z]{0,2}|LS[0-9]{2}[A-Z]{2}[0-9]{3}|RQ[0-9]{2}[A-Z0-9]{5,})$", RegexOption.IGNORE_CASE)
private val PROMO_STRICT_REGEX = Regex("^[A-Z]{3,8}[0-9]{2,6}$")

fun extractPromoCodesFromText(text: String, title: String): List<String> {
    if (text.isBlank()) return emptyList()
    val titleTokens = title.uppercase()
        .replace(Regex("[^A-Z0-9]"), " ")
        .split(Regex("\\s+"))
        .filter { it.length >= 4 }
        .toSet()
    val found = linkedSetOf<String>()
    for (line in text.lines()) {
        val hasExplicitCodeLabel = line.contains(Regex("(?:공구\\s*코드|할인\\s*코드|프로모션\\s*코드|쿠폰\\s*코드|소진시\\s*쿠폰|코드\\s*할인|코드\\s*:|코드\\s*\\$|🎟|Ⓐ|Ⓑ)"))
        val isCodeListLine = line.trim().matches(Regex("^[A-Z0-9,\\s()/\\$-]{5,80}$", RegexOption.IGNORE_CASE)) && line.contains(",")
        for (m in PROMO_CODE_REGEX.findAll(line)) {
            val up = m.value.uppercase()
            if (up in PROMO_BLACKLIST) continue
            if (up in titleTokens || titleTokens.any { it.contains(up) || up.contains(it) }) continue
            if (!up.contains(Regex("[A-Z]")) || !up.contains(Regex("[0-9]"))) continue
            if (up.matches(PROMO_UNIT_REGEX) || up.matches(PROMO_MODEL_REGEX)) continue
            if (((hasExplicitCodeLabel || isCodeListLine) && up.length >= 5) || (up.length >= 6 && up.matches(PROMO_STRICT_REGEX))) {
                found.add(up)
            }
        }
    }
    return found.take(10).toList()
}

/**
 * 사이트 칩의 메타 정보를 담는 고성능 정적 데이터 클래스
 */
@Immutable
private data class SiteChipInfo(
    val name: String,
    val bgColor: Color,
    val textColor: Color
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun DealDetailStatusScaffold(
    title: String,
    onBack: () -> Unit,
    content: @Composable BoxScope.() -> Unit
) {
    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        text = title,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        fontWeight = FontWeight.Bold,
                        style = MaterialTheme.typography.titleLarge
                    )
                },
                navigationIcon = {
                    IconButton(
                        onClick = onBack,
                        modifier = Modifier.sizeIn(minWidth = 48.dp, minHeight = 48.dp)
                    ) {
                        Icon(
                            imageVector = Icons.AutoMirrored.Filled.ArrowBack,
                            contentDescription = "뒤로가기",
                            tint = MaterialTheme.colorScheme.onSurface
                        )
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.surface
                )
            )
        }
    ) { padding ->
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(MaterialTheme.colorScheme.background)
                .padding(padding),
            contentAlignment = Alignment.Center,
            content = content
        )
    }
}

@Suppress("UNUSED_PARAMETER")
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DealDetailRoute(
    dealId: Int,
    viewModel: DealDetailViewModel,
    wishlistViewModel: WishlistViewModel,
    onBack: () -> Unit,
    onOpenUrl: (String) -> Unit,
    onNavigateToCommunity: () -> Unit,
    onNavigateToWatchlist: () -> Unit,
    onNavigateToDeal: (Int) -> Unit = {}
) {
    val uiState by viewModel.uiState.collectAsStateWithLifecycle()
    val wishlistState by wishlistViewModel.uiState.collectAsStateWithLifecycle()

    val snackbarHostState = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()

    LaunchedEffect(dealId) {
        viewModel.loadDealData(dealId)
    }

    LaunchedEffect(uiState.reportClosedFeedbackSeq) {
        val msg = uiState.reportClosedFeedback
        if (uiState.reportClosedFeedbackSeq > 0 && !msg.isNullOrBlank()) {
            snackbarHostState.showSnackbar(
                message = msg,
                duration = SnackbarDuration.Short
            )
        }
    }

    if (uiState.isLoading) {
        DealDetailStatusScaffold(title = "핫딜 상세", onBack = onBack) {
            Column(
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                CircularProgressIndicator(color = MaterialTheme.colorScheme.primary)
                Text(
                    text = "핫딜 정보를 불러오는 중이에요",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }
        return
    }

    if (uiState.error != null) {
        DealDetailStatusScaffold(title = "핫딜 상세", onBack = onBack) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 24.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(14.dp)
            ) {
                Icon(
                    imageVector = Icons.Default.ErrorOutline,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.error,
                    modifier = Modifier.size(44.dp)
                )
                Text(
                    text = uiState.error ?: DealDetailViewModel.STANDARD_DETAIL_ERROR_MESSAGE,
                    color = MaterialTheme.colorScheme.onSurface,
                    style = MaterialTheme.typography.titleMedium,
                    textAlign = TextAlign.Center
                )
                Button(
                    onClick = { viewModel.loadDealData(dealId) },
                    modifier = Modifier.heightIn(min = 48.dp),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.primary,
                        contentColor = MaterialTheme.colorScheme.onPrimary
                    )
                ) {
                    Text(
                        text = "다시 시도",
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.onPrimary
                    )
                }
            }
        }
        return
    }

    val deal = uiState.deal
    if (deal == null) {
        DealDetailStatusScaffold(title = "핫딜 상세", onBack = onBack) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 24.dp),
                horizontalAlignment = Alignment.CenterHorizontally,
                verticalArrangement = Arrangement.spacedBy(14.dp)
            ) {
                Icon(
                    imageVector = Icons.Default.Info,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.size(44.dp)
                )
                Text(
                    text = DealDetailViewModel.STANDARD_DETAIL_ERROR_MESSAGE,
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                    textAlign = TextAlign.Center
                )
                Button(
                    onClick = { viewModel.loadDealData(dealId) },
                    modifier = Modifier.heightIn(min = 48.dp),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.primary,
                        contentColor = MaterialTheme.colorScheme.onPrimary
                    )
                ) {
                    Text(
                        text = "다시 시도",
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.onPrimary
                    )
                }
            }
        }
        return
    }

    val localContext = LocalContext.current
    LaunchedEffect(deal.id) {
        com.ddaeany0919.insightdeal.presentation.mypage.history.RecentDealManager.addRecentDeal(localContext, deal)
    }

    val multiOptions = remember(deal.id, deal.sources, deal.optionsData) {
        DealDetailViewModel.extractValidMultiOptions(deal)
    }
    val selectedOption = remember(multiOptions, uiState.selectedOptionIndex) {
        if (multiOptions.isNotEmpty() && uiState.selectedOptionIndex in multiOptions.indices) {
            multiOptions[uiState.selectedOptionIndex]
        } else {
            null
        }
    }
    // 0원 유효 옵션 선택 시 대표가로 덮어쓰이지 않도록 >= 0L 기준 보존
    val effectivePrice = remember(selectedOption, deal.price) {
        selectedOption?.price?.takeIf { it >= 0L } ?: deal.price
    }
    val effectiveCurrency = remember(selectedOption, deal.currency) {
        selectedOption?.currency?.takeIf { it.isNotBlank() } ?: deal.currency
    }
    val rootTargetUrl = deal.ecommerceUrl?.takeIf { it.isNotBlank() } ?: deal.postUrl ?: ""
    val effectiveTargetUrl = remember(selectedOption, rootTargetUrl) {
        selectedOption?.ecommerceUrl?.takeIf { it.isNotBlank() }
            ?: selectedOption?.postUrl?.takeIf { it.isNotBlank() }
            ?: rootTargetUrl
    }
    val selectedOptionLabel = remember(selectedOption) {
        selectedOption?.let { cleanOptionTitle(it.siteName) }?.takeIf { it.isNotBlank() }
    }
    val effectiveTitle = remember(deal.title, selectedOptionLabel) {
        if (selectedOptionLabel != null && !deal.title.contains(selectedOptionLabel)) {
            "${deal.title} ($selectedOptionLabel)"
        } else {
            deal.title
        }
    }

    val currentPriceInt = deal.price.toInt()
    val existingWishlistItem = (wishlistState as? WishlistUiState.Success)?.items?.find {
        it.productUrl == effectiveTargetUrl || (effectiveTargetUrl.isBlank() && it.productUrl == rootTargetUrl)
    }
    val isBookmarked = existingWishlistItem != null

    // 다중 옵션(sources) 각각의 실제 가격(0원 포함), 구매처 링크, 통화 반영
    val pricesList = remember(deal.sources, deal.siteName, deal.price, deal.currency, rootTargetUrl) {
        deal.sources?.map { source ->
            val optionPrice = source.price?.takeIf { it >= 0L }?.toInt() ?: currentPriceInt
            val optionUrl = source.ecommerceUrl?.takeIf { it.isNotBlank() } ?: source.postUrl
            val optionCurrency = source.currency?.takeIf { it.isNotBlank() } ?: deal.currency
            MallPrice(
                platform = source.siteName,
                price = optionPrice,
                url = optionUrl,
                currency = optionCurrency
            )
        }?.takeIf { it.isNotEmpty() } ?: listOf(
            MallPrice(platform = deal.siteName, price = currentPriceInt, url = rootTargetUrl, currency = deal.currency)
        )
    }

    val selectedPeriod by viewModel.selectedPeriod.collectAsStateWithLifecycle()

    DealDetailScreen(
        deal = deal,
        priceHistory = uiState.priceHistory,
        isHistoryLoading = uiState.isHistoryLoading,
        mallPrices = pricesList,
        isBookmarked = isBookmarked,
        initialTargetPrice = existingWishlistItem?.targetPrice,
        votes = uiState.votes,
        buyCount = uiState.buyCount,
        passCount = uiState.passCount,
        userVote = uiState.userVote,
        commentCount = uiState.commentCount,
        historyCount = uiState.historyCount,
        isSearchFallback = uiState.isSearchFallback,
        isFree = uiState.isFree,
        isClosed = uiState.isClosed || deal.isClosed,
        reportCount = maxOf(uiState.reportCount, deal.reportCount),
        isReportingClosed = uiState.isReportingClosed,
        hasReportedClosed = uiState.hasReportedClosed,
        onReportClosed = { viewModel.reportClosed() },
        comments = uiState.comments,
        commentsLoaded = uiState.commentsLoaded,
        isCommentsLoading = uiState.isCommentsLoading,
        commentsError = uiState.commentsError,
        currentDeviceUuid = uiState.currentDeviceUuid,
        isVoting = uiState.isVoting,
        voteError = uiState.voteError,
        isSubmittingComment = uiState.isSubmittingComment,
        deletingCommentId = uiState.deletingCommentId,
        commentActionError = uiState.commentActionError,
        commentSubmitSuccessSeq = uiState.commentSubmitSuccessSeq,
        selectedPeriod = selectedPeriod,
        onPeriodSelected = { viewModel.setPeriod(it) },
        selectedOptionIndex = uiState.selectedOptionIndex,
        onSelectOption = { viewModel.selectOption(it) },
        onBack = onBack,
        onBookmarkToggle = {
            if (isBookmarked) {
                if (existingWishlistItem != null) {
                    wishlistViewModel.deleteItem(existingWishlistItem)
                }
            } else {
                val activePriceInt = effectivePrice.coerceAtLeast(0L).toInt()
                wishlistViewModel.addItem(
                    keyword = effectiveTitle,
                    productUrl = effectiveTargetUrl,
                    targetPrice = activePriceInt,
                    currentLowestPrice = activePriceInt,
                    currentLowestPlatform = deal.siteName
                )
                scope.launch {
                    val result = snackbarHostState.showSnackbar(
                        message = "관심 상품에 담았어요",
                        actionLabel = "찜 목록 보기",
                        duration = SnackbarDuration.Short
                    )
                    if (result == SnackbarResult.ActionPerformed) {
                        onNavigateToWatchlist()
                    }
                }
            }
        },
        onTargetPriceAlertRegister = { targetPrice ->
            if (existingWishlistItem != null) {
                wishlistViewModel.deleteItem(existingWishlistItem)
            }
            val activePriceInt = effectivePrice.coerceAtLeast(0L).toInt()
            wishlistViewModel.addItem(
                keyword = effectiveTitle,
                productUrl = effectiveTargetUrl,
                targetPrice = targetPrice,
                currentLowestPrice = activePriceInt,
                currentLowestPlatform = deal.siteName
            )
            scope.launch {
                val formattedTarget = formatPrice(targetPrice.toLong(), effectiveCurrency, effectiveTitle)
                val result = snackbarHostState.showSnackbar(
                    message = "목표가($formattedTarget) 이하로 내려가면 알려드릴게요",
                    actionLabel = "찜 목록 보기",
                    duration = SnackbarDuration.Short
                )
                if (result == SnackbarResult.ActionPerformed) {
                    onNavigateToWatchlist()
                }
            }
        },
        onShare = {
            val formattedSharePrice = formatDetailPriceText(
                price = effectivePrice,
                currency = effectiveCurrency,
                titleHint = effectiveTitle,
                isFree = uiState.isFree || deal.isFree
            )
            val shareText = buildString {
                append("[얼만데 핫딜 공유]\n")
                append("$effectiveTitle\n")
                append("현재 핫딜가: $formattedSharePrice\n")
                if (effectiveTargetUrl.isNotBlank()) append(effectiveTargetUrl)
            }
            val sendIntent = android.content.Intent(android.content.Intent.ACTION_SEND).apply {
                type = "text/plain"
                putExtra(android.content.Intent.EXTRA_SUBJECT, effectiveTitle)
                putExtra(android.content.Intent.EXTRA_TEXT, shareText)
            }
            val chooserIntent = android.content.Intent.createChooser(sendIntent, "핫딜 공유하기").apply {
                if (localContext !is android.app.Activity) {
                    addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK)
                }
            }
            try {
                localContext.startActivity(chooserIntent)
            } catch (_: Exception) {
                android.widget.Toast.makeText(localContext, "공유할 수 있는 앱을 찾지 못했습니다.", android.widget.Toast.LENGTH_SHORT).show()
            }
        },
        onOpenOrigin = onOpenUrl,
        onOpenPurchaseUrl = { purchaseUrl, purchasePrice, purchaseCurrency ->
            viewModel.trackOutboundClick(
                url = purchaseUrl,
                price = purchasePrice,
                currency = purchaseCurrency
            )
            CustomTabLauncher.launchShoppingUrl(localContext, purchaseUrl)
        },
        onVote = { voteType -> viewModel.vote(voteType) },
        onRetryVotes = { viewModel.refreshVotes() },
        onExpandComments = { viewModel.loadCommentsIfNeeded() },
        onRetryComments = { viewModel.loadCommentsIfNeeded(forceRefresh = true) },
        onAddComment = { content -> viewModel.addComment(content) },
        onDeleteComment = { commentId -> viewModel.deleteComment(commentId) },
        snackbarHostState = snackbarHostState,
        similarDeals = uiState.similarDeals,
        onNavigateToDeal = onNavigateToDeal
    )
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DealDetailScreen(
    deal: DealItem,
    priceHistory: List<PriceHistoryPoint>,
    isHistoryLoading: Boolean = false,
    mallPrices: List<MallPrice>,
    isBookmarked: Boolean,
    initialTargetPrice: Int? = null,
    votes: ApiDealVotes?,
    buyCount: Int = deal.buyCount,
    passCount: Int = deal.passCount,
    userVote: String? = deal.userVote,
    commentCount: Int = deal.commentCount,
    historyCount: Int = deal.historyCount,
    isSearchFallback: Boolean = deal.isSearchFallback,
    isFree: Boolean = deal.isFree,
    isClosed: Boolean = deal.isClosed,
    reportCount: Int = deal.reportCount,
    isReportingClosed: Boolean = false,
    hasReportedClosed: Boolean = false,
    onReportClosed: () -> Unit = {},
    comments: List<ApiDealComment> = emptyList(),
    commentsLoaded: Boolean = false,
    isCommentsLoading: Boolean = false,
    commentsError: String? = null,
    currentDeviceUuid: String = "",
    isVoting: Boolean = false,
    voteError: String? = null,
    isSubmittingComment: Boolean = false,
    deletingCommentId: Int? = null,
    commentActionError: String? = null,
    commentSubmitSuccessSeq: Int = 0,
    selectedPeriod: String,
    onPeriodSelected: (String) -> Unit,
    selectedOptionIndex: Int = 0,
    onSelectOption: (Int) -> Unit,
    onBack: () -> Unit,
    onBookmarkToggle: () -> Unit,
    onTargetPriceAlertRegister: (Int) -> Unit,
    onShare: () -> Unit,
    onOpenOrigin: (String) -> Unit,
    onOpenPurchaseUrl: (String, Long?, String?) -> Unit,
    onVote: (String) -> Unit,
    onRetryVotes: () -> Unit,
    onExpandComments: () -> Unit,
    onRetryComments: () -> Unit,
    onAddComment: (String) -> Unit,
    onDeleteComment: (Int) -> Unit,
    snackbarHostState: SnackbarHostState,
    similarDeals: List<DealItem> = emptyList(),
    onNavigateToDeal: (Int) -> Unit = {}
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val listState = rememberLazyListState()

    val multiOptions = remember(deal.id, deal.sources, deal.optionsData) {
        DealDetailViewModel.extractValidMultiOptions(deal)
    }
    val selectedOption = remember(multiOptions, selectedOptionIndex) {
        if (multiOptions.isNotEmpty() && selectedOptionIndex in multiOptions.indices) {
            multiOptions[selectedOptionIndex]
        } else null
    }
    val effectivePrice = selectedOption?.price?.takeIf { it >= 0L } ?: deal.price
    val effectiveCurrency = selectedOption?.currency?.takeIf { it.isNotBlank() } ?: deal.currency
    val promoCodes = remember(deal.contentHtml, deal.title) {
        extractPromoCodesFromText(deal.contentHtml ?: deal.title, deal.title)
    }

    val effectiveIsFree = isFree || deal.isFree
    val effectiveHistoryCount = maxOf(historyCount, priceHistory.size)
    val effectiveBuyCount = votes?.buy_count ?: buyCount
    val effectivePassCount = votes?.pass_count ?: passCount
    val effectiveUserVote = votes?.user_vote ?: userVote
    val effectiveCommentCount = if (commentsLoaded) comments.size else maxOf(commentCount, comments.size)
    val canShowTargetAlert = effectivePrice > 0L && !effectiveIsFree
    val isUsingSearchFallback = (isSearchFallback || deal.isSearchFallback) &&
        selectedOption?.ecommerceUrl.isNullOrBlank()

    // [안 B] 2급 아코디언 초기 상태는 모두 접힘(expanded = false)
    var chartExpanded by rememberSaveable(deal.id) { mutableStateOf(false) }
    var voteExpanded by rememberSaveable(deal.id) { mutableStateOf(false) }
    var commentsExpanded by rememberSaveable(deal.id) { mutableStateOf(false) }
    var targetExpanded by rememberSaveable(deal.id) { mutableStateOf(false) }
    var openTargetAlertDialogSeq by rememberSaveable(deal.id) { mutableIntStateOf(0) }

    // 🛡️ 제휴 수수료 고지 BottomSheet 상태 관리
    var showAffiliateSheet by remember { mutableStateOf(false) }
    var pendingUrl by remember { mutableStateOf<String?>(null) }
    val affiliateSheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    val affiliateScope = rememberCoroutineScope()

    // 🛡️ 제휴 수수료 고지 ModalBottomSheet (전자상거래법 준수)
    if (showAffiliateSheet && pendingUrl != null) {
        ModalBottomSheet(
            onDismissRequest = {
                showAffiliateSheet = false
                pendingUrl = null
            },
            sheetState = affiliateSheetState,
            containerColor = MaterialTheme.colorScheme.surface,
            tonalElevation = 4.dp,
            shape = RoundedCornerShape(topStart = 28.dp, topEnd = 28.dp)
        ) {
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .padding(horizontal = 24.dp, vertical = 16.dp),
                verticalArrangement = Arrangement.spacedBy(16.dp)
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Icon(
                        imageVector = Icons.Default.Info,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.size(24.dp)
                    )
                    Text(
                        text = if (isUsingSearchFallback) "쇼핑몰 검색 결과 이동 안내" else "외부 쇼핑몰 이동 안내",
                        style = MaterialTheme.typography.titleLarge,
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                }

                Surface(
                    color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f),
                    shape = RoundedCornerShape(16.dp)
                ) {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Text(
                            text = if (isUsingSearchFallback) {
                                "직접 링크가 제공되지 않아 해당 상품의 쇼핑몰 검색 결과 화면으로 연결됩니다."
                            } else {
                                "쿠팡 파트너스 및 제휴 마케팅 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
                            },
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurface,
                            lineHeight = 22.sp
                        )
                        Text(
                            text = "구매 가격에는 어떠한 추가 비용도 발생하지 않으며, 서비스 운영을 위해 사용됩니다.",
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            lineHeight = 20.sp
                        )
                    }
                }

                Button(
                    onClick = {
                        val url = pendingUrl
                        val codeToCopy = selectedOption?.code?.takeIf { it.isNotBlank() } ?: promoCodes.firstOrNull()
                        if (!codeToCopy.isNullOrBlank()) {
                            val clipboard = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as? android.content.ClipboardManager
                            clipboard?.setPrimaryClip(android.content.ClipData.newPlainText("promo_code", codeToCopy))
                            android.widget.Toast.makeText(context, "할인코드를 복사했어요 ($codeToCopy)", android.widget.Toast.LENGTH_SHORT).show()
                            affiliateScope.launch {
                                snackbarHostState.showSnackbar("할인코드를 복사했어요 ($codeToCopy)")
                            }
                        }
                        affiliateScope.launch {
                            affiliateSheetState.hide()
                        }.invokeOnCompletion {
                            showAffiliateSheet = false
                            pendingUrl = null
                            if (url != null) {
                                onOpenPurchaseUrl(url, effectivePrice, effectiveCurrency)
                            }
                        }
                    },
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 52.dp),
                    shape = RoundedCornerShape(14.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.primary
                    )
                ) {
                    Text(
                        text = if (isUsingSearchFallback) "쇼핑몰 검색 결과 보기" else "구매처로 이동",
                        fontWeight = FontWeight.Bold,
                        style = MaterialTheme.typography.titleMedium,
                        color = MaterialTheme.colorScheme.onPrimary
                    )
                }

                TextButton(
                    onClick = {
                        showAffiliateSheet = false
                        pendingUrl = null
                    },
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 48.dp)
                ) {
                    Text(
                        text = "닫기",
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }

                Spacer(Modifier.height(8.dp))
            }
        }
    }

    Scaffold(
        snackbarHost = { SnackbarHost(snackbarHostState) },
        bottomBar = {
            val targetUrl = remember(selectedOption, deal, mallPrices) {
                selectedOption?.ecommerceUrl?.takeIf { it.isNotBlank() }
                    ?: selectedOption?.postUrl?.takeIf { it.isNotBlank() }
                    ?: deal.ecommerceUrl?.takeIf { it.isNotBlank() }
                    ?: mallPrices.firstOrNull()?.url
                    ?: deal.sources?.firstOrNull()?.postUrl
            }
            val originalPostUrl = remember(deal) {
                deal.postUrl?.takeIf { it.isNotBlank() }
                    ?: deal.sources?.firstOrNull()?.postUrl?.takeIf { it.isNotBlank() }
            }
            if (targetUrl != null || originalPostUrl != null) {
                Surface(
                    color = MaterialTheme.colorScheme.surface,
                    tonalElevation = 4.dp,
                    shadowElevation = 12.dp,
                    modifier = Modifier.navigationBarsPadding()
                ) {
                    val detailFontScale = androidx.compose.ui.platform.LocalDensity.current.fontScale
                    val isLargeDetailFont = detailFontScale >= 1.3f
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 16.dp, vertical = 12.dp),
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        // 뼈대 ②: targetUrl과 동일하더라도 원본 커뮤니티 글 버튼 항상 유지
                        if (originalPostUrl != null) {
                            OutlinedButton(
                                onClick = { onOpenOrigin(originalPostUrl) },
                                modifier = Modifier
                                    .weight(if (isLargeDetailFont) 0.85f else 0.9f)
                                    .heightIn(min = 52.dp),
                                contentPadding = PaddingValues(horizontal = if (isLargeDetailFont) 10.dp else 16.dp, vertical = 10.dp),
                                shape = RoundedCornerShape(12.dp),
                                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
                            ) {
                                Text(
                                    text = if (isLargeDetailFont) "원본 글" else "원본 글 보기",
                                    fontWeight = FontWeight.SemiBold,
                                    fontSize = if (isLargeDetailFont) 13.sp else 14.sp,
                                    color = MaterialTheme.colorScheme.onSurface,
                                    letterSpacing = (-0.2).sp,
                                    maxLines = 1,
                                    softWrap = false,
                                    overflow = TextOverflow.Ellipsis
                                )
                            }
                        }

                        // 뼈대 ③: 구매처 다이렉트 링크 아웃 버튼 (검색 폴백 시 표준 CTA 적용)
                        if (targetUrl != null) {
                            val bottomPriceText = remember(effectivePrice, effectiveCurrency, selectedOption, effectiveIsFree) {
                                formatDetailPriceText(
                                    price = effectivePrice,
                                    currency = effectiveCurrency,
                                    titleHint = selectedOption?.let { cleanOptionTitle(it.siteName) } ?: deal.title,
                                    isFree = effectiveIsFree
                                )
                            }
                            val ctaLabel = when {
                                isUsingSearchFallback -> if (isLargeDetailFont) "쇼핑몰 검색" else "쇼핑몰 검색 결과 보기"
                                bottomPriceText == "본문 참조" || bottomPriceText == "가격 확인" -> "구매처 이동"
                                isLargeDetailFont -> "$bottomPriceText · 구매처"
                                else -> "$bottomPriceText · 구매처 이동"
                            }
                            Button(
                                onClick = {
                                    pendingUrl = targetUrl
                                    showAffiliateSheet = true
                                },
                                modifier = Modifier
                                    .weight(if (isLargeDetailFont) 1.55f else 1.4f)
                                    .heightIn(min = 52.dp),
                                contentPadding = PaddingValues(horizontal = if (isLargeDetailFont) 10.dp else 16.dp, vertical = 10.dp),
                                shape = RoundedCornerShape(12.dp),
                                colors = ButtonDefaults.buttonColors(
                                    containerColor = MaterialTheme.colorScheme.primary
                                )
                            ) {
                                Text(
                                    text = ctaLabel,
                                    fontWeight = FontWeight.Bold,
                                    fontSize = if (isLargeDetailFont) 13.sp else 15.sp,
                                    color = MaterialTheme.colorScheme.onPrimary,
                                    maxLines = 1,
                                    softWrap = false,
                                    overflow = TextOverflow.Ellipsis,
                                    letterSpacing = (-0.2).sp
                                )
                            }
                        }
                    }
                }
            }
        },
        topBar = {
            TopAppBar(
                title = {
                    val cleanHeaderTitle = remember(deal.title, deal.shopName, deal.ecommerceUrl) {
                        resolveShopBadgeAndCleanTitle(deal.title, deal.shopName, deal.ecommerceUrl).cleanTitle
                    }
                    Text(
                        text = cleanHeaderTitle,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        fontWeight = FontWeight.Bold,
                        style = MaterialTheme.typography.titleLarge
                    )
                },
                navigationIcon = {
                    IconButton(
                        onClick = onBack,
                        modifier = Modifier.sizeIn(minWidth = 48.dp, minHeight = 48.dp)
                    ) {
                        Icon(
                            imageVector = Icons.AutoMirrored.Filled.ArrowBack,
                            contentDescription = "뒤로가기",
                            tint = MaterialTheme.colorScheme.onSurface
                        )
                    }
                },
                actions = {
                    IconButton(
                        onClick = onShare,
                        modifier = Modifier.sizeIn(minWidth = 48.dp, minHeight = 48.dp)
                    ) {
                        Icon(
                            imageVector = Icons.Default.Share,
                            contentDescription = "공유",
                            tint = MaterialTheme.colorScheme.onSurface
                        )
                    }
                    IconButton(
                        onClick = onBookmarkToggle,
                        modifier = Modifier.sizeIn(minWidth = 48.dp, minHeight = 48.dp)
                    ) {
                        Icon(
                            imageVector = if (isBookmarked) Icons.Default.Bookmark else Icons.Default.BookmarkBorder,
                            contentDescription = "북마크",
                            tint = if (isBookmarked) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface
                        )
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.surface
                )
            )
        }
    ) { padding ->
        LazyColumn(
            state = listState,
            modifier = Modifier
                .fillMaxSize()
                .background(MaterialTheme.colorScheme.background)
                .padding(padding),
            contentPadding = PaddingValues(start = 16.dp, top = 16.dp, end = 16.dp, bottom = 96.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            // 1급 뼈대: 헤더 + 가격 + 검색 폴백 배지 + 1-RTT Summary Pill + 다중 옵션 + 본문 + 할인코드 + AI 요약
            item(key = "deal_header", contentType = "header") {
                DealHeader(
                    deal = deal,
                    selectedOption = selectedOption,
                    selectedOptionIndex = selectedOptionIndex,
                    multiOptions = multiOptions,
                    isSearchFallbackActive = isUsingSearchFallback,
                    isFreeDeal = effectiveIsFree,
                    isClosed = isClosed,
                    onSelectOption = onSelectOption,
                    onOpenPurchaseUrl = onOpenPurchaseUrl,
                    summaryPillsContent = {
                        DealSummaryPillsRow(
                            historyCount = effectiveHistoryCount,
                            buyCount = effectiveBuyCount,
                            passCount = effectivePassCount,
                            commentCount = effectiveCommentCount,
                            showTargetAlertPill = canShowTargetAlert,
                            isTargetAlertConfigured = initialTargetPrice != null && initialTargetPrice > 0,
                            isClosed = isClosed,
                            reportCount = reportCount,
                            isReportingClosed = isReportingClosed,
                            hasReportedClosed = hasReportedClosed,
                            onReportClosed = onReportClosed,
                            onHistoryPillClick = {
                                chartExpanded = true
                                scope.launch { listState.animateScrollToItem(1) }
                            },
                            onVotePillClick = {
                                voteExpanded = true
                                scope.launch { listState.animateScrollToItem(2) }
                            },
                            onCommentsPillClick = {
                                commentsExpanded = true
                                onExpandComments()
                                scope.launch { listState.animateScrollToItem(3) }
                            },
                            onTargetPillClick = {
                                targetExpanded = true
                                scope.launch { listState.animateScrollToItem(4) }
                            }
                        )
                    }
                )
            }

            // 2급 [안 B] 아코디언 ①: 가격 추이 · 시세 요약 (초기 접힘)
            item(key = "accordion_chart", contentType = "accordion_chart") {
                DetailAccordionSection(
                    title = "가격 추이 · 시세 요약",
                    icon = Icons.AutoMirrored.Filled.ShowChart,
                    summaryBadge = if (effectiveHistoryCount >= 2) "기록 ${effectiveHistoryCount}건" else "최초 포착 핫딜",
                    expanded = chartExpanded,
                    onToggle = { chartExpanded = !chartExpanded }
                ) {
                    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
                        PriceHistoryInteractiveCard(
                            history = priceHistory,
                            currency = effectiveCurrency,
                            selectedPeriod = selectedPeriod,
                            onPeriodSelected = onPeriodSelected,
                            currentDealId = deal.id,
                            isHistoryLoading = isHistoryLoading,
                            similarDeals = similarDeals,
                            onNavigateToDeal = onNavigateToDeal,
                            initialTargetPrice = initialTargetPrice,
                            onRequestTargetAlert = if (canShowTargetAlert) {
                                {
                                    targetExpanded = true
                                    openTargetAlertDialogSeq += 1
                                    scope.launch { listState.animateScrollToItem(4) }
                                }
                            } else {
                                null
                            }
                        )
                        if (priceHistory.size > 1 || deal.honeyScore > 0) {
                            AIBuyerGuide(
                                deal = deal,
                                priceHistory = priceHistory,
                                currentPrice = effectivePrice.toInt(),
                                currencyOverride = effectiveCurrency
                            )
                        }
                    }
                }
            }

            // 2급 [안 B] 아코디언 ②: 살까 · 말까 투표 (초기 접힘)
            item(key = "accordion_vote", contentType = "accordion_vote") {
                DetailAccordionSection(
                    title = "얼만데 살까 · 말까 투표",
                    icon = Icons.Default.Poll,
                    summaryBadge = "살까 $effectiveBuyCount · 말까 $effectivePassCount",
                    expanded = voteExpanded,
                    onToggle = { voteExpanded = !voteExpanded }
                ) {
                    DealVoteAccordionContent(
                        buyCount = effectiveBuyCount,
                        passCount = effectivePassCount,
                        userVote = effectiveUserVote,
                        isVoting = isVoting,
                        voteError = voteError,
                        onVote = onVote,
                        onRetryVotes = onRetryVotes
                    )
                }
            }

            // 2급 [안 B] 아코디언 ③: 한줄 의견 (초기 접힘, 펼침 시 Lazy-fetch)
            item(key = "accordion_comments", contentType = "accordion_comments") {
                DetailAccordionSection(
                    title = "얼만데 한줄 의견",
                    icon = Icons.Default.Forum,
                    summaryBadge = "${effectiveCommentCount}개",
                    expanded = commentsExpanded,
                    onToggle = {
                        val next = !commentsExpanded
                        commentsExpanded = next
                        if (next) {
                            onExpandComments()
                        }
                    }
                ) {
                    DealCommentsAccordionContent(
                        comments = comments,
                        currentDeviceUuid = currentDeviceUuid,
                        isLoading = isCommentsLoading,
                        loadError = commentsError,
                        actionError = commentActionError,
                        isSubmitting = isSubmittingComment,
                        deletingCommentId = deletingCommentId,
                        commentSubmitSuccessSeq = commentSubmitSuccessSeq,
                        onAddComment = onAddComment,
                        onDeleteComment = onDeleteComment,
                        onRetry = onRetryComments
                    )
                }
            }

            // 2급 [안 B] 아코디언 ④: 목표가 알림 (0원·무료 딜 제외, 초기 접힘)
            if (canShowTargetAlert) {
                item(key = "accordion_target", contentType = "accordion_target") {
                    val activeAlertPrice = remember(selectedOption, effectivePrice, mallPrices, deal.price) {
                        if (selectedOption != null && effectivePrice >= 0L) {
                            effectivePrice.toInt()
                        } else {
                            mallPrices.filter { it.price > 0 }.minOfOrNull { it.price } ?: effectivePrice.toInt()
                        }
                    }
                    val activeAlertTitleHint = remember(selectedOption, deal.title) {
                        selectedOption?.let { cleanOptionTitle(it.siteName) }?.takeIf { it.isNotBlank() } ?: deal.title
                    }
                    val targetBadge = remember(initialTargetPrice, effectiveCurrency, activeAlertTitleHint) {
                        if (initialTargetPrice != null && initialTargetPrice > 0) {
                            formatPrice(initialTargetPrice.toLong(), effectiveCurrency, activeAlertTitleHint)
                        } else {
                            "미설정"
                        }
                    }
                    DetailAccordionSection(
                        title = "목표가 알림",
                        icon = Icons.Default.Notifications,
                        summaryBadge = targetBadge,
                        expanded = targetExpanded,
                        onToggle = { targetExpanded = !targetExpanded }
                    ) {
                        PriceAlertRegistrationButton(
                            currentPrice = activeAlertPrice,
                            currency = effectiveCurrency,
                            titleHint = activeAlertTitleHint,
                            priceHistory = priceHistory,
                            initialTargetPrice = initialTargetPrice,
                            openDialogTriggerSeq = openTargetAlertDialogSeq,
                            onAlertClick = onTargetPriceAlertRegister
                        )
                    }
                }
            }

            if (similarDeals.isNotEmpty()) {
                item(key = "similar_deals", contentType = "similar_deals") {
                    SimilarDealsSection(
                        similarDeals = similarDeals,
                        onDealClick = onNavigateToDeal
                    )
                }
            }

            item(key = "affiliate_notice", contentType = "footer_notice") {
                Text(
                    text = "쿠팡 파트너스 및 제휴 마케팅 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다.",
                    style = MaterialTheme.typography.labelSmall,
                    color = LocalInsightDealColors.current.textMuted,
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 4.dp, bottom = 12.dp)
                )
            }
        }
    }
}

/**
 * 1-RTT Summary Pill 스트립 (진입 즉시 요약 카운트 노출, 탭 시 해당 아코디언 펼침+스크롤)
 */
@Composable
private fun DealSummaryPillsRow(
    historyCount: Int,
    buyCount: Int,
    passCount: Int,
    commentCount: Int,
    showTargetAlertPill: Boolean,
    isTargetAlertConfigured: Boolean,
    isClosed: Boolean = false,
    reportCount: Int = 0,
    isReportingClosed: Boolean = false,
    hasReportedClosed: Boolean = false,
    onReportClosed: () -> Unit = {},
    onHistoryPillClick: () -> Unit,
    onVotePillClick: () -> Unit,
    onCommentsPillClick: () -> Unit,
    onTargetPillClick: () -> Unit
) {
    val semantic = LocalInsightDealColors.current
    LazyRow(
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        modifier = Modifier.fillMaxWidth()
    ) {
        item(key = "pill_history") {
            SummaryActionPill(
                icon = Icons.AutoMirrored.Filled.ShowChart,
                label = if (historyCount >= 2) "가격 추이 ${historyCount}건" else "최초 포착 핫딜",
                onClick = onHistoryPillClick
            )
        }
        item(key = "pill_vote") {
            SummaryActionPill(
                icon = Icons.Default.Poll,
                label = "살까 $buyCount · 말까 $passCount",
                onClick = onVotePillClick
            )
        }
        item(key = "pill_comments") {
            SummaryActionPill(
                icon = Icons.Default.Forum,
                label = "의견 ${commentCount}개",
                onClick = onCommentsPillClick
            )
        }
        if (showTargetAlertPill) {
            item(key = "pill_target") {
                SummaryActionPill(
                    icon = Icons.Default.Notifications,
                    label = if (isTargetAlertConfigured) "목표가 설정됨" else "목표가 알림",
                    onClick = onTargetPillClick
                )
            }
        }
        item(key = "pill_report_closed") {
            val reportLabel = when {
                isClosed -> "품절/종료됨"
                hasReportedClosed -> if (reportCount > 0) "품절 제보 완료 (${reportCount})" else "품절 제보 완료"
                isReportingClosed -> "제보 중..."
                else -> if (reportCount > 0) "품절 제보 (${reportCount})" else "품절 제보"
            }
            val canClickReport = !isClosed && !hasReportedClosed && !isReportingClosed
            Surface(
                onClick = onReportClosed,
                enabled = canClickReport,
                shape = RoundedCornerShape(999.dp),
                color = if (isClosed || hasReportedClosed) semantic.dangerContainer else MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
                border = BorderStroke(
                    1.dp,
                    if (isClosed || hasReportedClosed) semantic.danger.copy(alpha = 0.4f) else MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.7f)
                ),
                modifier = Modifier
                    .heightIn(min = 48.dp)
                    .semantics {
                        role = Role.Button
                        stateDescription = when {
                            isClosed -> "품절 또는 종료된 딜"
                            hasReportedClosed -> "품절 제보 완료됨"
                            else -> "제보 가능"
                        }
                    }
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp)
                ) {
                    Icon(
                        imageVector = Icons.Default.Flag,
                        contentDescription = null,
                        tint = if (isClosed || hasReportedClosed) semantic.onDangerContainer else semantic.danger,
                        modifier = Modifier.size(16.dp)
                    )
                    Text(
                        text = reportLabel,
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = FontWeight.SemiBold,
                        color = if (isClosed || hasReportedClosed) semantic.onDangerContainer else MaterialTheme.colorScheme.onSurface
                    )
                }
            }
        }
    }
}

@Composable
private fun SummaryActionPill(
    icon: ImageVector,
    label: String,
    onClick: () -> Unit
) {
    Surface(
        onClick = onClick,
        shape = RoundedCornerShape(999.dp),
        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.7f)),
        modifier = Modifier.heightIn(min = 48.dp)
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            modifier = Modifier.padding(horizontal = 14.dp, vertical = 10.dp)
        ) {
            Icon(
                imageVector = icon,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
                modifier = Modifier.size(16.dp)
            )
            Text(
                text = label,
                style = MaterialTheme.typography.labelLarge,
                fontWeight = FontWeight.SemiBold,
                color = MaterialTheme.colorScheme.onSurface
            )
        }
    }
}

/**
 * [안 B] 공통 접이식 아코디언 섹션 (초기 접힘, 48dp+ 터치 타깃)
 */
@Composable
private fun DetailAccordionSection(
    title: String,
    icon: ImageVector,
    summaryBadge: String,
    expanded: Boolean,
    onToggle: () -> Unit,
    content: @Composable () -> Unit
) {
    Card(
        shape = RoundedCornerShape(16.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.65f)),
        elevation = CardDefaults.cardElevation(defaultElevation = 0.dp),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(modifier = Modifier.fillMaxWidth()) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .heightIn(min = 56.dp)
                    .semantics(mergeDescendants = true) {
                        role = Role.Button
                        stateDescription = if (expanded) "펼쳐짐" else "접힘"
                    }
                    .clickable(onClick = onToggle)
                    .padding(horizontal = 16.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(10.dp),
                    modifier = Modifier.weight(1f)
                ) {
                    Icon(
                        imageVector = icon,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.size(20.dp)
                    )
                    Text(
                        text = title,
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                }
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Surface(
                        shape = RoundedCornerShape(8.dp),
                        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.7f)
                    ) {
                        Text(
                            text = summaryBadge,
                            style = MaterialTheme.typography.labelSmall,
                            fontWeight = FontWeight.SemiBold,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                        )
                    }
                    Icon(
                        imageVector = if (expanded) Icons.Default.ExpandLess else Icons.Default.ExpandMore,
                        contentDescription = if (expanded) "접기" else "펼치기",
                        tint = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.size(22.dp)
                    )
                }
            }

            AnimatedVisibility(
                visible = expanded,
                enter = expandVertically(),
                exit = shrinkVertically()
            ) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(start = 16.dp, end = 16.dp, bottom = 16.dp)
                ) {
                    HorizontalDivider(
                        color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.5f),
                        modifier = Modifier.padding(bottom = 14.dp)
                    )
                    content()
                }
            }
        }
    }
}

/**
 * [안 B] 살까 · 말까 투표 아코디언 본문 (1-RTT 요약 연동 + 낙관적 업데이트 + 오류 재시도)
 */
@Composable
private fun DealVoteAccordionContent(
    buyCount: Int,
    passCount: Int,
    userVote: String?,
    isVoting: Boolean,
    voteError: String?,
    onVote: (String) -> Unit,
    onRetryVotes: () -> Unit
) {
    val totalVotes = buyCount + passCount
    val buyRatio = if (totalVotes > 0) (buyCount.toFloat() / totalVotes.toFloat()).coerceIn(0f, 1f) else 0.5f
    val buyPercent = if (totalVotes > 0) (buyRatio * 100f).toInt() else 0
    val normalizedVote = userVote?.lowercase(Locale.US)
    val isBuySelected = normalizedVote == "buy"
    val isPassSelected = normalizedVote == "save" || normalizedVote == "pass"

    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        if (totalVotes > 0) {
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = "지름 지수 $buyPercent% (${totalVotes}명 참여)",
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                    Text(
                        text = "살까 $buyCount · 말까 $passCount",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(10.dp)
                        .clip(RoundedCornerShape(999.dp))
                        .background(MaterialTheme.colorScheme.surfaceVariant)
                ) {
                    Box(
                        modifier = Modifier
                            .fillMaxHeight()
                            .fillMaxWidth(fraction = buyRatio)
                            .background(MaterialTheme.colorScheme.primary)
                    )
                }
            }
        } else {
            Text(
                text = "아직 등록된 투표가 없어요. 첫 투표를 남겨보세요!",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }

        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            if (isBuySelected) {
                Button(
                    onClick = { onVote("buy") },
                    enabled = !isVoting,
                    modifier = Modifier
                        .weight(1f)
                        .heightIn(min = 48.dp),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.primary,
                        contentColor = MaterialTheme.colorScheme.onPrimary
                    )
                ) {
                    Icon(
                        imageVector = Icons.Default.ThumbUp,
                        contentDescription = null,
                        modifier = Modifier.size(16.dp)
                    )
                    Spacer(Modifier.width(6.dp))
                    Text(
                        text = "살까 ($buyCount)",
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.onPrimary
                    )
                }
            } else {
                OutlinedButton(
                    onClick = { onVote("buy") },
                    enabled = !isVoting,
                    modifier = Modifier
                        .weight(1f)
                        .heightIn(min = 48.dp),
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
                ) {
                    Icon(
                        imageVector = Icons.Default.ThumbUp,
                        contentDescription = null,
                        modifier = Modifier.size(16.dp),
                        tint = MaterialTheme.colorScheme.onSurface
                    )
                    Spacer(Modifier.width(6.dp))
                    Text(
                        text = "살까 ($buyCount)",
                        fontWeight = FontWeight.SemiBold,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                }
            }

            if (isPassSelected) {
                Button(
                    onClick = { onVote("save") },
                    enabled = !isVoting,
                    modifier = Modifier
                        .weight(1f)
                        .heightIn(min = 48.dp),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.primary,
                        contentColor = MaterialTheme.colorScheme.onPrimary
                    )
                ) {
                    Icon(
                        imageVector = Icons.Default.ThumbDown,
                        contentDescription = null,
                        modifier = Modifier.size(16.dp)
                    )
                    Spacer(Modifier.width(6.dp))
                    Text(
                        text = "말까 ($passCount)",
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.onPrimary
                    )
                }
            } else {
                OutlinedButton(
                    onClick = { onVote("save") },
                    enabled = !isVoting,
                    modifier = Modifier
                        .weight(1f)
                        .heightIn(min = 48.dp),
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
                ) {
                    Icon(
                        imageVector = Icons.Default.ThumbDown,
                        contentDescription = null,
                        modifier = Modifier.size(16.dp),
                        tint = MaterialTheme.colorScheme.onSurface
                    )
                    Spacer(Modifier.width(6.dp))
                    Text(
                        text = "말까 ($passCount)",
                        fontWeight = FontWeight.SemiBold,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                }
            }
        }

        if (voteError != null) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = voteError,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.error,
                    modifier = Modifier.weight(1f)
                )
                TextButton(
                    onClick = onRetryVotes,
                    modifier = Modifier.heightIn(min = 48.dp)
                ) {
                    Text(
                        text = "다시 시도",
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.primary
                    )
                }
            }
        }
    }
}

/**
 * [안 B] 한줄평 아코디언 본문 (Lazy-fetch + 작성 + 본인 댓글 삭제 CRUD 완전 연결)
 */
@Composable
private fun DealCommentsAccordionContent(
    comments: List<ApiDealComment>,
    currentDeviceUuid: String,
    isLoading: Boolean,
    loadError: String?,
    actionError: String?,
    isSubmitting: Boolean,
    deletingCommentId: Int?,
    commentSubmitSuccessSeq: Int = 0,
    onAddComment: (String) -> Unit,
    onDeleteComment: (Int) -> Unit,
    onRetry: () -> Unit
) {
    var commentInput by remember { mutableStateOf("") }
    LaunchedEffect(commentSubmitSuccessSeq) {
        if (commentSubmitSuccessSeq > 0) {
            commentInput = ""
        }
    }

    Column(verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            OutlinedTextField(
                value = commentInput,
                onValueChange = { commentInput = it },
                placeholder = {
                    Text(
                        text = "이 핫딜에 대한 한줄평을 남겨보세요",
                        style = MaterialTheme.typography.bodyMedium
                    )
                },
                singleLine = false,
                maxLines = 3,
                shape = RoundedCornerShape(12.dp),
                modifier = Modifier.weight(1f)
            )
            Button(
                onClick = {
                    val trimmed = commentInput.trim()
                    if (trimmed.isNotEmpty()) {
                        onAddComment(trimmed)
                    }
                },
                enabled = commentInput.isNotBlank() && !isSubmitting,
                modifier = Modifier.heightIn(min = 48.dp),
                shape = RoundedCornerShape(12.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = MaterialTheme.colorScheme.primary,
                    contentColor = MaterialTheme.colorScheme.onPrimary
                )
            ) {
                if (isSubmitting) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(16.dp),
                        strokeWidth = 2.dp,
                        color = MaterialTheme.colorScheme.onPrimary
                    )
                } else {
                    Text(
                        text = "등록",
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.onPrimary
                    )
                }
            }
        }

        if (actionError != null) {
            Surface(
                shape = RoundedCornerShape(10.dp),
                color = MaterialTheme.colorScheme.errorContainer
            ) {
                Text(
                    text = actionError,
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onErrorContainer,
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 12.dp, vertical = 8.dp)
                )
            }
        }

        when {
            isLoading -> {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(vertical = 16.dp),
                    contentAlignment = Alignment.Center
                ) {
                    CircularProgressIndicator(
                        modifier = Modifier.size(28.dp),
                        color = MaterialTheme.colorScheme.primary
                    )
                }
            }
            loadError != null -> {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = loadError,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.error,
                        modifier = Modifier.weight(1f)
                    )
                    TextButton(
                        onClick = onRetry,
                        modifier = Modifier.heightIn(min = 48.dp)
                    ) {
                        Text(
                            text = "다시 시도",
                            fontWeight = FontWeight.Bold,
                            color = MaterialTheme.colorScheme.primary
                        )
                    }
                }
            }
            comments.isEmpty() -> {
                Text(
                    text = "아직 한줄평이 없어요. 첫 의견을 남겨보세요!",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(vertical = 8.dp)
                )
            }
            else -> {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    comments.forEach { comment ->
                        val isMyComment = currentDeviceUuid.isNotBlank() && comment.user_id == currentDeviceUuid
                        val isDeletingThis = deletingCommentId == comment.id
                        val relativeTime = rememberRelativeTime(comment.created_at)

                        Surface(
                            shape = RoundedCornerShape(12.dp),
                            color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.35f),
                            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.45f)),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Column(
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                                verticalArrangement = Arrangement.spacedBy(4.dp)
                            ) {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.SpaceBetween,
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    Row(
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                                        modifier = Modifier.weight(1f)
                                    ) {
                                        Text(
                                            text = comment.nickname.ifBlank { "익명의찰떡이" },
                                            style = MaterialTheme.typography.labelMedium,
                                            fontWeight = FontWeight.Bold,
                                            color = MaterialTheme.colorScheme.onSurface
                                        )
                                        if (relativeTime.isNotEmpty()) {
                                            Text(
                                                text = "• $relativeTime",
                                                style = MaterialTheme.typography.labelSmall,
                                                color = MaterialTheme.colorScheme.onSurfaceVariant
                                            )
                                        }
                                    }

                                    if (isMyComment) {
                                        TextButton(
                                            onClick = { onDeleteComment(comment.id) },
                                            enabled = !isDeletingThis,
                                            modifier = Modifier.heightIn(min = 48.dp)
                                        ) {
                                            if (isDeletingThis) {
                                                CircularProgressIndicator(
                                                    modifier = Modifier.size(14.dp),
                                                    strokeWidth = 2.dp
                                                )
                                            } else {
                                                Icon(
                                                    imageVector = Icons.Default.Delete,
                                                    contentDescription = "한줄평 삭제",
                                                    tint = MaterialTheme.colorScheme.error,
                                                    modifier = Modifier.size(16.dp)
                                                )
                                                Spacer(Modifier.width(4.dp))
                                                Text(
                                                    text = "삭제",
                                                    style = MaterialTheme.typography.labelMedium,
                                                    color = MaterialTheme.colorScheme.error,
                                                    fontWeight = FontWeight.SemiBold
                                                )
                                            }
                                        }
                                    }
                                }

                                Text(
                                    text = comment.content,
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = MaterialTheme.colorScheme.onSurface,
                                    lineHeight = 20.sp
                                )
                            }
                        }
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun PriceAlertRegistrationButton(
    currentPrice: Int,
    currency: String? = "KRW",
    titleHint: String? = null,
    priceHistory: List<PriceHistoryPoint> = emptyList(),
    initialTargetPrice: Int? = null,
    openDialogTriggerSeq: Int = 0,
    onAlertClick: (Int) -> Unit
) {
    if (currentPrice == 0) return
    val isSubunitCurrency = remember(currency) { isCentScaledCurrency(currency) }
    val historyMinPrice = remember(priceHistory) {
        priceHistory.minOfOrNull { it.price }?.takeIf { it > 0 }
    }
    val historyAvgPrice = remember(priceHistory) {
        if (priceHistory.size >= 2) priceHistory.map { it.price }.average().toInt().takeIf { it > 0 } else null
    }
    val defaultTargetPrice = remember(currentPrice, historyMinPrice, initialTargetPrice) {
        when {
            initialTargetPrice != null && initialTargetPrice > 0 -> initialTargetPrice
            historyMinPrice != null && historyMinPrice < currentPrice -> historyMinPrice
            else -> (currentPrice * 0.90).toInt()
        }
    }
    var showDialog by remember { mutableStateOf(false) }
    LaunchedEffect(openDialogTriggerSeq) {
        if (openDialogTriggerSeq > 0) {
            showDialog = true
        }
    }
    var inputPrice by remember(defaultTargetPrice, isSubunitCurrency) {
        mutableStateOf(formatEditableTargetInput(defaultTargetPrice, isSubunitCurrency))
    }
    var isConfigured by remember(initialTargetPrice) { mutableStateOf(initialTargetPrice != null && initialTargetPrice > 0) }
    var configuredPrice by remember(defaultTargetPrice) { mutableStateOf(defaultTargetPrice) }

    val formattedCurrentPrice = remember(currentPrice, currency, titleHint) {
        formatPrice(currentPrice.toLong(), currency, titleHint)
    }

    OutlinedButton(
        onClick = { showDialog = true },
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 52.dp),
        colors = ButtonDefaults.outlinedButtonColors(
            contentColor = if (isConfigured) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface
        ),
        border = BorderStroke(
            width = 1.5.dp,
            color = if (isConfigured) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outlineVariant
        ),
        shape = RoundedCornerShape(14.dp)
    ) {
        Icon(
            imageVector = if (isConfigured) Icons.Default.CheckCircle else Icons.Default.Notifications,
            contentDescription = null,
            modifier = Modifier.size(20.dp),
            tint = if (isConfigured) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface
        )
        Spacer(Modifier.width(8.dp))
        Text(
            text = if (isConfigured) "목표가 알림 설정 완료 (${formatPrice(configuredPrice.toLong(), currency, titleHint)})" else "목표가 도달 시 알림 설정",
            style = MaterialTheme.typography.titleSmall,
            fontWeight = FontWeight.Bold,
            letterSpacing = (-0.3).sp
        )
    }

    if (showDialog) {
        val calculatedPrice = remember(inputPrice, isSubunitCurrency) {
            parseEditableTargetInput(inputPrice, isSubunitCurrency)
        }
        val savedMoney = remember(currentPrice, calculatedPrice) {
            if (currentPrice > calculatedPrice && calculatedPrice > 0) {
                currentPrice - calculatedPrice
            } else {
                0
            }
        }
        val discountPercent = remember(currentPrice, calculatedPrice) {
            if (currentPrice > calculatedPrice && calculatedPrice > 0) {
                ((currentPrice - calculatedPrice).toFloat() / currentPrice * 100).toInt()
            } else {
                0
            }
        }

        AlertDialog(
            onDismissRequest = { showDialog = false },
            shape = RoundedCornerShape(24.dp),
            containerColor = MaterialTheme.colorScheme.surface,
            title = {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Icon(
                        imageVector = Icons.Default.Notifications,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.size(22.dp)
                    )
                    Text(
                        text = "알림 받을 목표가 설정",
                        fontWeight = FontWeight.ExtraBold,
                        style = MaterialTheme.typography.titleLarge,
                        letterSpacing = (-0.5).sp,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                }
            },
            text = {
                Column(modifier = Modifier.fillMaxWidth()) {
                    Text(
                        text = "설정한 가격 이하로 내려가면 바로 알려드려요.\n현재가 $formattedCurrentPrice",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        lineHeight = 20.sp,
                        letterSpacing = (-0.2).sp
                    )
                    Spacer(Modifier.height(14.dp))

                    if (historyMinPrice != null || historyAvgPrice != null) {
                        Text(
                            text = "추천 목표가",
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.Bold,
                            color = MaterialTheme.colorScheme.primary
                        )
                        Spacer(Modifier.height(6.dp))
                        Row(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            if (historyMinPrice != null) {
                                val semantic = LocalInsightDealColors.current
                                FilterChip(
                                    selected = (calculatedPrice == historyMinPrice),
                                    onClick = { inputPrice = formatEditableTargetInput(historyMinPrice, isSubunitCurrency) },
                                    leadingIcon = {
                                        Box(
                                            modifier = Modifier
                                                .size(7.dp)
                                                .background(semantic.success, RoundedCornerShape(4.dp))
                                        )
                                    },
                                    label = {
                                        Text(
                                            text = "역대 최저 ${formatPrice(historyMinPrice.toLong(), currency, titleHint)}",
                                            style = MaterialTheme.typography.labelMedium,
                                            fontWeight = FontWeight.Bold
                                        )
                                    },
                                    shape = RoundedCornerShape(8.dp),
                                    colors = FilterChipDefaults.filterChipColors(
                                        selectedContainerColor = semantic.successContainer,
                                        selectedLabelColor = semantic.onSuccessContainer
                                    )
                                )
                            }
                            if (historyAvgPrice != null && historyAvgPrice != historyMinPrice) {
                                FilterChip(
                                    selected = (calculatedPrice == historyAvgPrice),
                                    onClick = { inputPrice = formatEditableTargetInput(historyAvgPrice, isSubunitCurrency) },
                                    leadingIcon = {
                                        Box(
                                            modifier = Modifier
                                                .size(7.dp)
                                                .background(MaterialTheme.colorScheme.primary, RoundedCornerShape(4.dp))
                                        )
                                    },
                                    label = {
                                        Text(
                                            text = "평균가 ${formatPrice(historyAvgPrice.toLong(), currency, titleHint)}",
                                            style = MaterialTheme.typography.labelMedium,
                                            fontWeight = FontWeight.Bold
                                        )
                                    },
                                    shape = RoundedCornerShape(8.dp),
                                    colors = FilterChipDefaults.filterChipColors(
                                        selectedContainerColor = MaterialTheme.colorScheme.primaryContainer,
                                        selectedLabelColor = MaterialTheme.colorScheme.primary
                                    )
                                )
                            }
                        }
                        Spacer(Modifier.height(8.dp))
                    }

                    Row(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        PRESET_DISCOUNT_PERCENTS.forEach { percent ->
                            val presetPrice = (currentPrice * (100 - percent) / 100)
                            FilterChip(
                                selected = (calculatedPrice == presetPrice),
                                onClick = { inputPrice = formatEditableTargetInput(presetPrice, isSubunitCurrency) },
                                label = { Text("-$percent%") },
                                shape = RoundedCornerShape(8.dp),
                                colors = FilterChipDefaults.filterChipColors(
                                    selectedContainerColor = MaterialTheme.colorScheme.primaryContainer,
                                    selectedLabelColor = MaterialTheme.colorScheme.primary
                                )
                            )
                        }
                    }
                    Spacer(Modifier.height(12.dp))

                    val currencyUnitLabel = remember(currency) {
                        formatCurrencyUnitLabel(currency)
                    }

                    OutlinedTextField(
                        value = inputPrice,
                        onValueChange = { newValue ->
                            val valid = if (isSubunitCurrency) {
                                newValue.count { it == '.' } <= 1 && newValue.all { it.isDigit() || it == '.' }
                            } else {
                                newValue.all { it.isDigit() }
                            }
                            if (valid) inputPrice = newValue
                        },
                        label = { Text("목표 가격 ($currencyUnitLabel)") },
                        singleLine = true,
                        colors = OutlinedTextFieldDefaults.colors(
                            focusedBorderColor = MaterialTheme.colorScheme.primary,
                            unfocusedBorderColor = MaterialTheme.colorScheme.outline
                        ),
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier.fillMaxWidth(),
                        keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(
                            keyboardType = if (isSubunitCurrency) {
                                androidx.compose.ui.text.input.KeyboardType.Decimal
                            } else {
                                androidx.compose.ui.text.input.KeyboardType.Number
                            }
                        )
                    )

                    if (savedMoney > 0) {
                        Spacer(Modifier.height(12.dp))
                        Card(
                            colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.3f)),
                            shape = RoundedCornerShape(10.dp)
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 8.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(6.dp)
                            ) {
                                Icon(
                                    imageVector = Icons.Default.CheckCircle,
                                    contentDescription = null,
                                    tint = MaterialTheme.colorScheme.primary,
                                    modifier = Modifier.size(16.dp)
                                )
                                Text(
                                    text = "현재가보다 ${formatPrice(savedMoney.toLong(), currency, titleHint)} ($discountPercent%) 낮을 때 알림을 보내드려요",
                                    style = MaterialTheme.typography.labelMedium,
                                    fontWeight = FontWeight.Bold,
                                    color = MaterialTheme.colorScheme.primary,
                                    letterSpacing = (-0.3).sp
                                )
                            }
                        }
                    }
                }
            },
            confirmButton = {
                Button(
                    onClick = {
                        val target = parseEditableTargetInput(inputPrice, isSubunitCurrency)
                        if (target > 0) {
                            configuredPrice = target
                            onAlertClick(target)
                            isConfigured = true
                        }
                        showDialog = false
                    },
                    modifier = Modifier.heightIn(min = 48.dp),
                    shape = RoundedCornerShape(12.dp),
                    colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.primary)
                ) {
                    Text("설정 완료", fontWeight = FontWeight.Bold, color = MaterialTheme.colorScheme.onPrimary)
                }
            },
            dismissButton = {
                TextButton(
                    onClick = { showDialog = false }
                ) {
                    Text("취소", color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        )
    }
}

@Composable
private fun PriceHistoryInteractiveCard(
    history: List<PriceHistoryPoint>,
    currency: String = "KRW",
    selectedPeriod: String = "7d",
    onPeriodSelected: (String) -> Unit,
    currentDealId: Int = -1,
    isHistoryLoading: Boolean = false,
    similarDeals: List<DealItem> = emptyList(),
    onNavigateToDeal: (Int) -> Unit = {},
    initialTargetPrice: Int? = null,
    onRequestTargetAlert: (() -> Unit)? = null
) {
    val validHistory = remember(history) { history.filter { it.price > 0 } }
    val chartSemantic = LocalInsightDealColors.current
    val fontScale = androidx.compose.ui.platform.LocalDensity.current.fontScale
    val isLargeFont = fontScale >= 1.3f

    Card(
        elevation = CardDefaults.cardElevation(defaultElevation = 0.dp),
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.28f)),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.7f)),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(
            modifier = Modifier.padding(18.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            // 상단 헤더 (항상 표시 + 표본 상태 배지)
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "핫딜 가격 변동",
                    style = MaterialTheme.typography.titleMedium,
                    fontWeight = FontWeight.Bold,
                    color = MaterialTheme.colorScheme.onSurface,
                    letterSpacing = (-0.3).sp,
                    modifier = Modifier.semantics { heading() }
                )

                val headerBadgeBg = if (validHistory.size >= 2) {
                    chartSemantic.successContainer
                } else {
                    MaterialTheme.colorScheme.primaryContainer
                }
                val headerBadgeFg = if (validHistory.size >= 2) {
                    chartSemantic.onSuccessContainer
                } else {
                    MaterialTheme.colorScheme.onPrimaryContainer
                }
                val headerBadgeLabel = if (validHistory.size >= 2) {
                    "핫딜 기록 ${validHistory.size}건"
                } else {
                    "최초 포착 핫딜"
                }
                Surface(
                    shape = RoundedCornerShape(8.dp),
                    color = headerBadgeBg
                ) {
                    Text(
                        text = headerBadgeLabel,
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = FontWeight.Bold,
                        color = headerBadgeFg,
                        maxLines = 1,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp)
                    )
                }
            }

            // 6종 기간 선택 칩 (7일 / 1개월 / 3개월 / 6개월 / 1년 / 전체) — 1건 이하에서도 항상 전환 가능
            LazyRow(
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                verticalAlignment = Alignment.CenterVertically,
                modifier = Modifier.fillMaxWidth()
            ) {
                items(PERIOD_OPTIONS, key = { it.first }) { (periodKey, label) ->
                    val isSelected = periodKey == selectedPeriod
                    val containerColor = if (isSelected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surface
                    val contentColor = if (isSelected) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurfaceVariant
                    val borderStroke = if (isSelected) null else BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)

                    Box(
                        modifier = Modifier
                            .heightIn(min = 48.dp)
                            .semantics(mergeDescendants = true) {
                                role = Role.Tab
                                selected = isSelected
                            }
                            .clickable { onPeriodSelected(periodKey) },
                        contentAlignment = Alignment.Center
                    ) {
                        Surface(
                            shape = RoundedCornerShape(8.dp),
                            color = containerColor,
                            contentColor = contentColor,
                            border = borderStroke,
                            modifier = Modifier.heightIn(min = 34.dp)
                        ) {
                            Box(
                                contentAlignment = Alignment.Center,
                                modifier = Modifier.padding(horizontal = 11.dp, vertical = 6.dp)
                            ) {
                                Text(
                                    text = label,
                                    style = MaterialTheme.typography.labelMedium,
                                    fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium,
                                    maxLines = 1,
                                    softWrap = false
                                )
                            }
                        }
                    }
                }
            }

            if (isHistoryLoading) {
                LinearProgressIndicator(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(3.dp)
                        .clip(RoundedCornerShape(999.dp)),
                    color = MaterialTheme.colorScheme.primary,
                    trackColor = MaterialTheme.colorScheme.surfaceVariant
                )
            }

            when {
                // ① count <= 1: [최초 포착 핫딜] + 표준 안내 카피 + 유사 핫딜 아카이브 프리뷰 + 원클릭 [목표가 알림 설정] CTA
                validHistory.size <= 1 -> {
                    val singlePoint = validHistory.firstOrNull()
                    Surface(
                        shape = RoundedCornerShape(14.dp),
                        color = MaterialTheme.colorScheme.surface,
                        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.6f)),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Column(
                            modifier = Modifier.padding(14.dp),
                            verticalArrangement = Arrangement.spacedBy(10.dp)
                        ) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(8.dp)
                            ) {
                                Surface(
                                    shape = RoundedCornerShape(6.dp),
                                    color = MaterialTheme.colorScheme.primaryContainer
                                ) {
                                    Text(
                                        text = "최초 포착 핫딜",
                                        style = MaterialTheme.typography.labelMedium,
                                        fontWeight = FontWeight.ExtraBold,
                                        color = MaterialTheme.colorScheme.onPrimaryContainer,
                                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp)
                                    )
                                }
                                if (singlePoint != null && singlePoint.date.isNotBlank()) {
                                    Text(
                                        text = singlePoint.date,
                                        style = MaterialTheme.typography.labelMedium,
                                        color = chartSemantic.textMuted,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis
                                    )
                                }
                            }

                            Text(
                                text = "아직 비교할 가격 이력이 충분하지 않아요",
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.Bold,
                                color = MaterialTheme.colorScheme.onSurface,
                                lineHeight = 20.sp
                            )
                            Text(
                                text = "동일 상품의 핫딜이 2건 이상 쌓이면 가격 추이를 비교해 드려요. 위 기간 탭을 넓혀 과거 기록을 확인해 볼 수 있어요.",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                lineHeight = 18.sp
                            )

                            if (singlePoint != null && singlePoint.price > 0) {
                                val singleSource = remember(singlePoint) {
                                    formatHistoryPointSource(singlePoint.siteName, singlePoint.shopName, singlePoint.platform)
                                }
                                Surface(
                                    shape = RoundedCornerShape(10.dp),
                                    color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
                                    modifier = Modifier.fillMaxWidth()
                                ) {
                                    Row(
                                        modifier = Modifier
                                            .fillMaxWidth()
                                            .padding(horizontal = 12.dp, vertical = 10.dp),
                                        horizontalArrangement = Arrangement.SpaceBetween,
                                        verticalAlignment = Alignment.CenterVertically
                                    ) {
                                        Column(modifier = Modifier.weight(1f)) {
                                            Text(
                                                text = "현재 포착 가격",
                                                style = MaterialTheme.typography.labelMedium,
                                                color = chartSemantic.textMuted
                                            )
                                            if (!singleSource.isNullOrBlank()) {
                                                Text(
                                                    text = singleSource,
                                                    style = MaterialTheme.typography.labelMedium,
                                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                                    maxLines = 1,
                                                    overflow = TextOverflow.Ellipsis
                                                )
                                            }
                                        }
                                        Text(
                                            text = formatPrice(singlePoint.price.toLong(), singlePoint.currency ?: currency),
                                            style = MaterialTheme.typography.titleMedium.copy(
                                                fontFeatureSettings = PriceTextStyle.fontFeatureSettings,
                                                fontWeight = FontWeight.ExtraBold
                                            ),
                                            color = MaterialTheme.colorScheme.onSurface
                                        )
                                    }
                                }
                            }

                            // 기존 similarDeals 기반 과거·유사 핫딜 아카이브 프리뷰 (최대 3건)
                            val previewDeals = remember(similarDeals) { similarDeals.take(3) }
                            if (previewDeals.isNotEmpty()) {
                                HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.45f))
                                Text(
                                    text = "비슷한 상품 최근 핫딜 참고",
                                    style = MaterialTheme.typography.labelLarge,
                                    fontWeight = FontWeight.Bold,
                                    color = MaterialTheme.colorScheme.onSurface
                                )
                                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                                    previewDeals.forEach { simDeal ->
                                        @Suppress("USELESS_CAST")
                                        val simRawTitle = (simDeal.title as String?) ?: ""
                                        @Suppress("USELESS_CAST")
                                        val simSiteName = (simDeal.siteName as String?) ?: ""
                                        @Suppress("USELESS_CAST")
                                        val simCurrency = (simDeal.currency as String?)?.ifBlank { "KRW" } ?: "KRW"
                                        val simResolved = remember(simDeal.id, simRawTitle, simDeal.shopName) {
                                            resolveShopBadgeAndCleanTitle(
                                                rawTitle = simRawTitle,
                                                shopName = simDeal.shopName,
                                                ecommerceUrl = null
                                            )
                                        }
                                        val simTime = rememberRelativeTime(simDeal.createdAt)
                                        val simBadge = simResolved.shopBadge?.takeIf { it.isNotBlank() }
                                            ?: simSiteName.takeIf { it.isNotBlank() }
                                            ?: "핫딜"
                                        Surface(
                                            shape = RoundedCornerShape(10.dp),
                                            color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.4f),
                                            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.4f)),
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .heightIn(min = 48.dp)
                                                .clickable { onNavigateToDeal(simDeal.id) }
                                        ) {
                                            Row(
                                                modifier = Modifier
                                                    .fillMaxWidth()
                                                    .padding(horizontal = 12.dp, vertical = 8.dp),
                                                horizontalArrangement = Arrangement.SpaceBetween,
                                                verticalAlignment = Alignment.CenterVertically
                                            ) {
                                                Column(
                                                    modifier = Modifier.weight(1f),
                                                    verticalArrangement = Arrangement.spacedBy(2.dp)
                                                ) {
                                                    Text(
                                                        text = simResolved.cleanTitle.ifBlank { simRawTitle.ifBlank { "관련 핫딜" } },
                                                        style = MaterialTheme.typography.bodySmall,
                                                        fontWeight = FontWeight.SemiBold,
                                                        color = MaterialTheme.colorScheme.onSurface,
                                                        maxLines = 1,
                                                        overflow = TextOverflow.Ellipsis
                                                    )
                                                    Text(
                                                        text = listOfNotNull(simBadge, simTime.takeIf { it.isNotBlank() }).joinToString(" · "),
                                                        style = MaterialTheme.typography.labelMedium,
                                                        color = chartSemantic.textMuted,
                                                        maxLines = 1,
                                                        overflow = TextOverflow.Ellipsis
                                                    )
                                                }
                                                Spacer(Modifier.width(10.dp))
                                                Text(
                                                    text = formatPrice(simDeal.price, simCurrency, simResolved.cleanTitle),
                                                    style = MaterialTheme.typography.labelLarge.copy(
                                                        fontFeatureSettings = PriceTextStyle.fontFeatureSettings,
                                                        fontWeight = FontWeight.ExtraBold
                                                    ),
                                                    color = chartSemantic.priceAccent,
                                                    maxLines = 1
                                                )
                                            }
                                        }
                                    }
                                }
                            }

                            // 원클릭 [목표가 알림 설정] CTA
                            if (onRequestTargetAlert != null) {
                                val isTargetAlreadySet = initialTargetPrice != null && initialTargetPrice > 0
                                Button(
                                    onClick = onRequestTargetAlert,
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .heightIn(min = 48.dp),
                                    shape = RoundedCornerShape(12.dp),
                                    colors = ButtonDefaults.buttonColors(
                                        containerColor = MaterialTheme.colorScheme.primary,
                                        contentColor = MaterialTheme.colorScheme.onPrimary
                                    )
                                ) {
                                    Icon(
                                        imageVector = if (isTargetAlreadySet) Icons.Default.CheckCircle else Icons.Default.Notifications,
                                        contentDescription = null,
                                        modifier = Modifier.size(18.dp)
                                    )
                                    Spacer(Modifier.width(6.dp))
                                    Text(
                                        text = if (isTargetAlreadySet) {
                                            "목표가 알림 설정됨 (${formatPrice(initialTargetPrice!!.toLong(), currency)})"
                                        } else {
                                            "목표가 알림 설정"
                                        },
                                        style = MaterialTheme.typography.labelLarge,
                                        fontWeight = FontWeight.Bold,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis
                                    )
                                }
                            }
                        }
                    }
                }

                // ② count == 2: 빈약한 점 2개 차트 대신 직전 핫딜 대비 증감 비교 카드 + 2건 타임라인 리스트
                validHistory.size == 2 -> {
                    val prevPoint = validHistory[0]
                    val currPoint = validHistory[1]
                    val diff = currPoint.price - prevPoint.price
                    val deltaHeadline = remember(prevPoint.price, currPoint.price, currency) {
                        buildTwoPointDeltaHeadline(prevPoint.price, currPoint.price, currency)
                    }
                    val accentColor = when {
                        diff < 0 -> chartSemantic.success
                        diff > 0 -> chartSemantic.warning
                        else -> MaterialTheme.colorScheme.primary
                    }
                    val containerBg = when {
                        diff < 0 -> chartSemantic.successContainer.copy(alpha = 0.65f)
                        diff > 0 -> chartSemantic.warningContainer.copy(alpha = 0.65f)
                        else -> MaterialTheme.colorScheme.surface
                    }
                    val containerFg = when {
                        diff < 0 -> chartSemantic.onSuccessContainer
                        diff > 0 -> chartSemantic.onWarningContainer
                        else -> MaterialTheme.colorScheme.onSurface
                    }

                    Surface(
                        shape = RoundedCornerShape(14.dp),
                        color = containerBg,
                        border = BorderStroke(1.dp, accentColor.copy(alpha = 0.35f)),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Column(
                            modifier = Modifier.padding(14.dp),
                            verticalArrangement = Arrangement.spacedBy(10.dp)
                        ) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(6.dp)
                            ) {
                                Box(
                                    modifier = Modifier
                                        .size(8.dp)
                                        .clip(CircleShape)
                                        .background(accentColor)
                                )
                                Text(
                                    text = deltaHeadline,
                                    style = MaterialTheme.typography.titleSmall,
                                    fontWeight = FontWeight.ExtraBold,
                                    color = containerFg,
                                    lineHeight = 20.sp
                                )
                            }

                            if (isLargeFont) {
                                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                                    TwoPointComparisonTile(
                                        label = "직전 핫딜 (${prevPoint.date})",
                                        priceText = formatPrice(prevPoint.price.toLong(), prevPoint.currency ?: currency),
                                        highlight = false,
                                        accentColor = MaterialTheme.colorScheme.onSurface,
                                        modifier = Modifier.fillMaxWidth()
                                    )
                                    TwoPointComparisonTile(
                                        label = "최근 핫딜 (${currPoint.date})",
                                        priceText = formatPrice(currPoint.price.toLong(), currPoint.currency ?: currency),
                                        highlight = true,
                                        accentColor = accentColor,
                                        modifier = Modifier.fillMaxWidth()
                                    )
                                }
                            } else {
                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                                    verticalAlignment = Alignment.CenterVertically
                                ) {
                                    TwoPointComparisonTile(
                                        label = "직전 핫딜",
                                        priceText = formatPrice(prevPoint.price.toLong(), prevPoint.currency ?: currency),
                                        highlight = false,
                                        accentColor = MaterialTheme.colorScheme.onSurface,
                                        modifier = Modifier.weight(1f)
                                    )
                                    Icon(
                                        imageVector = Icons.AutoMirrored.Filled.ArrowForward,
                                        contentDescription = null,
                                        tint = chartSemantic.textMuted,
                                        modifier = Modifier.size(18.dp)
                                    )
                                    TwoPointComparisonTile(
                                        label = "최근 핫딜",
                                        priceText = formatPrice(currPoint.price.toLong(), currPoint.currency ?: currency),
                                        highlight = true,
                                        accentColor = accentColor,
                                        modifier = Modifier.weight(1f)
                                    )
                                }
                            }
                        }
                    }

                    PriceHistoryTimelineList(
                        history = validHistory,
                        currency = currency,
                        minPrice = minOf(prevPoint.price, currPoint.price),
                        hasVariance = prevPoint.price != currPoint.price,
                        currentDealId = currentDealId,
                        onNavigateToDeal = onNavigateToDeal
                    )
                }

                // ③ count >= 3: 3구간 포지션 게이지 + 1줄 요약 + 개선된 PriceChart + 과거 핫딜 타임라인
                else -> {
                    val chartPrices = remember(validHistory) { validHistory.map { it.price.toFloat() } }
                    val chartDates = remember(validHistory) { validHistory.map { it.date } }
                    val chartSources = remember(validHistory) {
                        validHistory.map { pt -> formatHistoryPointSource(pt.siteName, pt.shopName, pt.platform) }
                    }
                    val minPrice = remember(validHistory) { validHistory.minOf { it.price } }
                    val maxPrice = remember(validHistory) { validHistory.maxOf { it.price } }
                    val avgPrice = remember(validHistory) { validHistory.map { it.price }.average().roundToInt() }
                    val latestPrice = remember(validHistory) { validHistory.last().price }
                    val hasVariance = maxPrice > minPrice

                    // 핵심 3대 요약 지표 바 (역대 최저가 / 평균 핫딜가 / 기간 최고가)
                    Surface(
                        shape = RoundedCornerShape(14.dp),
                        color = MaterialTheme.colorScheme.surface.copy(alpha = 0.85f),
                        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.6f)),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(vertical = 12.dp, horizontal = 8.dp),
                            horizontalArrangement = Arrangement.SpaceEvenly,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.weight(1f)) {
                                Text(
                                    text = "역대 최저가",
                                    style = MaterialTheme.typography.labelMedium,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    maxLines = 1
                                )
                                Spacer(Modifier.height(4.dp))
                                Text(
                                    text = formatPrice(minPrice.toLong(), currency),
                                    style = MaterialTheme.typography.titleSmall.copy(
                                        fontFeatureSettings = PriceTextStyle.fontFeatureSettings,
                                        fontWeight = FontWeight.ExtraBold
                                    ),
                                    color = chartSemantic.success,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis
                                )
                            }
                            Box(
                                modifier = Modifier
                                    .width(1.dp)
                                    .height(28.dp)
                                    .background(MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.6f))
                            )
                            Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.weight(1f)) {
                                Text(
                                    text = "평균 핫딜가",
                                    style = MaterialTheme.typography.labelMedium,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    maxLines = 1
                                )
                                Spacer(Modifier.height(4.dp))
                                Text(
                                    text = formatPrice(avgPrice.toLong(), currency),
                                    style = MaterialTheme.typography.titleSmall.copy(
                                        fontFeatureSettings = PriceTextStyle.fontFeatureSettings,
                                        fontWeight = FontWeight.Bold
                                    ),
                                    color = MaterialTheme.colorScheme.onSurface,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis
                                )
                            }
                            Box(
                                modifier = Modifier
                                    .width(1.dp)
                                    .height(28.dp)
                                    .background(MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.6f))
                            )
                            Column(horizontalAlignment = Alignment.CenterHorizontally, modifier = Modifier.weight(1f)) {
                                Text(
                                    text = "기간 최고가",
                                    style = MaterialTheme.typography.labelMedium,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    maxLines = 1
                                )
                                Spacer(Modifier.height(4.dp))
                                Text(
                                    text = formatPrice(maxPrice.toLong(), currency),
                                    style = MaterialTheme.typography.titleSmall.copy(
                                        fontFeatureSettings = PriceTextStyle.fontFeatureSettings,
                                        fontWeight = FontWeight.Bold
                                    ),
                                    color = chartSemantic.warning,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis
                                )
                            }
                        }
                    }

                    // 3구간 포지션 게이지 (역대가 근접 / 평균 핫딜가 / 다소 높음)
                    if (hasVariance) {
                        PricePositionGauge(
                            currentPrice = latestPrice,
                            minPrice = minPrice,
                            avgPrice = avgPrice,
                            maxPrice = maxPrice,
                            currency = currency
                        )
                    }

                    // 1줄 요약 (수평선일 때는 "최근 N건 모두 동일가 유지" 정직 표시)
                    val summaryLine = remember(validHistory.size, latestPrice, minPrice, maxPrice, avgPrice) {
                        buildMultiPointSummaryLine(
                            count = validHistory.size,
                            latestPrice = latestPrice,
                            minPrice = minPrice,
                            maxPrice = maxPrice,
                            avgPrice = avgPrice
                        )
                    }
                    val isFavorablePrice = hasVariance && (latestPrice <= minPrice || latestPrice < avgPrice)
                    val badgeAccentColor = when {
                        !hasVariance -> chartSemantic.textMuted
                        isFavorablePrice -> chartSemantic.success
                        latestPrice > avgPrice -> chartSemantic.warning
                        else -> MaterialTheme.colorScheme.primary
                    }
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        Box(
                            modifier = Modifier
                                .size(7.dp)
                                .clip(CircleShape)
                                .background(badgeAccentColor)
                        )
                        Text(
                            text = summaryLine,
                            style = MaterialTheme.typography.labelLarge,
                            fontWeight = FontWeight.Bold,
                            color = badgeAccentColor,
                            letterSpacing = (-0.2).sp
                        )
                    }

                    // 고도화된 PriceChart (Y축 눈금 + 마커 강조 + 탭 출처 툴팁)
                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(225.dp)
                    ) {
                        PriceChart(
                            prices = chartPrices,
                            dates = chartDates,
                            modifier = Modifier.fillMaxSize(),
                            currency = currency,
                            sources = chartSources
                        )
                    }

                    Text(
                        text = "포인트를 탭하거나 좌우로 움직여 날짜·출처별 가격을 확인해 보세요",
                        style = MaterialTheme.typography.labelMedium,
                        color = chartSemantic.textMuted,
                        letterSpacing = (-0.1).sp
                    )

                    // 과거 핫딜 타임라인 리스트
                    PriceHistoryTimelineList(
                        history = validHistory,
                        currency = currency,
                        minPrice = minPrice,
                        hasVariance = hasVariance,
                        currentDealId = currentDealId,
                        onNavigateToDeal = onNavigateToDeal
                    )
                }
            }
        }
    }
}

@Composable
private fun TwoPointComparisonTile(
    label: String,
    priceText: String,
    highlight: Boolean,
    accentColor: Color,
    modifier: Modifier = Modifier
) {
    Surface(
        shape = RoundedCornerShape(10.dp),
        color = MaterialTheme.colorScheme.surface.copy(alpha = if (highlight) 0.95f else 0.72f),
        border = BorderStroke(
            width = if (highlight) 1.2.dp else 1.dp,
            color = if (highlight) accentColor.copy(alpha = 0.45f) else MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.5f)
        ),
        modifier = modifier
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(3.dp)
        ) {
            Text(
                text = label,
                style = MaterialTheme.typography.labelMedium,
                color = LocalInsightDealColors.current.textMuted,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
            Text(
                text = priceText,
                style = MaterialTheme.typography.titleMedium.copy(
                    fontFeatureSettings = PriceTextStyle.fontFeatureSettings,
                    fontWeight = FontWeight.ExtraBold
                ),
                color = if (highlight) accentColor else MaterialTheme.colorScheme.onSurface,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )
        }
    }
}

@Composable
private fun PriceHistoryTimelineList(
    history: List<PriceHistoryPoint>,
    currency: String,
    minPrice: Int,
    hasVariance: Boolean,
    currentDealId: Int,
    onNavigateToDeal: (Int) -> Unit
) {
    if (history.isEmpty()) return
    val semantic = LocalInsightDealColors.current
    var showAll by remember(history) { mutableStateOf(false) }

    // 최신순 표시를 위해 역순 인덱스 리스트 구성 (직전 기록 대비 증감 계산 유지)
    val reversedIndices = remember(history) { history.indices.reversed().toList() }
    val visibleIndices = if (showAll || reversedIndices.size <= 5) reversedIndices else reversedIndices.take(5)

    Surface(
        shape = RoundedCornerShape(12.dp),
        color = MaterialTheme.colorScheme.surface.copy(alpha = 0.85f),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.5f)),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Text(
                text = "과거 핫딜 타임라인",
                style = MaterialTheme.typography.labelLarge,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurface
            )

            visibleIndices.forEachIndexed { displayOrder, originalIdx ->
                val point = history[originalIdx]
                val prevPoint = history.getOrNull(originalIdx - 1)
                val diff = if (prevPoint != null && prevPoint.price > 0) point.price - prevPoint.price else 0
                val isMin = hasVariance && point.price == minPrice
                val isLatest = originalIdx == history.lastIndex
                val pointCurrency = point.currency?.takeIf { it.isNotBlank() } ?: currency
                val sourceLabel = remember(point) {
                    formatHistoryPointSource(point.siteName, point.shopName, point.platform)
                }
                val linkedDealId = point.dealId?.takeIf { it > 0 && it != currentDealId }

                if (displayOrder > 0) {
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f))
                }

                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 48.dp)
                        .then(
                            if (linkedDealId != null) {
                                Modifier.clickable { onNavigateToDeal(linkedDealId) }
                            } else {
                                Modifier
                            }
                        )
                        .padding(vertical = 4.dp),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        modifier = Modifier.weight(1f)
                    ) {
                        Box(
                            modifier = Modifier
                                .size(8.dp)
                                .clip(CircleShape)
                                .background(
                                    when {
                                        isMin -> semantic.success
                                        isLatest -> MaterialTheme.colorScheme.primary
                                        else -> MaterialTheme.colorScheme.outline
                                    }
                                )
                        )
                        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(6.dp)
                            ) {
                                Text(
                                    text = point.date.ifBlank { "기록" },
                                    style = MaterialTheme.typography.bodySmall,
                                    fontWeight = if (isLatest) FontWeight.Bold else FontWeight.Medium,
                                    color = MaterialTheme.colorScheme.onSurface,
                                    maxLines = 1
                                )
                                if (isMin) {
                                    Surface(
                                        shape = RoundedCornerShape(4.dp),
                                        color = semantic.successContainer
                                    ) {
                                        Text(
                                            text = "최저",
                                            style = MaterialTheme.typography.labelMedium,
                                            fontWeight = FontWeight.Bold,
                                            color = semantic.onSuccessContainer,
                                            modifier = Modifier.padding(horizontal = 5.dp, vertical = 1.dp)
                                        )
                                    }
                                }
                            }
                            if (!sourceLabel.isNullOrBlank()) {
                                Text(
                                    text = sourceLabel,
                                    style = MaterialTheme.typography.labelMedium,
                                    color = semantic.textMuted,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis
                                )
                            }
                        }
                    }

                    Spacer(Modifier.width(8.dp))

                    Column(horizontalAlignment = Alignment.End) {
                        Text(
                            text = formatPrice(point.price.toLong(), pointCurrency),
                            style = MaterialTheme.typography.bodyMedium.copy(
                                fontFeatureSettings = PriceTextStyle.fontFeatureSettings,
                                fontWeight = FontWeight.Bold
                            ),
                            color = if (isMin) semantic.success else MaterialTheme.colorScheme.onSurface,
                            maxLines = 1
                        )
                        if (diff != 0) {
                            val sign = if (diff > 0) "+" else "-"
                            Text(
                                text = "$sign${formatPriceDeltaAmount(diff.toLong(), pointCurrency)}",
                                style = MaterialTheme.typography.labelMedium.copy(
                                    fontFeatureSettings = PriceTextStyle.fontFeatureSettings,
                                    fontWeight = FontWeight.SemiBold
                                ),
                                color = if (diff < 0) semantic.success else semantic.warning,
                                maxLines = 1
                            )
                        }
                    }
                }
            }

            if (reversedIndices.size > 5) {
                TextButton(
                    onClick = { showAll = !showAll },
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 48.dp)
                ) {
                    Text(
                        text = if (showAll) "타임라인 접기" else "과거 기록 전체 보기 (${reversedIndices.size}건)",
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.primary
                    )
                }
            }
        }
    }
}

@Composable
private fun AIBuyerGuide(
    deal: DealItem,
    priceHistory: List<PriceHistoryPoint>,
    currentPrice: Int,
    currencyOverride: String? = null
) {
    if (currentPrice <= 0) return

    val validHistory = remember(priceHistory) { priceHistory.filter { it.price > 0 } }
    val currency = remember(currencyOverride, deal.currency) { currencyOverride ?: deal.currency }
    val minPrice = remember(validHistory, currentPrice) { validHistory.minOfOrNull { it.price } ?: currentPrice }
    val maxPrice = remember(validHistory, currentPrice) { validHistory.maxOfOrNull { it.price } ?: currentPrice }
    val isFlatHistory = remember(validHistory, minPrice, maxPrice) { validHistory.size >= 2 && maxPrice <= minPrice }
    val isRecordLow = remember(currentPrice, minPrice, maxPrice, validHistory) {
        validHistory.size >= 2 && maxPrice > minPrice && currentPrice <= minPrice
    }

    val isGoodDeal = deal.honeyScore >= 100

    // 다크모드/라이트모드에 완벽 반응하는 프리미엄 테마 컬러 동적 맵핑
    val isDark = LocalIsDarkTheme.current

    val titleColor = remember(isRecordLow, isGoodDeal, isDark) {
        if (isRecordLow || isGoodDeal) {
            if (isDark) Color(0xFF4ADE80) else Color(0xFF166534)
        } else {
            if (isDark) Color(0xFF94A3B8) else Color(0xFF334155)
        }
    }
    val containerColor = remember(isRecordLow, isGoodDeal, isDark) {
        if (isRecordLow || isGoodDeal) {
            if (isDark) Color(0xFF064E3B).copy(alpha = 0.3f) else Color(0xFFF0FDF4)
        } else {
            if (isDark) Color(0xFF1E293B).copy(alpha = 0.3f) else Color(0xFFF8FAFC)
        }
    }
    val borderColor = remember(isRecordLow, isGoodDeal, isDark) {
        if (isRecordLow || isGoodDeal) {
            if (isDark) Color(0xFF059669) else Color(0xFF4ADE80)
        } else {
            if (isDark) Color(0xFF334155) else Color(0xFFE2E8F0)
        }
    }

    // 통화별 가격 차이 포매팅 헬퍼 함수 (USD/EUR/GBP/CNY 센트·펜스 단위 및 JPY/KRW 모두 일원화)
    val formatDiff = remember(currency) {
        { diffVal: Int -> formatPriceDeltaAmount(diffVal.toLong(), currency) }
    }

    Card(
        elevation = CardDefaults.cardElevation(defaultElevation = 2.dp),
        shape = RoundedCornerShape(20.dp),
        colors = CardDefaults.cardColors(containerColor = containerColor),
        border = BorderStroke(1.dp, borderColor),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(modifier = Modifier.padding(20.dp).fillMaxWidth()) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = if (isRecordLow || isGoodDeal) {
                        if (isDark) Color(0xFF065F46) else Color(0xFFDCFCE7)
                    } else {
                        if (isDark) Color(0xFF334155) else Color(0xFFE2E8F0)
                    },
                    modifier = Modifier.size(38.dp)
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        Icon(
                            imageVector = Icons.Default.AutoAwesome,
                            contentDescription = "AI",
                            tint = titleColor,
                            modifier = Modifier.size(20.dp)
                        )
                    }
                }
                Spacer(Modifier.width(12.dp))
                Column {
                    val guideSemantic = LocalInsightDealColors.current
                    Text(
                        text = "시세 요약",
                        style = MaterialTheme.typography.titleMedium,
                        fontWeight = FontWeight.ExtraBold,
                        color = titleColor,
                        letterSpacing = (-0.3).sp,
                        modifier = Modifier.semantics { heading() }
                    )
                    Text(
                        text = if (isRecordLow || isGoodDeal) "지금 구매하기 좋은 가격이에요" else "목표가 알림 설정을 추천해요",
                        style = MaterialTheme.typography.labelMedium,
                        color = if (isRecordLow || isGoodDeal) guideSemantic.success else guideSemantic.textMuted,
                        fontWeight = FontWeight.Bold,
                        letterSpacing = (-0.2).sp
                    )
                }
            }
            Spacer(Modifier.height(16.dp))
            HorizontalDivider(color = borderColor.copy(alpha = 0.5f))
            Spacer(Modifier.height(16.dp))

            if (validHistory.size <= 1) {
                val guideSemantic = LocalInsightDealColors.current
                Text(
                    text = "커뮤니티 추천도 ${deal.honeyScore}점",
                    style = MaterialTheme.typography.titleMedium,
                    color = if (isGoodDeal) {
                        guideSemantic.success
                    } else {
                        MaterialTheme.colorScheme.onSurface
                    },
                    fontWeight = FontWeight.ExtraBold,
                    letterSpacing = (-0.3).sp
                )
                Spacer(Modifier.height(8.dp))
                val message = remember(isGoodDeal) {
                    if (isGoodDeal) {
                        "비슷한 상품의 최근 핫딜가보다 저렴한 편이에요. 품절되기 전에 조건을 확인해 보세요."
                    } else {
                        "최근 올라온 비슷한 상품과 가격대가 비슷해요. 급하지 않다면 목표가 알림을 켜두고 기다려 보세요."
                    }
                }
                Text(
                    text = message,
                    style = MaterialTheme.typography.bodyMedium,
                    color = if (isDark) Color(0xFFCBD5E1) else Color(0xFF334155),
                    lineHeight = 22.sp,
                    letterSpacing = (-0.2).sp
                )
            } else if (isFlatHistory) {
                Text(
                    text = "동일한 핫딜가가 유지되고 있어요",
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                    fontWeight = FontWeight.ExtraBold,
                    letterSpacing = (-0.3).sp
                )
                Spacer(Modifier.height(8.dp))
                Text(
                    text = "최근 ${validHistory.size}건 모두 같은 가격(${formatPrice(minPrice.toLong(), currency)})으로 유지되고 있어요. 더 낮은 특가가 올라오면 바로 받을 수 있게 목표가 알림을 설정해 보세요.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = if (isDark) Color(0xFFCBD5E1) else Color(0xFF334155),
                    lineHeight = 22.sp,
                    letterSpacing = (-0.2).sp
                )
            } else if (isRecordLow) {
                Text(
                    text = "최근 핫딜 중 가장 낮은 가격",
                    style = MaterialTheme.typography.titleMedium,
                    color = if (isDark) Color(0xFFF87171) else Color(0xFFDC2626),
                    fontWeight = FontWeight.ExtraBold,
                    letterSpacing = (-0.3).sp
                )
                Spacer(Modifier.height(8.dp))
                val diffFromMax = maxPrice - currentPrice
                val formattedDiff = remember(diffFromMax, formatDiff) { formatDiff(diffFromMax) }
                Text(
                    text = "이전 최고가보다 약 ${formattedDiff} 저렴한 역대 최저가예요. 구매를 고민 중이었다면 좋은 타이밍이에요.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = if (isDark) Color(0xFFCBD5E1) else Color(0xFF334155),
                    lineHeight = 22.sp,
                    letterSpacing = (-0.2).sp
                )
            } else {
                val prevPrice = remember(validHistory) {
                    if (validHistory.size >= 2) validHistory[validHistory.size - 2].price else currentPrice
                }
                val diffFromPrev = currentPrice - prevPrice
                val diffFromMin = currentPrice - minPrice

                val formattedDiffPrev = remember(diffFromPrev, formatDiff) { formatDiff(kotlin.math.abs(diffFromPrev)) }
                val formattedDiffMin = remember(diffFromMin, formatDiff) { formatDiff(diffFromMin) }

                val dynamicMessage = remember(diffFromPrev, diffFromMin, formattedDiffPrev, formattedDiffMin) {
                    when {
                        diffFromPrev > 0 -> {
                            "직전 핫딜보다 ${formattedDiffPrev} 올랐고, 역대 최저가보다는 ${formattedDiffMin} 높아요. 급하지 않다면 목표가 알림을 설정해 보세요."
                        }
                        diffFromPrev < 0 -> {
                            "직전 핫딜보다 ${formattedDiffPrev} 내려왔어요. 역대 최저가와 ${formattedDiffMin} 차이여서 조건이 괜찮은 편이에요."
                        }
                        else -> {
                            "직전 핫딜과 같은 가격을 유지하고 있어요 (역대 최저가 대비 +${formattedDiffMin}). 목표가 알림을 켜두면 더 내려갔을 때 바로 알려드려요."
                        }
                    }
                }

                Text(
                    text = "이전 핫딜가와 비교해 봤어요",
                    style = MaterialTheme.typography.titleMedium,
                    color = if (isDark) Color(0xFF60A5FA) else Color(0xFF2563EB),
                    fontWeight = FontWeight.ExtraBold,
                    letterSpacing = (-0.3).sp
                )
                Spacer(Modifier.height(8.dp))
                Text(
                     text = dynamicMessage,
                     style = MaterialTheme.typography.bodyMedium,
                     color = if (isDark) Color(0xFFCBD5E1) else Color(0xFF334155),
                     lineHeight = 22.sp,
                     letterSpacing = (-0.2).sp
                )
            }
        }
    }
}

@OptIn(ExperimentalFoundationApi::class, ExperimentalLayoutApi::class)
@Composable
fun DealHeader(
    deal: DealItem,
    selectedOption: DealSource? = null,
    selectedOptionIndex: Int = 0,
    multiOptions: List<DealSource> = emptyList(),
    isSearchFallbackActive: Boolean = deal.isSearchFallback,
    isFreeDeal: Boolean = deal.isFree,
    isClosed: Boolean = deal.isClosed,
    onSelectOption: (Int) -> Unit,
    onOpenPurchaseUrl: (String, Long?, String?) -> Unit,
    summaryPillsContent: (@Composable () -> Unit)? = null
) {
    val context = LocalContext.current
    val semantic = LocalInsightDealColors.current
    val scope = rememberCoroutineScope()
    var copiedCode by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(copiedCode) {
        if (copiedCode != null) {
            delay(2000L)
            copiedCode = null
        }
    }
    val promoCodes = remember(deal.contentHtml, deal.title) {
        extractPromoCodesFromText(deal.contentHtml ?: deal.title, deal.title)
    }
    val effectiveImageUrl = selectedOption?.imageUrl?.takeIf { it.isNotBlank() } ?: deal.imageUrl
    val galleryImages = remember(deal.id, effectiveImageUrl, deal.bodyImages) {
        buildList {
            effectiveImageUrl?.trim()?.takeIf { it.isNotEmpty() }?.let(::add)
            addAll(deal.resolvedBodyImages)
        }
            .map { it.trim() }
            .filter { it.startsWith("http", ignoreCase = true) || it.startsWith("/") }
            .distinct()
    }
    var showLightbox by remember { mutableStateOf(false) }
    var lightboxInitialIndex by remember { mutableIntStateOf(0) }

    if (showLightbox && galleryImages.isNotEmpty()) {
        DealImageLightboxDialog(
            images = galleryImages,
            initialIndex = lightboxInitialIndex.coerceIn(0, galleryImages.lastIndex),
            siteName = deal.siteName,
            postUrl = deal.postUrl,
            onDismiss = { showLightbox = false }
        )
    }

    Column(modifier = Modifier.fillMaxWidth()) {
        if (galleryImages.isEmpty()) {
            // P1-02: 이미지 미존재 시에도 카드 영역을 숨기지 않고 BrandPlaceholder 렌더링
            Card(
                shape = RoundedCornerShape(20.dp),
                border = BorderStroke(1.dp, semantic.cardBorder),
                colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
                modifier = Modifier.fillMaxWidth()
            ) {
                Box(
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 176.dp, max = 220.dp)
                ) {
                    BrandPlaceholder(
                        siteName = deal.siteName,
                        modifier = Modifier.fillMaxSize()
                    )
                    if (isClosed) {
                        Surface(
                            shape = RoundedCornerShape(8.dp),
                            color = semantic.dangerContainer,
                            modifier = Modifier
                                .align(Alignment.TopEnd)
                                .padding(12.dp)
                        ) {
                            Text(
                                text = "품절/종료",
                                style = MaterialTheme.typography.labelMedium,
                                fontWeight = FontWeight.ExtraBold,
                                color = semantic.onDangerContainer,
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp)
                            )
                        }
                    }
                }
            }
        } else {
            val pagerState = rememberPagerState(initialPage = 0, pageCount = { galleryImages.size })
            Card(
                shape = RoundedCornerShape(20.dp),
                border = BorderStroke(1.dp, semantic.cardBorder),
                colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant),
                modifier = Modifier
                    .fillMaxWidth()
                    .semantics(mergeDescendants = true) {
                        role = Role.Button
                        contentDescription = "상품 이미지 크게 보기 (${pagerState.currentPage + 1}/${galleryImages.size})"
                    }
                    .clickable(onClickLabel = "상품 이미지 크게 보기") {
                        lightboxInitialIndex = pagerState.currentPage
                        showLightbox = true
                    }
            ) {
                Box(modifier = Modifier.fillMaxWidth()) {
                    HorizontalPager(
                        state = pagerState,
                        modifier = Modifier.fillMaxWidth()
                    ) { pageIdx ->
                        val rawUrl = galleryImages[pageIdx]
                        val primaryHeaderUrl = remember(deal.id, rawUrl) {
                            com.ddaeany0919.insightdeal.data.util.ImageUrlResolver.resolve(rawUrl, targetWidth = 800)
                        }
                        val fallbackHeaderUrl = remember(deal.id, rawUrl) {
                            com.ddaeany0919.insightdeal.data.util.ImageUrlResolver.getFallbackBackendProxyUrl(rawUrl)
                        }
                        var activeHeaderUrl by remember(primaryHeaderUrl) { mutableStateOf(primaryHeaderUrl) }
                        var imageLoadFailed by remember(primaryHeaderUrl) { mutableStateOf(false) }

                        if (imageLoadFailed || activeHeaderUrl.isNullOrBlank()) {
                            BrandPlaceholder(
                                siteName = deal.siteName,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .heightIn(min = 176.dp, max = 220.dp)
                            )
                        } else {
                            val isLowResHeaderInset = com.ddaeany0919.insightdeal.data.util.ImageUrlResolver.isLowResFmkoreaThumbnail(rawUrl)
                            val headerImageRequest = remember(activeHeaderUrl, deal.postUrl) {
                                ImageRequest.Builder(context)
                                    .data(activeHeaderUrl)
                                    .setHeader("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36")
                                    .setHeader("Referer", deal.postUrl ?: "https://insightdeal.com/")
                                    .crossfade(true)
                                    .precision(coil.size.Precision.EXACT)
                                    .build()
                            }
                            if (isLowResHeaderInset) {
                                Box(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .height(176.dp)
                                        .background(MaterialTheme.colorScheme.surfaceVariant),
                                    contentAlignment = Alignment.Center
                                ) {
                                    AsyncImage(
                                        model = headerImageRequest,
                                        contentDescription = null,
                                        onError = {
                                            if (!activeHeaderUrl.orEmpty().contains("/api/proxy-image", ignoreCase = true) &&
                                                fallbackHeaderUrl != null &&
                                                activeHeaderUrl != fallbackHeaderUrl
                                            ) {
                                                activeHeaderUrl = fallbackHeaderUrl
                                            } else {
                                                imageLoadFailed = true
                                            }
                                        },
                                        colorFilter = if (isClosed) DETAIL_CLOSED_COLOR_FILTER else null,
                                        modifier = Modifier
                                            .size(width = 70.dp, height = 50.dp)
                                            .clip(RoundedCornerShape(8.dp)),
                                        contentScale = ContentScale.Fit,
                                        alpha = 1.0f
                                    )
                                }
                            } else {
                                AsyncImage(
                                    model = headerImageRequest,
                                    contentDescription = null,
                                    onError = {
                                        if (!activeHeaderUrl.orEmpty().contains("/api/proxy-image", ignoreCase = true) &&
                                            fallbackHeaderUrl != null &&
                                            activeHeaderUrl != fallbackHeaderUrl
                                        ) {
                                            activeHeaderUrl = fallbackHeaderUrl
                                        } else {
                                            imageLoadFailed = true
                                        }
                                    },
                                    colorFilter = if (isClosed) DETAIL_CLOSED_COLOR_FILTER else null,
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .heightIn(min = 176.dp, max = 280.dp)
                                        .background(MaterialTheme.colorScheme.surfaceVariant),
                                    contentScale = ContentScale.Fit,
                                    alpha = 1.0f
                                )
                            }
                        }
                    }

                    if (isClosed) {
                        Surface(
                            shape = RoundedCornerShape(8.dp),
                            color = semantic.dangerContainer,
                            modifier = Modifier
                                .align(Alignment.TopEnd)
                                .padding(12.dp)
                        ) {
                            Text(
                                text = "품절/종료",
                                style = MaterialTheme.typography.labelMedium,
                                fontWeight = FontWeight.ExtraBold,
                                color = semantic.onDangerContainer,
                                modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
                            )
                        }
                    }

                    Surface(
                        shape = RoundedCornerShape(999.dp),
                        color = Color(0xCC111827),
                        modifier = Modifier
                            .align(Alignment.BottomEnd)
                            .padding(12.dp)
                            .clearAndSetSemantics {}
                    ) {
                        Text(
                            text = "${pagerState.currentPage + 1} / ${galleryImages.size} · 확대",
                            style = MaterialTheme.typography.labelSmall,
                            fontWeight = FontWeight.Bold,
                            color = Color.White,
                            modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp)
                        )
                    }
                }
            }

            if (galleryImages.size > 1) {
                Spacer(modifier = Modifier.height(10.dp))
                LazyRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    items(galleryImages.size) { idx ->
                        val isCurrent = pagerState.currentPage == idx
                        val thumbRaw = galleryImages[idx]
                        val thumbPrimary = remember(deal.id, thumbRaw) {
                            com.ddaeany0919.insightdeal.data.util.ImageUrlResolver.resolve(thumbRaw, targetWidth = 200)
                        }
                        val thumbFallback = remember(deal.id, thumbRaw) {
                            com.ddaeany0919.insightdeal.data.util.ImageUrlResolver.getFallbackBackendProxyUrl(thumbRaw)
                        }
                        var activeThumb by remember(thumbPrimary) { mutableStateOf(thumbPrimary) }
                        var thumbFailed by remember(thumbPrimary) { mutableStateOf(false) }

                        Box(
                            modifier = Modifier
                                .size(52.dp)
                                .clip(RoundedCornerShape(10.dp))
                                .border(
                                    width = if (isCurrent) 2.dp else 1.dp,
                                    color = if (isCurrent) MaterialTheme.colorScheme.primary else semantic.cardBorder,
                                    shape = RoundedCornerShape(10.dp)
                                )
                                .semantics {
                                    role = Role.Tab
                                    selected = isCurrent
                                    contentDescription = "이미지 썸네일 ${idx + 1}"
                                }
                                .clickable {
                                    scope.launch { pagerState.animateScrollToPage(idx) }
                                }
                        ) {
                            if (thumbFailed || activeThumb.isNullOrBlank()) {
                                BrandPlaceholder(
                                    siteName = deal.siteName,
                                    modifier = Modifier.fillMaxSize()
                                )
                            } else {
                                AsyncImage(
                                    model = ImageRequest.Builder(context)
                                        .data(activeThumb)
                                        .setHeader("Referer", deal.postUrl ?: "https://insightdeal.com/")
                                        .crossfade(true)
                                        .build(),
                                    contentDescription = null,
                                    onError = {
                                        if (
                                            thumbFallback != null &&
                                            activeThumb != thumbFallback &&
                                            !activeThumb.orEmpty().contains("/api/proxy-image", ignoreCase = true)
                                        ) {
                                            activeThumb = thumbFallback
                                        } else {
                                            thumbFailed = true
                                        }
                                    },
                                    colorFilter = if (isClosed) DETAIL_CLOSED_COLOR_FILTER else null,
                                    contentScale = ContentScale.Crop,
                                    modifier = Modifier.fillMaxSize()
                                )
                            }
                        }
                    }
                }
            }
        }

        Column(modifier = Modifier.padding(vertical = 16.dp)) {
            val resolvedShopTitle = remember(deal.title, deal.shopName, selectedOption?.ecommerceUrl, deal.ecommerceUrl) {
                resolveShopBadgeAndCleanTitle(
                    rawTitle = deal.title,
                    shopName = deal.shopName,
                    ecommerceUrl = selectedOption?.ecommerceUrl ?: deal.ecommerceUrl
                )
            }
            val displayShippingInfo = remember(deal.shippingFee, deal.category, resolvedShopTitle.cleanTitle) {
                val isDigitalTitle = resolvedShopTitle.cleanTitle.contains("요금제") || resolvedShopTitle.cleanTitle.contains("데이터")
                val hideShipping = deal.category in DIGITAL_CATEGORIES || isDigitalTitle

                if (hideShipping) {
                    null
                } else {
                    val sanitized = formatDisplayShippingFee(deal.shippingFee)
                    if (sanitized == null) {
                        null
                    } else {
                        val compactShip = sanitized.replace(Regex("\\s+"), "")
                        val isNoiseShipping = sanitized.contains(Regex("(평생|선착순|적립|증정|무제한|약정|할부)")) ||
                            sanitized.matches(Regex("^\\d+(?:개월|년|일)$"))
                        when {
                            isNoiseShipping -> null
                            compactShip == "유클무료" -> "무료 (유클)"
                            compactShip == "스클무료" -> "무료 (스클)"
                            sanitized == "배송비 확인 필요" -> null
                            sanitized == "0" || sanitized == "0원" || sanitized == "무배" || sanitized == "무료" || sanitized == "무료배송" -> "무료"
                            sanitized.matches(SHIPPING_ZERO_SLASH_REGEX) -> sanitized.replace(SHIPPING_ZERO_PREFIX_REGEX, "무료 ")
                            sanitized == "유료" || sanitized == "유료배송" -> "유료"
                            sanitized.matches(SHIPPING_NUMERIC_REGEX) -> "${sanitized}원"
                            else -> sanitized.replace("무료배송", "무료").replace("유료배송", "유료")
                        }
                    }
                }
            }
            val paidShippingFeeKrw = remember(displayShippingInfo) {
                val info = displayShippingInfo.orEmpty()
                if (info.isBlank() || info.contains("무료") || info.contains("무배") || info.contains("확인")) {
                    0L
                } else {
                    val digits = info.replace(Regex("[^0-9]"), "")
                    digits.toLongOrNull()?.takeIf { it in 100L..200_000L } ?: 0L
                }
            }

            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
                modifier = Modifier.fillMaxWidth()
            ) {
                // Light/Dark/AMOLED 3모드 고대비 보장을 위해 테마 컨테이너/텍스트 토큰으로 통일
                val primaryContainer = MaterialTheme.colorScheme.primaryContainer
                val onPrimaryContainer = MaterialTheme.colorScheme.onPrimaryContainer
                val surfaceVariant = MaterialTheme.colorScheme.surfaceVariant
                val onSurfaceVariant = MaterialTheme.colorScheme.onSurfaceVariant

                val safeSiteNames = ((deal.siteNames as List<String>?) ?: emptyList())
                val siteChips = remember(
                    safeSiteNames,
                    deal.siteName,
                    primaryContainer,
                    onPrimaryContainer,
                    surfaceVariant,
                    onSurfaceVariant
                ) {
                    val rawList = if (safeSiteNames.isNotEmpty()) safeSiteNames else deal.siteName.split(",").map { it.trim() }
                    val distinctRawList = rawList.map { sName ->
                        if (sName.contains(" - ")) {
                            sName.substringBefore(" - ").trim()
                        } else {
                            sName.trim()
                        }
                    }.distinct()

                    distinctRawList.map { sName ->
                        val siteNameLower = sName.lowercase(Locale.getDefault())
                        val isKnownCommunity = siteNameLower.contains("뽐뿌") ||
                            siteNameLower.contains("퀘이사존") ||
                            siteNameLower.contains("루리웹") ||
                            siteNameLower.contains("펨코") ||
                            siteNameLower.contains("에펨코리아") ||
                            siteNameLower.contains("빠삭") ||
                            siteNameLower.contains("클리앙") ||
                            siteNameLower.contains("딜바다") ||
                            siteNameLower.contains("어미새") ||
                            siteNameLower.contains("쿨엔조이") ||
                            siteNameLower.contains("아카라이브")
                        val (bgColor, textColor) = if (isKnownCommunity) {
                            primaryContainer to onPrimaryContainer
                        } else {
                            surfaceVariant to onSurfaceVariant
                        }
                        SiteChipInfo(name = sName, bgColor = bgColor, textColor = textColor)
                    }
                }

                Row(
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    siteChips.forEach { chip ->
                        Text(
                            text = chip.name,
                            style = MaterialTheme.typography.labelMedium,
                            color = chip.textColor,
                            fontWeight = FontWeight.Bold,
                            modifier = Modifier
                                .background(chip.bgColor, RoundedCornerShape(6.dp))
                                .padding(horizontal = 10.dp, vertical = 5.dp)
                        )
                    }
                    if (!resolvedShopTitle.shopBadge.isNullOrBlank()) {
                        Surface(
                            shape = RoundedCornerShape(6.dp),
                            color = MaterialTheme.colorScheme.surfaceVariant,
                            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.6f))
                        ) {
                            Text(
                                text = resolvedShopTitle.shopBadge,
                                style = MaterialTheme.typography.labelMedium,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                fontWeight = FontWeight.SemiBold,
                                modifier = Modifier.padding(horizontal = 9.dp, vertical = 4.dp)
                            )
                        }
                    }
                    if (isClosed) {
                        Surface(
                            shape = RoundedCornerShape(6.dp),
                            color = semantic.dangerContainer
                        ) {
                            Text(
                                text = "품절/종료",
                                style = MaterialTheme.typography.labelMedium,
                                fontWeight = FontWeight.ExtraBold,
                                color = semantic.onDangerContainer,
                                modifier = Modifier.padding(horizontal = 9.dp, vertical = 4.dp)
                            )
                        }
                    }
                }

                if (displayShippingInfo != null) {
                    Surface(
                        color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f),
                        shape = RoundedCornerShape(6.dp),
                        modifier = Modifier.padding(start = 8.dp)
                    ) {
                        Text(
                            text = "배송비: $displayShippingInfo",
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                            fontWeight = FontWeight.Medium
                        )
                    }
                }
            }

            Spacer(modifier = Modifier.height(14.dp))

            Text(
                text = resolvedShopTitle.cleanTitle,
                style = MaterialTheme.typography.titleLarge,
                fontWeight = FontWeight.ExtraBold,
                maxLines = 3,
                overflow = TextOverflow.Ellipsis,
                lineHeight = 28.sp,
                letterSpacing = (-0.5).sp,
                color = MaterialTheme.colorScheme.onSurface
            )

            Spacer(modifier = Modifier.height(16.dp))

            if (selectedOption != null) {
                Surface(
                    shape = RoundedCornerShape(6.dp),
                    color = MaterialTheme.colorScheme.primary.copy(alpha = 0.12f),
                    modifier = Modifier.padding(bottom = 6.dp)
                ) {
                    Text(
                        text = "선택: #${selectedOptionIndex + 1} ${cleanOptionTitle(selectedOption.siteName)}",
                        style = MaterialTheme.typography.labelSmall,
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.primary,
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp)
                    )
                }
            }

            val effectivePrice = selectedOption?.price?.takeIf { it >= 0L } ?: deal.price
            val effectiveCurrency = selectedOption?.currency?.takeIf { it.isNotBlank() } ?: deal.currency

            Row(verticalAlignment = Alignment.Bottom) {
                if (deal.discountRate != null && deal.discountRate > 0 && selectedOption == null) {
                    Text(
                        text = "${deal.discountRate}%",
                        style = MaterialTheme.typography.headlineLarge,
                        color = MaterialTheme.colorScheme.error,
                        fontWeight = FontWeight.Black,
                        letterSpacing = (-0.5).sp
                    )
                    Spacer(modifier = Modifier.width(8.dp))
                }

                val priceText = remember(effectivePrice, effectiveCurrency, resolvedShopTitle.cleanTitle, selectedOption, isFreeDeal) {
                    formatDetailPriceText(
                        price = effectivePrice,
                        currency = effectiveCurrency,
                        titleHint = selectedOption?.let { cleanOptionTitle(it.siteName) } ?: resolvedShopTitle.cleanTitle,
                        isFree = isFreeDeal
                    )
                }
                val isUnconfirmedPrice = priceText == "가격 확인"
                val basePriceStyle = if (isUnconfirmedPrice) MaterialTheme.typography.titleLarge else MaterialTheme.typography.headlineLarge
                Text(
                    text = priceText,
                    style = basePriceStyle.copy(
                        fontFeatureSettings = PriceTextStyle.fontFeatureSettings,
                        fontWeight = FontWeight.Black,
                        letterSpacing = (-0.5).sp
                    ),
                    color = if (isUnconfirmedPrice) {
                        semantic.textMuted
                    } else {
                        semantic.priceAccent
                    }
                )

                if (isUnconfirmedPrice) {
                    Spacer(modifier = Modifier.width(6.dp))
                    Icon(
                        imageVector = Icons.Default.Info,
                        contentDescription = null,
                        tint = semantic.textMuted,
                        modifier = Modifier.size(20.dp).padding(bottom = 2.dp)
                    )
                }
            }

            val estimatedForeignKrw = remember(effectivePrice, effectiveCurrency, isClosed, isFreeDeal) {
                if (!isClosed && !isFreeDeal) {
                    estimateKrwEquivalent(effectivePrice, effectiveCurrency)
                } else {
                    null
                }
            }
            if (estimatedForeignKrw != null) {
                Spacer(modifier = Modifier.height(4.dp))
                Text(
                    text = "약 ${formatPrice(estimatedForeignKrw, "KRW")} (참고 환율 기준)",
                    style = MaterialTheme.typography.labelMedium.copy(
                        fontFeatureSettings = PriceTextStyle.fontFeatureSettings,
                        fontWeight = FontWeight.SemiBold
                    ),
                    color = semantic.textMuted
                )
            }

            if (
                !isClosed &&
                !isFreeDeal &&
                effectivePrice > 0 &&
                (effectiveCurrency.isNullOrBlank() || effectiveCurrency.equals("KRW", ignoreCase = true)) &&
                paidShippingFeeKrw > 0
            ) {
                Spacer(modifier = Modifier.height(4.dp))
                Text(
                    text = "배송비 포함 약 ${formatPrice(effectivePrice + paidShippingFeeKrw, "KRW")}",
                    style = MaterialTheme.typography.labelSmall.copy(
                        fontFeatureSettings = PriceTextStyle.fontFeatureSettings,
                        fontWeight = FontWeight.SemiBold
                    ),
                    color = semantic.textMuted
                )
            }

            val selectedOptionTitle = selectedOption?.let { cleanOptionTitle(it.siteName) }.orEmpty()
            val unitFromOption = remember(
                selectedOptionTitle,
                effectivePrice,
                effectiveCurrency,
                deal.category,
                isClosed,
                isFreeDeal
            ) {
                if (!isClosed && !isFreeDeal && selectedOptionTitle.isNotBlank()) {
                    computeUnitPriceBadge(
                        title = selectedOptionTitle,
                        price = effectivePrice,
                        currency = effectiveCurrency,
                        category = deal.category
                    )
                } else {
                    null
                }
            }
            val unitFromDealTitle = remember(
                resolvedShopTitle.cleanTitle,
                effectivePrice,
                deal.price,
                effectiveCurrency,
                deal.category,
                selectedOption,
                selectedOptionTitle,
                unitFromOption,
                isClosed,
                isFreeDeal,
                deal.hasOptions
            ) {
                if (
                    !isClosed &&
                    !isFreeDeal &&
                    unitFromOption == null &&
                    !(deal.hasOptions && selectedOption == null) &&
                    (selectedOption == null ||
                        effectivePrice == deal.price ||
                        Regex("^(?:로켓배송|무료배송|기본|선택\\s*\\d+|옵션\\s*\\d+)$", RegexOption.IGNORE_CASE)
                            .matches(selectedOptionTitle.trim()))
                ) {
                    computeUnitPriceBadge(
                        title = resolvedShopTitle.cleanTitle,
                        price = effectivePrice,
                        currency = effectiveCurrency,
                        category = deal.category
                    )
                } else {
                    null
                }
            }
            val detailUnitPriceBadge = unitFromOption ?: unitFromDealTitle
            val rawDetailPaymentCondBadge = remember(
                deal.title,
                selectedOptionTitle,
                deal.shippingFee,
                isClosed,
                isFreeDeal
            ) {
                if (!isClosed && !isFreeDeal) {
                    val combined = if (selectedOptionTitle.isNotBlank()) "${deal.title} $selectedOptionTitle" else deal.title
                    extractPaymentConditionBadge(combined, deal.shippingFee)
                } else {
                    null
                }
            }
            val rawShippingForDedup = remember(deal.category, deal.shippingFee) {
                if (deal.category in DIGITAL_CATEGORIES) "" else decodeHtmlEntities(deal.shippingFee)
            }
            val detailPaymentCondBadge = if (
                rawDetailPaymentCondBadge != null &&
                !((rawDetailPaymentCondBadge == "와우회원 조건" && rawShippingForDedup.contains("와우")) ||
                    (rawDetailPaymentCondBadge == "네멤 조건" && rawShippingForDedup.contains("네멤")))
            ) {
                rawDetailPaymentCondBadge
            } else {
                null
            }
            if (detailUnitPriceBadge != null || detailPaymentCondBadge != null) {
                Spacer(modifier = Modifier.height(6.dp))
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                    modifier = Modifier.semantics(mergeDescendants = true) {
                        contentDescription = listOfNotNull(
                            detailUnitPriceBadge?.let { "${it.label}, ${it.detail}" },
                            detailPaymentCondBadge
                        ).joinToString(", ")
                    }
                ) {
                    if (detailUnitPriceBadge != null) {
                        Surface(
                            shape = RoundedCornerShape(6.dp),
                            color = semantic.infoContainer,
                            border = BorderStroke(0.5.dp, semantic.info.copy(alpha = 0.35f)),
                            modifier = Modifier.align(Alignment.CenterVertically)
                        ) {
                            Text(
                                text = detailUnitPriceBadge.label,
                                fontSize = 12.sp,
                                lineHeight = 16.sp,
                                fontWeight = FontWeight.Bold,
                                color = semantic.onInfoContainer,
                                style = PriceTextStyle,
                                maxLines = 1,
                                modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp)
                            )
                        }
                        if (detailUnitPriceBadge.detail.isNotBlank()) {
                            Text(
                                text = detailUnitPriceBadge.detail,
                                style = MaterialTheme.typography.labelSmall.copy(
                                    fontFeatureSettings = PriceTextStyle.fontFeatureSettings,
                                    fontWeight = FontWeight.SemiBold
                                ),
                                color = semantic.textMuted,
                                modifier = Modifier.align(Alignment.CenterVertically)
                            )
                        }
                    }
                    if (detailPaymentCondBadge != null) {
                        Surface(
                            shape = RoundedCornerShape(6.dp),
                            color = semantic.warningContainer,
                            border = BorderStroke(0.5.dp, semantic.onWarningContainer.copy(alpha = 0.35f)),
                            modifier = Modifier.align(Alignment.CenterVertically)
                        ) {
                            Text(
                                text = detailPaymentCondBadge,
                                fontSize = 12.sp,
                                lineHeight = 16.sp,
                                fontWeight = FontWeight.Bold,
                                color = semantic.onWarningContainer,
                                maxLines = 1,
                                modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp)
                            )
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.height(10.dp))
            val absoluteTimeText = remember(deal.createdAt) {
                parseBackendTimestampToKst(deal.createdAt)?.format(DETAIL_DATE_FORMATTER).orEmpty()
            }
            val relativeTime = rememberRelativeTime(deal.createdAt)
            val timeDisplayText = remember(relativeTime, absoluteTimeText) {
                when {
                    relativeTime.isNotEmpty() && absoluteTimeText.isNotEmpty() -> "$relativeTime ($absoluteTimeText)"
                    relativeTime.isNotEmpty() -> relativeTime
                    absoluteTimeText.isNotEmpty() -> absoluteTimeText
                    else -> "등록일 정보 없음"
                }
            }

            val dealAgeDays = remember(deal.createdAt) {
                val parsed = parseBackendTimestampToKst(deal.createdAt)
                if (parsed != null) {
                    java.time.Duration.between(
                        parsed,
                        java.time.OffsetDateTime.now(java.time.ZoneId.of("Asia/Seoul"))
                    ).toDays().coerceAtLeast(0L)
                } else {
                    0L
                }
            }
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween,
                modifier = Modifier.fillMaxWidth()
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    modifier = Modifier.weight(1f)
                ) {
                    Text(
                        text = "등록 $timeDisplayText",
                        style = MaterialTheme.typography.bodySmall,
                        color = semantic.textMuted,
                        fontWeight = FontWeight.Medium
                    )

                    Text(
                        text = "•",
                        style = MaterialTheme.typography.bodySmall,
                        color = semantic.textMuted
                    )

                    Text(
                        text = "조회 ${deal.viewCount}회",
                        style = MaterialTheme.typography.bodySmall,
                        color = semantic.textMuted,
                        fontWeight = FontWeight.Medium
                    )
                }

                Surface(
                    shape = RoundedCornerShape(8.dp),
                    color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f),
                    modifier = Modifier.clickable {
                        val clipboard = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as? android.content.ClipboardManager
                        clipboard?.setPrimaryClip(android.content.ClipData.newPlainText("title", resolvedShopTitle.cleanTitle))
                        android.widget.Toast.makeText(context, "상품명을 복사했어요", android.widget.Toast.LENGTH_SHORT).show()
                    }
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(4.dp),
                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                    ) {
                        Icon(
                            imageVector = Icons.Default.ContentCopy,
                            contentDescription = "상품명 복사",
                            tint = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.size(12.dp)
                        )
                        Text(
                            text = "상품명 복사",
                            style = MaterialTheme.typography.labelSmall,
                            fontWeight = FontWeight.SemiBold,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }
                }
            }

            if (!isClosed && dealAgeDays >= 3L) {
                Spacer(modifier = Modifier.height(10.dp))
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = semantic.warningContainer,
                    border = BorderStroke(1.dp, semantic.onWarningContainer.copy(alpha = 0.25f)),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 9.dp)
                    ) {
                        Icon(
                            imageVector = Icons.Default.Info,
                            contentDescription = null,
                            tint = semantic.onWarningContainer,
                            modifier = Modifier.size(16.dp)
                        )
                        Text(
                            text = "등록된 지 ${dealAgeDays}일 지난 핫딜이에요 · 가격과 품절 여부를 꼭 다시 확인해 주세요",
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.SemiBold,
                            color = semantic.onWarningContainer
                        )
                    }
                }
            }

            if (isSearchFallbackActive) {
                Spacer(modifier = Modifier.height(12.dp))
                Surface(
                    shape = RoundedCornerShape(10.dp),
                    color = semantic.warningContainer,
                    border = BorderStroke(1.dp, semantic.onWarningContainer.copy(alpha = 0.25f)),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp)
                    ) {
                        Icon(
                            imageVector = Icons.Default.Info,
                            contentDescription = null,
                            tint = semantic.onWarningContainer,
                            modifier = Modifier.size(16.dp)
                        )
                        Text(
                            text = "직접 링크 미제공 · 쇼핑몰 검색 결과로 이동해요",
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.SemiBold,
                            color = semantic.onWarningContainer
                        )
                    }
                }
            }

            if (summaryPillsContent != null) {
                Spacer(modifier = Modifier.height(14.dp))
                summaryPillsContent()
            }

            val dealLevelSubUrls = remember(deal.id, deal.subUrls, deal.sources, deal.ecommerceUrl) {
                deal.resolvedSubUrls
            }
            if (dealLevelSubUrls.isNotEmpty() && multiOptions.size <= 1) {
                Spacer(modifier = Modifier.height(12.dp))
                androidx.compose.foundation.lazy.LazyRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    items(dealLevelSubUrls.size) { subIdx ->
                        val subUrl = dealLevelSubUrls[subIdx]
                        OutlinedButton(
                            onClick = {
                                onOpenPurchaseUrl(subUrl, deal.price, deal.currency)
                            },
                            modifier = Modifier.heightIn(min = 48.dp),
                            contentPadding = PaddingValues(horizontal = 12.dp, vertical = 0.dp),
                            shape = RoundedCornerShape(8.dp),
                            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant)
                        ) {
                            Text(
                                text = "보조 구매처 ${subIdx + 1}",
                                style = MaterialTheme.typography.labelMedium,
                                fontWeight = FontWeight.SemiBold,
                                color = MaterialTheme.colorScheme.onSurface
                            )
                        }
                    }
                }
            }

            val cleanedBodyText = remember(deal.contentHtml, deal.title) {
                val raw = deal.contentHtml.orEmpty()
                if (raw.isBlank()) ""
                else {
                    val normalizedTitle = deal.title
                        .replace(Regex("\\[[^\\]]*\\]"), "")
                        .lowercase()
                        .replace(Regex("[^0-9a-z가-힣]"), "")
                    val step1 = raw
                        .replace(Regex("<br\\s*/?>", RegexOption.IGNORE_CASE), "\n")
                        .replace(Regex("</(p|div|li|tr|h[1-6])>", RegexOption.IGNORE_CASE), "\n")
                        .replace(Regex("\\(\\s*링크\\s*:\\s*https?://[^)]+\\)", RegexOption.IGNORE_CASE), "")
                        .replace(Regex("\\[첨부된\\s*이미지\\s*링크들\\]\\s*:?[\\s\\S]*$", RegexOption.IGNORE_CASE), "")
                        .replace(Regex("\\[상품이미지\\s*:\\s*https?://[^\\]]+\\]", RegexOption.IGNORE_CASE), "")
                        .replace(Regex("\\[원산지\\s*:\\s*상세설명에\\s*표시\\]", RegexOption.IGNORE_CASE), "")
                        .replace(Regex("링크오류\\s*해결방법\\s*:?\\s*(?:갤럭시\\s*:[^\\n]{0,260})?(?:아이폰\\s*:[^\\n]{0,160}(?:앱\\s*연결|열기))?", RegexOption.IGNORE_CASE), "")
                        .replace(Regex("Your browser does not support the video tag\\.?", RegexOption.IGNORE_CASE), "")
                        .replace(Regex("<[^>]+>"), " ")
                        .replace("&nbsp;", " ")
                        .replace("&amp;", "&")
                        .replace("&lt;", "<")
                        .replace("&gt;", ">")
                        .replace("&quot;", "\"")
                        .replace("&#039;", "'")
                        .replace("&#39;", "'")
                        .replace("\uFFFD", "")
                        .replace("장비구니", "장바구니")
                        .replace(Regex("https?://\\S+"), "")
                        .replace(Regex("\\s+(?=[📱📶💰📦🎁⚠️✅🎟️🔥👉ⒶⒷ①②③④⑤])"), "\n")
                        .replace(Regex("\\s*🔗\\s*"), "\n")
                        .replace(Regex("\\s+(?=(?:[1-9]\\.\\s+[가-힣A-Za-z]))"), "\n\n")
                        .replace(Regex("([^\\n])\\s*(최종가\\s*:\\s*[0-9,]+원)"), "$1\n$2\n")
                    var preLines = step1.lines()
                        .map { it.replace(Regex("\\s+"), " ").trim() }
                        .filter { it.isNotEmpty() }
                    val headWindow = preLines.take(14)
                    if (headWindow.any { it == "상품정보" } && headWindow.any { it == "상품명" || it == "제조사" }) {
                        val contentIdx = preLines.take(20).indexOfFirst {
                            it == "내용" || it.startsWith("내용 ") || it.startsWith("내용:")
                        }
                        if (contentIdx >= 0) {
                            val target = preLines[contentIdx]
                            val rest = if (target == "내용") "" else target.drop(2).trimStart(':', ' ').trim()
                            preLines = buildList {
                                if (rest.isNotEmpty()) add(rest)
                                addAll(preLines.drop(contentIdx + 1))
                            }
                        }
                    }
                    val lines = preLines
                        .map { it.replace(Regex("^(?:보기|바로가기|제품\\s*바로가기|상품\\s*바로가기)\\s*>{1,}\\s*", RegexOption.IGNORE_CASE), "▪ ") }
                        .map { it.replace(Regex("\\s+최근\\s*본\\s*상품\\s*>\\s*$", RegexOption.IGNORE_CASE), "") }
                    val validLines = mutableListOf<String>()
                    var inFxWidget = false
                    for ((idx, ln) in lines.withIndex()) {
                        if (ln.isEmpty() || ln == "▪") continue
                        if (ln.matches(Regex("^(?:송금\\s*\\(전신환\\)|매매기준율|보내실\\s*때|받으실\\s*때|고시회차|통화명)$", RegexOption.IGNORE_CASE))) {
                            inFxWidget = true
                            continue
                        }
                        if (inFxWidget) {
                            if (ln.matches(Regex("^(?:\\d+(?:\\.\\d+)?|USD|EUR|GBP|JPY|CNY)$", RegexOption.IGNORE_CASE))) continue
                            inFxWidget = false
                        }
                        if (ln.matches(Regex("^[\\-=*_~.,:;()\\[\\]/\\\\]+$"))) continue
                        if (ln.matches(Regex("^(?:링크|바로가기|보기)\\s*>{0,}$", RegexOption.IGNORE_CASE))) continue
                        if (ln.matches(Regex("^(?:링크|구매\\s*링크)\\s*>{2,}.*$", RegexOption.IGNORE_CASE))) continue
                        if (ln.matches(Regex("^>{2,}.*$"))) continue
                        if (ln.matches(Regex("^링크오류\\s*(?:해결방법|시)?\\s*:?$", RegexOption.IGNORE_CASE))) continue
                        if (ln.matches(Regex("^(?:갤럭시|아이폰)\\s*:\\s*.*(?:링크\\s*꾹|새로운\\s*탭|앱\\s*연결|알리익스프레스\\s*앱).*$", RegexOption.IGNORE_CASE))) continue
                        if (ln.matches(Regex("^2\\)\\s*알리앱\\s*꾹\\s*눌러서.*$", RegexOption.IGNORE_CASE))) continue
                        if (ln.matches(Regex("^지원되는\\s*링크\\s*열기\\s*비활성화.*$", RegexOption.IGNORE_CASE))) continue
                        if (ln.matches(Regex("^(?:블랙프라이데이\\s*)?기획전\\s*바로가기\\s*$", RegexOption.IGNORE_CASE))) continue
                        if (ln.matches(Regex("^퀘이사존\\s*$"))) continue
                        if (ln.matches(Regex("^카\\s*톡\\s*상\\s*담$"))) continue
                        if (ln.matches(Regex("^상\\s*품\\s*바\\s*로\\s*가\\s*기$"))) continue
                        if (ln.matches(Regex("^-\\s*가격은\\s*쿠폰\\s*적용\\s*전\\s*가격을\\s*적어주세요.*$", RegexOption.IGNORE_CASE))) continue
                        if (ln.contains("게시글 본문은 원본 링크에서 확인") || ln.contains("원본 게시글에서 확인")) continue
                        if (ln.matches(Regex("^출처\\s*:.*$", RegexOption.IGNORE_CASE))) continue
                        if (ln.replace(" ", "") == deal.title.replace(" ", "")) continue
                        if (idx == 0 && normalizedTitle.length >= 6) {
                            val hasEllipsis = ln.trimEnd().endsWith("...") || ln.trimEnd().endsWith("…")
                            val compactLine = ln
                                .replace(Regex("\\[[^\\]]*\\]"), "")
                                .lowercase()
                                .replace(Regex("[^0-9a-z가-힣]"), "")
                            val minPrefixLen = maxOf(10, (normalizedTitle.length * 0.85f).toInt())
                            if (compactLine.isNotEmpty() && (
                                    compactLine == normalizedTitle ||
                                    (compactLine.contains(normalizedTitle) && compactLine.length <= normalizedTitle.length + 12) ||
                                    (hasEllipsis && compactLine.length >= 10 && normalizedTitle.startsWith(compactLine)) ||
                                    (compactLine.length >= minPrefixLen && normalizedTitle.startsWith(compactLine))
                                )
                            ) continue
                        }
                        val cleanLn = ln
                            .replace(Regex(",\\s*,+"), ", ")
                            .replace(Regex("([A-Za-z0-9]{4,})\\s*,\\s*(?=[A-Za-z0-9]{4,})"), "$1, ")
                            .replace(Regex(",\\s*$"), "")
                            .trim()
                        if (cleanLn.isEmpty()) continue
                        val isCodeOnly = cleanLn.matches(Regex("^[A-Z0-9]{4,14}(?:\\s*,\\s*[A-Z0-9]{4,14})*$", RegexOption.IGNORE_CASE)) &&
                            cleanLn.contains(Regex("[A-Za-z]")) && cleanLn.contains(Regex("[0-9]"))
                        if (isCodeOnly && validLines.isNotEmpty()) {
                            val prev = validLines.last()
                            if (prev.contains(Regex("(?:코드|쿠폰|할인)")) || prev.contains(Regex("[A-Z0-9]{4,14}\\)?$", RegexOption.IGNORE_CASE))) {
                                validLines[validLines.lastIndex] = when {
                                    prev.endsWith(")") -> "${prev.dropLast(1)}, $cleanLn)"
                                    prev.endsWith(":") || prev.endsWith(",") -> "$prev $cleanLn"
                                    else -> "$prev ($cleanLn)"
                                }
                                continue
                            }
                        }
                        validLines.add(cleanLn)
                    }
                    val formattedLines = mutableListOf<String>()
                    for (i in validLines.indices) {
                        val ln = validLines[i]
                        formattedLines.add(ln)
                        val isFinal = ln.contains(Regex("^(?:최종가|최종\\s*체감가|최대\\s*혜택가|최대\\s*할인가|합계)(?=\\s|:|$)")) ||
                            ln.contains(Regex("최저가\\s*:\\s*\\$?[0-9,.]+"))
                        if (isFinal && i < validLines.lastIndex) {
                            val next1 = validLines.getOrNull(i + 1).orEmpty()
                            val next2 = validLines.getOrNull(i + 2).orEmpty()
                            val isNext1Payment = next1.contains(Regex("^(?:우리카드|국민카드|결제\\s*할인|카드\\s*할인|※\\s*관세|\\*[0-9]+인치)"))
                            val hasFollowUp = next1.contains(Regex("^(?:최종가|최대\\s*할인가)(?=\\s|:|$)")) ||
                                (isNext1Payment && next2.contains(Regex("^(?:최종가|최대\\s*할인가)(?=\\s|:|$)")))
                            if (!hasFollowUp) {
                                formattedLines.add("────────────────────────")
                            }
                        }
                    }
                    val joined = formattedLines.joinToString("\n").trim()
                    if (joined.length < 4 || joined.replace(" ", "") == deal.title.replace(" ", "")) "" else joined
                }
            }

            val effectiveAiItems = remember(deal.id, deal.aiSummary, deal.aiSummaryItems) {
                resolveEffectiveAiSummaryItems(deal)
            }
            val showStructuredAiSummary = effectiveAiItems.isNotEmpty()
            val isCertifiedHotBadge = deal.isHotAiCertified ||
                (deal.aiSummary?.contains("커뮤니티 인증 핫딜") == true) ||
                (deal.aiSummary?.contains("커뮤니티 인기") == true)

            if (showStructuredAiSummary) {
                Spacer(modifier = Modifier.height(16.dp))
                Surface(
                    color = MaterialTheme.colorScheme.surface,
                    shape = RoundedCornerShape(12.dp),
                    border = BorderStroke(0.75.dp, semantic.cardBorder),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(
                        modifier = Modifier.padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(6.dp)
                            ) {
                                Icon(
                                    imageVector = Icons.Default.AutoAwesome,
                                    contentDescription = null,
                                    tint = MaterialTheme.colorScheme.primary,
                                    modifier = Modifier.size(16.dp)
                                )
                                Text(
                                    text = "AI 구매 요약",
                                    style = MaterialTheme.typography.labelLarge,
                                    fontWeight = FontWeight.Bold,
                                    color = MaterialTheme.colorScheme.onSurface,
                                    modifier = Modifier.semantics { heading() }
                                )
                            }
                            if (isCertifiedHotBadge) {
                                Surface(
                                    shape = RoundedCornerShape(6.dp),
                                    color = MaterialTheme.colorScheme.secondaryContainer
                                ) {
                                    Text(
                                        text = "커뮤니티 인기",
                                        style = MaterialTheme.typography.labelSmall,
                                        fontWeight = FontWeight.SemiBold,
                                        color = MaterialTheme.colorScheme.onSecondaryContainer,
                                        modifier = Modifier.padding(horizontal = 7.dp, vertical = 3.dp)
                                    )
                                }
                            }
                        }
                        HorizontalDivider(thickness = 0.75.dp, color = semantic.cardBorder)
                        effectiveAiItems.forEach { summaryItem ->
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.spacedBy(8.dp),
                                verticalAlignment = Alignment.Top
                            ) {
                                Surface(
                                    shape = RoundedCornerShape(6.dp),
                                    color = MaterialTheme.colorScheme.primary.copy(alpha = 0.1f),
                                    modifier = Modifier.widthIn(min = 58.dp)
                                ) {
                                    Text(
                                        text = summaryItem.k,
                                        style = MaterialTheme.typography.labelSmall,
                                        fontWeight = FontWeight.Bold,
                                        color = MaterialTheme.colorScheme.primary,
                                        textAlign = TextAlign.Center,
                                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp)
                                    )
                                }
                                Text(
                                    text = summaryItem.v,
                                    style = MaterialTheme.typography.bodyMedium,
                                    lineHeight = 20.sp,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    modifier = Modifier.weight(1f)
                                )
                            }
                        }
                    }
                }
            }

            if (cleanedBodyText.isNotEmpty() || promoCodes.isNotEmpty()) {
                val bodyLines = remember(cleanedBodyText) {
                    if (cleanedBodyText.isEmpty()) emptyList() else cleanedBodyText.lines()
                }
                val shouldCollapseBody = (showStructuredAiSummary && (bodyLines.size > 2 || cleanedBodyText.length > 90)) ||
                    (multiOptions.size > 1 && cleanedBodyText.length > 140)
                var isBodyExpanded by remember(deal.id) { mutableStateOf(!shouldCollapseBody) }
                var showAllPromoCodes by remember(deal.id) { mutableStateOf(false) }
                val visiblePromoCodes = if (showAllPromoCodes || promoCodes.size <= 4) promoCodes else promoCodes.take(4)
                val extraPromoCodeCount = (promoCodes.size - 4).coerceAtLeast(0)
                Spacer(modifier = Modifier.height(18.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = if (shouldCollapseBody) "상세 본문 원문" else "상세 내용 및 구매 조건",
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.Bold,
                        color = MaterialTheme.colorScheme.onSurface,
                        modifier = Modifier.semantics { heading() }
                    )
                    if (promoCodes.isNotEmpty()) {
                        Text(
                            text = "코드 터치 시 복사",
                            style = MaterialTheme.typography.labelSmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            fontWeight = FontWeight.Medium
                        )
                    }
                }
                if (promoCodes.isNotEmpty()) {
                    Spacer(modifier = Modifier.height(8.dp))
                    LazyRow(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        items(visiblePromoCodes) { code ->
                            val isCopied = copiedCode == code
                            val chipBg by animateColorAsState(
                                targetValue = if (isCopied) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.4f),
                                label = "promoChipBg"
                            )
                            val chipFg by animateColorAsState(
                                targetValue = if (isCopied) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.primary,
                                label = "promoChipFg"
                            )
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = chipBg,
                                border = BorderStroke(
                                    1.dp,
                                    if (isCopied) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.primary.copy(alpha = 0.35f)
                                ),
                                modifier = Modifier
                                    .heightIn(min = 48.dp)
                                    .clickable {
                                        val clipboard = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as? android.content.ClipboardManager
                                        clipboard?.setPrimaryClip(android.content.ClipData.newPlainText("promo_code", code))
                                        copiedCode = code
                                        android.widget.Toast.makeText(context, "할인코드를 복사했어요 ($code)", android.widget.Toast.LENGTH_SHORT).show()
                                    }
                            ) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(5.dp),
                                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                                ) {
                                    Icon(
                                        imageVector = if (isCopied) Icons.Default.Check else Icons.Default.ContentCopy,
                                        contentDescription = null,
                                        tint = chipFg,
                                        modifier = Modifier.size(13.dp)
                                    )
                                    Text(
                                        text = if (isCopied) "$code 복사됨" else code,
                                        style = MaterialTheme.typography.labelMedium,
                                        fontWeight = FontWeight.Bold,
                                        color = chipFg
                                    )
                                }
                            }
                        }
                        if (extraPromoCodeCount > 0) {
                            item(key = "promo_more_toggle") {
                                Surface(
                                    shape = RoundedCornerShape(8.dp),
                                    color = MaterialTheme.colorScheme.surface,
                                    border = BorderStroke(1.dp, semantic.cardBorder),
                                    modifier = Modifier
                                        .heightIn(min = 48.dp)
                                        .clickable { showAllPromoCodes = !showAllPromoCodes }
                                ) {
                                    Box(
                                        contentAlignment = Alignment.Center,
                                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp)
                                    ) {
                                        Text(
                                            text = if (showAllPromoCodes) "코드 접기" else "+ 나머지 ${extraPromoCodeCount}개 코드",
                                            style = MaterialTheme.typography.labelMedium,
                                            fontWeight = FontWeight.Bold,
                                            color = MaterialTheme.colorScheme.onSurfaceVariant
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
                if (cleanedBodyText.isNotEmpty()) {
                    Spacer(modifier = Modifier.height(8.dp))
                    Card(
                        shape = RoundedCornerShape(14.dp),
                        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.25f)),
                        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.4f)),
                        elevation = CardDefaults.cardElevation(0.dp),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Column(modifier = Modifier.padding(16.dp)) {
                            Text(
                                text = cleanedBodyText,
                                style = MaterialTheme.typography.bodyMedium.copy(
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    lineHeight = 22.sp,
                                    letterSpacing = (-0.1).sp
                                ),
                                maxLines = if (shouldCollapseBody && !isBodyExpanded) 2 else Int.MAX_VALUE,
                                overflow = TextOverflow.Ellipsis
                            )
                            if (shouldCollapseBody) {
                                TextButton(
                                    onClick = { isBodyExpanded = !isBodyExpanded },
                                    modifier = Modifier
                                        .heightIn(min = 48.dp)
                                        .padding(top = 4.dp),
                                    contentPadding = PaddingValues(horizontal = 6.dp, vertical = 4.dp)
                                ) {
                                    Text(
                                        text = if (isBodyExpanded) "원문 접기 ▴" else "원문 전체 보기 ▾",
                                        style = MaterialTheme.typography.labelMedium,
                                        fontWeight = FontWeight.Bold
                                    )
                                }
                            }
                        }
                    }
                }
            }

            if (shouldShowFallbackSummary(cleanedBodyText, effectiveAiItems)) {
                Spacer(modifier = Modifier.height(14.dp))
                val summaryPrice = formatDetailPriceText(
                    price = effectivePrice,
                    currency = effectiveCurrency,
                    titleHint = resolvedShopTitle.cleanTitle,
                    isFree = isFreeDeal
                )
                Surface(
                    shape = RoundedCornerShape(12.dp),
                    color = MaterialTheme.colorScheme.surface,
                    border = BorderStroke(0.75.dp, semantic.cardBorder),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(
                        modifier = Modifier.padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                text = "핵심 3줄 체크",
                                style = MaterialTheme.typography.labelLarge,
                                fontWeight = FontWeight.Bold,
                                color = MaterialTheme.colorScheme.onSurface
                            )
                            Text(
                                text = "구매 조건 요약",
                                style = MaterialTheme.typography.labelSmall,
                                fontWeight = FontWeight.Medium,
                                color = semantic.textMuted
                            )
                        }
                        HorizontalDivider(thickness = 0.75.dp, color = semantic.cardBorder)
                        Text(
                            text = "• 판매처: ${resolvedShopTitle.shopBadge ?: deal.siteName}\n• 혜택가: $summaryPrice${displayShippingInfo?.let { "\n• 배송비: $it" }.orEmpty()}",
                            style = MaterialTheme.typography.bodySmall.copy(lineHeight = 19.sp),
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        if (cleanedBodyText.isBlank()) {
                            Text(
                                text = "본문이 짧거나 이미지 위주예요. 아래 원본 게시글에서 상세 조건을 확인해 보세요.",
                                style = MaterialTheme.typography.bodySmall,
                                color = semantic.textMuted
                            )
                        }
                    }
                }
            }

            if (multiOptions.size > 1) {
                Spacer(modifier = Modifier.height(16.dp))
                Card(
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.35f)),
                    shape = RoundedCornerShape(14.dp),
                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.5f)),
                    elevation = CardDefaults.cardElevation(0.dp),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(
                        modifier = Modifier.padding(14.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp)
                    ) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                text = "옵션 선택 (${multiOptions.size}개)",
                                style = MaterialTheme.typography.titleSmall,
                                fontWeight = FontWeight.Bold,
                                color = MaterialTheme.colorScheme.onSurface
                            )
                            Text(
                                text = "선택 시 가격·시세 반영",
                                style = MaterialTheme.typography.labelSmall,
                                color = LocalInsightDealColors.current.textMuted
                            )
                        }

                        multiOptions.forEachIndexed { index, opt ->
                            val isSelected = selectedOptionIndex == index
                            val optName = cleanOptionTitle(opt.siteName)
                            val optPriceVal = opt.price ?: 0L
                            val optCurrencyVal = opt.currency ?: deal.currency
                            val optPriceText = formatDetailPriceText(
                                price = optPriceVal,
                                currency = optCurrencyVal,
                                titleHint = optName,
                                isFree = isFreeDeal && optPriceVal == 0L
                            )
                            val optTargetUrl = opt.ecommerceUrl?.takeIf { it.isNotBlank() } ?: opt.postUrl
                            val optSubUrls = remember(opt.subUrls, optTargetUrl) {
                                opt.subUrls.orEmpty()
                                    .map { it.trim() }
                                    .filter { it.startsWith("http", ignoreCase = true) && it != optTargetUrl }
                                    .distinct()
                            }

                            Surface(
                                shape = RoundedCornerShape(12.dp),
                                color = if (isSelected) MaterialTheme.colorScheme.primaryContainer.copy(alpha = 0.22f) else MaterialTheme.colorScheme.surface,
                                border = if (isSelected) BorderStroke(1.5.dp, MaterialTheme.colorScheme.primary) else BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.5f)),
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .semantics {
                                        selected = isSelected
                                    }
                                    .clickable {
                                        onSelectOption(index)
                                    }
                            ) {
                                Column(
                                    modifier = Modifier.padding(10.dp),
                                    verticalArrangement = Arrangement.spacedBy(8.dp)
                                ) {
                                    Row(
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(10.dp)
                                    ) {
                                        if (!opt.imageUrl.isNullOrBlank()) {
                                            val primaryOptImg = remember(opt.imageUrl) {
                                                com.ddaeany0919.insightdeal.data.util.ImageUrlResolver.resolve(opt.imageUrl, targetWidth = 120)
                                            }
                                            val fallbackOptImg = remember(opt.imageUrl) {
                                                com.ddaeany0919.insightdeal.data.util.ImageUrlResolver.getFallbackBackendProxyUrl(opt.imageUrl)
                                            }
                                            var activeOptImg by remember(primaryOptImg) { mutableStateOf(primaryOptImg) }

                                            AsyncImage(
                                                model = coil.request.ImageRequest.Builder(context)
                                                    .data(activeOptImg)
                                                    .crossfade(true)
                                                    .build(),
                                                onError = {
                                                    if (
                                                        fallbackOptImg != null &&
                                                        activeOptImg != fallbackOptImg &&
                                                        !activeOptImg.orEmpty().contains("/api/proxy-image", ignoreCase = true)
                                                    ) {
                                                        activeOptImg = fallbackOptImg
                                                    }
                                                },
                                                contentDescription = optName,
                                                modifier = Modifier
                                                    .size(48.dp)
                                                    .clip(RoundedCornerShape(8.dp))
                                                    .background(MaterialTheme.colorScheme.surfaceVariant),
                                                contentScale = ContentScale.Crop
                                            )
                                        } else {
                                            Box(
                                                modifier = Modifier
                                                    .size(48.dp)
                                                    .clip(RoundedCornerShape(8.dp))
                                                    .background(if (isSelected) MaterialTheme.colorScheme.primary.copy(alpha = 0.12f) else MaterialTheme.colorScheme.surfaceVariant),
                                                contentAlignment = Alignment.Center
                                            ) {
                                                Text(
                                                    text = "${index + 1}",
                                                    style = MaterialTheme.typography.titleMedium,
                                                    fontWeight = FontWeight.Bold,
                                                    color = if (isSelected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant
                                                )
                                            }
                                        }

                                        Column(
                                            modifier = Modifier.weight(1f),
                                            verticalArrangement = Arrangement.spacedBy(2.dp)
                                        ) {
                                            Text(
                                                text = optName,
                                                style = MaterialTheme.typography.bodyMedium,
                                                fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Medium,
                                                color = MaterialTheme.colorScheme.onSurface,
                                                maxLines = 2,
                                                overflow = TextOverflow.Ellipsis
                                            )
                                            Row(
                                                verticalAlignment = Alignment.CenterVertically,
                                                horizontalArrangement = Arrangement.spacedBy(6.dp)
                                            ) {
                                                Text(
                                                    text = optPriceText,
                                                    style = MaterialTheme.typography.bodyMedium,
                                                    fontWeight = FontWeight.Bold,
                                                    color = if (isSelected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurfaceVariant
                                                )
                                                if (!opt.code.isNullOrBlank()) {
                                                    val isOptCodeCopied = copiedCode == opt.code
                                                    val chipBg by animateColorAsState(
                                                        targetValue = if (isOptCodeCopied) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.secondaryContainer.copy(alpha = 0.75f),
                                                        label = "optCodeBg"
                                                    )
                                                    val chipFg by animateColorAsState(
                                                        targetValue = if (isOptCodeCopied) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSecondaryContainer,
                                                        label = "optCodeFg"
                                                    )
                                                    Surface(
                                                        shape = RoundedCornerShape(6.dp),
                                                        color = chipBg,
                                                        modifier = Modifier
                                                            .heightIn(min = 48.dp)
                                                            .clickable {
                                                                val clipboard = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as? android.content.ClipboardManager
                                                                clipboard?.setPrimaryClip(android.content.ClipData.newPlainText("promo_code", opt.code))
                                                                copiedCode = opt.code
                                                                android.widget.Toast.makeText(context, "할인코드를 복사했어요 (${opt.code})", android.widget.Toast.LENGTH_SHORT).show()
                                                            }
                                                    ) {
                                                        Row(
                                                            verticalAlignment = Alignment.CenterVertically,
                                                            horizontalArrangement = Arrangement.spacedBy(3.dp),
                                                            modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp)
                                                        ) {
                                                            Icon(
                                                                imageVector = if (isOptCodeCopied) Icons.Default.Check else Icons.Default.ContentCopy,
                                                                contentDescription = null,
                                                                tint = chipFg,
                                                                modifier = Modifier.size(11.dp)
                                                            )
                                                            Text(
                                                                text = if (isOptCodeCopied) "${opt.code} 복사됨" else opt.code,
                                                                style = MaterialTheme.typography.labelSmall,
                                                                fontWeight = FontWeight.SemiBold,
                                                                color = chipFg
                                                            )
                                                        }
                                                    }
                                                }
                                            }
                                        }

                                        Row(
                                            verticalAlignment = Alignment.CenterVertically,
                                            horizontalArrangement = Arrangement.spacedBy(6.dp)
                                        ) {
                                            if (isSelected) {
                                                Icon(
                                                    imageVector = Icons.Default.CheckCircle,
                                                    contentDescription = "선택됨",
                                                    tint = MaterialTheme.colorScheme.primary,
                                                    modifier = Modifier.size(18.dp)
                                                )
                                            }
                                            if (optTargetUrl.isNotBlank()) {
                                                OutlinedButton(
                                                    onClick = {
                                                        val codeToCopy = opt.code?.takeIf { it.isNotBlank() } ?: promoCodes.firstOrNull()
                                                        if (!codeToCopy.isNullOrBlank()) {
                                                            val clipboard = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as? android.content.ClipboardManager
                                                            clipboard?.setPrimaryClip(android.content.ClipData.newPlainText("promo_code", codeToCopy))
                                                            copiedCode = codeToCopy
                                                            android.widget.Toast.makeText(context, "할인코드를 복사했어요 ($codeToCopy)", android.widget.Toast.LENGTH_SHORT).show()
                                                        }
                                                        val finalOptUrl = if (optTargetUrl.startsWith("http", ignoreCase = true)) optTargetUrl else "https://$optTargetUrl"
                                                        onOpenPurchaseUrl(finalOptUrl, optPriceVal, optCurrencyVal)
                                                    },
                                                    modifier = Modifier.heightIn(min = 48.dp),
                                                    contentPadding = PaddingValues(horizontal = 10.dp, vertical = 0.dp),
                                                    shape = RoundedCornerShape(8.dp),
                                                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.6f))
                                                ) {
                                                    Text(
                                                        text = "구매",
                                                        style = MaterialTheme.typography.labelSmall,
                                                        fontWeight = FontWeight.Bold,
                                                        color = MaterialTheme.colorScheme.primary
                                                    )
                                                }
                                            }
                                        }
                                    }

                                    if (optSubUrls.isNotEmpty()) {
                                        LazyRow(
                                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                                            modifier = Modifier.fillMaxWidth()
                                        ) {
                                            items(optSubUrls.size) { subIdx ->
                                                val subUrl = optSubUrls[subIdx]
                                                Surface(
                                                    shape = RoundedCornerShape(6.dp),
                                                    color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.65f),
                                                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.6f)),
                                                    modifier = Modifier
                                                        .heightIn(min = 48.dp)
                                                        .clickable {
                                                            onOpenPurchaseUrl(subUrl, optPriceVal, optCurrencyVal)
                                                        }
                                                ) {
                                                    Box(
                                                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                                                        contentAlignment = Alignment.Center
                                                    ) {
                                                        Text(
                                                            text = "보조 구매처 ${subIdx + 1}",
                                                            style = MaterialTheme.typography.labelSmall,
                                                            fontWeight = FontWeight.Medium,
                                                            color = MaterialTheme.colorScheme.onSurfaceVariant
                                                        )
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}

/**
 * P1-03 전체화면 핀치줌·스와이프 라이트박스 이미지 뷰어 다이얼로그
 * - scale == 1f에서는 HorizontalPager 좌우 스와이프가 정상 작동하며, 확대 시(scale > 1.02f) 팬과 경계 클램핑이 활성화됩니다.
 */
@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun DealImageLightboxDialog(
    images: List<String>,
    initialIndex: Int,
    siteName: String,
    postUrl: String?,
    onDismiss: () -> Unit
) {
    val context = LocalContext.current
    val pagerState = rememberPagerState(initialPage = initialIndex, pageCount = { images.size })
    var currentScale by remember { mutableFloatStateOf(1f) }
    var currentOffset by remember { mutableStateOf(Offset.Zero) }

    LaunchedEffect(pagerState.currentPage) {
        currentScale = 1f
        currentOffset = Offset.Zero
    }

    Dialog(
        onDismissRequest = onDismiss,
        properties = DialogProperties(usePlatformDefaultWidth = false)
    ) {
        Box(
            modifier = Modifier
                .fillMaxSize()
                .background(Color.Black)
        ) {
            HorizontalPager(
                state = pagerState,
                userScrollEnabled = currentScale <= 1.02f,
                modifier = Modifier.fillMaxSize()
            ) { pageIdx ->
                val rawUrl = images[pageIdx]
                val primaryUrl = remember(rawUrl) {
                    com.ddaeany0919.insightdeal.data.util.ImageUrlResolver.resolve(rawUrl, targetWidth = 1200)
                }
                val fallbackUrl = remember(rawUrl) {
                    com.ddaeany0919.insightdeal.data.util.ImageUrlResolver.getFallbackBackendProxyUrl(rawUrl)
                }
                var activeUrl by remember(primaryUrl) { mutableStateOf(primaryUrl) }
                var loadFailed by remember(primaryUrl) { mutableStateOf(false) }
                var containerSize by remember { mutableStateOf(IntSize.Zero) }

                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .onSizeChanged { containerSize = it }
                        .pointerInput(pageIdx) {
                            detectTapGestures(
                                onDoubleTap = {
                                    if (currentScale > 1.02f) {
                                        currentScale = 1f
                                        currentOffset = Offset.Zero
                                    } else {
                                        currentScale = 2.5f
                                        currentOffset = Offset.Zero
                                    }
                                }
                            )
                        }
                        .pointerInput(pageIdx) {
                            awaitEachGesture {
                                awaitFirstDown(requireUnconsumed = false)
                                do {
                                    val event = awaitPointerEvent()
                                    val pressedCount = event.changes.count { it.pressed }
                                    val zoomChange = event.calculateZoom()
                                    val panChange = event.calculatePan()
                                    if (pressedCount >= 2 || currentScale > 1.02f) {
                                        val nextScale = (currentScale * zoomChange).coerceIn(1f, 4f)
                                        val maxX = ((containerSize.width * (nextScale - 1f)) / 2f).coerceAtLeast(0f)
                                        val maxY = ((containerSize.height * (nextScale - 1f)) / 2f).coerceAtLeast(0f)
                                        val nextOffset = if (nextScale <= 1.02f) {
                                            Offset.Zero
                                        } else {
                                            Offset(
                                                x = (currentOffset.x + panChange.x).coerceIn(-maxX, maxX),
                                                y = (currentOffset.y + panChange.y).coerceIn(-maxY, maxY)
                                            )
                                        }
                                        currentScale = nextScale
                                        currentOffset = nextOffset
                                        event.changes.forEach { it.consume() }
                                    }
                                } while (event.changes.any { it.pressed })
                            }
                        },
                    contentAlignment = Alignment.Center
                ) {
                    if (loadFailed || activeUrl.isNullOrBlank()) {
                        BrandPlaceholder(
                            siteName = siteName,
                            modifier = Modifier
                                .fillMaxWidth(0.75f)
                                .heightIn(min = 200.dp, max = 260.dp)
                        )
                    } else {
                        AsyncImage(
                            model = ImageRequest.Builder(context)
                                .data(activeUrl)
                                .setHeader("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36")
                                .setHeader("Referer", postUrl ?: "https://insightdeal.com/")
                                .crossfade(true)
                                .build(),
                            contentDescription = "상품 확대 이미지 ${pageIdx + 1}",
                            onError = {
                                if (
                                    fallbackUrl != null &&
                                    activeUrl != fallbackUrl &&
                                    !activeUrl.orEmpty().contains("/api/proxy-image", ignoreCase = true)
                                ) {
                                    activeUrl = fallbackUrl
                                } else {
                                    loadFailed = true
                                }
                            },
                            contentScale = ContentScale.Fit,
                            modifier = Modifier
                                .fillMaxSize()
                                .graphicsLayer {
                                    scaleX = currentScale
                                    scaleY = currentScale
                                    translationX = currentOffset.x
                                    translationY = currentOffset.y
                                }
                        )
                    }
                }
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .statusBarsPadding()
                    .padding(horizontal = 16.dp, vertical = 12.dp)
                    .align(Alignment.TopCenter),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Surface(
                    shape = RoundedCornerShape(999.dp),
                    color = Color(0xAA111827)
                ) {
                    Text(
                        text = "${pagerState.currentPage + 1} / ${images.size}",
                        color = Color.White,
                        style = MaterialTheme.typography.labelLarge,
                        fontWeight = FontWeight.Bold,
                        modifier = Modifier.padding(horizontal = 12.dp, vertical = 6.dp)
                    )
                }
                IconButton(
                    onClick = onDismiss,
                    modifier = Modifier
                        .sizeIn(minWidth = 48.dp, minHeight = 48.dp)
                        .background(Color(0xAA111827), RoundedCornerShape(999.dp))
                ) {
                    Icon(
                        imageVector = Icons.Default.Close,
                        contentDescription = "이미지 뷰어 닫기",
                        tint = Color.White
                    )
                }
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .navigationBarsPadding()
                    .padding(horizontal = 16.dp, vertical = 16.dp)
                    .align(Alignment.BottomCenter),
                horizontalArrangement = Arrangement.Center,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Surface(
                    shape = RoundedCornerShape(999.dp),
                    color = Color(0xAA111827)
                ) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                        modifier = Modifier.padding(horizontal = 14.dp, vertical = 8.dp)
                    ) {
                        Text(
                            text = "두 손가락 확대 · 더블탭 1x/2.5x",
                            color = Color.White,
                            style = MaterialTheme.typography.labelSmall
                        )
                        if (currentScale > 1.02f) {
                            TextButton(
                                onClick = {
                                    currentScale = 1f
                                    currentOffset = Offset.Zero
                                },
                                modifier = Modifier.heightIn(min = 48.dp)
                            ) {
                                Text("원본 크기", color = Color(0xFF34D399), fontWeight = FontWeight.Bold)
                            }
                        }
                    }
                }
            }
        }
    }
}

/**
 * 비슷한 핫딜 보조 섹션 (백엔드 축소 페이로드 10개 필드만 null-safe 사용, 3대 핵심 뼈대 무침해)
 */
@Composable
private fun SimilarDealsSection(
    similarDeals: List<DealItem>,
    onDealClick: (Int) -> Unit
) {
    val visibleDeals = remember(similarDeals) {
        (similarDeals as List<DealItem?>)
            .filterNotNull()
            .filter { it.id > 0 }
            .distinctBy { it.id }
            .take(4)
    }
    if (visibleDeals.isEmpty()) return

    val semantic = LocalInsightDealColors.current
    val context = LocalContext.current

    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 4.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(
                text = "비슷한 핫딜",
                fontSize = 16.sp,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.semantics { heading() }
            )
            Text(
                text = "같은 카테고리·키워드에서 찾은 관련 특가예요",
                fontSize = 12.sp,
                color = semantic.textMuted
            )
        }

        LazyRow(
            horizontalArrangement = Arrangement.spacedBy(10.dp),
            contentPadding = PaddingValues(vertical = 2.dp)
        ) {
            items(
                items = visibleDeals,
                key = { it.id },
                contentType = { "similar_deal_card" }
            ) { item ->
                val rawTitle = item.title as String? ?: ""
                val safeSiteName = item.siteName as String? ?: ""
                val safeShopName = item.shopName
                val safeCurrency = (item.currency as String?)?.takeIf { it.isNotBlank() } ?: "KRW"
                val resolvedTitle = remember(item.id, rawTitle, safeShopName) {
                    resolveShopBadgeAndCleanTitle(
                        rawTitle = rawTitle,
                        shopName = safeShopName,
                        ecommerceUrl = null
                    )
                }
                val cleanTitle = remember(resolvedTitle.cleanTitle, rawTitle) {
                    resolvedTitle.cleanTitle.ifBlank { decodeHtmlEntities(rawTitle) }
                }
                val badgeText = remember(resolvedTitle.shopBadge, safeSiteName, item.category) {
                    resolvedTitle.shopBadge?.takeIf { it.isNotBlank() }
                        ?: safeSiteName.takeIf { it.isNotBlank() }
                        ?: item.category?.takeIf { it.isNotBlank() }
                        ?: "핫딜"
                }
                val priceText = remember(item.id, item.price, safeCurrency, cleanTitle) {
                    formatPrice(item.price, safeCurrency, cleanTitle)
                }
                val shippingText = remember(item.id, item.shippingFee) {
                    formatDisplayShippingFee(item.shippingFee)
                        ?.takeIf { it != "배송비 확인 필요" }
                }
                val relativeTime = rememberRelativeTime(item.createdAt)
                val rawImageUrl = item.imageUrl?.takeIf { it.isNotBlank() }
                val primaryImageUrl = remember(item.id, rawImageUrl) {
                    com.ddaeany0919.insightdeal.data.util.ImageUrlResolver.resolve(rawImageUrl, targetWidth = 200)
                }
                val fallbackProxyUrl = remember(item.id, rawImageUrl) {
                    com.ddaeany0919.insightdeal.data.util.ImageUrlResolver.getFallbackBackendProxyUrl(rawImageUrl)
                }
                var activeImageUrl by remember(primaryImageUrl) { mutableStateOf(primaryImageUrl) }
                var imageFailed by remember(primaryImageUrl) { mutableStateOf(false) }

                Card(
                    modifier = Modifier
                        .width(172.dp)
                        .heightIn(min = 196.dp)
                        .bounceClick(onClickLabel = "$cleanTitle 상세 보기") {
                            onDealClick(item.id)
                        },
                    shape = RoundedCornerShape(14.dp),
                    border = BorderStroke(1.dp, semantic.cardBorder),
                    elevation = CardDefaults.cardElevation(defaultElevation = 0.dp),
                    colors = CardDefaults.cardColors(
                        containerColor = MaterialTheme.colorScheme.surface,
                        contentColor = MaterialTheme.colorScheme.onSurface
                    )
                ) {
                    Column(modifier = Modifier.fillMaxWidth()) {
                        if (imageFailed || activeImageUrl.isNullOrBlank()) {
                            BrandPlaceholder(
                                siteName = safeSiteName,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .height(94.dp)
                                    .clip(RoundedCornerShape(topStart = 14.dp, topEnd = 14.dp)),
                                textStyle = TextStyle(fontSize = 14.sp, fontWeight = FontWeight.Bold)
                            )
                        } else {
                            AsyncImage(
                                model = ImageRequest.Builder(context)
                                    .data(activeImageUrl)
                                    .setHeader("User-Agent", "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36")
                                    .crossfade(true)
                                    .build(),
                                contentDescription = cleanTitle,
                                contentScale = ContentScale.Crop,
                                onError = {
                                    if (
                                        fallbackProxyUrl != null &&
                                        activeImageUrl != fallbackProxyUrl &&
                                        !activeImageUrl.orEmpty().contains("/api/proxy-image", ignoreCase = true)
                                    ) {
                                        activeImageUrl = fallbackProxyUrl
                                    } else {
                                        imageFailed = true
                                    }
                                },
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .height(94.dp)
                                    .background(MaterialTheme.colorScheme.surfaceVariant)
                                    .clip(RoundedCornerShape(topStart = 14.dp, topEnd = 14.dp))
                            )
                        }

                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(10.dp),
                            verticalArrangement = Arrangement.spacedBy(5.dp)
                        ) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceBetween,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                Surface(
                                    shape = RoundedCornerShape(4.dp),
                                    color = MaterialTheme.colorScheme.secondaryContainer
                                ) {
                                    Text(
                                        text = badgeText,
                                        fontSize = 12.sp,
                                        lineHeight = 16.sp,
                                        fontWeight = FontWeight.SemiBold,
                                        color = MaterialTheme.colorScheme.onSecondaryContainer,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis,
                                        modifier = Modifier.padding(horizontal = 5.dp, vertical = 2.dp)
                                    )
                                }
                                if (relativeTime.isNotEmpty()) {
                                    Text(
                                        text = relativeTime,
                                        fontSize = 12.sp,
                                        lineHeight = 16.sp,
                                        color = semantic.textMuted,
                                        maxLines = 1
                                    )
                                }
                            }

                            Text(
                                text = cleanTitle.ifBlank { "관련 핫딜" },
                                fontSize = 13.sp,
                                fontWeight = FontWeight.SemiBold,
                                lineHeight = 18.sp,
                                color = MaterialTheme.colorScheme.onSurface,
                                maxLines = 2,
                                overflow = TextOverflow.Ellipsis
                            )

                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(4.dp)
                            ) {
                                Text(
                                    text = priceText,
                                    style = PriceTextStyle.copy(
                                        fontSize = 13.5.sp,
                                        lineHeight = 18.sp,
                                        fontWeight = FontWeight.ExtraBold
                                    ),
                                    color = if (item.price > 0L || priceText == "무료") semantic.priceAccent else semantic.textMuted,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis,
                                    modifier = Modifier.weight(1f, fill = false)
                                )
                                if (shippingText != null) {
                                    Text(
                                        text = shippingText,
                                        fontSize = 12.sp,
                                        lineHeight = 16.sp,
                                        color = semantic.textMuted,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis
                                    )
                                }
                            }
                        }
                    }
                }
            }
        }
    }
}
