package com.ddaeany0919.insightdeal

import com.ddaeany0919.insightdeal.data.ApiPricePoint
import com.ddaeany0919.insightdeal.data.HistoryState
import com.ddaeany0919.insightdeal.data.PriceHistoryApi
import com.ddaeany0919.insightdeal.data.PriceHistoryDealSearchResponse
import com.ddaeany0919.insightdeal.data.PriceHistoryMatchedDeal
import com.ddaeany0919.insightdeal.data.PriceHistoryRepository
import com.ddaeany0919.insightdeal.models.PriceHistoryPoint
import com.ddaeany0919.insightdeal.presentation.DETAIL_CURRENCY_KRW_RATES
import com.ddaeany0919.insightdeal.presentation.DealDetailViewModel
import com.ddaeany0919.insightdeal.presentation.PERIOD_OPTIONS
import com.ddaeany0919.insightdeal.presentation.PricePositionZone
import com.ddaeany0919.insightdeal.presentation.buildMultiPointSummaryLine
import com.ddaeany0919.insightdeal.presentation.buildTwoPointDeltaHeadline
import com.ddaeany0919.insightdeal.presentation.estimateKrwEquivalent
import com.ddaeany0919.insightdeal.presentation.evaluatePricePositionZone
import com.ddaeany0919.insightdeal.presentation.formatAxisPriceLabel
import com.ddaeany0919.insightdeal.presentation.formatCurrencyUnitLabel
import com.ddaeany0919.insightdeal.presentation.formatHistoryPointSource
import com.ddaeany0919.insightdeal.presentation.formatPriceDeltaAmount
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.runBlocking
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import retrofit2.Response
import java.io.File

/**
 * 안드로이드 가격 추이 UX 고도화 · GBP 환산 · 6종 기간 · isRecordLow 수평선/1건 방어 · PriceHistoryRepository 404 해소 단위 테스트
 */
class InsightDealPriceHistoryUxUnitTest {

    private fun resolveAppJavaRoot(): File {
        return listOf(File("src/main/java"), File("app/src/main/java"))
            .firstOrNull { it.exists() }
            ?: error("app/src/main/java 경로를 찾을 수 없습니다.")
    }

    @Test
    fun computeIsRecordLow_blocksSinglePointAndFlatline_andAllowsTrueLow() {
        // 빈 이력 · 0원 현재가 차단
        assertFalse(DealDetailViewModel.computeIsRecordLow(15000L, emptyList()))
        assertFalse(
            DealDetailViewModel.computeIsRecordLow(
                0L,
                listOf(
                    PriceHistoryPoint(date = "11.18", price = 15000),
                    PriceHistoryPoint(date = "11.19", price = 12000)
                )
            )
        )

        // 1건 단건은 절대 역대 최저가(true)로 판정하면 안 됨
        assertFalse(
            DealDetailViewModel.computeIsRecordLow(
                15000L,
                listOf(PriceHistoryPoint(date = "11.19", price = 15000))
            )
        )
        // 0원 더미 + 유효 1건도 유효 표본 1건이므로 차단
        assertFalse(
            DealDetailViewModel.computeIsRecordLow(
                15000L,
                listOf(
                    PriceHistoryPoint(date = "11.18", price = 0),
                    PriceHistoryPoint(date = "11.19", price = 15000)
                )
            )
        )

        // min == max 수평선(2건 / 3건 모두 동일가)은 절대 역대 최저가(true)가 되면 안 됨
        assertFalse(
            DealDetailViewModel.computeIsRecordLow(
                25000L,
                listOf(
                    PriceHistoryPoint(date = "11.18", price = 25000),
                    PriceHistoryPoint(date = "11.19", price = 25000)
                )
            )
        )
        assertFalse(
            DealDetailViewModel.computeIsRecordLow(
                24000L,
                listOf(
                    PriceHistoryPoint(date = "11.17", price = 25000),
                    PriceHistoryPoint(date = "11.18", price = 25000),
                    PriceHistoryPoint(date = "11.19", price = 25000)
                )
            )
        )

        // 유효 표본 2건 이상 & max > min & currentPrice <= minPrice 일 때만 true
        val variedHistory = listOf(
            PriceHistoryPoint(date = "11.18", price = 29900),
            PriceHistoryPoint(date = "11.19", price = 25900)
        )
        assertTrue(DealDetailViewModel.computeIsRecordLow(25900L, variedHistory))
        assertTrue(DealDetailViewModel.computeIsRecordLow(24900L, variedHistory))
        assertFalse(DealDetailViewModel.computeIsRecordLow(26000L, variedHistory))
    }

    @Test
    fun resolveInitialHistoryPeriod_prefersBackendField_andKeepsLegacyFallback() {
        val longDateHistory = listOf(
            PriceHistoryPoint(date = "26.10.15", price = 22000),
            PriceHistoryPoint(date = "26.11.19", price = 18000)
        )
        val shortDateHistory = listOf(
            PriceHistoryPoint(date = "11.18 10:00", price = 22000),
            PriceHistoryPoint(date = "11.19 10:00", price = 18000)
        )

        // 서버 initial_history_period 최우선 적용 (6종 모두 수용)
        assertEquals(
            "6m",
            DealDetailViewModel.resolveInitialHistoryPeriod("6m", "7d", longDateHistory, usedInitialHistory = true)
        )
        assertEquals(
            "1y",
            DealDetailViewModel.resolveInitialHistoryPeriod("1y", "7d", shortDateHistory, usedInitialHistory = true)
        )
        assertEquals(
            "all",
            DealDetailViewModel.resolveInitialHistoryPeriod("ALL", "7d", shortDateHistory, usedInitialHistory = true)
        )
        assertEquals(
            "7d",
            DealDetailViewModel.resolveInitialHistoryPeriod("7d", "7d", longDateHistory, usedInitialHistory = true)
        )

        // initial_history_period 누락 시 레거시 yy.MM.dd 날짜 포맷 폴백 -> "3m"
        assertEquals(
            "3m",
            DealDetailViewModel.resolveInitialHistoryPeriod(null, "7d", longDateHistory, usedInitialHistory = true)
        )
        assertEquals(
            "7d",
            DealDetailViewModel.resolveInitialHistoryPeriod(null, "7d", shortDateHistory, usedInitialHistory = true)
        )

        // 사용자가 이미 다른 기간을 선택한 상태면 덮어쓰지 않음
        assertEquals(
            "1m",
            DealDetailViewModel.resolveInitialHistoryPeriod("3m", "1m", longDateHistory, usedInitialHistory = true)
        )
    }

    @Test
    fun gbpCurrencyConversionAndFormatting_alignWithBackendRate17Point8() {
        assertEquals(17.8, DETAIL_CURRENCY_KRW_RATES["GBP"] ?: 0.0, 0.0001)
        // £100.00 (10000 pence) -> 178,000원
        assertEquals(178_000L, estimateKrwEquivalent(10_000L, "GBP"))
        assertEquals(178_000L, estimateKrwEquivalent(10_000L, "gbp"))
        // £35.50 (3550 pence) -> 63,190원
        assertEquals(63_190L, estimateKrwEquivalent(3_550L, "GBP"))
        // 타 외화 환율 정합 확인
        assertEquals(210_000L, estimateKrwEquivalent(15_000L, "USD"))
        assertEquals(152_000L, estimateKrwEquivalent(10_000L, "EUR"))
        assertEquals(36_855L, estimateKrwEquivalent(18_900L, "CNY"))
        assertEquals(27_900L, estimateKrwEquivalent(3_000L, "JPY"))
        // KRW 및 0원 이하는 null 반환
        assertNull(estimateKrwEquivalent(15_000L, "KRW"))
        assertNull(estimateKrwEquivalent(0L, "GBP"))

        assertEquals("GBP (£)", formatCurrencyUnitLabel("GBP"))
        assertEquals("£0", formatPriceDeltaAmount(0L, "GBP"))
        assertEquals("£12.50", formatPriceDeltaAmount(-1250L, "GBP"))
    }

    @Test
    fun periodOptions_matchSixBackendAndWebPeriodsInExactOrder() {
        val expected = listOf(
            "7d" to "7일",
            "1m" to "1개월",
            "3m" to "3개월",
            "6m" to "6개월",
            "1y" to "1년",
            "all" to "전체"
        )
        assertEquals(expected, PERIOD_OPTIONS)
        assertEquals(
            expected.map { it.first }.toSet(),
            DealDetailViewModel.SUPPORTED_HISTORY_PERIODS
        )
    }

    @Test
    fun progressiveDisclosureHelpers_andThreeZoneGauge_workAccurately() {
        // 2건 직전 핫딜 대비 증감 문구
        assertEquals(
            "직전 핫딜보다 3,000원(-15%) 저렴해요",
            buildTwoPointDeltaHeadline(prevPrice = 20000, currentPrice = 17000, currency = "KRW")
        )
        assertEquals(
            "직전 핫딜보다 2,000원(+10%) 높아요",
            buildTwoPointDeltaHeadline(prevPrice = 20000, currentPrice = 22000, currency = "KRW")
        )
        assertEquals(
            "직전 핫딜과 같은 가격이에요",
            buildTwoPointDeltaHeadline(prevPrice = 20000, currentPrice = 20000, currency = "KRW")
        )

        // 3건 이상 1줄 요약 (수평선 방어 포함)
        assertEquals(
            "최근 3건 모두 동일가 유지",
            buildMultiPointSummaryLine(count = 3, latestPrice = 25000, minPrice = 25000, maxPrice = 25000, avgPrice = 25000)
        )
        val recordLowSummary = buildMultiPointSummaryLine(
            count = 5,
            latestPrice = 18000,
            minPrice = 18000,
            maxPrice = 26000,
            avgPrice = 22000
        )
        assertTrue(recordLowSummary.startsWith("과거 핫딜 5건 중 최저가예요"))
        assertTrue(recordLowSummary.contains("평균보다 18% 저렴"))

        // 3구간 포지션 게이지 분류
        assertEquals(PricePositionZone.NEAR_RECORD_LOW, evaluatePricePositionZone(10000, 10000, 20000))
        assertEquals(PricePositionZone.NEAR_RECORD_LOW, evaluatePricePositionZone(12000, 10000, 20000))
        assertEquals(PricePositionZone.AVERAGE_HOTDEAL, evaluatePricePositionZone(15000, 10000, 20000))
        assertEquals(PricePositionZone.SLIGHTLY_HIGH, evaluatePricePositionZone(19000, 10000, 20000))
        // 수평선은 중립 구간 반환
        assertEquals(PricePositionZone.AVERAGE_HOTDEAL, evaluatePricePositionZone(15000, 15000, 15000))

        // Y축 눈금 포맷 및 출처 정제
        assertEquals("25,900원", formatAxisPriceLabel(25900L, "KRW", compact = false))
        assertEquals("129만", formatAxisPriceLabel(1_290_000L, "KRW", compact = true))
        assertEquals("£45", formatAxisPriceLabel(4500L, "GBP", compact = true))

        assertEquals("뽐뿌 · 쿠팡", formatHistoryPointSource("뽐뿌", "쿠팡", "community"))
        assertEquals("퀘이사존", formatHistoryPointSource("퀘이사존", "퀘이사존", "community"))
        assertNull(formatHistoryPointSource(null, null, "community"))
        assertNull(formatHistoryPointSource("", "naver", "naver"))
    }

    @Test
    fun priceHistoryRepository_usesCommunityHistoryEndpoint_andHandlesKeywordSearchCleanly() = runBlocking {
        assertEquals("7d", PriceHistoryRepository.mapPeriodDaysToApiPeriod(7))
        assertEquals("1m", PriceHistoryRepository.mapPeriodDaysToApiPeriod(30))
        assertEquals("3m", PriceHistoryRepository.mapPeriodDaysToApiPeriod(90))
        assertEquals("6m", PriceHistoryRepository.mapPeriodDaysToApiPeriod(180))
        assertEquals("1y", PriceHistoryRepository.mapPeriodDaysToApiPeriod(365))
        assertEquals("all", PriceHistoryRepository.mapPeriodDaysToApiPeriod(999))

        assertEquals(12345, PriceHistoryRepository.extractDealIdFromUrl("https://insightdeal.com/deals/12345"))
        assertEquals(777, PriceHistoryRepository.extractDealIdFromUrl("deal_detail/777"))
        assertNull(PriceHistoryRepository.extractDealIdFromUrl("https://www.coupang.com/vp/products/999"))

        val requestedPeriods = mutableListOf<String>()
        val fakeApi = object : PriceHistoryApi {
            override suspend fun getDealPriceHistory(
                dealId: Int,
                period: String,
                query: String?,
                currency: String?
            ): Response<List<ApiPricePoint>> {
                requestedPeriods += "$dealId:$period"
                return if (dealId == 501) {
                    Response.success(
                        listOf(
                            ApiPricePoint(date = "11.15", price = 0, platform = "community"),
                            ApiPricePoint(date = "11.16", price = 32000, siteName = "뽐뿌", shopName = "쿠팡"),
                            ApiPricePoint(date = "11.19", price = 27900, siteName = "어미새", shopName = "지마켓")
                        )
                    )
                } else {
                    Response.error(404, "{}".toResponseBody("application/json".toMediaType()))
                }
            }

            override suspend fun searchCommunityDeals(
                keyword: String,
                limit: Int
            ): Response<PriceHistoryDealSearchResponse> {
                val matches = if (keyword.contains("키보드")) {
                    listOf(PriceHistoryMatchedDeal(id = 501, title = "기계식 키보드 특가"))
                } else {
                    emptyList()
                }
                return Response.success(PriceHistoryDealSearchResponse(deals = matches))
            }
        }

        val repo = PriceHistoryRepository(api = fakeApi, ioDispatcher = Dispatchers.Unconfined)

        // 키워드 기반 정상 탐색 -> 0원 필터링 + 시간순 down 트렌드 + 출처 결합 확인
        val kwHistory = repo.getPriceHistoryForKeyword(keyword = "기계식 키보드", periodDays = 30)
        assertEquals(2, kwHistory.dataPoints.size)
        assertEquals(27900, kwHistory.lowestEver)
        assertEquals(32000, kwHistory.highestEver)
        assertEquals("down", kwHistory.currentTrend)
        assertEquals("11.19", kwHistory.lastUpdated)
        assertEquals(listOf("뽐뿌 · 쿠팡", "어미새 · 지마켓"), kwHistory.platforms)
        assertEquals(listOf("501:1m"), requestedPeriods)
        assertTrue(repo.historyState.value is HistoryState.Success)

        // 매칭 딜이 없는 키워드는 404 호출 없이 빈 이력으로 정상 종료
        val unmatched = repo.getPriceHistoryForKeyword(keyword = "존재하지않는상품XYZ", periodDays = 30)
        assertNotNull(unmatched)
        assertTrue(unmatched.dataPoints.isEmpty())
        assertEquals(1, requestedPeriods.size)
    }

    @Test
    fun staticContracts_preserveCiGate2Copies_port8080_andZeroVmContextLeak() {
        val javaRoot = resolveAppJavaRoot()
        val detailSrc = File(javaRoot, "com/ddaeany0919/insightdeal/presentation/DealDetailScreen.kt").readText()
        val repoSrc = File(javaRoot, "com/ddaeany0919/insightdeal/data/PriceHistoryRepository.kt").readText()
        val detailVmSrc = File(javaRoot, "com/ddaeany0919/insightdeal/presentation/DealDetailViewModel.kt").readText()
        val wishlistVmSrc = File(javaRoot, "com/ddaeany0919/insightdeal/presentation/wishlist/WishlistViewModel.kt").readText()
        val priceVmSrc = File(javaRoot, "com/ddaeany0919/insightdeal/presentation/price/PriceChartViewModel.kt").readText()

        // CI Gate 2 필수 3대 카피 보존
        assertTrue(detailSrc.contains("직접 링크 미제공 · 쇼핑몰 검색 결과로 이동해요"))
        assertTrue(detailSrc.contains("쇼핑몰 검색 결과 보기"))
        assertTrue(detailSrc.contains("아직 비교할 가격 이력이 충분하지 않아요"))

        // GEMINI.md 규칙 5 금지 패턴 부재
        assertFalse(detailSrc.contains("PriceComparison"))

        // 신규 4개 커뮤니티 & formatDisplayShippingFee 적용 확인
        for (site in listOf("딜바다", "어미새", "쿨엔조이", "아카라이브")) {
            assertTrue("DealDetailScreen.kt isKnownCommunity에 $site 누락", detailSrc.contains("\"$site\""))
        }
        assertTrue(detailSrc.contains("formatDisplayShippingFee("))

        // PriceHistoryRepository CI Gate 2 계약 + 404/비관리 스코프 제거 확인
        assertTrue(repoSrc.contains("BuildConfig.BASE_URL"))
        assertTrue(repoSrc.contains("NetworkModule.createService"))
        assertTrue(repoSrc.contains("api/community/deals/{dealId}/history"))
        assertFalse(repoSrc.contains("/api/product/{productId}/history"))
        assertFalse(repoSrc.contains("CoroutineScope(Dispatchers.IO).launch"))

        // ViewModel Context 참조 금지 (MVVM)
        assertFalse(detailVmSrc.contains("android.content.Context"))
        assertFalse(wishlistVmSrc.contains("android.content.Context"))
        assertFalse(priceVmSrc.contains("android.content.Context"))
    }
}
