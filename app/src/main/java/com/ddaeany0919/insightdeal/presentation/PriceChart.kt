package com.ddaeany0919.insightdeal.presentation

import android.graphics.Paint
import android.graphics.RectF
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.clipRect
import androidx.compose.ui.graphics.nativeCanvas
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.ddaeany0919.insightdeal.presentation.theme.LocalInsightDealColors
import com.ddaeany0919.insightdeal.presentation.theme.PriceTextStyle
import java.util.Locale
import kotlin.math.abs
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt

/**
 * 3구간 가격 포지션 게이지 분류
 */
enum class PricePositionZone(val label: String) {
    NEAR_RECORD_LOW("역대가 근접"),
    AVERAGE_HOTDEAL("평균 핫딜가"),
    SLIGHTLY_HIGH("다소 높음")
}

/**
 * 현재가가 기간 내 [minPrice, maxPrice] 범위에서 어느 구간에 속하는지 계산합니다.
 */
fun evaluatePricePositionZone(
    currentPrice: Int,
    minPrice: Int,
    maxPrice: Int
): PricePositionZone {
    if (maxPrice <= minPrice) return PricePositionZone.AVERAGE_HOTDEAL
    val fraction = ((currentPrice - minPrice).toFloat() / (maxPrice - minPrice).toFloat()).coerceIn(0f, 1f)
    return when {
        fraction <= 0.33f -> PricePositionZone.NEAR_RECORD_LOW
        fraction <= 0.67f -> PricePositionZone.AVERAGE_HOTDEAL
        else -> PricePositionZone.SLIGHTLY_HIGH
    }
}

/**
 * Y축 눈금용 간결 가격 포매터 (좁은 폭 / 200% fontScale 시 겹침 방지)
 */
fun formatAxisPriceLabel(
    price: Long,
    currency: String = "KRW",
    compact: Boolean = false
): String {
    if (price <= 0L) return ""
    val normCurr = currency.trim().uppercase(Locale.US)
    if (normCurr.isEmpty() || normCurr == "KRW") {
        if (compact && price >= 100_000L) {
            val man = price / 10_000.0
            return if (price % 10_000L == 0L) {
                "${price / 10_000L}만"
            } else {
                String.format(Locale.US, "%.1f만", man)
            }
        }
        return String.format(Locale.US, "%,d원", price)
    }
    return formatPrice(price, normCurr)
}

/**
 * 이력 포인트의 출처(커뮤니티·쇼핑몰) 라벨을 정제합니다.
 * 백엔드 내부 식별자("community", "naver")는 사용자 노출에서 제외합니다.
 */
fun formatHistoryPointSource(
    siteName: String?,
    shopName: String?,
    platform: String? = null
): String? {
    fun clean(raw: String?): String? {
        val trimmed = raw?.trim().orEmpty()
        if (trimmed.isEmpty()) return null
        if (trimmed.equals("community", ignoreCase = true) || trimmed.equals("naver", ignoreCase = true)) {
            return null
        }
        return trimmed
    }

    val site = clean(siteName)
    val shop = clean(shopName)
    val fallback = clean(platform)

    return when {
        site != null && shop != null && !site.equals(shop, ignoreCase = true) -> "$site · $shop"
        site != null -> site
        shop != null -> shop
        fallback != null -> fallback
        else -> null
    }
}

@Immutable
private data class ChartPointEntry(
    val price: Float,
    val date: String,
    val source: String?
)

/**
 * 3구간 가격 포지션 게이지 (역대가 근접 / 평균 핫딜가 / 다소 높음)
 * - 200% fontScale 환경에서도 텍스트가 겹치거나 잘리지 않도록 적응형 배치 적용
 */
@Composable
fun PricePositionGauge(
    currentPrice: Int,
    minPrice: Int,
    avgPrice: Int,
    maxPrice: Int,
    currency: String = "KRW",
    modifier: Modifier = Modifier
) {
    if (maxPrice <= minPrice || currentPrice <= 0) return

    val semantic = LocalInsightDealColors.current
    val fontScale = LocalDensity.current.fontScale
    val isLargeFont = fontScale >= 1.3f

    val posFraction = remember(currentPrice, minPrice, maxPrice) {
        ((currentPrice - minPrice).toFloat() / (maxPrice - minPrice).toFloat()).coerceIn(0f, 1f)
    }
    val avgFraction = remember(avgPrice, minPrice, maxPrice) {
        ((avgPrice - minPrice).toFloat() / (maxPrice - minPrice).toFloat()).coerceIn(0f, 1f)
    }
    val posPercent = remember(posFraction) { (posFraction * 100f).roundToInt() }
    val zone = remember(currentPrice, minPrice, maxPrice) {
        evaluatePricePositionZone(currentPrice, minPrice, maxPrice)
    }

    val pinColor = when (zone) {
        PricePositionZone.NEAR_RECORD_LOW -> semantic.success
        PricePositionZone.AVERAGE_HOTDEAL -> MaterialTheme.colorScheme.primary
        PricePositionZone.SLIGHTLY_HIGH -> semantic.warning
    }
    val zoneBgColor = when (zone) {
        PricePositionZone.NEAR_RECORD_LOW -> semantic.successContainer
        PricePositionZone.AVERAGE_HOTDEAL -> MaterialTheme.colorScheme.primaryContainer
        PricePositionZone.SLIGHTLY_HIGH -> semantic.warningContainer
    }
    val zoneFgColor = when (zone) {
        PricePositionZone.NEAR_RECORD_LOW -> semantic.onSuccessContainer
        PricePositionZone.AVERAGE_HOTDEAL -> MaterialTheme.colorScheme.onPrimaryContainer
        PricePositionZone.SLIGHTLY_HIGH -> semantic.onWarningContainer
    }

    val statusText = remember(currentPrice, minPrice, posPercent) {
        if (currentPrice <= minPrice) "현재 역대 최저가" else "하위 ${posPercent}% 위치"
    }
    val gaugeA11yDescription = remember(zone, statusText, minPrice, avgPrice, maxPrice, currency) {
        "가격 위치 게이지: ${zone.label}, $statusText. 최저 ${formatPrice(minPrice.toLong(), currency)}, 평균 ${formatPrice(avgPrice.toLong(), currency)}, 최고 ${formatPrice(maxPrice.toLong(), currency)}"
    }

    Surface(
        color = MaterialTheme.colorScheme.surface.copy(alpha = 0.72f),
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.45f)),
        modifier = modifier
            .fillMaxWidth()
            .semantics(mergeDescendants = true) {
                contentDescription = gaugeA11yDescription
            }
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            if (isLargeFont) {
                Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                    Surface(
                        shape = RoundedCornerShape(6.dp),
                        color = zoneBgColor
                    ) {
                        Text(
                            text = zone.label,
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.ExtraBold,
                            color = zoneFgColor,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp)
                        )
                    }
                    Text(
                        text = statusText,
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = FontWeight.Bold,
                        color = pinColor
                    )
                }
            } else {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Surface(
                        shape = RoundedCornerShape(6.dp),
                        color = zoneBgColor
                    ) {
                        Text(
                            text = zone.label,
                            style = MaterialTheme.typography.labelMedium,
                            fontWeight = FontWeight.ExtraBold,
                            color = zoneFgColor,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp)
                        )
                    }
                    Text(
                        text = statusText,
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = FontWeight.ExtraBold,
                        color = pinColor
                    )
                }
            }

            // 3구간 스펙트럼 트랙 + 평균가 눈금 + 현재가 핀
            BoxWithConstraints(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(16.dp),
                contentAlignment = Alignment.CenterStart
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(8.dp)
                        .clip(RoundedCornerShape(999.dp)),
                    horizontalArrangement = Arrangement.spacedBy(2.dp)
                ) {
                    Box(
                        modifier = Modifier
                            .weight(1f)
                            .height(8.dp)
                            .background(
                                if (zone == PricePositionZone.NEAR_RECORD_LOW) {
                                    semantic.success
                                } else {
                                    semantic.success.copy(alpha = 0.45f)
                                }
                            )
                    )
                    Box(
                        modifier = Modifier
                            .weight(1f)
                            .height(8.dp)
                            .background(
                                if (zone == PricePositionZone.AVERAGE_HOTDEAL) {
                                    MaterialTheme.colorScheme.primary
                                } else {
                                    MaterialTheme.colorScheme.primary.copy(alpha = 0.45f)
                                }
                            )
                    )
                    Box(
                        modifier = Modifier
                            .weight(1f)
                            .height(8.dp)
                            .background(
                                if (zone == PricePositionZone.SLIGHTLY_HIGH) {
                                    semantic.warning
                                } else {
                                    semantic.warning.copy(alpha = 0.45f)
                                }
                            )
                    )
                }

                // 평균가 눈금선
                val avgOffsetDp = (maxWidth - 2.dp) * avgFraction
                Box(
                    modifier = Modifier
                        .offset(x = avgOffsetDp)
                        .width(2.dp)
                        .height(12.dp)
                        .background(MaterialTheme.colorScheme.surface)
                )

                // 현재가 마커 핀
                val pinSize = 14.dp
                val pinOffsetDp = (maxWidth - pinSize) * posFraction
                Box(
                    modifier = Modifier
                        .offset(x = pinOffsetDp)
                        .size(pinSize)
                        .clip(CircleShape)
                        .background(pinColor)
                        .border(2.dp, MaterialTheme.colorScheme.surface, CircleShape)
                )
            }

            // 하단 3구간 라벨
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.Top
            ) {
                Text(
                    text = PricePositionZone.NEAR_RECORD_LOW.label,
                    style = MaterialTheme.typography.labelMedium,
                    fontWeight = if (zone == PricePositionZone.NEAR_RECORD_LOW) FontWeight.Bold else FontWeight.Medium,
                    color = if (zone == PricePositionZone.NEAR_RECORD_LOW) semantic.success else semantic.textMuted,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                    textAlign = TextAlign.Start,
                    modifier = Modifier.weight(1f)
                )
                Text(
                    text = PricePositionZone.AVERAGE_HOTDEAL.label,
                    style = MaterialTheme.typography.labelMedium,
                    fontWeight = if (zone == PricePositionZone.AVERAGE_HOTDEAL) FontWeight.Bold else FontWeight.Medium,
                    color = if (zone == PricePositionZone.AVERAGE_HOTDEAL) MaterialTheme.colorScheme.primary else semantic.textMuted,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                    textAlign = TextAlign.Center,
                    modifier = Modifier.weight(1f)
                )
                Text(
                    text = PricePositionZone.SLIGHTLY_HIGH.label,
                    style = MaterialTheme.typography.labelMedium,
                    fontWeight = if (zone == PricePositionZone.SLIGHTLY_HIGH) FontWeight.Bold else FontWeight.Medium,
                    color = if (zone == PricePositionZone.SLIGHTLY_HIGH) semantic.warning else semantic.textMuted,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                    textAlign = TextAlign.End,
                    modifier = Modifier.weight(1f)
                )
            }
        }
    }
}

/**
 * 핫구사(Hotgusa) 스타일 고명확도 가격 변동 차트 (PriceChart)
 * - Y축 가격 눈금(최고가 / 평균가 / 최저가) 겹침 방지 + 200% fontScale 안전 렌더링
 * - 최저가 / 최고가 / 최신 포인트 마커 강조
 * - 탭/드래그 시 해당 포인트의 날짜·가격·평균 대비 증감·출처(siteName/shopName) 툴팁 카드 표시
 * - [jetpack-compose-performance] Paint 및 Path 객체 remember 캐싱으로 60fps 드로잉 보장
 */
@Composable
fun PriceChart(
    prices: List<Float>,
    dates: List<String>,
    modifier: Modifier = Modifier,
    currency: String = "KRW",
    sources: List<String?> = emptyList()
) {
    val entries = remember(prices, dates, sources) {
        prices.mapIndexedNotNull { idx, p ->
            if (p.isFinite() && p > 0f) {
                ChartPointEntry(
                    price = p,
                    date = dates.getOrNull(idx).orEmpty(),
                    source = sources.getOrNull(idx)?.trim()?.takeIf { it.isNotEmpty() }
                )
            } else {
                null
            }
        }
    }
    val safePrices = remember(entries) { entries.map { it.price } }
    val safeDates = remember(entries) { entries.map { it.date } }

    if (entries.size < 2) return

    var selectedIndex by remember(entries) { mutableStateOf<Int?>(null) }

    val maxPrice = remember(safePrices) { safePrices.maxOrNull() ?: 0f }
    val minPrice = remember(safePrices) { safePrices.minOrNull() ?: 0f }
    val avgPrice = remember(safePrices) { if (safePrices.isNotEmpty()) safePrices.average().toFloat() else 0f }
    val minIndex = remember(safePrices, minPrice) { safePrices.indexOfLast { it == minPrice }.coerceAtLeast(0) }
    val maxIndex = remember(safePrices, maxPrice) { safePrices.indexOfFirst { it == maxPrice }.coerceAtLeast(0) }
    val hasVariance = maxPrice > minPrice

    val range = remember(maxPrice, minPrice) {
        if (maxPrice - minPrice == 0f) max(1f, maxPrice * 0.12f) else maxPrice - minPrice
    }
    val padding = remember(range) { range * 0.28f }

    val chartMax = maxPrice + padding
    val chartMin = max(0f, minPrice - padding)

    val semantic = LocalInsightDealColors.current
    val primaryColor = MaterialTheme.colorScheme.primary
    val surfaceColor = MaterialTheme.colorScheme.surface
    val onSurfaceColor = MaterialTheme.colorScheme.onSurfaceVariant
    val dividerColor = MaterialTheme.colorScheme.outlineVariant
    val lowBadgeColor = semantic.success
    val lowPillBgColor = semantic.successContainer
    val lowPillFgColor = semantic.onSuccessContainer
    val highBadgeColor = semantic.warning
    val highPillBgColor = semantic.warningContainer
    val highPillFgColor = semantic.onWarningContainer

    val gradientBrush = remember(primaryColor) {
        Brush.verticalGradient(
            colors = listOf(primaryColor.copy(alpha = 0.32f), Color.Transparent)
        )
    }

    val dashEffect = remember { PathEffect.dashPathEffect(floatArrayOf(10f, 8f), 0f) }
    val linePath = remember { Path() }
    val fillPath = remember { Path() }

    val density = LocalDensity.current
    val safeCanvasScale = density.fontScale.coerceIn(1f, 1.25f)

    val yAxisPaint = remember(onSurfaceColor, density, safeCanvasScale) {
        Paint().apply {
            color = onSurfaceColor.toArgb()
            textSize = with(density) { (10.5f * safeCanvasScale).dp.toPx() }
            isAntiAlias = true
            textAlign = Paint.Align.RIGHT
        }
    }
    val axisPaint = remember(onSurfaceColor, density, safeCanvasScale) {
        Paint().apply {
            color = onSurfaceColor.toArgb()
            textSize = with(density) { (10.5f * safeCanvasScale).dp.toPx() }
            isAntiAlias = true
            textAlign = Paint.Align.CENTER
        }
    }
    val badgePaint = remember(density, safeCanvasScale) {
        Paint().apply {
            textSize = with(density) { (10f * safeCanvasScale).dp.toPx() }
            isAntiAlias = true
            textAlign = Paint.Align.CENTER
            isFakeBoldText = true
        }
    }
    val pillBgPaint = remember {
        Paint().apply {
            isAntiAlias = true
            style = Paint.Style.FILL
        }
    }
    val pillRect = remember { RectF() }

    // 진입 시 애니메이션 그리기
    val lineProgress = remember { Animatable(0f) }
    LaunchedEffect(safePrices) {
        lineProgress.snapTo(0f)
        lineProgress.animateTo(1f, animationSpec = tween(750))
    }

    val yAxisRawMaxLabel = remember(maxPrice, currency) { formatAxisPriceLabel(maxPrice.toLong(), currency, compact = false) }
    val yAxisRawAvgLabel = remember(avgPrice, currency) { formatAxisPriceLabel(avgPrice.toLong(), currency, compact = false) }
    val yAxisRawMinLabel = remember(minPrice, currency) { formatAxisPriceLabel(minPrice.toLong(), currency, compact = false) }
    val yAxisCompactMaxLabel = remember(maxPrice, currency) { formatAxisPriceLabel(maxPrice.toLong(), currency, compact = true) }
    val yAxisCompactAvgLabel = remember(avgPrice, currency) { formatAxisPriceLabel(avgPrice.toLong(), currency, compact = true) }
    val yAxisCompactMinLabel = remember(minPrice, currency) { formatAxisPriceLabel(minPrice.toLong(), currency, compact = true) }

    val plotBoundsRef = remember { floatArrayOf(0f, 1f) }

    Box(modifier = modifier) {
        Canvas(
            modifier = Modifier
                .fillMaxSize()
                .pointerInput(entries) {
                    val touchSlopPx = viewConfiguration.touchSlop
                    awaitPointerEventScope {
                        var activeDownPos: Offset? = null
                        var isHorizontalDrag = false
                        var isVerticalScroll = false
                        while (true) {
                            val event = awaitPointerEvent(PointerEventPass.Initial)
                            val change = event.changes.firstOrNull() ?: continue
                            val plotLeft = plotBoundsRef[0]
                            val plotRight = plotBoundsRef[1]
                            val plotWidth = (plotRight - plotLeft).coerceAtLeast(1f)

                            fun resolveIndex(xPos: Float): Int {
                                val normalizedX = (xPos - plotLeft).coerceIn(0f, plotWidth)
                                val step = plotWidth / max(1, entries.size - 1)
                                return ((normalizedX + step / 2f) / step)
                                    .toInt()
                                    .coerceIn(0, entries.lastIndex)
                            }

                            if (change.pressed) {
                                if (activeDownPos == null) {
                                    activeDownPos = change.position
                                    isHorizontalDrag = false
                                    isVerticalScroll = false
                                } else if (!isVerticalScroll) {
                                    val dx = abs(change.position.x - activeDownPos.x)
                                    val dy = abs(change.position.y - activeDownPos.y)
                                    if (dy > touchSlopPx && dy > dx * 1.25f) {
                                        isVerticalScroll = true
                                    } else if (dx > touchSlopPx) {
                                        isHorizontalDrag = true
                                        selectedIndex = resolveIndex(change.position.x)
                                    }
                                }
                            } else {
                                if (activeDownPos != null && !isVerticalScroll && !isHorizontalDrag) {
                                    val tappedIdx = resolveIndex(change.position.x)
                                    selectedIndex = if (selectedIndex == tappedIdx) null else tappedIdx
                                }
                                activeDownPos = null
                                isHorizontalDrag = false
                                isVerticalScroll = false
                            }
                        }
                    }
                }
        ) {
            val width = size.width
            val bottomLabelSpace = 24.dp.toPx()
            val topPadding = 14.dp.toPx()
            val plotBottom = (size.height - bottomLabelSpace).coerceAtLeast(topPadding + 24.dp.toPx())
            val plotHeight = (plotBottom - topPadding).coerceAtLeast(1f)

            // Y축 눈금 폭 측정 (좁은 화면·큰 글씨에서는 compact 라벨 자동 전환)
            val rawMaxWidth = max(
                yAxisPaint.measureText(yAxisRawMaxLabel),
                max(yAxisPaint.measureText(yAxisRawAvgLabel), yAxisPaint.measureText(yAxisRawMinLabel))
            )
            val useCompactAxis = rawMaxWidth > width * 0.27f
            val maxTickText = if (useCompactAxis) yAxisCompactMaxLabel else yAxisRawMaxLabel
            val avgTickText = if (useCompactAxis) yAxisCompactAvgLabel else yAxisRawAvgLabel
            val minTickText = if (useCompactAxis) yAxisCompactMinLabel else yAxisRawMinLabel

            val measuredTickWidth = max(
                yAxisPaint.measureText(maxTickText),
                max(yAxisPaint.measureText(avgTickText), yAxisPaint.measureText(minTickText))
            )
            val plotLeft = (measuredTickWidth + 10.dp.toPx()).coerceIn(44.dp.toPx(), width * 0.34f)
            val plotRight = (width - 10.dp.toPx()).coerceAtLeast(plotLeft + 24.dp.toPx())
            val plotWidth = (plotRight - plotLeft).coerceAtLeast(1f)
            plotBoundsRef[0] = plotLeft
            plotBoundsRef[1] = plotRight

            val xStep = if (safePrices.size > 1) plotWidth / (safePrices.size - 1) else plotWidth
            val yRange = (chartMax - chartMin).coerceAtLeast(0.001f)
            fun yForPrice(price: Float): Float =
                plotBottom - ((price - chartMin) / yRange) * plotHeight

            linePath.reset()
            fillPath.reset()
            val points = ArrayList<Offset>(safePrices.size)

            safePrices.forEachIndexed { i, price ->
                val x = plotLeft + i * xStep
                val y = yForPrice(price)
                points.add(Offset(x, y))

                if (i == 0) {
                    linePath.moveTo(x, y)
                    fillPath.moveTo(x, plotBottom)
                    fillPath.lineTo(x, y)
                } else {
                    val prev = points[i - 1]
                    if (safePrices.size < 5) {
                        linePath.lineTo(x, y)
                        fillPath.lineTo(x, y)
                    } else {
                        val controlX = (prev.x + x) / 2f
                        linePath.cubicTo(controlX, prev.y, controlX, y, x, y)
                        fillPath.cubicTo(controlX, prev.y, controlX, y, x, y)
                    }
                }
            }

            // 1. Y축 구분선 및 눈금(최고가 / 평균가 / 최저가) — 픽셀 간격 검사로 겹침 원천 차단
            fun safeCoerceIn(value: Float, low: Float, high: Float): Float =
                if (low <= high) value.coerceIn(low, high) else (low + high) / 2f

            val tickBaselineOffset = yAxisPaint.textSize * 0.34f
            val minTickGapPx = yAxisPaint.textSize * 1.45f
            val tickRightX = plotLeft - 6.dp.toPx()

            drawLine(
                color = dividerColor.copy(alpha = 0.5f),
                start = Offset(plotLeft, topPadding),
                end = Offset(plotLeft, plotBottom),
                strokeWidth = 1.dp.toPx()
            )
            drawLine(
                color = dividerColor.copy(alpha = 0.5f),
                start = Offset(plotLeft, plotBottom),
                end = Offset(plotRight, plotBottom),
                strokeWidth = 1.dp.toPx()
            )

            val avgY = yForPrice(avgPrice)
            if (hasVariance) {
                val maxY = yForPrice(maxPrice)
                val minY = yForPrice(minPrice)

                // 최고가/최저가 수평 가이드선
                drawLine(
                    color = dividerColor.copy(alpha = 0.32f),
                    start = Offset(plotLeft, maxY),
                    end = Offset(plotRight, maxY),
                    strokeWidth = 0.8.dp.toPx()
                )
                drawLine(
                    color = dividerColor.copy(alpha = 0.32f),
                    start = Offset(plotLeft, minY),
                    end = Offset(plotRight, minY),
                    strokeWidth = 0.8.dp.toPx()
                )
                // 평균가 수평 점선 기준선
                drawLine(
                    color = onSurfaceColor.copy(alpha = 0.34f),
                    start = Offset(plotLeft, avgY),
                    end = Offset(plotRight, avgY),
                    strokeWidth = 1.2.dp.toPx(),
                    pathEffect = dashEffect
                )

                // 최고가 Y축 눈금
                val maxLabelY = safeCoerceIn(maxY + tickBaselineOffset, topPadding + tickBaselineOffset, plotBottom - 4.dp.toPx())
                yAxisPaint.color = highBadgeColor.toArgb()
                yAxisPaint.isFakeBoldText = true
                drawContext.canvas.nativeCanvas.drawText(maxTickText, tickRightX, maxLabelY, yAxisPaint)

                // 최저가 Y축 눈금
                val minLabelY = safeCoerceIn(minY + tickBaselineOffset, min(maxLabelY + minTickGapPx, plotBottom), plotBottom)
                yAxisPaint.color = lowBadgeColor.toArgb()
                yAxisPaint.isFakeBoldText = true
                drawContext.canvas.nativeCanvas.drawText(minTickText, tickRightX, minLabelY, yAxisPaint)

                // 평균가 Y축 눈금 (최고·최저 눈금과 충분한 간격이 확보될 때만 표시)
                val avgLabelY = avgY + tickBaselineOffset
                if (abs(avgLabelY - maxLabelY) >= minTickGapPx && abs(avgLabelY - minLabelY) >= minTickGapPx) {
                    yAxisPaint.color = onSurfaceColor.toArgb()
                    yAxisPaint.isFakeBoldText = false
                    drawContext.canvas.nativeCanvas.drawText(avgTickText, tickRightX, avgLabelY, yAxisPaint)
                }
            } else {
                // 수평선(동일가)일 때는 중앙 기준 눈금 1개만 정직하게 표시
                drawLine(
                    color = onSurfaceColor.copy(alpha = 0.30f),
                    start = Offset(plotLeft, avgY),
                    end = Offset(plotRight, avgY),
                    strokeWidth = 1.2.dp.toPx(),
                    pathEffect = dashEffect
                )
                yAxisPaint.color = onSurfaceColor.toArgb()
                yAxisPaint.isFakeBoldText = true
                drawContext.canvas.nativeCanvas.drawText(
                    avgTickText,
                    tickRightX,
                    safeCoerceIn(avgY + tickBaselineOffset, topPadding + tickBaselineOffset, plotBottom),
                    yAxisPaint
                )
            }

            // 2. 메인 곡선 & 그라데이션 렌더링
            clipRect(left = plotLeft, right = plotLeft + plotWidth * lineProgress.value) {
                fillPath.lineTo(plotRight, plotBottom)
                fillPath.close()

                drawPath(path = fillPath, brush = gradientBrush)

                drawPath(
                    path = linePath,
                    color = primaryColor,
                    style = Stroke(
                        width = 3.dp.toPx(),
                        cap = StrokeCap.Round,
                        join = StrokeJoin.Round
                    )
                )
            }

            // 3. 데이터 포인트 마커 강조 (최저가/최고가/최신 포인트 강조)
            if (safePrices.size <= 24 && lineProgress.value > 0.82f) {
                points.forEachIndexed { idx, pt ->
                    val isMin = hasVariance && idx == minIndex
                    val isMax = hasVariance && idx == maxIndex && maxIndex != minIndex
                    val isLatest = idx == points.lastIndex
                    val dotColor = when {
                        isMin -> lowBadgeColor
                        isMax -> highBadgeColor
                        else -> primaryColor
                    }
                    if (isMin || isMax || isLatest) {
                        drawCircle(
                            color = dotColor.copy(alpha = 0.22f),
                            radius = 8.5.dp.toPx(),
                            center = pt
                        )
                    }
                    val outerR = if (isMin || isMax || isLatest) 5.dp.toPx() else 3.6.dp.toPx()
                    val innerR = if (isMin || isMax || isLatest) 2.3.dp.toPx() else 1.7.dp.toPx()
                    drawCircle(color = dotColor, radius = outerR, center = pt)
                    drawCircle(color = surfaceColor, radius = innerR, center = pt)
                }
            }

            // 4. X축 날짜 라벨 렌더링 (겹침 및 동일 날짜 중복 방지)
            val indicesToDraw = mutableListOf<Int>()
            val drawnDates = mutableSetOf<String>()
            if (safeDates.isNotEmpty()) {
                val lastLabel = safeDates.last()
                indicesToDraw.add(safeDates.lastIndex)
                if (lastLabel.isNotBlank()) drawnDates.add(lastLabel)
                var lastAddedLeftEdge = plotRight - axisPaint.measureText(lastLabel)

                for (i in safeDates.lastIndex - 1 downTo 0) {
                    val safeDate = safeDates[i]
                    if (safeDate.isBlank() || safeDate in drawnDates) continue
                    val x = plotLeft + i * xStep
                    val textWidth = axisPaint.measureText(safeDate)
                    val safeX = safeCoerceIn(x, plotLeft + textWidth / 2f, plotRight - textWidth / 2f)
                    val rightEdge = safeX + textWidth / 2f

                    if (rightEdge + 18.dp.toPx() < lastAddedLeftEdge) {
                        indicesToDraw.add(i)
                        drawnDates.add(safeDate)
                        lastAddedLeftEdge = safeX - textWidth / 2f
                    }
                }
            }
            indicesToDraw.reverse()

            indicesToDraw.forEach { i ->
                val safeDate = safeDates[i]
                val x = plotLeft + i * xStep
                val textWidth = axisPaint.measureText(safeDate)
                val safeX = safeCoerceIn(x, plotLeft + textWidth / 2f, plotRight - textWidth / 2f)
                drawContext.canvas.nativeCanvas.drawText(
                    safeDate,
                    safeX,
                    size.height - 4.dp.toPx(),
                    axisPaint
                )
            }

            // 5. 미선택 상태: 최저가 / 최고가 콜아웃 배지 (변동폭이 있을 때만 표시)
            if (selectedIndex == null && hasVariance && lineProgress.value > 0.9f && points.isNotEmpty()) {
                val minPt = points[minIndex]
                val minLabel = "최저 ${formatAxisPriceLabel(minPrice.toLong(), currency, compact = useCompactAxis)}"
                val minTextW = badgePaint.measureText(minLabel)
                val minX = safeCoerceIn(minPt.x, plotLeft + minTextW / 2f + 6.dp.toPx(), plotRight - minTextW / 2f - 6.dp.toPx())
                val minY = min(plotBottom - 8.dp.toPx(), minPt.y + 18.dp.toPx())

                pillBgPaint.color = lowPillBgColor.toArgb()
                pillRect.set(
                    minX - minTextW / 2f - 5.dp.toPx(),
                    minY - 11.dp.toPx(),
                    minX + minTextW / 2f + 5.dp.toPx(),
                    minY + 3.dp.toPx()
                )
                drawContext.canvas.nativeCanvas.drawRoundRect(pillRect, 5.dp.toPx(), 5.dp.toPx(), pillBgPaint)
                badgePaint.color = lowPillFgColor.toArgb()
                drawContext.canvas.nativeCanvas.drawText(minLabel, minX, minY, badgePaint)

                if (maxIndex != minIndex) {
                    val maxPt = points[maxIndex]
                    val maxLabel = "최고 ${formatAxisPriceLabel(maxPrice.toLong(), currency, compact = useCompactAxis)}"
                    val maxTextW = badgePaint.measureText(maxLabel)
                    val maxX = safeCoerceIn(maxPt.x, plotLeft + maxTextW / 2f + 6.dp.toPx(), plotRight - maxTextW / 2f - 6.dp.toPx())
                    val maxY = max(topPadding + 10.dp.toPx(), maxPt.y - 10.dp.toPx())

                    pillBgPaint.color = highPillBgColor.toArgb()
                    pillRect.set(
                        maxX - maxTextW / 2f - 5.dp.toPx(),
                        maxY - 11.dp.toPx(),
                        maxX + maxTextW / 2f + 5.dp.toPx(),
                        maxY + 3.dp.toPx()
                    )
                    drawContext.canvas.nativeCanvas.drawRoundRect(pillRect, 5.dp.toPx(), 5.dp.toPx(), pillBgPaint)
                    badgePaint.color = highPillFgColor.toArgb()
                    drawContext.canvas.nativeCanvas.drawText(maxLabel, maxX, maxY, badgePaint)
                }
            }

            // 6. 선택된 포인트 강조 (수직 점선 가이드 + 확대 마커)
            selectedIndex?.takeIf { it in points.indices }?.let { index ->
                val point = points[index]
                drawLine(
                    color = primaryColor.copy(alpha = 0.55f),
                    start = Offset(point.x, topPadding),
                    end = Offset(point.x, plotBottom),
                    strokeWidth = 1.5.dp.toPx(),
                    pathEffect = dashEffect
                )
                drawCircle(color = primaryColor.copy(alpha = 0.24f), radius = 11.dp.toPx(), center = point)
                drawCircle(color = primaryColor, radius = 6.5.dp.toPx(), center = point)
                drawCircle(color = surfaceColor, radius = 3.dp.toPx(), center = point)
            }
        }

        // 7. 탭/선택 포인트 Compose 툴팁 카드 (날짜·가격·평균 대비·출처 siteName/shopName 표시, 200% fontScale 안전)
        selectedIndex?.takeIf { it in entries.indices }?.let { idx ->
            val selectedEntry = entries[idx]
            val diffPct = if (avgPrice > 0f) {
                (((selectedEntry.price - avgPrice) / avgPrice) * 100f).roundToInt()
            } else {
                0
            }
            val diffText = when {
                !hasVariance -> "동일가"
                diffPct < 0 -> "평균 ${diffPct}%"
                diffPct > 0 -> "평균 +${diffPct}%"
                else -> "평균가"
            }
            val diffColor = when {
                diffPct < 0 -> semantic.success
                diffPct > 0 -> semantic.warning
                else -> semantic.textMuted
            }

            Surface(
                shape = RoundedCornerShape(10.dp),
                color = MaterialTheme.colorScheme.surface.copy(alpha = 0.96f),
                border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.45f)),
                shadowElevation = 3.dp,
                modifier = Modifier
                    .align(Alignment.TopEnd)
                    .padding(top = 2.dp, end = 4.dp)
                    .clickable { selectedIndex = null }
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(6.dp)
                        ) {
                            Text(
                                text = formatPrice(selectedEntry.price.toLong(), currency),
                                style = MaterialTheme.typography.labelLarge.copy(
                                    fontFeatureSettings = PriceTextStyle.fontFeatureSettings,
                                    fontWeight = FontWeight.ExtraBold
                                ),
                                color = MaterialTheme.colorScheme.onSurface,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                            Text(
                                text = diffText,
                                style = MaterialTheme.typography.labelMedium,
                                fontWeight = FontWeight.Bold,
                                color = diffColor,
                                maxLines = 1
                            )
                        }
                        val metaLine = buildString {
                            if (selectedEntry.date.isNotBlank()) append(selectedEntry.date)
                            if (!selectedEntry.source.isNullOrBlank()) {
                                if (isNotEmpty()) append(" · ")
                                append(selectedEntry.source)
                            }
                        }
                        if (metaLine.isNotEmpty()) {
                            Text(
                                text = metaLine,
                                style = MaterialTheme.typography.labelMedium,
                                color = semantic.textMuted,
                                maxLines = 1,
                                overflow = TextOverflow.Ellipsis
                            )
                        }
                    }
                    Icon(
                        imageVector = Icons.Default.Close,
                        contentDescription = "툴팁 닫기",
                        tint = semantic.textMuted,
                        modifier = Modifier.size(16.dp)
                    )
                }
            }
        }
    }
}
