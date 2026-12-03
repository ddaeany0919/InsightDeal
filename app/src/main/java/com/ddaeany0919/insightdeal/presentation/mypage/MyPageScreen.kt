package com.ddaeany0919.insightdeal.presentation.mypage

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowForwardIos
import androidx.compose.material.icons.outlined.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import coil.compose.AsyncImage
import coil.request.ImageRequest
import com.ddaeany0919.insightdeal.data.LocalDataProvider
import com.ddaeany0919.insightdeal.models.DealItem
import com.ddaeany0919.insightdeal.network.ApiService
import com.ddaeany0919.insightdeal.network.NetworkModule
import com.ddaeany0919.insightdeal.presentation.A11yIconButton
import com.ddaeany0919.insightdeal.presentation.KeywordManagerViewModel
import com.ddaeany0919.insightdeal.presentation.community.CommunityBoardUiState
import com.ddaeany0919.insightdeal.presentation.community.CommunityBoardViewModel
import com.ddaeany0919.insightdeal.presentation.formatDisplayShippingFee
import com.ddaeany0919.insightdeal.presentation.formatPrice
import com.ddaeany0919.insightdeal.presentation.home.BrandPlaceholder
import com.ddaeany0919.insightdeal.presentation.home.KeywordSettingsBottomSheet
import com.ddaeany0919.insightdeal.presentation.home.NotificationHistoryBottomSheet
import com.ddaeany0919.insightdeal.presentation.mypage.history.MyCommentsUiState
import com.ddaeany0919.insightdeal.presentation.mypage.history.MyCommentsViewModel
import com.ddaeany0919.insightdeal.presentation.mypage.history.NotificationHistoryManager
import com.ddaeany0919.insightdeal.presentation.mypage.history.RecentDealManager
import com.ddaeany0919.insightdeal.presentation.theme.LocalInsightDealColors
import com.ddaeany0919.insightdeal.presentation.theme.PriceTextStyle
import com.ddaeany0919.insightdeal.presentation.wishlist.WishlistViewModel
import java.net.URLEncoder

private fun buildProxiedThumbUrl(rawUrl: String?, targetWidth: Int = 200): String? {
    return com.ddaeany0919.insightdeal.data.util.ImageUrlResolver.resolve(rawUrl, targetWidth = targetWidth)
}

private fun buildFallbackThumbUrl(rawUrl: String?): String? {
    return com.ddaeany0919.insightdeal.data.util.ImageUrlResolver.getFallbackBackendProxyUrl(rawUrl)
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun MyPageScreen(
    onNavigateToSettings: () -> Unit,
    onNavigateToWatchlist: () -> Unit,
    onNavigateToMyPosts: () -> Unit,
    onNavigateToMyComments: () -> Unit,
    onNavigateToRecentDeals: () -> Unit,
    navController: androidx.navigation.NavController? = null,
    wishlistViewModel: WishlistViewModel? = null
) {
    val context = LocalContext.current
    val semantic = LocalInsightDealColors.current
    val isLargeFontScale = LocalDensity.current.fontScale >= 1.3f
    val deviceUuid = remember {
        runCatching { LocalDataProvider.getDeviceUuid() }.getOrDefault("")
    }

    LaunchedEffect(Unit) {
        NotificationHistoryManager.init(context)
    }

    val recentDeals by RecentDealManager.recentDeals.collectAsState()

    val boardViewModel: CommunityBoardViewModel = androidx.lifecycle.viewmodel.compose.viewModel()
    val boardUiState by boardViewModel.uiState.collectAsState()
    LaunchedEffect(Unit) {
        boardViewModel.loadPosts()
    }
    val myPostsCount = if (boardUiState is CommunityBoardUiState.Success) {
        (boardUiState as CommunityBoardUiState.Success).posts.count {
            deviceUuid.isNotBlank() && it.userId == deviceUuid
        }
    } else 0

    val myCommentsViewModel: MyCommentsViewModel = androidx.lifecycle.viewmodel.compose.viewModel()
    val myCommentsUiState by myCommentsViewModel.uiState.collectAsState()
    LaunchedEffect(deviceUuid) {
        if (deviceUuid.isNotBlank()) {
            myCommentsViewModel.loadComments(deviceUuid)
        }
    }
    val myCommentsCount = if (myCommentsUiState is MyCommentsUiState.Success) {
        (myCommentsUiState as MyCommentsUiState.Success).comments.size
    } else 0

    val keywordViewModel: KeywordManagerViewModel = androidx.lifecycle.viewmodel.compose.viewModel()
    val keywords by keywordViewModel.keywords.collectAsState()
    val activeKeywordCount = remember(keywords) { keywords.count { it.isActive } }

    val deviceSyncViewModel: DeviceSyncViewModel = androidx.lifecycle.viewmodel.compose.viewModel()
    val syncUiState by deviceSyncViewModel.uiState.collectAsState()
    LaunchedEffect(syncUiState.syncCompletedSeq) {
        if (syncUiState.syncCompletedSeq > 0) {
            keywordViewModel.fetchKeywords()
            wishlistViewModel?.syncFromServer()
            NotificationHistoryManager.syncWithServer(context)
        }
    }

    var showNotificationHistory by remember { mutableStateOf(false) }
    var showKeywordDialog by remember { mutableStateOf(false) }
    var showDeviceSyncSheet by remember { mutableStateOf(false) }

    val api = remember { NetworkModule.createService<ApiService>() }
    var recommendedDeals by remember { mutableStateOf<List<DealItem>>(emptyList()) }

    LaunchedEffect(recentDeals) {
        try {
            val response = api.getCommunityHotDeals(limit = 40)
            if (response.isSuccessful) {
                val allDeals = response.body()?.deals.orEmpty().filter { !it.isClosed && it.price > 0 }
                val preferredCategories = recentDeals.mapNotNull { it.category }.distinct().take(3)
                val recentIds = recentDeals.map { it.id }.toSet()

                val matched = if (preferredCategories.isNotEmpty()) {
                    allDeals.filter { it.id !in recentIds && it.category in preferredCategories }
                } else {
                    emptyList()
                }
                recommendedDeals = (matched + allDeals.filter { it.id !in recentIds })
                    .distinctBy { it.id }
                    .take(3)
            }
        } catch (_: Exception) {
        }
    }

    Scaffold(
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        text = "내 정보",
                        style = MaterialTheme.typography.titleLarge.copy(
                            fontWeight = FontWeight.ExtraBold,
                            letterSpacing = (-0.5).sp
                        )
                    )
                },
                actions = {
                    A11yIconButton(
                        onClick = { showNotificationHistory = true },
                        contentDescription = "알림 내역"
                    ) {
                        Icon(
                            imageVector = Icons.Outlined.Notifications,
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.onBackground
                        )
                    }
                    A11yIconButton(
                        onClick = onNavigateToSettings,
                        contentDescription = "설정"
                    ) {
                        Icon(
                            imageVector = Icons.Outlined.Settings,
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.onBackground
                        )
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background,
                    titleContentColor = MaterialTheme.colorScheme.onBackground
                )
            )
        }
    ) { paddingValues ->
        LazyColumn(
            modifier = Modifier
                .fillMaxSize()
                .padding(paddingValues),
            contentPadding = PaddingValues(bottom = 36.dp)
        ) {
            // 1. 프로필 & 핵심 요약 카드
            item(key = "profile_summary_card") {
                Card(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp, vertical = 8.dp),
                    shape = RoundedCornerShape(18.dp),
                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.55f)),
                    elevation = CardDefaults.cardElevation(defaultElevation = 0.dp)
                ) {
                    Column(modifier = Modifier.padding(18.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Box(
                                modifier = Modifier
                                    .size(48.dp)
                                    .clip(CircleShape)
                                    .background(MaterialTheme.colorScheme.primary.copy(alpha = 0.12f)),
                                contentAlignment = Alignment.Center
                            ) {
                                Icon(
                                    imageVector = Icons.Outlined.Person,
                                    contentDescription = null,
                                    tint = MaterialTheme.colorScheme.primary,
                                    modifier = Modifier.size(24.dp)
                                )
                            }
                            Spacer(modifier = Modifier.width(14.dp))
                            Column(modifier = Modifier.weight(1f)) {
                                if (isLargeFontScale) {
                                    Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                        Text(
                                            text = "기기 기반 이용 중",
                                            style = MaterialTheme.typography.titleMedium.copy(
                                                fontSize = 17.sp,
                                                lineHeight = 23.sp,
                                                fontWeight = FontWeight.ExtraBold,
                                                letterSpacing = (-0.3).sp
                                            ),
                                            color = MaterialTheme.colorScheme.onSurface
                                        )
                                        Surface(
                                            shape = RoundedCornerShape(6.dp),
                                            color = MaterialTheme.colorScheme.surfaceVariant
                                        ) {
                                            Text(
                                                text = "기기 저장",
                                                fontSize = 11.sp,
                                                lineHeight = 15.sp,
                                                fontWeight = FontWeight.Bold,
                                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                                maxLines = 1,
                                                softWrap = false,
                                                modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp)
                                            )
                                        }
                                    }
                                } else {
                                    Row(
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                                    ) {
                                        Text(
                                            text = "기기 기반 이용 중",
                                            style = MaterialTheme.typography.titleMedium.copy(
                                                fontSize = 17.sp,
                                                lineHeight = 23.sp,
                                                fontWeight = FontWeight.ExtraBold,
                                                letterSpacing = (-0.3).sp
                                            ),
                                            color = MaterialTheme.colorScheme.onSurface,
                                            modifier = Modifier.weight(1f, fill = false)
                                        )
                                        Surface(
                                            shape = RoundedCornerShape(6.dp),
                                            color = MaterialTheme.colorScheme.surfaceVariant
                                        ) {
                                            Text(
                                                text = "기기 저장",
                                                fontSize = 11.sp,
                                                lineHeight = 15.sp,
                                                fontWeight = FontWeight.Bold,
                                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                                maxLines = 1,
                                                softWrap = false,
                                                modifier = Modifier.padding(horizontal = 6.dp, vertical = 2.dp)
                                            )
                                        }
                                    }
                                }
                                Spacer(modifier = Modifier.height(3.dp))
                                Text(
                                    text = "이 기기에 알림 설정과 관심 목록이 안전하게 저장됩니다.",
                                    style = MaterialTheme.typography.bodySmall.copy(
                                        letterSpacing = (-0.1).sp
                                    ),
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            }
                        }

                        Spacer(modifier = Modifier.height(16.dp))
                        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.45f))
                        Spacer(modifier = Modifier.height(14.dp))

                        if (isLargeFontScale) {
                            Column(
                                modifier = Modifier.fillMaxWidth(),
                                verticalArrangement = Arrangement.spacedBy(4.dp)
                            ) {
                                SummaryStatRowItem(
                                    label = "알림 키워드",
                                    value = "${activeKeywordCount}개",
                                    onClick = { navController?.navigate("keyword_alarm") }
                                )
                                HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f))
                                SummaryStatRowItem(
                                    label = "최근 본 딜",
                                    value = "${recentDeals.size}건",
                                    onClick = onNavigateToRecentDeals
                                )
                                HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f))
                                SummaryStatRowItem(
                                    label = "작성 글·댓글",
                                    value = "${myPostsCount + myCommentsCount}건",
                                    onClick = onNavigateToMyPosts
                                )
                            }
                        } else {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                horizontalArrangement = Arrangement.SpaceEvenly,
                                verticalAlignment = Alignment.CenterVertically
                            ) {
                                SummaryStatItem(
                                    modifier = Modifier.weight(1f),
                                    label = "알림 키워드",
                                    value = "${activeKeywordCount}개",
                                    onClick = { navController?.navigate("keyword_alarm") }
                                )
                                Box(
                                    modifier = Modifier
                                        .width(1.dp)
                                        .height(28.dp)
                                        .background(MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.45f))
                                )
                                SummaryStatItem(
                                    modifier = Modifier.weight(1f),
                                    label = "최근 본 딜",
                                    value = "${recentDeals.size}건",
                                    onClick = onNavigateToRecentDeals
                                )
                                Box(
                                    modifier = Modifier
                                        .width(1.dp)
                                        .height(28.dp)
                                        .background(MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.45f))
                                )
                                SummaryStatItem(
                                    modifier = Modifier.weight(1f),
                                    label = "작성 글·댓글",
                                    value = "${myPostsCount + myCommentsCount}건",
                                    onClick = onNavigateToMyPosts
                                )
                            }
                        }
                    }
                }
            }

            // 2. 최근 본 핫딜 섹션
            item(key = "recent_deals_section") {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(top = 16.dp, bottom = 8.dp)
                ) {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 18.dp),
                        horizontalArrangement = Arrangement.SpaceBetween,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Text(
                            text = "최근 본 핫딜",
                            style = MaterialTheme.typography.titleMedium.copy(
                                fontWeight = FontWeight.ExtraBold,
                                letterSpacing = (-0.3).sp
                            ),
                            color = MaterialTheme.colorScheme.onBackground,
                            modifier = Modifier.semantics { heading() }
                        )
                        if (recentDeals.isNotEmpty()) {
                            Box(
                                modifier = Modifier
                                    .heightIn(min = 48.dp)
                                    .clip(RoundedCornerShape(8.dp))
                                    .clickable { onNavigateToRecentDeals() }
                                    .padding(horizontal = 8.dp),
                                contentAlignment = Alignment.Center
                            ) {
                                Text(
                                    text = "전체보기",
                                    fontSize = 13.sp,
                                    lineHeight = 18.sp,
                                    color = MaterialTheme.colorScheme.primary,
                                    fontWeight = FontWeight.SemiBold
                                )
                            }
                        }
                    }
                    Spacer(modifier = Modifier.height(10.dp))

                    if (recentDeals.isEmpty()) {
                        Card(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 16.dp),
                            shape = RoundedCornerShape(14.dp),
                            colors = CardDefaults.cardColors(
                                containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.25f)
                            ),
                            border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.4f)),
                            elevation = CardDefaults.cardElevation(defaultElevation = 0.dp)
                        ) {
                            Box(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(vertical = 22.dp),
                                contentAlignment = Alignment.Center
                            ) {
                                Text(
                                    text = "최근 확인한 핫딜이 없습니다.",
                                    fontSize = 13.sp,
                                    lineHeight = 18.sp,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            }
                        }
                    } else {
                        LazyRow(
                            contentPadding = PaddingValues(horizontal = 16.dp),
                            horizontalArrangement = Arrangement.spacedBy(10.dp),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            items(
                                items = recentDeals.take(10),
                                key = { it.id },
                                contentType = { "recent_deal_card" }
                            ) { deal ->
                                val proxiedUrl = remember(deal.id, deal.imageUrl) {
                                    buildProxiedThumbUrl(deal.imageUrl, 200)
                                }
                                val fallbackUrl = remember(deal.id, deal.imageUrl) {
                                    buildFallbackThumbUrl(deal.imageUrl)
                                }
                                var activeRecentUrl by remember(proxiedUrl) { mutableStateOf(proxiedUrl) }
                                Card(
                                    modifier = Modifier
                                        .width(if (isLargeFontScale) 168.dp else 136.dp)
                                        .clickable { navController?.navigate("deal_detail/${deal.id}") },
                                    shape = RoundedCornerShape(14.dp),
                                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
                                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.5f)),
                                    elevation = CardDefaults.cardElevation(defaultElevation = 0.dp)
                                ) {
                                    Column(modifier = Modifier.padding(8.dp)) {
                                        Box(
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .height(86.dp)
                                                .clip(RoundedCornerShape(10.dp))
                                                .background(MaterialTheme.colorScheme.surfaceVariant)
                                        ) {
                                            if (!proxiedUrl.isNullOrBlank()) {
                                                AsyncImage(
                                                    model = ImageRequest.Builder(context)
                                                        .data(activeRecentUrl)
                                                        .crossfade(true)
                                                        .build(),
                                                    onError = {
                                                        if (fallbackUrl != null && activeRecentUrl != fallbackUrl) {
                                                            activeRecentUrl = fallbackUrl
                                                        }
                                                    },
                                                    contentDescription = null,
                                                    modifier = Modifier.fillMaxSize(),
                                                    contentScale = ContentScale.Crop
                                                )
                                            } else {
                                                BrandPlaceholder(
                                                    siteName = deal.siteName,
                                                    modifier = Modifier.fillMaxSize()
                                                )
                                            }
                                        }
                                        Spacer(modifier = Modifier.height(8.dp))
                                        Text(
                                            text = deal.title.replace(Regex("^[\\uD83C-\\uDBFF\\uDC00-\\uDFFF\\u2600-\\u27BF\\uFE0F]+\\s*"), ""),
                                            style = MaterialTheme.typography.bodySmall.copy(
                                                fontWeight = FontWeight.SemiBold,
                                                letterSpacing = (-0.2).sp
                                            ),
                                            maxLines = 2,
                                            overflow = TextOverflow.Ellipsis,
                                            color = MaterialTheme.colorScheme.onSurface
                                        )
                                        Spacer(modifier = Modifier.height(2.dp))
                                        Text(
                                            text = formatPrice(deal.price, deal.currency, deal.title),
                                            style = PriceTextStyle.copy(
                                                fontSize = 12.sp,
                                                lineHeight = 16.sp,
                                                fontWeight = FontWeight.ExtraBold
                                            ),
                                            color = semantic.priceAccent
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // 3. 관심 카테고리 추천 딜 섹션 (실제 데이터 기반)
            if (recommendedDeals.isNotEmpty()) {
                item(key = "recommended_deals_section") {
                    Column(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(horizontal = 16.dp, vertical = 12.dp)
                    ) {
                        Text(
                            text = "주목할 만한 인기 핫딜",
                            style = MaterialTheme.typography.titleMedium.copy(
                                fontWeight = FontWeight.ExtraBold,
                                letterSpacing = (-0.3).sp
                            ),
                            color = MaterialTheme.colorScheme.onBackground,
                            modifier = Modifier
                                .padding(horizontal = 2.dp)
                                .semantics { heading() }
                        )
                        Spacer(modifier = Modifier.height(10.dp))
                        Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                            recommendedDeals.forEach { deal ->
                                val proxiedUrl = remember(deal.id, deal.imageUrl) {
                                    buildProxiedThumbUrl(deal.imageUrl, 200)
                                }
                                val fallbackUrl = remember(deal.id, deal.imageUrl) {
                                    buildFallbackThumbUrl(deal.imageUrl)
                                }
                                var activeRecUrl by remember(proxiedUrl) { mutableStateOf(proxiedUrl) }
                                Card(
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .clickable { navController?.navigate("deal_detail/${deal.id}") },
                                    shape = RoundedCornerShape(14.dp),
                                    colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
                                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.5f)),
                                    elevation = CardDefaults.cardElevation(defaultElevation = 0.dp)
                                ) {
                                    Row(
                                        modifier = Modifier.padding(12.dp),
                                        verticalAlignment = Alignment.CenterVertically
                                    ) {
                                        Box(
                                            modifier = Modifier
                                                .size(56.dp)
                                                .clip(RoundedCornerShape(10.dp))
                                                .background(MaterialTheme.colorScheme.surfaceVariant)
                                        ) {
                                            if (!proxiedUrl.isNullOrBlank()) {
                                                AsyncImage(
                                                    model = ImageRequest.Builder(context)
                                                        .data(activeRecUrl)
                                                        .crossfade(true)
                                                        .build(),
                                                    onError = {
                                                        if (fallbackUrl != null && activeRecUrl != fallbackUrl) {
                                                            activeRecUrl = fallbackUrl
                                                        }
                                                    },
                                                    contentDescription = null,
                                                    modifier = Modifier.fillMaxSize(),
                                                    contentScale = ContentScale.Crop
                                                )
                                            } else {
                                                BrandPlaceholder(
                                                    siteName = deal.siteName,
                                                    modifier = Modifier.fillMaxSize()
                                                )
                                            }
                                        }
                                        Spacer(modifier = Modifier.width(12.dp))
                                        Column(modifier = Modifier.weight(1f)) {
                                            Row(
                                                verticalAlignment = Alignment.CenterVertically,
                                                horizontalArrangement = Arrangement.spacedBy(6.dp)
                                            ) {
                                                Surface(
                                                    shape = RoundedCornerShape(4.dp),
                                                    color = MaterialTheme.colorScheme.surfaceVariant
                                                ) {
                                                    Text(
                                                        text = deal.siteName.substringBefore(",").trim(),
                                                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                                                        fontSize = 11.sp,
                                                        lineHeight = 15.sp,
                                                        fontWeight = FontWeight.Bold,
                                                        modifier = Modifier.padding(horizontal = 5.dp, vertical = 2.dp)
                                                    )
                                                }
                                                val cleanedShip = formatDisplayShippingFee(deal.shippingFee)
                                                val shipLabel = when {
                                                    cleanedShip == null || cleanedShip == "배송비 확인 필요" || cleanedShip == "배송비확인필요" -> null
                                                    cleanedShip in listOf("0", "0원", "무배", "무료", "무료배송") -> "배송비: 무료"
                                                    cleanedShip.startsWith("배송비") -> cleanedShip
                                                    else -> "배송비: ${cleanedShip.replace("무료배송", "무료")}"
                                                }
                                                if (shipLabel != null) {
                                                    Text(
                                                        text = shipLabel,
                                                        fontSize = 11.sp,
                                                        lineHeight = 15.sp,
                                                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                                                        maxLines = 1,
                                                        overflow = TextOverflow.Ellipsis
                                                    )
                                                }
                                            }
                                            Spacer(modifier = Modifier.height(4.dp))
                                            Text(
                                                text = deal.title.replace(Regex("^[\\uD83C-\\uDBFF\\uDC00-\\uDFFF\\u2600-\\u27BF\\uFE0F]+\\s*"), ""),
                                                fontSize = 13.sp,
                                                lineHeight = 18.sp,
                                                fontWeight = FontWeight.Bold,
                                                color = MaterialTheme.colorScheme.onSurface,
                                                maxLines = 2,
                                                overflow = TextOverflow.Ellipsis,
                                                letterSpacing = (-0.2).sp
                                            )
                                            Spacer(modifier = Modifier.height(2.dp))
                                            Text(
                                                text = formatPrice(deal.price, deal.currency, deal.title),
                                                style = PriceTextStyle.copy(
                                                    fontSize = 13.sp,
                                                    lineHeight = 18.sp,
                                                    fontWeight = FontWeight.ExtraBold
                                                ),
                                                color = semantic.priceAccent
                                            )
                                        }
                                        Icon(
                                            imageVector = Icons.AutoMirrored.Filled.ArrowForwardIos,
                                            contentDescription = null,
                                            modifier = Modifier.size(13.dp),
                                            tint = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.45f)
                                        )
                                    }
                                }
                            }
                        }
                    }
                }
            }

            // 4. 나의 활동 및 관리 메뉴
            item(key = "my_activity_menu") {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 16.dp, vertical = 12.dp)
                ) {
                    Text(
                        text = "활동 및 관리",
                        style = MaterialTheme.typography.titleMedium.copy(
                            fontWeight = FontWeight.ExtraBold,
                            letterSpacing = (-0.3).sp
                        ),
                        color = MaterialTheme.colorScheme.onBackground,
                        modifier = Modifier
                            .padding(horizontal = 2.dp, vertical = 6.dp)
                            .semantics { heading() }
                    )

                    Card(
                        shape = RoundedCornerShape(16.dp),
                        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
                        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.55f)),
                        elevation = CardDefaults.cardElevation(defaultElevation = 0.dp),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Column(modifier = Modifier.padding(horizontal = 14.dp, vertical = 4.dp)) {
                            MyPageMenuItem(
                                icon = Icons.Outlined.Sync,
                                iconColor = MaterialTheme.colorScheme.primary,
                                title = "다른 기기와 동기화",
                                value = "6자리 코드",
                                onClick = {
                                    deviceSyncViewModel.clearFeedback()
                                    showDeviceSyncSheet = true
                                }
                            )
                            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f))
                            MyPageMenuItem(
                                icon = Icons.Outlined.FavoriteBorder,
                                title = "관심 상품 목록 (찜)",
                                onClick = onNavigateToWatchlist
                            )
                            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f))
                            MyPageMenuItem(
                                icon = Icons.Outlined.NotificationsActive,
                                title = "키워드 알림 관리",
                                value = if (activeKeywordCount > 0) "${activeKeywordCount}개 활성" else "설정",
                                onClick = { navController?.navigate("keyword_alarm") }
                            )
                            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f))
                            MyPageMenuItem(
                                icon = Icons.Outlined.History,
                                title = "최근 본 핫딜 내역",
                                value = "${recentDeals.size}건",
                                onClick = onNavigateToRecentDeals
                            )
                            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f))
                            MyPageMenuItem(
                                icon = Icons.Outlined.Article,
                                title = "내가 작성한 게시글",
                                value = "${myPostsCount}건",
                                onClick = onNavigateToMyPosts
                            )
                            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f))
                            MyPageMenuItem(
                                icon = Icons.Outlined.ChatBubbleOutline,
                                title = "내가 작성한 댓글",
                                value = "${myCommentsCount}건",
                                onClick = onNavigateToMyComments
                            )
                            HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.35f))
                            MyPageMenuItem(
                                icon = Icons.Outlined.Settings,
                                title = "앱 환경설정",
                                onClick = onNavigateToSettings
                            )
                        }
                    }
                }
            }
        }
    }

    if (showNotificationHistory) {
        NotificationHistoryBottomSheet(
            onDismiss = { showNotificationHistory = false },
            onNavigateToKeywordSettings = {
                showNotificationHistory = false
                showKeywordDialog = true
            },
            onOpenUrlInWebView = { url ->
                showNotificationHistory = false
                val lowerUrl = url.lowercase()
                val isCommunityPost = listOf(
                    "ppomppu.co.kr", "fmkorea.com", "quasarzone.com",
                    "ruliweb.com", "clien.net", "bbasak.com",
                    "dealbada.com", "eomisae.co.kr", "coolenjoy.net",
                    "arca.live"
                ).any { lowerUrl.contains(it) }
                if (isCommunityPost && navController != null) {
                    val encodedUrl = URLEncoder.encode(url, "UTF-8")
                    navController.navigate("webview/$encodedUrl")
                } else {
                    com.ddaeany0919.insightdeal.utils.CustomTabLauncher.launchShoppingUrl(context, url)
                }
            }
        )
    }

    if (showKeywordDialog) {
        KeywordSettingsBottomSheet(
            onDismiss = { showKeywordDialog = false },
            keywordViewModel = keywordViewModel
        )
    }

    if (showDeviceSyncSheet) {
        DeviceSyncBottomSheet(
            uiState = syncUiState,
            onIssueCode = { deviceSyncViewModel.issuePairingCode() },
            onClaimCode = { code -> deviceSyncViewModel.claimPairingCode(code) },
            onDismiss = { showDeviceSyncSheet = false }
        )
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun DeviceSyncBottomSheet(
    uiState: DeviceSyncUiState,
    onIssueCode: () -> Unit,
    onClaimCode: (String) -> Unit,
    onDismiss: () -> Unit
) {
    var selectedTab by remember { mutableIntStateOf(0) }
    var inputCode by remember { mutableStateOf("") }
    val clipboardManager = LocalClipboardManager.current
    val semantic = LocalInsightDealColors.current
    var copiedNotice by remember { mutableStateOf(false) }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true),
        containerColor = MaterialTheme.colorScheme.surface,
        dragHandle = { BottomSheetDefaults.DragHandle() }
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .navigationBarsPadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp, vertical = 8.dp)
                .padding(bottom = 28.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            Text(
                text = "다른 기기와 동기화",
                style = MaterialTheme.typography.headlineMedium.copy(
                    fontWeight = FontWeight.ExtraBold
                ),
                color = MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.semantics { heading() }
            )
            Text(
                text = "로그인 없이 6자리 일회성 코드로 웹·토스·다른 안드로이드 기기와 관심 목록, 키워드, 방해금지 설정을 바로 연결할 수 있어요.",
                fontSize = 12.5.sp,
                lineHeight = 18.sp,
                color = semantic.textMuted
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                listOf("내 코드 발급", "코드 입력하기").forEachIndexed { idx, label ->
                    val isSelected = selectedTab == idx
                    Surface(
                        onClick = { selectedTab = idx },
                        shape = RoundedCornerShape(10.dp),
                        color = if (isSelected) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.surfaceVariant,
                        modifier = Modifier
                            .weight(1f)
                            .heightIn(min = 48.dp)
                            .semantics {
                                role = Role.Tab
                                selected = isSelected
                            }
                    ) {
                        Box(
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 8.dp),
                            contentAlignment = Alignment.Center
                        ) {
                            Text(
                                text = label,
                                fontSize = 13.5.sp,
                                lineHeight = 18.sp,
                                fontWeight = FontWeight.Bold,
                                textAlign = TextAlign.Center,
                                maxLines = 2,
                                color = if (isSelected) MaterialTheme.colorScheme.onPrimary else MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                    }
                }
            }

            if (selectedTab == 0) {
                Surface(
                    shape = RoundedCornerShape(14.dp),
                    color = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.5f),
                    border = BorderStroke(1.dp, semantic.cardBorder),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Column(
                        modifier = Modifier.padding(16.dp),
                        horizontalAlignment = Alignment.CenterHorizontally,
                        verticalArrangement = Arrangement.spacedBy(10.dp)
                    ) {
                        val issuedCode = uiState.issuedCode
                        if (issuedCode.isNullOrBlank()) {
                            Text(
                                text = "발급 버튼을 누르면 10분간 유효한 6자리 일회성 코드가 생성됩니다.",
                                fontSize = 12.5.sp,
                                lineHeight = 18.sp,
                                color = semantic.textMuted,
                                textAlign = TextAlign.Center
                            )
                        } else {
                            val mins = uiState.remainingSec / 60
                            val secs = uiState.remainingSec % 60
                            Text(
                                text = issuedCode.chunked(3).joinToString(" "),
                                style = PriceTextStyle.copy(
                                    fontSize = 30.sp,
                                    lineHeight = 36.sp,
                                    fontWeight = FontWeight.ExtraBold,
                                    letterSpacing = 3.sp
                                ),
                                color = MaterialTheme.colorScheme.primary
                            )
                            Text(
                                text = if (uiState.remainingSec > 0) {
                                    String.format(java.util.Locale.ROOT, "남은 시간 %02d:%02d", mins, secs)
                                } else {
                                    "코드가 만료되었어요. 새로 발급해 주세요."
                                },
                                fontSize = 12.sp,
                                lineHeight = 16.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = if (uiState.remainingSec > 0) semantic.success else semantic.danger
                            )
                            OutlinedButton(
                                onClick = {
                                    clipboardManager.setText(AnnotatedString(issuedCode))
                                    copiedNotice = true
                                },
                                modifier = Modifier.heightIn(min = 48.dp)
                            ) {
                                Text(
                                    text = if (copiedNotice) "복사됨" else "코드 복사",
                                    fontWeight = FontWeight.SemiBold
                                )
                            }
                        }

                        if (!uiState.issueError.isNullOrBlank()) {
                            Text(
                                text = uiState.issueError,
                                fontSize = 12.sp,
                                lineHeight = 16.sp,
                                color = semantic.danger,
                                textAlign = TextAlign.Center
                            )
                        }

                        Button(
                            onClick = {
                                copiedNotice = false
                                onIssueCode()
                            },
                            enabled = !uiState.isIssuing,
                            modifier = Modifier
                                .fillMaxWidth()
                                .heightIn(min = 48.dp),
                            shape = RoundedCornerShape(12.dp)
                        ) {
                            if (uiState.isIssuing) {
                                CircularProgressIndicator(
                                    modifier = Modifier.size(18.dp),
                                    strokeWidth = 2.dp,
                                    color = MaterialTheme.colorScheme.onPrimary
                                )
                            } else {
                                Text(
                                    text = if (uiState.issuedCode.isNullOrBlank()) "6자리 코드 발급" else "새 코드 다시 발급",
                                    fontWeight = FontWeight.Bold
                                )
                            }
                        }
                    }
                }
            } else {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    OutlinedTextField(
                        value = inputCode,
                        onValueChange = { raw ->
                            inputCode = raw.filter { it.isDigit() }.take(6)
                        },
                        label = { Text("6자리 동기화 코드 입력") },
                        placeholder = { Text("예: 482910") },
                        singleLine = true,
                        keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(
                            keyboardType = KeyboardType.Number
                        ),
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(12.dp)
                    )

                    if (!uiState.claimError.isNullOrBlank()) {
                        Surface(
                            shape = RoundedCornerShape(10.dp),
                            color = semantic.dangerContainer,
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Text(
                                text = uiState.claimError,
                                fontSize = 12.5.sp,
                                lineHeight = 18.sp,
                                color = semantic.onDangerContainer,
                                modifier = Modifier.padding(12.dp)
                            )
                        }
                    }

                    if (!uiState.claimSuccessMessage.isNullOrBlank()) {
                        Surface(
                            shape = RoundedCornerShape(10.dp),
                            color = semantic.successContainer,
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Text(
                                text = uiState.claimSuccessMessage,
                                fontSize = 12.5.sp,
                                lineHeight = 18.sp,
                                fontWeight = FontWeight.SemiBold,
                                color = semantic.onSuccessContainer,
                                modifier = Modifier.padding(12.dp)
                            )
                        }
                    }

                    Button(
                        onClick = { onClaimCode(inputCode) },
                        enabled = !uiState.isClaiming && inputCode.length == 6,
                        modifier = Modifier
                            .fillMaxWidth()
                            .heightIn(min = 48.dp),
                        shape = RoundedCornerShape(12.dp)
                    ) {
                        if (uiState.isClaiming) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(18.dp),
                                strokeWidth = 2.dp,
                                color = MaterialTheme.colorScheme.onPrimary
                            )
                        } else {
                            Text("동기화 연결하기", fontWeight = FontWeight.Bold)
                        }
                    }
                }
            }
        }
    }
}

@Composable
private fun SummaryStatItem(
    modifier: Modifier = Modifier,
    label: String,
    value: String,
    onClick: () -> Unit
) {
    Column(
        modifier = modifier
            .heightIn(min = 48.dp)
            .clip(RoundedCornerShape(10.dp))
            .clickable(onClick = onClick)
            .padding(vertical = 4.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.Center
    ) {
        Text(
            text = value,
            fontSize = 15.sp,
            lineHeight = 20.sp,
            fontWeight = FontWeight.ExtraBold,
            color = MaterialTheme.colorScheme.onSurface
        )
        Spacer(modifier = Modifier.height(2.dp))
        Text(
            text = label,
            fontSize = 11.5.sp,
            lineHeight = 15.sp,
            fontWeight = FontWeight.Medium,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
    }
}

@Composable
private fun SummaryStatRowItem(
    label: String,
    value: String,
    onClick: () -> Unit
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 48.dp)
            .clip(RoundedCornerShape(10.dp))
            .clickable(onClick = onClick)
            .padding(horizontal = 4.dp, vertical = 8.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically
    ) {
        Text(
            text = label,
            style = MaterialTheme.typography.bodyMedium.copy(
                fontWeight = FontWeight.Medium
            ),
            color = MaterialTheme.colorScheme.onSurfaceVariant,
            modifier = Modifier.weight(1f)
        )
        Spacer(modifier = Modifier.width(8.dp))
        Text(
            text = value,
            style = MaterialTheme.typography.titleSmall.copy(
                fontWeight = FontWeight.ExtraBold
            ),
            color = MaterialTheme.colorScheme.onSurface
        )
    }
}

@Composable
fun MyPageMenuItem(
    icon: ImageVector,
    title: String,
    value: String? = null,
    iconColor: Color = MaterialTheme.colorScheme.onSurfaceVariant,
    textColor: Color = MaterialTheme.colorScheme.onSurface,
    onClick: () -> Unit
) {
    val isLargeFontScale = LocalDensity.current.fontScale >= 1.3f
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 48.dp)
            .clickable(onClick = onClick)
            .padding(vertical = 14.dp, horizontal = 4.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Icon(
            imageVector = icon,
            contentDescription = null,
            modifier = Modifier.size(20.dp),
            tint = iconColor
        )
        Spacer(modifier = Modifier.width(12.dp))
        if (isLargeFontScale && value != null) {
            Column(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(2.dp)
            ) {
                Text(
                    text = title,
                    style = MaterialTheme.typography.bodyMedium.copy(
                        fontWeight = FontWeight.SemiBold,
                        letterSpacing = (-0.2).sp
                    ),
                    color = textColor
                )
                Text(
                    text = value,
                    style = MaterialTheme.typography.bodySmall.copy(
                        fontWeight = FontWeight.Medium
                    ),
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            Spacer(modifier = Modifier.width(6.dp))
        } else {
            Text(
                text = title,
                style = MaterialTheme.typography.bodyMedium.copy(
                    fontWeight = FontWeight.SemiBold,
                    letterSpacing = (-0.2).sp
                ),
                color = textColor,
                modifier = Modifier.weight(1f)
            )
            if (value != null) {
                Text(
                    text = value,
                    fontSize = 13.sp,
                    lineHeight = 18.sp,
                    fontWeight = FontWeight.Medium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Spacer(modifier = Modifier.width(6.dp))
            }
        }
        Icon(
            imageVector = Icons.AutoMirrored.Filled.ArrowForwardIos,
            contentDescription = null,
            modifier = Modifier.size(13.dp),
            tint = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = 0.4f)
        )
    }
}
