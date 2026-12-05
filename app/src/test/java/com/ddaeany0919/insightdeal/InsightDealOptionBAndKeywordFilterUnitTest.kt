package com.ddaeany0919.insightdeal

import com.ddaeany0919.insightdeal.models.AiSummaryItem
import com.ddaeany0919.insightdeal.models.DealItem
import com.ddaeany0919.insightdeal.presentation.SmartKeywordBadge
import com.ddaeany0919.insightdeal.presentation.buildSmartKeywordQuery
import com.ddaeany0919.insightdeal.presentation.parseSmartKeywordBadges
import com.ddaeany0919.insightdeal.presentation.resolveEffectiveAiSummaryItems
import com.ddaeany0919.insightdeal.presentation.shouldShowFallbackSummary
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class InsightDealOptionBAndKeywordFilterUnitTest {

    private fun baseDeal(
        id: Int = 23906,
        title: String = "테스트 상품",
        aiSummary: String? = null,
        aiSummaryItems: List<AiSummaryItem> = emptyList(),
        isHotAiCertified: Boolean = false
    ): DealItem = DealItem(
        id = id,
        title = title,
        price = 19440L,
        siteName = "뽐뿌",
        aiSummary = aiSummary,
        aiSummaryItems = aiSummaryItems,
        isHotAiCertified = isHotAiCertified
    )

    @Test
    fun resolveEffectiveAiSummaryItems_prefersStructuredItemsOverText() {
        val deal = baseDeal(
            aiSummary = "✅ 체감가: 구버전 텍스트",
            aiSummaryItems = listOf(
                AiSummaryItem(k = "체감가", v = "토스앱 혜택 및 쿠폰 적용 시 19,440원"),
                AiSummaryItem(k = "구매경로", v = "오늘의집 기획전 · 토스 결제"),
                AiSummaryItem(k = "", v = "빈 키 무시")
            )
        )
        val result = resolveEffectiveAiSummaryItems(deal)
        assertEquals(2, result.size)
        assertEquals("체감가", result[0].k)
        assertEquals("토스앱 혜택 및 쿠폰 적용 시 19,440원", result[0].v)
        assertEquals("구매경로", result[1].k)
    }

    @Test
    fun resolveEffectiveAiSummaryItems_parsesKvLinesFromLegacyTextAndDropsStubBadge() {
        val stubDeal = baseDeal(id = 27966, aiSummary = "🔥 [커뮤니티 인증 핫딜]")
        assertTrue(resolveEffectiveAiSummaryItems(stubDeal).isEmpty())

        val kvDeal = baseDeal(
            aiSummary = "✅ 체감가: 13,980원\n✅ 구매경로: 네이버 브랜드스토어 쿠폰 적용"
        )
        val parsed = resolveEffectiveAiSummaryItems(kvDeal)
        assertEquals(2, parsed.size)
        assertEquals(AiSummaryItem(k = "체감가", v = "13,980원"), parsed[0])
        assertEquals(AiSummaryItem(k = "구매경로", v = "네이버 브랜드스토어 쿠폰 적용"), parsed[1])
    }

    @Test
    fun shouldShowFallbackSummary_hidesShortSimpleDealWith37CharsAndShowsWhenBodyMissingAndNoAi() {
        val body37 = "손질되어 있어 바로 사용하면 됨 (국내산 한우)"
        assertFalse(shouldShowFallbackSummary(body37, emptyList()))
        assertTrue(shouldShowFallbackSummary("짧은 본문", emptyList()))
        assertFalse(
            shouldShowFallbackSummary(
                "짧은 본문",
                listOf(AiSummaryItem(k = "체감가", v = "19,440원"))
            )
        )
    }

    @Test
    fun parseSmartKeywordBadges_parsesAllFilterTokensCorrectly() {
        val badges = parseSmartKeywordBadges("아이폰 -케이스 >=500000 :1500000 +인기")
        assertEquals(
            listOf(
                SmartKeywordBadge(label = "아이폰", kind = "base"),
                SmartKeywordBadge(label = "제외: 케이스", kind = "exclude"),
                SmartKeywordBadge(label = "500,000원 이상", kind = "min_price"),
                SmartKeywordBadge(label = "1,500,000원 이하", kind = "max_price"),
                SmartKeywordBadge(label = "인기만", kind = "hot_only")
            ),
            badges
        )

        val alt = parseSmartKeywordBadges("노트북 min:800000 @쿠팡 *hot")
        assertEquals(
            listOf(
                SmartKeywordBadge(label = "노트북", kind = "base"),
                SmartKeywordBadge(label = "800,000원 이상", kind = "min_price"),
                SmartKeywordBadge(label = "쇼핑몰: 쿠팡", kind = "shop"),
                SmartKeywordBadge(label = "인기만", kind = "hot_only")
            ),
            alt
        )
    }

    @Test
    fun buildSmartKeywordQuery_composesStructuredFieldsAndDeduplicatesRawSyntax() {
        assertEquals(
            "",
            buildSmartKeywordQuery(
                baseKeyword = "   ",
                excludeWords = "케이스",
                minPrice = "50000",
                onlyHot = true
            )
        )

        assertEquals(
            "에어팟 -케이스 -필름 >=100000 :250000 @쿠팡 +인기",
            buildSmartKeywordQuery(
                baseKeyword = "에어팟",
                excludeWords = "케이스, -필름",
                minPrice = "100,000",
                maxPrice = "250000",
                shopFilter = "@쿠팡",
                onlyHot = true
            )
        )

        // 파워유저가 원시 문법을 직접 입력해도 중복 토큰이 붙지 않음
        assertEquals(
            "아이폰 -케이스 >=500000 :1500000 @11번가 +인기",
            buildSmartKeywordQuery(
                baseKeyword = "아이폰 -케이스 >=500000 :1500000 @11번가 +인기",
                excludeWords = "케이스",
                minPrice = "700000",
                maxPrice = "1200000",
                shopFilter = "쿠팡",
                onlyHot = true
            )
        )
    }
}
