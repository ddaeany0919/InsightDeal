package com.ddaeany0919.insightdeal.data

import android.util.Log
import com.ddaeany0919.insightdeal.network.NetworkModule
import com.google.gson.annotations.SerializedName
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineDispatcher
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.withContext
import retrofit2.Response
import retrofit2.http.GET
import retrofit2.http.Path
import retrofit2.http.Query
import java.util.Locale
import java.util.concurrent.ConcurrentHashMap

/**
 * 📈 가격 히스토리 데이터 모델
 */
data class PricePoint(
    val date: String,
    val price: Int,
    val platform: String,
    val isAvailable: Boolean = true
)

data class PriceHistory(
    val productName: String,
    val periodDays: Int,
    val dataPoints: List<PricePoint>,
    val platforms: List<String>,
    val lowestEver: Int,
    val highestEver: Int,
    val currentTrend: String, // "up", "down", "stable"
    val lastUpdated: String,
    val traceId: String
)

/**
 * 🌐 실존 백엔드 가격 히스토리 API 인터페이스 (/api/community/deals/{dealId}/history)
 */
interface PriceHistoryApi {
    @GET("api/community/deals/{dealId}/history")
    suspend fun getDealPriceHistory(
        @Path("dealId") dealId: Int,
        @Query("period") period: String = "1m",
        @Query("query") query: String? = null,
        @Query("currency") currency: String? = null
    ): Response<List<ApiPricePoint>>

    @GET("api/community/hot-deals")
    suspend fun searchCommunityDeals(
        @Query("keyword") keyword: String,
        @Query("limit") limit: Int = 3
    ): Response<PriceHistoryDealSearchResponse>
}

data class PriceHistoryDealSearchResponse(
    @SerializedName("deals") val deals: List<PriceHistoryMatchedDeal> = emptyList()
)

data class PriceHistoryMatchedDeal(
    @SerializedName("id") val id: Int = 0,
    @SerializedName("title") val title: String = ""
)

/**
 * 💬 가격 히스토리 API 응답 (기존 DTO 호환 보존)
 */
data class ApiHistoryResponse(
    @SerializedName("product_name") val product_name: String = "",
    @SerializedName("period_days") val period_days: Int = 30,
    @SerializedName("data_points") val data_points: List<ApiPricePoint> = emptyList(),
    @SerializedName("platforms") val platforms: List<String> = emptyList(),
    @SerializedName("lowest_ever") val lowest_ever: Int = 0,
    @SerializedName("highest_ever") val highest_ever: Int = 0,
    @SerializedName("current_trend") val current_trend: String = "stable",
    @SerializedName("last_updated") val last_updated: String = "",
    @SerializedName("trace_id") val trace_id: String = ""
)

data class ApiPricePoint(
    @SerializedName(value = "recordedAt", alternate = ["date", "tracked_at", "trackedAt", "recorded_at"])
    val date: String = "",
    @SerializedName("price")
    val price: Int = 0,
    @SerializedName("platform")
    val platform: String? = null,
    @SerializedName(value = "site_name", alternate = ["siteName"])
    val siteName: String? = null,
    @SerializedName(value = "shop_name", alternate = ["shopName"])
    val shopName: String? = null,
    @SerializedName(value = "is_available", alternate = ["isAvailable"])
    val is_available: Boolean = true
)

/**
 * 🔄 가격 히스토리 로딩 상태
 */
sealed class HistoryState {
    object Idle : HistoryState()
    object Loading : HistoryState()
    data class Success(val history: PriceHistory) : HistoryState()
    data class Error(val message: String, val canRetry: Boolean = true) : HistoryState()
    data class Cached(val history: PriceHistory, val isStale: Boolean = false) : HistoryState()
}

/**
 * 📈 커뮤니티 핫딜 가격 히스토리 리포지토리
 * - 실존 엔드포인트(/api/community/deals/{dealId}/history) 연동
 * - 비관리 CoroutineScope 제거 -> 구조적 동시성(suspend + withContext(ioDispatcher)) 적용
 */
class PriceHistoryRepository(
    private val api: PriceHistoryApi = NetworkModule.createService<PriceHistoryApi>(),
    private val ioDispatcher: CoroutineDispatcher = Dispatchers.IO
) {
    companion object {
        private const val TAG = "PriceHistory"
        private val BASE_URL = com.ddaeany0919.insightdeal.BuildConfig.BASE_URL
        private const val CACHE_DURATION_MS = 300_000L // 5분 캐시
        private val DEAL_ID_URL_REGEX = Regex(
            "(?:/deals/|deal_detail/|deal_id=)(\\d+)",
            RegexOption.IGNORE_CASE
        )

        fun mapPeriodDaysToApiPeriod(periodDays: Int): String = when {
            periodDays <= 7 -> "7d"
            periodDays <= 31 -> "1m"
            periodDays <= 95 -> "3m"
            periodDays <= 185 -> "6m"
            periodDays <= 366 -> "1y"
            else -> "all"
        }

        fun extractDealIdFromUrl(url: String?): Int? {
            if (url.isNullOrBlank()) return null
            return DEAL_ID_URL_REGEX.find(url)?.groupValues?.getOrNull(1)?.toIntOrNull()?.takeIf { it > 0 }
        }
    }

    private val historyCache = ConcurrentHashMap<String, Pair<PriceHistory, Long>>()

    // UI 상태 관리
    private val _historyState = MutableStateFlow<HistoryState>(HistoryState.Idle)
    val historyState: StateFlow<HistoryState> = _historyState.asStateFlow()

    /**
     * 📈 dealId 기반 가격 히스토리 조회 (/api/community/deals/{dealId}/history)
     */
    suspend fun getPriceHistory(
        productName: String,
        productId: Int,
        periodDays: Int = 30,
        forceRefresh: Boolean = false
    ): PriceHistory? {
        if (productId <= 0) {
            return emptyHistory(productName, periodDays)
        }

        val apiPeriod = mapPeriodDaysToApiPeriod(periodDays)
        val cacheKey = "${productId}_${apiPeriod}"

        if (!forceRefresh) {
            getCachedHistory(cacheKey)?.let { cached ->
                _historyState.value = HistoryState.Cached(cached)
                return cached
            }
        }

        _historyState.value = HistoryState.Loading

        return withContext(ioDispatcher) {
            try {
                val response = api.getDealPriceHistory(
                    dealId = productId,
                    period = apiPeriod
                )
                val validPoints = if (response.isSuccessful) {
                    response.body().orEmpty().filter { it.price > 0 }
                } else {
                    emptyList()
                }

                if (validPoints.isNotEmpty()) {
                    val history = mapToHistory(productName, periodDays, validPoints)
                    historyCache[cacheKey] = history to System.currentTimeMillis()
                    _historyState.value = HistoryState.Success(history)
                    history
                } else {
                    val empty = emptyHistory(productName, periodDays)
                    historyCache[cacheKey] = empty to System.currentTimeMillis()
                    _historyState.value = HistoryState.Error("아직 비교할 가격 이력이 충분하지 않아요")
                    empty
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                runCatching { Log.e(TAG, "히스토리 조회 실패 (dealId=$productId, base=$BASE_URL)", e) }
                _historyState.value = HistoryState.Error("네트워크 오류")
                null
            }
        }
    }

    /**
     * 📈 위시리스트 키워드/링크 기반 가격 히스토리 조회 (로컬 Room ID로 404를 유발하지 않고 실제 dealId 탐색)
     */
    suspend fun getPriceHistoryForKeyword(
        keyword: String,
        explicitDealId: Int? = null,
        periodDays: Int = 30,
        forceRefresh: Boolean = false
    ): PriceHistory {
        if (explicitDealId != null && explicitDealId > 0) {
            return getPriceHistory(keyword, explicitDealId, periodDays, forceRefresh)
                ?: emptyHistory(keyword, periodDays)
        }

        val trimmedKeyword = keyword.trim()
        if (trimmedKeyword.isEmpty()) {
            return emptyHistory(keyword, periodDays)
        }

        val apiPeriod = mapPeriodDaysToApiPeriod(periodDays)
        val cacheKey = "kw_${trimmedKeyword.lowercase(Locale.ROOT)}_$apiPeriod"
        if (!forceRefresh) {
            getCachedHistory(cacheKey)?.let { cached ->
                _historyState.value = HistoryState.Cached(cached)
                return cached
            }
        }

        _historyState.value = HistoryState.Loading

        return withContext(ioDispatcher) {
            try {
                val searchResp = api.searchCommunityDeals(keyword = trimmedKeyword, limit = 3)
                val matchedDealId = if (searchResp.isSuccessful) {
                    searchResp.body()?.deals?.firstOrNull { it.id > 0 }?.id
                } else {
                    null
                }

                if (matchedDealId == null) {
                    val empty = emptyHistory(trimmedKeyword, periodDays)
                    historyCache[cacheKey] = empty to System.currentTimeMillis()
                    _historyState.value = HistoryState.Error("아직 비교할 가격 이력이 충분하지 않아요")
                    return@withContext empty
                }

                val historyResp = api.getDealPriceHistory(
                    dealId = matchedDealId,
                    period = apiPeriod
                )
                val validPoints = if (historyResp.isSuccessful) {
                    historyResp.body().orEmpty().filter { it.price > 0 }
                } else {
                    emptyList()
                }

                val resolved = if (validPoints.isNotEmpty()) {
                    mapToHistory(trimmedKeyword, periodDays, validPoints).also {
                        _historyState.value = HistoryState.Success(it)
                    }
                } else {
                    emptyHistory(trimmedKeyword, periodDays).also {
                        _historyState.value = HistoryState.Error("아직 비교할 가격 이력이 충분하지 않아요")
                    }
                }
                historyCache[cacheKey] = resolved to System.currentTimeMillis()
                resolved
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                runCatching { Log.e(TAG, "키워드 히스토리 조회 실패 (keyword=$trimmedKeyword)", e) }
                _historyState.value = HistoryState.Error("네트워크 오류")
                emptyHistory(trimmedKeyword, periodDays)
            }
        }
    }

    private fun emptyHistory(productName: String, periodDays: Int): PriceHistory = PriceHistory(
        productName = productName,
        periodDays = periodDays,
        dataPoints = emptyList(),
        platforms = emptyList(),
        lowestEver = 0,
        highestEver = 0,
        currentTrend = "stable",
        lastUpdated = "",
        traceId = ""
    )

    /**
     * 💨 캐시된 히스토리 반환
     */
    private fun getCachedHistory(cacheKey: String): PriceHistory? {
        val cached = historyCache[cacheKey] ?: return null
        val (history, timestamp) = cached
        return if (System.currentTimeMillis() - timestamp < CACHE_DURATION_MS) {
            history
        } else {
            historyCache.remove(cacheKey)
            null
        }
    }

    /**
     * 🔄 API 응답을 앱 내부 모델로 매핑 (시간순 정렬 기준 최신-직전 트렌드 계산)
     */
    private fun mapToHistory(
        productName: String,
        periodDays: Int,
        apiPoints: List<ApiPricePoint>
    ): PriceHistory {
        val dataPoints = apiPoints
            .filter { it.price > 0 }
            .map { point ->
                val resolvedPlatform = listOf(point.siteName, point.shopName, point.platform)
                    .mapNotNull { it?.trim()?.takeIf { s -> s.isNotEmpty() && !s.equals("community", true) && !s.equals("naver", true) } }
                    .distinct()
                    .joinToString(" · ")
                PricePoint(
                    date = point.date,
                    price = point.price,
                    platform = resolvedPlatform,
                    isAvailable = point.is_available
                )
            }

        val prices = dataPoints.map { it.price }
        val lowest = prices.minOrNull() ?: 0
        val highest = prices.maxOrNull() ?: 0

        val trend = if (prices.size >= 2) {
            val latest = prices.last()
            val prev = prices[prices.lastIndex - 1]
            when {
                latest < prev -> "down"
                latest > prev -> "up"
                else -> "stable"
            }
        } else {
            "stable"
        }

        return PriceHistory(
            productName = productName,
            periodDays = periodDays,
            dataPoints = dataPoints,
            platforms = dataPoints.map { it.platform }.filter { it.isNotBlank() }.distinct(),
            lowestEver = lowest,
            highestEver = highest,
            currentTrend = trend,
            lastUpdated = dataPoints.lastOrNull()?.date ?: "",
            traceId = ""
        )
    }

    /**
     * 🧹 캐시 정리
     */
    fun clearExpiredCache() {
        val now = System.currentTimeMillis()
        val expired = historyCache.filter { (_, timestampPair) ->
            now - timestampPair.second >= CACHE_DURATION_MS
        }

        expired.keys.forEach { historyCache.remove(it) }
        if (expired.isNotEmpty()) {
            runCatching { Log.d(TAG, "만료된 히스토리 캐시 ${expired.size}개 정리") }
        }
    }

    fun clearAllCache() {
        val size = historyCache.size
        historyCache.clear()
        runCatching { Log.d(TAG, "전체 히스토리 캐시 ${size}개 청소") }
    }

    fun getCacheStats(): Pair<Int, Int> {
        val total = historyCache.size
        val expired = historyCache.values.count { (_, timestamp) ->
            System.currentTimeMillis() - timestamp >= CACHE_DURATION_MS
        }
        return total to (total - expired)
    }
}
