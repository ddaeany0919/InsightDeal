package com.ddaeany0919.insightdeal

import com.ddaeany0919.insightdeal.core.formatNotificationPrice
import com.ddaeany0919.insightdeal.data.util.ImageUrlResolver
import com.ddaeany0919.insightdeal.models.DealItem
import com.ddaeany0919.insightdeal.models.PriceHistoryPoint
import com.ddaeany0919.insightdeal.presentation.formatDisplayShippingFee
import com.ddaeany0919.insightdeal.presentation.formatPrice
import com.ddaeany0919.insightdeal.presentation.isCentScaledCurrency
import com.google.gson.Gson
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.net.URLEncoder

/**
 * 안드로이드 코어·보안·데이터·테마 감사 P0/P1 수정 회귀 방지 유닛 테스트
 */
class InsightDealCoreAuditFixesUnitTest {

    private fun resolveProjectRoot(): File {
        val candidates = listOf(File("."), File(".."))
        return candidates.first { File(it, "settings.gradle").exists() && File(it, "app/build.gradle").exists() }
    }

    private fun resolveAppJavaRoot(): File {
        return listOf(File("src/main/java"), File("app/src/main/java")).first { it.exists() }
    }

    private fun resolveAppResRoot(): File {
        return listOf(File("src/main/res"), File("app/src/main/res")).first { it.exists() }
    }

    // -----------------------------------------------------------------------
    // 1. StringUtils: GBP 파운드 포맷 · 센트 스케일 · 제목 힌트 · 명시 통화 보호
    // -----------------------------------------------------------------------
    @Test
    fun formatPrice_supportsGbpSubunitsAndHintsWithoutHijackingExplicitKrw() {
        assertTrue(isCentScaledCurrency("GBP"))
        assertTrue(isCentScaledCurrency(" gbp "))

        assertEquals("£100", formatPrice(10000L, "GBP"))
        assertEquals("£35.50", formatPrice(3550L, "GBP"))
        assertEquals("£0.99", formatPrice(99L, "GBP"))

        // currency 누락 시 제목 힌트(£ / 파운드) 추론
        assertEquals("£35.50", formatPrice(3550L, null, "[영국 직구] 런던 코트 £35.50"))
        assertEquals("£35.50", formatPrice(3550L, "", "영국 직구 35.50파운드 무료배송"))

        // 서버가 KRW를 명시했으면 제목에 £/파운드가 있어도 절대 덮어쓰지 않음
        assertEquals("15,000원", formatPrice(15000L, "KRW", "소고기 1파운드 £10 상당 특가"))
    }

    // -----------------------------------------------------------------------
    // 2. StringUtils: formatDisplayShippingFee 플레이스홀더 필터링 및 엔티티 정제
    // -----------------------------------------------------------------------
    @Test
    fun formatDisplayShippingFee_filtersPlaceholdersAndCleansValidShippingText() {
        val hiddenInputs = listOf(
            null,
            "",
            "   ",
            "&nbsp;",
            "정보 없음",
            "정보없음",
            "  정보  없음 ",
            "확인 필요",
            "확인필요",
            "미확인",
            "알 수 없음",
            "null",
            "NULL",
            "undefined",
            "Undefined",
            "-"
        )
        for (input in hiddenInputs) {
            assertNull("플레이스홀더 '$input'는 null을 반환해야 합니다.", formatDisplayShippingFee(input))
        }

        assertEquals("무료배송", formatDisplayShippingFee("  무료배송  "))
        assertEquals("3,000원 & 조건부 무료", formatDisplayShippingFee(" 3,000원 &amp; 조건부 무료 "))
        assertEquals("2,500원", formatDisplayShippingFee("2,500원"))
    }

    // -----------------------------------------------------------------------
    // 3. ImageUrlResolver: seorincomputer 프록시 강제 & quasarzone 직접 HTTPS 로드
    // -----------------------------------------------------------------------
    @Test
    fun imageUrlResolver_proxiesSeorincomputerAndLoadsQuasarzoneDirectlyViaHttps() {
        val debugBase = "http://10.0.2.2:8080"
        val releaseBase = "https://insightdeal.site"

        val seorinUrl = "https://seorincomputer.co.kr/data/pimg/163/163082_600.jpg"
        assertTrue(ImageUrlResolver.isBlockedCommunity(seorinUrl))
        val seorinResolved = ImageUrlResolver.resolve(seorinUrl, 600, releaseBase, isDebug = false)
        assertNotNull(seorinResolved)
        assertTrue(seorinResolved!!.startsWith("https://insightdeal.site/api/proxy-image?url="))
        assertTrue(seorinResolved.contains(URLEncoder.encode(seorinUrl, "UTF-8")))
        assertTrue(seorinResolved.contains("&w=600&v=5"))
        assertFalse(seorinResolved.contains("wsrv.nl"))

        val quasarHttps = "https://img2.quasarzone.com/editor/2026/12/sample.jpg"
        val quasarHttp = "http://img2.quasarzone.com/editor/2026/12/sample.jpg"
        assertFalse(ImageUrlResolver.isBlockedCommunity(quasarHttps))
        assertTrue(ImageUrlResolver.isDirectHttpsDomain(quasarHttps))

        // GCP 미국 프록시 및 wsrv.nl 해외 CDN을 거치지 않고 기기에서 직접 HTTPS 로드
        assertEquals(
            quasarHttps,
            ImageUrlResolver.resolve(quasarHttps, 600, releaseBase, isDebug = false)
        )
        assertEquals(
            quasarHttps,
            ImageUrlResolver.resolve(quasarHttp, 600, debugBase, isDebug = true)
        )

        // 직접 로드 실패 시 백엔드 프록시 폴백 경로는 계속 동작
        val quasarFallback = ImageUrlResolver.getFallbackBackendProxyUrl(quasarHttps, releaseBase, isDebug = false)
        assertEquals(
            "https://insightdeal.site/api/proxy-image?url=${URLEncoder.encode(quasarHttps, "UTF-8")}&v=5",
            quasarFallback
        )

        // 펨코 70x50 초저화질 썸네일은 wsrv.nl 확대 없이 직접 HTTPS 로드(UI에서 70x50 무확대 인셋 배치)
        val fmkoreaLowRes = "https://image.fmkorea.com/filesn/cache/thumb/20261203/10621452216_70x50.crop.webp?c=20261203185718"
        val fmkoreaLowResProxied = "https://insightdeal.site/api/proxy-image?url=${URLEncoder.encode(fmkoreaLowRes, "UTF-8")}"
        val fmkoreaFullRes = "https://image.fmkorea.com/files/attach/new4/20261203/sample_product.jpg"
        assertTrue(ImageUrlResolver.isLowResFmkoreaThumbnail(fmkoreaLowRes))
        assertTrue(ImageUrlResolver.isLowResFmkoreaThumbnail(fmkoreaLowResProxied))
        assertFalse(ImageUrlResolver.isLowResFmkoreaThumbnail(fmkoreaFullRes))
        val resolvedLowRes = ImageUrlResolver.resolve(fmkoreaLowRes, 600, releaseBase, isDebug = false)
        assertEquals(fmkoreaLowRes, resolvedLowRes)
        assertFalse(resolvedLowRes.orEmpty().contains("wsrv.nl"))
        assertNotNull(ImageUrlResolver.getFallbackBackendProxyUrl(fmkoreaLowRes, releaseBase, isDebug = false))
        assertNotNull(ImageUrlResolver.resolve(fmkoreaFullRes, 600, releaseBase, isDebug = false))
    }

    // -----------------------------------------------------------------------
    // 4. DealItem.initialHistoryPeriod & PriceHistoryPoint Additive-only 호환성
    // -----------------------------------------------------------------------
    @Test
    fun dealItemAndPriceHistoryPoint_parseAdditiveFieldsAndPreserveDefaults() {
        val gson = Gson()
        val json = """
            {
              "id": 4201,
              "title": "영국 직구 키보드",
              "price": 8500,
              "currency": "GBP",
              "site_name": "퀘이사존",
              "initial_history_period": "6m",
              "initial_history": [
                {
                  "date": "2026-11-20",
                  "price": 8500,
                  "platform": "아마존UK",
                  "deal_id": 4201,
                  "shop_name": "아마존",
                  "site_name": "퀘이사존",
                  "currency": "GBP"
                }
              ]
            }
        """.trimIndent()

        val deal = gson.fromJson(json, DealItem::class.java)
        assertEquals("6m", deal.initialHistoryPeriod)
        assertEquals(1, deal.initialHistory?.size)
        val point = deal.initialHistory!!.first()
        assertEquals("2026-11-20", point.date)
        assertEquals(8500, point.price)
        assertEquals(4201, point.dealId)
        assertEquals("아마존", point.shopName)
        assertEquals("퀘이사존", point.siteName)
        assertEquals("GBP", point.currency)

        // withClosedReportState 복사 시 initialHistoryPeriod 보존 확인
        val closedCopy = deal.withClosedReportState(closed = true, count = 3)
        assertEquals("6m", closedCopy.initialHistoryPeriod)
        assertTrue(closedCopy.isClosed)
        assertEquals(3, closedCopy.reportCount)

        // 기존 위치 인자 생성자 하위 호환성 확인
        val legacyPoint = PriceHistoryPoint("2026-11-01", 19900, "쿠팡")
        assertNull(legacyPoint.dealId)
        assertNull(legacyPoint.shopName)
        assertNull(legacyPoint.siteName)
        assertNull(legacyPoint.currency)
    }

    // -----------------------------------------------------------------------
    // 5. NotificationService: 다중 통화 가격 포맷 연계 검증
    // -----------------------------------------------------------------------
    @Test
    fun formatNotificationPrice_respectsCurrencyAndDefaultsSafelyToKrw() {
        assertEquals("£35.50", formatNotificationPrice(3550L, "GBP", "영국 직구"))
        assertEquals("$19.99", formatNotificationPrice(1999L, "USD", "아마존 SSD"))
        assertEquals("€12.50", formatNotificationPrice(1250L, "EUR", "독일 직구"))
        assertEquals("¥3,500", formatNotificationPrice(3500L, "JPY", "일본 직구"))
        assertEquals("25,000원", formatNotificationPrice(25000L, null, "국내 딜 ($58)"))
        assertEquals("무료", formatNotificationPrice(0L, "KRW", "스팀 무료 배포"))
    }

    // -----------------------------------------------------------------------
    // 6. DealDao GBP 환산, 보안 잠금 방어, ProGuard/Gradle/XML 테마 정합성 검증
    // -----------------------------------------------------------------------
    @Test
    fun coreAuditContracts_daoGbp_lockGuards_proguard_gradle_andEmeraldResources() {
        val root = resolveProjectRoot()
        val javaRoot = resolveAppJavaRoot()
        val resRoot = resolveAppResRoot()

        // DealDao: minPrice / maxPrice / price_asc / price_desc 4곳 모두 GBP * 17.8 반영
        val daoText = File(javaRoot, "com/ddaeany0919/insightdeal/local/db/DealDao.kt").readText()
        val gbpCount = Regex("WHEN 'GBP' THEN price \\* 17\\.8").findAll(daoText).count()
        assertEquals("DealDao.kt의 4개 KRW 환산 CASE 모두에 GBP(17.8)가 포함되어야 합니다.", 4, gbpCount)

        // MainActivity: 생체 단독 PIN 미설정 갇힘 방지 & PlatformScreen onNavigateToDetail 연결
        val mainActivityText = File(javaRoot, "com/ddaeany0919/insightdeal/MainActivity.kt").readText()
        assertTrue(mainActivityText.contains("BiometricOnlyLockOverlay("))
        assertTrue(mainActivityText.contains("correctPin.isBlank()"))
        val platformBlock = mainActivityText.substringAfter("composable(\"platform\")")
            .substringBefore("composable(\"deal_detail/{dealId}\")")
        assertTrue(platformBlock.contains("onNavigateToDetail"))
        assertTrue(platformBlock.contains("navController.navigate(\"deal_detail/\$dealId\")"))

        // PinLockDialog: correctPin.isBlank() 방어 가드
        val pinDialogText = File(javaRoot, "com/ddaeany0919/insightdeal/presentation/components/PinLockDialog.kt").readText()
        assertTrue(pinDialogText.contains("if (correctPin.isBlank())"))

        // SettingsScreen: PIN 선행 유도, BuildConfig.VERSION_NAME, titleLarge 통일
        val settingsText = File(javaRoot, "com/ddaeany0919/insightdeal/presentation/settings/SettingsScreen.kt").readText()
        assertTrue(settingsText.contains("BuildConfig.VERSION_NAME"))
        assertFalse("SettingsScreen.kt에 하드코딩된 1.0.0 버전 문자열이 남아있습니다.", settingsText.contains("\"1.0.0\""))
        assertFalse("SettingsScreen.kt에 하드코딩된 앱 버전: 1.0.0이 남아있습니다.", settingsText.contains("앱 버전: 1.0.0"))
        assertTrue(settingsText.contains("style = MaterialTheme.typography.titleLarge"))
        assertTrue(settingsText.contains("existingPin.length != 4"))

        // ProGuard: Coil 패키지 오타 수정 & Retrofit 규칙 보존
        val proguardText = File(root, "app/proguard-rules.pro").readText()
        assertTrue(proguardText.contains("-keep class coil.** { *; }"))
        assertFalse(proguardText.contains("io.coilkt"))
        assertTrue(proguardText.contains("-keep class retrofit2.** { *; }"))
        assertTrue(proguardText.contains("kotlin.coroutines.Continuation"))

        // app/build.gradle: CI assembleRelease 무중단 + bundleRelease/requireReleaseSigning 가드
        val gradleText = File(root, "app/build.gradle").readText()
        assertTrue(gradleText.contains("requireReleaseSigning"))
        assertTrue(gradleText.contains("bundleRelease"))
        assertTrue(gradleText.contains("http://10.0.2.2:8080/"))

        // XML 리소스: 오렌지(#FF6F0F) 제거 → 에메랄드(#006B47) 동기화, colorSecondary 명시, strings.xml 오타 제거
        val colorsXml = File(resRoot, "values/colors.xml").readText()
        assertFalse("colors.xml에 구 오렌지(#FF6F0F)가 남아있습니다.", colorsXml.contains("#FF6F0F", ignoreCase = true))
        assertTrue(colorsXml.contains("#006B47"))

        val themesXml = File(resRoot, "values/themes.xml").readText()
        assertTrue(themesXml.contains("name=\"colorSecondary\""))
        assertTrue(themesXml.contains("@color/light_emerald_primary"))
        assertTrue(themesXml.contains("@color/light_emerald_secondary"))

        val stringsXml = File(resRoot, "values/strings.xml").readText()
        assertFalse("strings.xml search_hint에 불필요한 따옴표가 남아있습니다.", stringsXml.contains("노트북...)\""))
        assertTrue(stringsXml.contains("핫딜 검색 (갤럭시, 아이폰, 노트북...)</string>"))
    }
}
