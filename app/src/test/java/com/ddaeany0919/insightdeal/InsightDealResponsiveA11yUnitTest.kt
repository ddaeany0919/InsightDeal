package com.ddaeany0919.insightdeal

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

/**
 * 크로스 플랫폼 레이아웃/접근성 QA([P1]/[P2]) Android Compose 회귀 방어 단위 테스트
 * - Material 3 / WCAG 2.2 AA 48.dp 최소 터치타겟 준수
 * - 320dp 소형 폰 + fontScale 1.35f~2.0f 큰 글씨에서 칩/가격/CTA/다이얼로그 잘림 방지
 */
class InsightDealResponsiveA11yUnitTest {

    private fun resolveAppJavaRoot(): File {
        return listOf(File("src/main/java"), File("app/src/main/java"))
            .first { it.exists() }
    }

    @Test
    fun homeScreen_enforces48dpTouchTargetsAndLargeFontSafety() {
        val javaRoot = resolveAppJavaRoot()
        val homeSrc = File(
            javaRoot,
            "com/ddaeany0919/insightdeal/presentation/home/HomeScreen.kt"
        ).readText()

        // 1) HomeSelectablePillChip & 상세 필터 칩: 고정 height 대신 heightIn(min = ...) 사용
        val pillChipSection = homeSrc.substringAfter("private fun HomeSelectablePillChip(")
            .substringBefore("private fun HomeActiveFilterChip(")
        assertTrue(
            "HomeSelectablePillChip Surface는 고배율 폰트 확장을 위해 heightIn(min = chipHeight)를 사용해야 합니다.",
            pillChipSection.contains("Modifier.heightIn(min = chipHeight)")
        )
        assertFalse(
            "HomeSelectablePillChip Surface에 고정 height(chipHeight)가 남아 있으면 안 됩니다.",
            pillChipSection.contains("Modifier.height(chipHeight)")
        )

        val detailFilterSection = homeSrc.substringAfter("contentDescription = if (activeSheetFilterCount > 0)")
            .substringBefore("Icons.Outlined.Tune")
        assertTrue(
            "상세 필터 칩 Surface는 고배율 폰트 대응을 위해 heightIn(min = 32.dp)를 사용해야 합니다.",
            detailFilterSection.contains("Modifier.heightIn(min = 32.dp)")
        )
        assertFalse(
            "상세 필터 칩 Surface에 고정 height(32.dp)가 남아 있으면 안 됩니다.",
            detailFilterSection.contains("Modifier.height(32.dp)")
        )

        // 1-B) 안 A 카테고리 피커 버튼 + HomeCategoryBottomSheet (가로 스크롤 슬라이더 제거 확인)
        assertTrue(
            "HomeScreen 상단은 안 A 카테고리 바텀시트 트리거와 우측 정렬(Alignment.End) 및 HomeCategoryBottomSheet(weight 스크롤 방어 포함)를 포함해야 합니다.",
            homeSrc.contains("private fun HomeCategoryBottomSheet(") &&
                homeSrc.contains("showCategoryBottomSheet = true") &&
                homeSrc.contains("alignment = Alignment.End") &&
                homeSrc.contains("카테고리 선택") &&
                homeSrc.substringAfter("private fun HomeCategoryBottomSheet(")
                    .substringBefore("private fun HomeFilterBottomSheet(")
                    .contains(".weight(1f, fill = false)")
        )
        assertFalse(
            "기존 가로 스크롤 카테고리 하단 슬라이더(showCategorySlider)가 남아 있으면 안 됩니다.",
            homeSrc.contains("showCategorySlider")
        )
        assertFalse(
            "웹·토스·앱 UX 통일을 위해 홈 피드 내 키워드 알림 유도 배너가 제거되어야 합니다.",
            homeSrc.contains("원하는 상품 키워드를 등록하면") || homeSrc.contains("hide_home_kw_banner")
        )

        // 2) DealCardComposable: 썸네일 하트 & 우상단 MoreVert 48.dp 터치타겟 + 고배율 가격 2줄 허용
        val dealCardSection = homeSrc.substringAfter("fun DealCardComposable(")
            .substringBefore("fun KeywordSettingsBottomSheet(")

        val heartSection = dealCardSection.substringAfter("좌측 88.dp 썸네일 우상단")
            .substringBefore("Spacer(modifier = Modifier.width(12.dp))")
        assertTrue(
            "미니 하트 찜 버튼의 물리적 터치 타겟은 최소 48.dp여야 합니다.",
            heartSection.contains(".sizeIn(minWidth = 48.dp, minHeight = 48.dp)")
        )
        assertTrue(
            "미니 하트 시각 원형 배지(28.dp)는 유지되어야 합니다.",
            heartSection.contains(".size(28.dp)")
        )

        val moreVertSection = dealCardSection.substringAfter("우상단 컴팩트 더보기 슬롯")
            .substringBefore("modifier = cardInteractionModifier")
        assertTrue(
            "우상단 MoreVert 버튼의 물리적 터치 타겟은 최소 48.dp여야 합니다.",
            moreVertSection.contains(".sizeIn(minWidth = 48.dp, minHeight = 48.dp)")
        )
        assertFalse(
            "우상단 MoreVert 버튼이 32.dp 고정 터치 영역으로 되돌아가면 안 됩니다.",
            moreVertSection.contains(".size(32.dp)")
        )

        assertTrue(
            "DealCardComposable 가격 텍스트는 큰 글씨(isLargeFontScale)에서 2줄 줄바꿈을 허용해야 합니다.",
            dealCardSection.contains("maxLines = if (isLargeFontScale) 2 else 1") &&
                dealCardSection.contains("softWrap = isLargeFontScale")
        )
    }

    @Test
    fun dealDetailScreen_enforcesFlowRowDialogAndLargeFontBottomCta() {
        val javaRoot = resolveAppJavaRoot()
        val detailSrc = File(
            javaRoot,
            "com/ddaeany0919/insightdeal/presentation/DealDetailScreen.kt"
        ).readText()

        // 1) 하단 구매처 CTA 고배율 2줄 허용
        val bottomCtaSection = detailSrc.substringAfter("text = ctaLabel,")
            .substringBefore("topBar = {")
        assertTrue(
            "하단 구매처 CTA 텍스트는 고배율(isLargeDetailFont)에서 2줄 줄바꿈을 허용해야 합니다.",
            bottomCtaSection.contains("maxLines = if (isLargeDetailFont) 2 else 1") &&
                bottomCtaSection.contains("softWrap = isLargeDetailFont")
        )

        // 2) 목표가 설정 AlertDialog: 세로 스크롤 + 추천가/할인율 FlowRow
        val alertDialogSection = detailSrc.substringAfter("private fun PriceAlertRegistrationButton(")
            .substringBefore("if (savedMoney > 0)")
        assertTrue(
            "목표가 설정 AlertDialog 본문은 고배율·가로모드 대응을 위해 verticalScroll을 포함해야 합니다.",
            alertDialogSection.contains(".verticalScroll(rememberScrollState())")
        )
        val flowRowCount = Regex("""\bFlowRow\s*\(""").findAll(alertDialogSection).count()
        assertTrue(
            "목표가 설정 AlertDialog의 추천 목표가 및 할인율 프리셋 칩은 모두 FlowRow를 사용해야 합니다. (현재=$flowRowCount)",
            flowRowCount >= 2
        )
    }

    @Test
    fun standardWishlistCard_enforcesEllipsisAndFlowRowWrapping() {
        val javaRoot = resolveAppJavaRoot()
        val wishlistCardSrc = File(
            javaRoot,
            "com/ddaeany0919/insightdeal/presentation/components/StandardWishlistCard.kt"
        ).readText()

        val keywordTextSection = wishlistCardSrc.substringAfter("text = item.keyword,")
            .substringBefore("val platformName")
        assertTrue(
            "위시리스트 키워드 제목에 TextOverflow.Ellipsis가 적용되어야 합니다.",
            keywordTextSection.contains("overflow = TextOverflow.Ellipsis")
        )

        val flowRowCount = Regex("""\bFlowRow\s*\(""").findAll(wishlistCardSrc).count()
        assertTrue(
            "StandardWishlistCard 하단 메타/액션 영역은 좁은 화면·고배율 방어를 위해 FlowRow를 사용해야 합니다. (현재=$flowRowCount)",
            flowRowCount >= 2
        )
    }

    @Test
    fun keywordManagerScreen_simplifiesInputUxAndHidesDeveloperSyntax() {
        val javaRoot = resolveAppJavaRoot()
        val kwSrc = File(
            javaRoot,
            "com/ddaeany0919/insightdeal/presentation/KeywordManagerScreen.kt"
        ).readText()
        val homeSrc = File(
            javaRoot,
            "com/ddaeany0919/insightdeal/presentation/home/HomeScreen.kt"
        ).readText()

        assertTrue(
            "KeywordManagerScreen 입력란은 웹·토스와 동일한 일반 사용자용 placeholder를 사용해야 합니다.",
            kwSrc.contains("키워드 입력 (예: 제로콜라, 에어팟)")
        )
        assertTrue(
            "KeywordManagerScreen 상세 조건 영역은 기본 접힘(false) 토글로 제공되어야 합니다.",
            kwSrc.contains("var isAdvancedFiltersOpen by remember { mutableStateOf(false) }") &&
                kwSrc.contains("상세 조건 (제외어·가격·쇼핑몰)") &&
                kwSrc.contains("buildSmartKeywordQuery(")
        )
        assertFalse(
            "개발자 문법 예시 placeholder 및 원시 문법 도움말/칩이 기본 UI에 노출되면 안 됩니다.",
            kwSrc.contains("예: 아이폰 -케이스 >=500000 :1500000 +인기") ||
                kwSrc.contains("+ 제외단어 (-단어)") ||
                kwSrc.contains("+ 최소금액 (>=가격)") ||
                kwSrc.contains("+ 상한금액 (:가격)") ||
                kwSrc.contains("🔥 인기만 (+인기)") ||
                kwSrc.contains("-제외어, >=최소금액, :최대금액, +인기")
        )
        assertTrue(
            "HomeScreen KeywordSettingsBottomSheet도 동일한 placeholder를 사용해야 합니다.",
            homeSrc.substringAfter("fun KeywordSettingsBottomSheet(")
                .substringBefore("fun CoupangSettingsDialog(")
                .contains("키워드 입력 (예: 제로콜라, 에어팟)")
        )
    }
}
