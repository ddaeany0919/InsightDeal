package com.ddaeany0919.insightdeal.presentation

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.os.Build
import android.widget.Toast
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.Spring
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.spring
import androidx.compose.animation.core.tween
import androidx.compose.animation.expandVertically
import androidx.compose.animation.expandHorizontally
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.shrinkVertically
import androidx.compose.animation.shrinkHorizontally
import kotlinx.coroutines.launch
import kotlinx.coroutines.delay
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.CheckCircle
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowUp
import androidx.compose.material.icons.filled.Notifications
import androidx.compose.material.icons.filled.NotificationsActive
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.composed
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.lifecycle.viewmodel.compose.viewModel
import com.ddaeany0919.insightdeal.presentation.components.DndTimePickerDialog
import com.ddaeany0919.insightdeal.presentation.theme.LocalInsightDealColors

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun KeywordManagerScreen(
    onNavigateBack: () -> Unit,
    viewModel: KeywordManagerViewModel = viewModel()
) {
    val context = LocalContext.current
    val haptic = LocalHapticFeedback.current
    val isLargeFontScale = LocalDensity.current.fontScale >= 1.3f
    val coroutineScope = rememberCoroutineScope()

    // ViewModel StateFlow 구독
    val keywords by viewModel.keywords.collectAsState()
    val isLoading by viewModel.isLoading.collectAsState()
    val errorMessage by viewModel.errorMessage.collectAsState()

    val dndEnabled by viewModel.dndEnabled.collectAsState()
    val dndStartTime by viewModel.dndStartTime.collectAsState()
    val dndEndTime by viewModel.dndEndTime.collectAsState()

    // 🗓️ 요일별 DND 설정을 위한 StateFlow 구독
    val weekDndSettings by viewModel.weekDndSettings.collectAsState()
    val testPushState by viewModel.testPushState.collectAsStateWithLifecycle()
    val snackbarHostState = remember { SnackbarHostState() }
    var selectedDayKey by remember { mutableStateOf("mon") }

    LaunchedEffect(testPushState.feedbackSeq) {
        val feedback = testPushState.message
        if (testPushState.feedbackSeq > 0 && !feedback.isNullOrBlank()) {
            snackbarHostState.showSnackbar(
                message = feedback,
                duration = SnackbarDuration.Short
            )
            viewModel.clearTestPushFeedback()
        }
    }

    var keywordInput by remember { mutableStateOf("") }
    var isAdvancedFiltersOpen by remember { mutableStateOf(false) }
    var excludeInput by remember { mutableStateOf("") }
    var minPriceInput by remember { mutableStateOf("") }
    var maxPriceInput by remember { mutableStateOf("") }
    var shopFilterInput by remember { mutableStateOf("") }
    var onlyHotInput by remember { mutableStateOf(false) }

    val submitKeyword = {
        val composedKeyword = buildSmartKeywordQuery(
            baseKeyword = keywordInput,
            excludeWords = excludeInput,
            minPrice = minPriceInput,
            maxPrice = maxPriceInput,
            shopFilter = shopFilterInput,
            onlyHot = onlyHotInput
        )
        if (composedKeyword.isNotBlank()) {
            viewModel.addKeyword(composedKeyword)
            keywordInput = ""
            excludeInput = ""
            minPriceInput = ""
            maxPriceInput = ""
            shopFilterInput = ""
            onlyHotInput = false
        }
    }

    // 시간 피커 다이얼로그용 상태
    var showTimePickerDialog by remember { mutableStateOf(false) }
    // timePickerTarget: "global_start", "global_end", "day_start_[dayKey]", "day_end_[dayKey]"
    var timePickerTarget by remember { mutableStateOf("global_start") }

    // 권한 관련 상태 및 다이얼로그 제어
    var showPermissionGuideDialog by remember { mutableStateOf(false) }

    // Android 13+ 알림 런타임 권한 요청 런처
    val permissionLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.RequestPermission()
    ) { isGranted: Boolean ->
        if (isGranted) {
            Toast.makeText(context, "알림 권한이 허용되었어요.", Toast.LENGTH_SHORT).show()
        } else {
            Toast.makeText(context, "알림 권한이 꺼져 있어요. 기기 설정에서 허용할 수 있어요.", Toast.LENGTH_LONG).show()
        }
    }

    // 권한 여부 체크 함수
    fun hasNotificationPermission(ctx: Context): Boolean {
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            ContextCompat.checkSelfPermission(
                ctx,
                Manifest.permission.POST_NOTIFICATIONS
            ) == PackageManager.PERMISSION_GRANTED
        } else {
            true
        }
    }

    // 최초 진입 시 알림 권한 체크 후 없으면 Toss 스타일 설득 다이얼로그 팝업
    LaunchedEffect(Unit) {
        if (!hasNotificationPermission(context)) {
            showPermissionGuideDialog = true
        }
    }

    // 에러 발생 시 알림 다이얼로그
    if (errorMessage != null) {
        AlertDialog(
            onDismissRequest = { viewModel.clearError() },
            title = { Text("알림", fontWeight = FontWeight.Bold) },
            text = { Text(errorMessage!!) },
            confirmButton = {
                TextButton(onClick = { viewModel.clearError() }) { Text("확인") }
            }
        )
    }

    // Toss 스타일 프리미엄 알림 권한 가이드 다이얼로그 (유저 설득형)
    if (showPermissionGuideDialog) {
        AlertDialog(
            onDismissRequest = { showPermissionGuideDialog = false },
            confirmButton = {
                Button(
                    onClick = {
                        showPermissionGuideDialog = false
                        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                            permissionLauncher.launch(Manifest.permission.POST_NOTIFICATIONS)
                        }
                    },
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 52.dp),
                    shape = RoundedCornerShape(16.dp),
                    colors = ButtonDefaults.buttonColors(
                        containerColor = MaterialTheme.colorScheme.primary
                    )
                ) {
                    Text("알림 켜기", fontWeight = FontWeight.Bold, fontSize = 16.sp)
                }
            },
            dismissButton = {
                TextButton(
                    onClick = { showPermissionGuideDialog = false },
                    modifier = Modifier
                        .fillMaxWidth()
                        .heightIn(min = 48.dp)
                ) {
                    Text(
                        "나중에 설정할게요",
                        color = LocalInsightDealColors.current.textMuted,
                        fontSize = 14.sp
                    )
                }
            },
            title = {
                Column(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalAlignment = Alignment.CenterHorizontally
                ) {
                    Box(
                        modifier = Modifier
                            .size(56.dp)
                            .clip(RoundedCornerShape(18.dp))
                            .background(MaterialTheme.colorScheme.primary),
                        contentAlignment = Alignment.Center
                    ) {
                        Icon(
                            imageVector = Icons.Default.NotificationsActive,
                            contentDescription = null,
                            tint = MaterialTheme.colorScheme.onPrimary,
                            modifier = Modifier.size(32.dp)
                        )
                    }
                    Spacer(modifier = Modifier.height(16.dp))
                    Text(
                        text = "특가 타이밍을 가장 먼저 알려드릴게요",
                        style = MaterialTheme.typography.titleLarge.copy(
                            fontWeight = FontWeight.Black
                        ),
                        textAlign = TextAlign.Center
                    )
                }
            },
            text = {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .verticalScroll(rememberScrollState())
                        .padding(top = 8.dp)
                ) {
                    Text(
                        text = "알림을 허용하시면 이런 혜택을 드려요.",
                        fontWeight = FontWeight.Bold,
                        fontSize = 14.sp,
                        color = MaterialTheme.colorScheme.onSurface,
                        modifier = Modifier.padding(bottom = 12.dp)
                    )

                    // 혜택 리스트
                    val benefits = listOf(
                        "등록한 키워드가 포함된 특가가 올라오면 바로 알려드려요",
                        "방해금지 시간을 설정하면 해제 시각(기본 08:00)에 밤사이 놓친 핫딜을 1건으로 요약해 받아볼 수 있어요",
                        "인기 상품이 품절되기 전에 빠르게 확인할 수 있어요"
                    )
                    benefits.forEach { benefit ->
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(vertical = 4.dp),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Icon(
                                imageVector = Icons.Default.CheckCircle,
                                contentDescription = null,
                                tint = MaterialTheme.colorScheme.primary,
                                modifier = Modifier.size(18.dp)
                            )
                            Spacer(modifier = Modifier.width(8.dp))
                            Text(
                                text = benefit,
                                fontSize = 13.sp,
                                lineHeight = 18.sp,
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                fontWeight = FontWeight.Medium
                            )
                        }
                    }

                    Spacer(modifier = Modifier.height(16.dp))

                    // 법적 고지 문구
                    Text(
                        text = "본 알림 서비스는 정보통신망법(제50조)을 준수하며, 야간 시간대(21:00 ~ 익일 08:00)의 광고성 푸시는 수신 동의 여부와 관계없이 설정된 방해금지 규칙에 따라 완전히 필터링됩니다.",
                        fontSize = 11.sp,
                        color = LocalInsightDealColors.current.textMuted,
                        lineHeight = 16.sp,
                        textAlign = TextAlign.Center
                    )
                }
            },
            shape = RoundedCornerShape(28.dp),
            modifier = Modifier.padding(horizontal = 8.dp)
        )
    }

    // 공용 Compose Material 3 DndTimePickerDialog (24시간제 · Locale.ROOT · 에메랄드 테마 · 200% fontScale 대응)
    if (showTimePickerDialog) {
        val initialTimeStr = when {
            timePickerTarget == "global_start" -> dndStartTime
            timePickerTarget == "global_end" -> dndEndTime
            timePickerTarget.startsWith("day_start_") -> {
                val dayKey = timePickerTarget.removePrefix("day_start_")
                getDaySetting(weekDndSettings, dayKey).start
            }
            timePickerTarget.startsWith("day_end_") -> {
                val dayKey = timePickerTarget.removePrefix("day_end_")
                getDaySetting(weekDndSettings, dayKey).end
            }
            else -> "22:00"
        }
        val pickerTitle = when {
            timePickerTarget == "global_start" -> "방해금지 시작 시간"
            timePickerTarget == "global_end" -> "방해금지 종료 시간"
            timePickerTarget.startsWith("day_start_") -> {
                val dayKey = timePickerTarget.removePrefix("day_start_")
                val dayName = getDayNameKor(dayKey)
                "${dayName}요일 방해금지 시작 시간"
            }
            timePickerTarget.startsWith("day_end_") -> {
                val dayKey = timePickerTarget.removePrefix("day_end_")
                val dayName = getDayNameKor(dayKey)
                "${dayName}요일 방해금지 종료 시간"
            }
            else -> "시간 설정"
        }
        val isEndTarget = timePickerTarget == "global_end" || timePickerTarget.startsWith("day_end_")

        DndTimePickerDialog(
            title = pickerTitle,
            initialTime = initialTimeStr,
            defaultHour = if (isEndTarget) 8 else 22,
            defaultMinute = 0,
            onDismiss = { showTimePickerDialog = false },
            onConfirm = { formattedTime ->
                when {
                    timePickerTarget == "global_start" -> {
                        viewModel.updateDndSettings(enabled = dndEnabled, startTime = formattedTime, endTime = dndEndTime)
                    }
                    timePickerTarget == "global_end" -> {
                        viewModel.updateDndSettings(enabled = dndEnabled, startTime = dndStartTime, endTime = formattedTime)
                    }
                    timePickerTarget.startsWith("day_start_") -> {
                        val dayKey = timePickerTarget.removePrefix("day_start_")
                        val currentSetting = getDaySetting(weekDndSettings, dayKey)
                        val updatedSetting = currentSetting.copy(start = formattedTime)
                        val newWeekSettings = updateWeekDndSetting(weekDndSettings, dayKey, updatedSetting)
                        viewModel.updateWeekDndSettings(newWeekSettings)
                    }
                    timePickerTarget.startsWith("day_end_") -> {
                        val dayKey = timePickerTarget.removePrefix("day_end_")
                        val currentSetting = getDaySetting(weekDndSettings, dayKey)
                        val updatedSetting = currentSetting.copy(end = formattedTime)
                        val newWeekSettings = updateWeekDndSetting(weekDndSettings, dayKey, updatedSetting)
                        viewModel.updateWeekDndSettings(newWeekSettings)
                    }
                }
                showTimePickerDialog = false
            }
        )
    }

    Scaffold(
        modifier = Modifier.imePadding(),
        snackbarHost = { SnackbarHost(hostState = snackbarHostState) },
        topBar = {
            TopAppBar(
                title = {
                    Text(
                        text = "키워드 및 알림 설정",
                        style = MaterialTheme.typography.titleLarge.copy(
                            fontWeight = FontWeight.Bold
                        )
                    )
                },
                navigationIcon = {
                    IconButton(onClick = onNavigateBack) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, contentDescription = "뒤로가기")
                    }
                },
                colors = TopAppBarDefaults.topAppBarColors(
                    containerColor = MaterialTheme.colorScheme.background
                )
            )
        }
    ) { padding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(padding)
                .padding(horizontal = 20.dp, vertical = 8.dp)
        ) {
            // LazyColumn으로 감싸 스크롤이 가능하게 구조적 확장 (키보드 팝업이나 요일별 상세 추가로 인한 오버플로우 방지)
            LazyColumn(
                modifier = Modifier
                    .fillMaxWidth()
                    .weight(1f),
                verticalArrangement = Arrangement.spacedBy(16.dp),
                contentPadding = PaddingValues(bottom = 24.dp)
            ) {
                // 💎 Toss 스타일 프리미엄 방해금지(DND) 카드 레이아웃
                item {
                    Card(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(20.dp)),
                        colors = CardDefaults.cardColors(
                            containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.4f)
                        ),
                        border = CardDefaults.outlinedCardBorder(enabled = true)
                    ) {
                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(20.dp)
                        ) {
                            Row(
                                modifier = Modifier.fillMaxWidth(),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.SpaceBetween
                            ) {
                                Column(modifier = Modifier.weight(1f)) {
                                    if (isLargeFontScale) {
                                        Column(
                                            modifier = Modifier.fillMaxWidth(),
                                            verticalArrangement = Arrangement.spacedBy(6.dp)
                                        ) {
                                            Text(
                                                text = "야간 알림 차단 (방해금지 시간)",
                                                style = MaterialTheme.typography.titleMedium.copy(
                                                    fontWeight = FontWeight.Bold
                                                ),
                                                color = MaterialTheme.colorScheme.onSurface,
                                                modifier = Modifier.semantics { heading() }
                                            )
                                            if (dndEnabled) {
                                                Surface(
                                                    shape = RoundedCornerShape(30.dp),
                                                    color = LocalInsightDealColors.current.successContainer,
                                                    border = BorderStroke(1.dp, LocalInsightDealColors.current.success.copy(alpha = 0.3f))
                                                ) {
                                                    Row(
                                                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                                                        verticalAlignment = Alignment.CenterVertically
                                                    ) {
                                                        Box(
                                                            modifier = Modifier
                                                                .size(6.dp)
                                                                .clip(CircleShape)
                                                                .background(LocalInsightDealColors.current.success)
                                                        )
                                                        Spacer(modifier = Modifier.width(4.dp))
                                                        Text(
                                                            text = "동기화 완료",
                                                            fontSize = 11.sp,
                                                            lineHeight = 15.sp,
                                                            fontWeight = FontWeight.Bold,
                                                            color = LocalInsightDealColors.current.onSuccessContainer,
                                                            maxLines = 2,
                                                            softWrap = true
                                                        )
                                                    }
                                                }
                                            }
                                        }
                                    } else {
                                        Row(
                                            verticalAlignment = Alignment.CenterVertically,
                                            modifier = Modifier.fillMaxWidth()
                                        ) {
                                            Text(
                                                text = "야간 알림 차단 (방해금지 시간)",
                                                style = MaterialTheme.typography.titleMedium.copy(
                                                    fontWeight = FontWeight.Bold
                                                ),
                                                color = MaterialTheme.colorScheme.onSurface,
                                                modifier = Modifier
                                                    .weight(1f, fill = false)
                                                    .semantics { heading() }
                                            )
                                            if (dndEnabled) {
                                                Spacer(modifier = Modifier.width(6.dp))
                                                Surface(
                                                    shape = RoundedCornerShape(30.dp),
                                                    color = LocalInsightDealColors.current.successContainer,
                                                    border = BorderStroke(1.dp, LocalInsightDealColors.current.success.copy(alpha = 0.3f))
                                                ) {
                                                    Row(
                                                        modifier = Modifier.padding(horizontal = 8.dp, vertical = 3.dp),
                                                        verticalAlignment = Alignment.CenterVertically
                                                    ) {
                                                        Box(
                                                            modifier = Modifier
                                                                .size(6.dp)
                                                                .clip(CircleShape)
                                                                .background(LocalInsightDealColors.current.success)
                                                        )
                                                        Spacer(modifier = Modifier.width(4.dp))
                                                        Text(
                                                            text = "동기화 완료",
                                                            fontSize = 11.sp,
                                                            lineHeight = 15.sp,
                                                            fontWeight = FontWeight.Bold,
                                                            color = LocalInsightDealColors.current.onSuccessContainer,
                                                            maxLines = 2,
                                                            softWrap = true
                                                        )
                                                    }
                                                }
                                            }
                                        }
                                    }
                                    Spacer(modifier = Modifier.height(4.dp))
                                    Text(
                                        text = "설정한 시간에는 즉시 알림을 멈추고, 해제 시각(${dndEndTime})에 놓친 핫딜을 1건으로 요약해 보내드려요 (알림함에서도 확인 가능)",
                                        style = MaterialTheme.typography.bodySmall,
                                        color = LocalInsightDealColors.current.textMuted
                                    )
                                }
                                Switch(
                                    checked = dndEnabled,
                                    onCheckedChange = {
                                        haptic.performHapticFeedback(androidx.compose.ui.hapticfeedback.HapticFeedbackType.LongPress)
                                        viewModel.updateDndSettings(enabled = it, startTime = dndStartTime, endTime = dndEndTime)
                                    },
                                    colors = SwitchDefaults.colors(
                                        checkedThumbColor = MaterialTheme.colorScheme.primary,
                                        checkedTrackColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.3f)
                                    )
                                )
                            }

                            // DND 활성화 시 부드러운 시작/종료 시간 조절 칩 노출
                            AnimatedVisibility(
                                visible = dndEnabled,
                                enter = fadeIn() + expandVertically(expandFrom = Alignment.Top),
                                exit = fadeOut() + shrinkVertically(shrinkTowards = Alignment.Top)
                            ) {
                                Column {
                                    HorizontalDivider(
                                        modifier = Modifier.padding(vertical = 16.dp),
                                        color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.6f)
                                    )

                                    if (isLargeFontScale) {
                                        Column(
                                            modifier = Modifier.fillMaxWidth(),
                                            verticalArrangement = Arrangement.spacedBy(10.dp)
                                        ) {
                                            Row(
                                                modifier = Modifier.fillMaxWidth(),
                                                verticalAlignment = Alignment.CenterVertically,
                                                horizontalArrangement = Arrangement.spacedBy(10.dp)
                                            ) {
                                                TimeCapsule(
                                                    label = "시작 시간",
                                                    time = dndStartTime,
                                                    modifier = Modifier.weight(1f),
                                                    onClick = {
                                                        timePickerTarget = "global_start"
                                                        showTimePickerDialog = true
                                                    }
                                                )
                                                Text(
                                                    text = "부터",
                                                    style = MaterialTheme.typography.bodyMedium.copy(fontWeight = FontWeight.Medium),
                                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                                )
                                            }
                                            Row(
                                                modifier = Modifier.fillMaxWidth(),
                                                verticalAlignment = Alignment.CenterVertically,
                                                horizontalArrangement = Arrangement.spacedBy(10.dp)
                                            ) {
                                                TimeCapsule(
                                                    label = "종료 시간",
                                                    time = dndEndTime,
                                                    modifier = Modifier.weight(1f),
                                                    onClick = {
                                                        timePickerTarget = "global_end"
                                                        showTimePickerDialog = true
                                                    }
                                                )
                                                Text(
                                                    text = "까지",
                                                    style = MaterialTheme.typography.bodyMedium.copy(fontWeight = FontWeight.Medium),
                                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                                )
                                            }
                                        }
                                    } else {
                                        Row(
                                            modifier = Modifier.fillMaxWidth(),
                                            verticalAlignment = Alignment.CenterVertically,
                                            horizontalArrangement = Arrangement.SpaceEvenly
                                        ) {
                                            // 시작 시간 조절 캡슐 버튼
                                            TimeCapsule(
                                                label = "시작 시간",
                                                time = dndStartTime,
                                                onClick = {
                                                    timePickerTarget = "global_start"
                                                    showTimePickerDialog = true
                                                }
                                            )

                                            Text(
                                                text = "부터",
                                                style = MaterialTheme.typography.bodyMedium.copy(fontWeight = FontWeight.Medium),
                                                color = MaterialTheme.colorScheme.onSurfaceVariant
                                            )

                                            // 종료 시간 조절 캡슐 버튼
                                            TimeCapsule(
                                                label = "종료 시간",
                                                time = dndEndTime,
                                                onClick = {
                                                    timePickerTarget = "global_end"
                                                    showTimePickerDialog = true
                                                }
                                            )

                                            Text(
                                                text = "까지",
                                                style = MaterialTheme.typography.bodyMedium.copy(fontWeight = FontWeight.Medium),
                                                color = MaterialTheme.colorScheme.onSurfaceVariant
                                            )
                                        }
                                    }
                                }
                            }
                        }
                    }
                }

                // 🗓️ 요일별 세부 DND 설정 카드 (전체 DND가 활성화되었을 때만 우아하게 슬라이드 노출)
                item {
                    AnimatedVisibility(
                        visible = dndEnabled,
                        enter = fadeIn() + expandVertically(),
                        exit = fadeOut() + shrinkVertically()
                    ) {
                        Card(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(20.dp)),
                            colors = CardDefaults.cardColors(
                                containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.4f)
                            ),
                            border = CardDefaults.outlinedCardBorder(enabled = true)
                        ) {
                            Column(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(20.dp)
                            ) {
                                Text(
                                    text = "요일별 개별 시간 설정",
                                    style = MaterialTheme.typography.titleMedium.copy(
                                        fontWeight = FontWeight.Bold
                                    ),
                                    color = MaterialTheme.colorScheme.onSurface,
                                    modifier = Modifier.semantics { heading() }
                                )
                                Spacer(modifier = Modifier.height(4.dp))
                                Text(
                                    text = "특정 요일만 알림을 차단하거나, 요일마다 다르게 시간을 지정하세요.",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )

                                Spacer(modifier = Modifier.height(12.dp))
                                val templates = listOf(
                                    "weekdays" to "평일만",
                                    "weekends" to "주말만",
                                    "everyday" to "매일",
                                    "clear" to "해제"
                                )
                                val templateRows = if (isLargeFontScale) templates.chunked(2) else listOf(templates)
                                Column(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalArrangement = Arrangement.spacedBy(8.dp)
                                ) {
                                    templateRows.forEach { rowItems ->
                                        Row(
                                            modifier = Modifier.fillMaxWidth(),
                                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                                        ) {
                                            rowItems.forEach { (type, label) ->
                                                Box(
                                                    modifier = Modifier
                                                        .weight(1f)
                                                        .heightIn(min = 48.dp)
                                                        .clip(RoundedCornerShape(12.dp))
                                                        .background(MaterialTheme.colorScheme.primary.copy(alpha = 0.06f))
                                                        .border(
                                                            width = 1.dp,
                                                            color = MaterialTheme.colorScheme.primary.copy(alpha = 0.15f),
                                                            shape = RoundedCornerShape(12.dp)
                                                        )
                                                        .bounceClick {
                                                            haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                                                            viewModel.applyDndTemplate(type)
                                                        }
                                                        .padding(horizontal = 6.dp, vertical = 8.dp),
                                                    contentAlignment = Alignment.Center
                                                ) {
                                                    Text(
                                                        text = label,
                                                        style = MaterialTheme.typography.labelMedium.copy(
                                                            fontWeight = FontWeight.Bold
                                                        ),
                                                        color = MaterialTheme.colorScheme.primary
                                                    )
                                                }
                                            }
                                        }
                                    }
                                }

                                Spacer(modifier = Modifier.height(16.dp))

                                val days = listOf(
                                    "mon" to "월",
                                    "tue" to "화",
                                    "wed" to "수",
                                    "thu" to "목",
                                    "fri" to "금",
                                    "sat" to "토",
                                    "sun" to "일"
                                )

                                @OptIn(ExperimentalLayoutApi::class)
                                FlowRow(
                                    modifier = Modifier.fillMaxWidth(),
                                    horizontalArrangement = Arrangement.spacedBy(4.dp, Alignment.CenterHorizontally),
                                    verticalArrangement = Arrangement.spacedBy(6.dp)
                                ) {
                                    days.forEach { (dayKey, dayName) ->
                                        val isSelected = selectedDayKey == dayKey
                                        val daySetting = getDaySetting(weekDndSettings, dayKey)
                                        val isDayEnabled = daySetting.enabled

                                        // 프리미엄 룩앤필의 둥근 모서리 요일 칩셋
                                        Box(
                                            modifier = Modifier
                                                .sizeIn(minWidth = 48.dp, minHeight = 48.dp)
                                                .clip(RoundedCornerShape(12.dp))
                                                .background(
                                                    when {
                                                        isSelected -> MaterialTheme.colorScheme.primary
                                                        isDayEnabled -> MaterialTheme.colorScheme.primary.copy(alpha = 0.15f)
                                                        else -> MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.8f)
                                                    }
                                                )
                                                .border(
                                                    width = 1.dp,
                                                    color = when {
                                                        isSelected -> MaterialTheme.colorScheme.primary
                                                        isDayEnabled -> MaterialTheme.colorScheme.primary.copy(alpha = 0.4f)
                                                        else -> Color.Transparent
                                                    },
                                                    shape = RoundedCornerShape(12.dp)
                                                )
                                                .semantics {
                                                    role = Role.Tab
                                                    selected = isSelected
                                                    stateDescription = "${dayName}요일 " + if (isDayEnabled) "차단 켜짐" else "차단 꺼짐"
                                                }
                                                .bounceClick(role = null) {
                                                    haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                                                    selectedDayKey = dayKey
                                                },
                                            contentAlignment = Alignment.Center
                                        ) {
                                            Column(
                                                horizontalAlignment = Alignment.CenterHorizontally,
                                                verticalArrangement = Arrangement.Center
                                            ) {
                                                Text(
                                                    text = dayName,
                                                    fontWeight = if (isSelected) FontWeight.ExtraBold else FontWeight.Bold,
                                                    fontSize = 13.sp,
                                                    color = when {
                                                        isSelected -> MaterialTheme.colorScheme.onPrimary
                                                        isDayEnabled -> MaterialTheme.colorScheme.primary
                                                        else -> MaterialTheme.colorScheme.onSurfaceVariant
                                                    }
                                                )
                                                if (isDayEnabled && !isSelected) {
                                                    Spacer(modifier = Modifier.height(2.dp))
                                                    Box(
                                                        modifier = Modifier
                                                            .size(4.dp)
                                                            .clip(RoundedCornerShape(2.dp))
                                                            .background(MaterialTheme.colorScheme.primary)
                                                    )
                                                }
                                            }
                                        }
                                    }
                                }

                                HorizontalDivider(
                                    modifier = Modifier.padding(vertical = 16.dp),
                                    color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.6f)
                                )

                                val selectedDaySetting = getDaySetting(weekDndSettings, selectedDayKey)
                                val selectedDayName = getDayNameKor(selectedDayKey)

                                Row(
                                    modifier = Modifier.fillMaxWidth(),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.SpaceBetween
                                ) {
                                    Text(
                                        text = "${selectedDayName}요일 알림 차단 예약",
                                        fontWeight = FontWeight.Bold,
                                        fontSize = 14.sp,
                                        color = MaterialTheme.colorScheme.onSurface
                                    )

                                    Switch(
                                        checked = selectedDaySetting.enabled,
                                        onCheckedChange = { isChecked ->
                                            haptic.performHapticFeedback(androidx.compose.ui.hapticfeedback.HapticFeedbackType.LongPress)
                                            val updated = selectedDaySetting.copy(enabled = isChecked)
                                            val newSettings = updateWeekDndSetting(weekDndSettings, selectedDayKey, updated)
                                            viewModel.updateWeekDndSettings(newSettings)
                                        },
                                        colors = SwitchDefaults.colors(
                                            checkedThumbColor = MaterialTheme.colorScheme.primary,
                                            checkedTrackColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.3f)
                                        )
                                    )
                                }

                                AnimatedVisibility(
                                    visible = selectedDaySetting.enabled,
                                    enter = fadeIn() + expandVertically(expandFrom = Alignment.Top),
                                    exit = fadeOut() + shrinkVertically(shrinkTowards = Alignment.Top)
                                ) {
                                    Column {
                                        Spacer(modifier = Modifier.height(16.dp))
                                        if (isLargeFontScale) {
                                            Column(
                                                modifier = Modifier.fillMaxWidth(),
                                                verticalArrangement = Arrangement.spacedBy(10.dp)
                                            ) {
                                                Row(
                                                    modifier = Modifier.fillMaxWidth(),
                                                    verticalAlignment = Alignment.CenterVertically,
                                                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                                                ) {
                                                    TimeCapsule(
                                                        label = "시작 시간",
                                                        time = selectedDaySetting.start,
                                                        modifier = Modifier.weight(1f),
                                                        onClick = {
                                                            timePickerTarget = "day_start_$selectedDayKey"
                                                            showTimePickerDialog = true
                                                        }
                                                    )
                                                    Text(
                                                        text = "부터",
                                                        style = MaterialTheme.typography.bodyMedium.copy(fontWeight = FontWeight.Medium),
                                                        color = MaterialTheme.colorScheme.onSurfaceVariant
                                                    )
                                                }
                                                Row(
                                                    modifier = Modifier.fillMaxWidth(),
                                                    verticalAlignment = Alignment.CenterVertically,
                                                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                                                ) {
                                                    TimeCapsule(
                                                        label = "종료 시간",
                                                        time = selectedDaySetting.end,
                                                        modifier = Modifier.weight(1f),
                                                        onClick = {
                                                            timePickerTarget = "day_end_$selectedDayKey"
                                                            showTimePickerDialog = true
                                                        }
                                                    )
                                                    Text(
                                                        text = "까지",
                                                        style = MaterialTheme.typography.bodyMedium.copy(fontWeight = FontWeight.Medium),
                                                        color = MaterialTheme.colorScheme.onSurfaceVariant
                                                    )
                                                }
                                            }
                                        } else {
                                            Row(
                                                modifier = Modifier.fillMaxWidth(),
                                                verticalAlignment = Alignment.CenterVertically,
                                                horizontalArrangement = Arrangement.SpaceEvenly
                                            ) {
                                                TimeCapsule(
                                                    label = "시작 시간",
                                                    time = selectedDaySetting.start,
                                                    onClick = {
                                                        timePickerTarget = "day_start_$selectedDayKey"
                                                        showTimePickerDialog = true
                                                    }
                                                )

                                                Text(
                                                    text = "부터",
                                                    style = MaterialTheme.typography.bodyMedium.copy(fontWeight = FontWeight.Medium),
                                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                                )

                                                TimeCapsule(
                                                    label = "종료 시간",
                                                    time = selectedDaySetting.end,
                                                    onClick = {
                                                        timePickerTarget = "day_end_$selectedDayKey"
                                                        showTimePickerDialog = true
                                                    }
                                                )

                                                Text(
                                                    text = "까지",
                                                    style = MaterialTheme.typography.bodyMedium.copy(fontWeight = FontWeight.Medium),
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

                // 테스트 푸시 알림 발송 카드
                item(key = "test_push_card") {
                    Card(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clip(RoundedCornerShape(20.dp)),
                        colors = CardDefaults.cardColors(
                            containerColor = MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.4f)
                        ),
                        border = CardDefaults.outlinedCardBorder(enabled = true)
                    ) {
                        Column(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(20.dp),
                            verticalArrangement = Arrangement.spacedBy(12.dp)
                        ) {
                            Column {
                                Text(
                                    text = "푸시 알림 수신 테스트",
                                    style = MaterialTheme.typography.titleMedium.copy(
                                        fontWeight = FontWeight.Bold
                                    ),
                                    color = MaterialTheme.colorScheme.onSurface,
                                    modifier = Modifier.semantics { heading() }
                                )
                                Spacer(modifier = Modifier.height(4.dp))
                                Text(
                                    text = "현재 기기로 테스트 알림을 발송해 수신 상태를 바로 확인해 보세요.",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            }
                            Button(
                                onClick = {
                                    haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                                    viewModel.sendTestPush()
                                },
                                enabled = !testPushState.isSending,
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .heightIn(min = 48.dp),
                                shape = RoundedCornerShape(14.dp),
                                colors = ButtonDefaults.buttonColors(
                                    containerColor = MaterialTheme.colorScheme.primary,
                                    contentColor = MaterialTheme.colorScheme.onPrimary
                                )
                            ) {
                                if (testPushState.isSending) {
                                    CircularProgressIndicator(
                                        modifier = Modifier.size(18.dp),
                                        color = MaterialTheme.colorScheme.onPrimary,
                                        strokeWidth = 2.dp
                                    )
                                    Spacer(modifier = Modifier.width(8.dp))
                                    Text("테스트 알림 발송 중...", fontWeight = FontWeight.Bold)
                                } else {
                                    Icon(
                                        imageVector = Icons.Default.NotificationsActive,
                                        contentDescription = null,
                                        modifier = Modifier.size(18.dp)
                                    )
                                    Spacer(modifier = Modifier.width(8.dp))
                                    Text("테스트 알림 보내기", fontWeight = FontWeight.Bold)
                                }
                            }
                        }
                    }
                }

                // 키워드 입력 및 추가 영역
                item {
                    Column(modifier = Modifier.fillMaxWidth()) {
                        Text(
                            text = "알림 키워드 등록",
                            style = MaterialTheme.typography.titleMedium.copy(
                                fontWeight = FontWeight.Bold
                            ),
                            modifier = Modifier
                                .padding(bottom = 8.dp)
                                .semantics { heading() }
                        )
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            OutlinedTextField(
                                value = keywordInput,
                                onValueChange = { keywordInput = it },
                                modifier = Modifier.weight(1f),
                                placeholder = { Text("키워드 입력 (예: 제로콜라, 에어팟)", fontSize = 13.sp) },
                                singleLine = true,
                                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                                keyboardActions = KeyboardActions(onDone = { submitKeyword() }),
                                shape = RoundedCornerShape(14.dp),
                                colors = OutlinedTextFieldDefaults.colors(
                                    focusedBorderColor = MaterialTheme.colorScheme.primary,
                                    unfocusedBorderColor = MaterialTheme.colorScheme.outline.copy(alpha = 0.6f)
                                ),
                                enabled = !isLoading
                            )
                            Spacer(modifier = Modifier.width(10.dp))
                            Button(
                                onClick = { submitKeyword() },
                                modifier = Modifier.heightIn(min = 56.dp),
                                shape = RoundedCornerShape(14.dp),
                                enabled = !isLoading
                            ) {
                                if (isLoading) {
                                    CircularProgressIndicator(
                                        modifier = Modifier.size(24.dp),
                                        color = MaterialTheme.colorScheme.onPrimary,
                                        strokeWidth = 2.dp
                                    )
                                } else {
                                    Icon(Icons.Default.Add, contentDescription = "추가")
                                }
                            }
                        }
                        Spacer(modifier = Modifier.height(8.dp))
                        val activeAdvancedCount = remember(
                            excludeInput,
                            minPriceInput,
                            maxPriceInput,
                            shopFilterInput,
                            onlyHotInput
                        ) {
                            listOf(
                                excludeInput.isNotBlank(),
                                minPriceInput.any { it.isDigit() },
                                maxPriceInput.any { it.isDigit() },
                                shopFilterInput.isNotBlank(),
                                onlyHotInput
                            ).count { it }
                        }
                        Surface(
                            onClick = { isAdvancedFiltersOpen = !isAdvancedFiltersOpen },
                            shape = RoundedCornerShape(10.dp),
                            color = if (activeAdvancedCount > 0 || isAdvancedFiltersOpen) {
                                MaterialTheme.colorScheme.primary.copy(alpha = 0.08f)
                            } else {
                                MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.55f)
                            },
                            border = BorderStroke(
                                width = 1.dp,
                                color = if (activeAdvancedCount > 0 || isAdvancedFiltersOpen) {
                                    MaterialTheme.colorScheme.primary.copy(alpha = 0.35f)
                                } else {
                                    MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.7f)
                                }
                            ),
                            modifier = Modifier
                                .heightIn(min = 48.dp)
                                .semantics {
                                    role = Role.Button
                                    stateDescription = if (isAdvancedFiltersOpen) "펼쳐짐" else "접힘"
                                }
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(6.dp)
                            ) {
                                Text(
                                    text = if (activeAdvancedCount > 0) {
                                        "상세 조건 (제외어·가격·쇼핑몰) · ${activeAdvancedCount}개"
                                    } else {
                                        "상세 조건 (제외어·가격·쇼핑몰)"
                                    },
                                    fontSize = 12.5.sp,
                                    lineHeight = 17.sp,
                                    fontWeight = FontWeight.Bold,
                                    color = if (activeAdvancedCount > 0 || isAdvancedFiltersOpen) {
                                        MaterialTheme.colorScheme.primary
                                    } else {
                                        MaterialTheme.colorScheme.onSurfaceVariant
                                    }
                                )
                                Icon(
                                    imageVector = if (isAdvancedFiltersOpen) {
                                        Icons.Default.KeyboardArrowUp
                                    } else {
                                        Icons.Default.KeyboardArrowDown
                                    },
                                    contentDescription = null,
                                    tint = if (activeAdvancedCount > 0 || isAdvancedFiltersOpen) {
                                        MaterialTheme.colorScheme.primary
                                    } else {
                                        MaterialTheme.colorScheme.onSurfaceVariant
                                    },
                                    modifier = Modifier.size(18.dp)
                                )
                            }
                        }

                        AnimatedVisibility(
                            visible = isAdvancedFiltersOpen,
                            enter = fadeIn() + expandVertically(expandFrom = Alignment.Top),
                            exit = fadeOut() + shrinkVertically(shrinkTowards = Alignment.Top)
                        ) {
                            Column(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(top = 10.dp),
                                verticalArrangement = Arrangement.spacedBy(8.dp)
                            ) {
                                OutlinedTextField(
                                    value = excludeInput,
                                    onValueChange = { excludeInput = it },
                                    modifier = Modifier.fillMaxWidth(),
                                    placeholder = { Text("제외어 (예: 케이스 필름)", fontSize = 12.5.sp) },
                                    singleLine = true,
                                    shape = RoundedCornerShape(12.dp),
                                    enabled = !isLoading
                                )
                                if (isLargeFontScale) {
                                    Column(
                                        modifier = Modifier.fillMaxWidth(),
                                        verticalArrangement = Arrangement.spacedBy(8.dp)
                                    ) {
                                        OutlinedTextField(
                                            value = minPriceInput,
                                            onValueChange = { value -> minPriceInput = value.filter { it.isDigit() } },
                                            modifier = Modifier.fillMaxWidth(),
                                            placeholder = { Text("최소 금액 (원)", fontSize = 12.5.sp) },
                                            singleLine = true,
                                            keyboardOptions = KeyboardOptions(
                                                keyboardType = KeyboardType.Number,
                                                imeAction = ImeAction.Next
                                            ),
                                            shape = RoundedCornerShape(12.dp),
                                            enabled = !isLoading
                                        )
                                        OutlinedTextField(
                                            value = maxPriceInput,
                                            onValueChange = { value -> maxPriceInput = value.filter { it.isDigit() } },
                                            modifier = Modifier.fillMaxWidth(),
                                            placeholder = { Text("상한 금액 (원)", fontSize = 12.5.sp) },
                                            singleLine = true,
                                            keyboardOptions = KeyboardOptions(
                                                keyboardType = KeyboardType.Number,
                                                imeAction = ImeAction.Next
                                            ),
                                            shape = RoundedCornerShape(12.dp),
                                            enabled = !isLoading
                                        )
                                    }
                                } else {
                                    Row(
                                        modifier = Modifier.fillMaxWidth(),
                                        horizontalArrangement = Arrangement.spacedBy(8.dp)
                                    ) {
                                        OutlinedTextField(
                                            value = minPriceInput,
                                            onValueChange = { value -> minPriceInput = value.filter { it.isDigit() } },
                                            modifier = Modifier.weight(1f),
                                            placeholder = { Text("최소 금액 (원)", fontSize = 12.5.sp) },
                                            singleLine = true,
                                            keyboardOptions = KeyboardOptions(
                                                keyboardType = KeyboardType.Number,
                                                imeAction = ImeAction.Next
                                            ),
                                            shape = RoundedCornerShape(12.dp),
                                            enabled = !isLoading
                                        )
                                        OutlinedTextField(
                                            value = maxPriceInput,
                                            onValueChange = { value -> maxPriceInput = value.filter { it.isDigit() } },
                                            modifier = Modifier.weight(1f),
                                            placeholder = { Text("상한 금액 (원)", fontSize = 12.5.sp) },
                                            singleLine = true,
                                            keyboardOptions = KeyboardOptions(
                                                keyboardType = KeyboardType.Number,
                                                imeAction = ImeAction.Next
                                            ),
                                            shape = RoundedCornerShape(12.dp),
                                            enabled = !isLoading
                                        )
                                    }
                                }
                                OutlinedTextField(
                                    value = shopFilterInput,
                                    onValueChange = { shopFilterInput = it },
                                    modifier = Modifier.fillMaxWidth(),
                                    placeholder = { Text("쇼핑몰 (예: 쿠팡)", fontSize = 12.5.sp) },
                                    singleLine = true,
                                    keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                                    keyboardActions = KeyboardActions(onDone = { submitKeyword() }),
                                    shape = RoundedCornerShape(12.dp),
                                    enabled = !isLoading
                                )
                                Box(
                                    modifier = Modifier
                                        .heightIn(min = 48.dp)
                                        .clip(RoundedCornerShape(10.dp))
                                        .background(
                                            if (onlyHotInput) {
                                                MaterialTheme.colorScheme.primary.copy(alpha = 0.14f)
                                            } else {
                                                MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.6f)
                                            }
                                        )
                                        .border(
                                            width = 1.dp,
                                            color = if (onlyHotInput) {
                                                MaterialTheme.colorScheme.primary.copy(alpha = 0.45f)
                                            } else {
                                                MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.7f)
                                            },
                                            shape = RoundedCornerShape(10.dp)
                                        )
                                        .semantics {
                                            role = Role.Checkbox
                                            selected = onlyHotInput
                                        }
                                        .clickable(enabled = !isLoading) {
                                            onlyHotInput = !onlyHotInput
                                        }
                                        .padding(horizontal = 14.dp, vertical = 10.dp),
                                    contentAlignment = Alignment.Center
                                ) {
                                    Text(
                                        text = "🔥 인기 딜만 받기",
                                        fontSize = 12.5.sp,
                                        lineHeight = 17.sp,
                                        fontWeight = FontWeight.Bold,
                                        color = if (onlyHotInput) {
                                            MaterialTheme.colorScheme.primary
                                        } else {
                                            MaterialTheme.colorScheme.onSurfaceVariant
                                        }
                                    )
                                }
                            }
                        }
                    }
                }

                // 🌟 추천 키워드 가로 스크롤 칩 (LazyRow) 배치 및 마이크로 인터랙션
                item {
                    val recommendedKeywords = remember { listOf("아이폰", "갤럭시", "PS5", "닌텐도", "그래픽카드", "모니터", "닭가슴살", "캠핑") }
                    LazyRow(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        contentPadding = PaddingValues(horizontal = 2.dp),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        items(items = recommendedKeywords, key = { it }, contentType = { "recommended_keyword_chip" }) { keyword ->
                            Box(
                                modifier = Modifier
                                    .heightIn(min = 48.dp)
                                    .clip(RoundedCornerShape(30.dp))
                                    .background(MaterialTheme.colorScheme.primary.copy(alpha = 0.08f))
                                    .border(
                                        width = 1.dp,
                                        color = MaterialTheme.colorScheme.primary.copy(alpha = 0.2f),
                                        shape = RoundedCornerShape(30.dp)
                                    )
                                    .bounceClick {
                                        keywordInput = keyword
                                    }
                                    .padding(horizontal = 14.dp, vertical = 10.dp),
                                contentAlignment = Alignment.Center
                            ) {
                                Text(
                                    text = "#$keyword",
                                    style = MaterialTheme.typography.labelMedium.copy(
                                        fontWeight = FontWeight.Bold
                                    ),
                                    color = MaterialTheme.colorScheme.primary
                                )
                            }
                        }
                    }
                }

                // 등록된 키워드 제목
                item {
                    if (isLargeFontScale) {
                        Column(
                            modifier = Modifier.fillMaxWidth(),
                            verticalArrangement = Arrangement.spacedBy(4.dp)
                        ) {
                            Text(
                                text = "등록된 알림 키워드 (${keywords.size}개)",
                                style = MaterialTheme.typography.titleMedium.copy(
                                    fontWeight = FontWeight.Bold
                                ),
                                modifier = Modifier.semantics { heading() }
                            )
                            Text(
                                text = "칩을 누르면 알림 ON/OFF 전환",
                                style = MaterialTheme.typography.bodySmall,
                                color = LocalInsightDealColors.current.textMuted
                            )
                        }
                    } else {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                text = "등록된 알림 키워드 (${keywords.size}개)",
                                style = MaterialTheme.typography.titleMedium.copy(
                                    fontWeight = FontWeight.Bold
                                ),
                                modifier = Modifier.semantics { heading() }
                            )
                            Text(
                                text = "칩을 누르면 알림 ON/OFF 전환",
                                style = MaterialTheme.typography.bodySmall,
                                color = LocalInsightDealColors.current.textMuted
                            )
                        }
                    }
                }

                // 키워드 리스트 (LazyColumn 중첩 스크롤 방지를 위해 단일 item 내 FlowRow 칩셋 배치로 리팩토링)
                if (keywords.isEmpty()) {
                    item {
                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .heightIn(min = 160.dp),
                            contentAlignment = Alignment.Center
                        ) {
                            Text(
                                text = "등록된 키워드가 없습니다.\n관심 있는 핫딜 키워드를 추가해보세요!",
                                color = MaterialTheme.colorScheme.onSurfaceVariant,
                                fontSize = 14.sp,
                                fontWeight = FontWeight.Normal,
                                textAlign = TextAlign.Center
                            )
                        }
                    }
                } else {
                    item {
                        @OptIn(ExperimentalLayoutApi::class)
                        FlowRow(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            keywords.forEach { keyword ->
                                var isVisible by remember(keyword.id) { mutableStateOf(true) }

                                AnimatedVisibility(
                                    visible = isVisible,
                                    enter = fadeIn() + expandHorizontally(expandFrom = Alignment.CenterHorizontally),
                                    exit = fadeOut() + shrinkHorizontally(animationSpec = tween(300))
                                ) {
                                    InputChip(
                                        selected = keyword.isActive,
                                        onClick = {
                                            haptic.performHapticFeedback(androidx.compose.ui.hapticfeedback.HapticFeedbackType.TextHandleMove)
                                            viewModel.toggleKeyword(keyword)
                                        },
                                        label = {
                                            val formattedChipLabel = remember(keyword.keyword, keyword.isActive) {
                                                val parsedBadges = parseSmartKeywordBadges(keyword.keyword)
                                                val baseWords = parsedBadges.filter { it.kind == "base" }.joinToString(" ") { it.label }
                                                val condWords = parsedBadges.filter { it.kind != "base" }.joinToString(" · ") { it.label }
                                                val summary = when {
                                                    baseWords.isNotEmpty() && condWords.isNotEmpty() -> "$baseWords ($condWords)"
                                                    condWords.isNotEmpty() -> condWords
                                                    else -> keyword.keyword
                                                }
                                                if (keyword.isActive) summary else "$summary (일시정지)"
                                            }
                                            Text(
                                                text = formattedChipLabel,
                                                fontWeight = FontWeight.Bold,
                                                fontSize = 13.sp,
                                                lineHeight = 18.sp
                                            )
                                        },
                                        trailingIcon = {
                                            Box(
                                                modifier = Modifier
                                                    .sizeIn(minWidth = 48.dp, minHeight = 48.dp)
                                                    .clickable(enabled = !isLoading) {
                                                        haptic.performHapticFeedback(androidx.compose.ui.hapticfeedback.HapticFeedbackType.LongPress)
                                                        isVisible = false
                                                        // 300ms 소멸 애니메이션 대기 후 서버 삭제 격발
                                                        coroutineScope.launch {
                                                            delay(300)
                                                            viewModel.deleteKeyword(keyword.keyword)
                                                        }
                                                    },
                                                contentAlignment = Alignment.Center
                                            ) {
                                                Icon(
                                                    imageVector = Icons.Default.Close,
                                                    contentDescription = "삭제",
                                                    modifier = Modifier.size(16.dp)
                                                )
                                            }
                                        },
                                        colors = InputChipDefaults.inputChipColors(
                                            selectedContainerColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.08f),
                                            selectedLabelColor = MaterialTheme.colorScheme.primary,
                                            selectedTrailingIconColor = MaterialTheme.colorScheme.primary
                                        ),
                                        border = InputChipDefaults.inputChipBorder(
                                            enabled = true,
                                            selected = true,
                                            selectedBorderColor = MaterialTheme.colorScheme.primary.copy(alpha = 0.3f),
                                            selectedBorderWidth = 1.dp
                                        ),
                                        shape = RoundedCornerShape(30.dp),
                                        modifier = Modifier.padding(vertical = 2.dp)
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

@Composable
fun TimeCapsule(
    label: String,
    time: String,
    modifier: Modifier = Modifier,
    onClick: () -> Unit
) {
    Column(
        horizontalAlignment = Alignment.CenterHorizontally,
        modifier = modifier
            .heightIn(min = 48.dp)
            .clip(RoundedCornerShape(14.dp))
            .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.8f))
            .bounceClick { onClick() }
            .padding(horizontal = 16.dp, vertical = 10.dp)
    ) {
        Text(
            text = label,
            fontSize = 11.5.sp,
            lineHeight = 15.sp,
            color = MaterialTheme.colorScheme.primary,
            fontWeight = FontWeight.Bold
        )
        Spacer(modifier = Modifier.height(2.dp))
        Text(
            text = time,
            style = MaterialTheme.typography.titleMedium.copy(
                fontWeight = FontWeight.ExtraBold
            ),
            color = MaterialTheme.colorScheme.onSurface
        )
    }
}

@Composable
fun KeywordItem(keyword: String, onDelete: () -> Unit, isEnabled: Boolean) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .background(MaterialTheme.colorScheme.surfaceVariant.copy(alpha = 0.4f))
            .padding(horizontal = 16.dp, vertical = 14.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Row(
            modifier = Modifier.weight(1f),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Icon(
                Icons.Default.Notifications,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
                modifier = Modifier.size(20.dp)
            )
            Spacer(modifier = Modifier.width(12.dp))
            Text(
                text = keyword,
                fontSize = 15.sp,
                lineHeight = 20.sp,
                fontWeight = FontWeight.Bold,
                color = MaterialTheme.colorScheme.onSurface
            )
        }

        IconButton(
            onClick = onDelete,
            enabled = isEnabled,
            modifier = Modifier.size(48.dp)
        ) {
            Icon(
                imageVector = Icons.Default.Delete,
                contentDescription = "삭제",
                tint = if (isEnabled) MaterialTheme.colorScheme.error.copy(alpha = 0.8f) else Color.Gray,
                modifier = Modifier.size(20.dp)
            )
        }
    }
}

// 헬퍼 유틸리티 함수들 정의
internal data class SmartKeywordBadge(
    val label: String,
    val kind: String
)

internal fun buildSmartKeywordQuery(
    baseKeyword: String,
    excludeWords: String = "",
    minPrice: String = "",
    maxPrice: String = "",
    shopFilter: String = "",
    onlyHot: Boolean = false
): String {
    val base = baseKeyword.trim()
    if (base.isEmpty()) return ""

    val baseTokens = base.split(Regex("\\s+")).filter { it.isNotBlank() }
    val baseLower = baseTokens.map { it.lowercase() }
    val tokens = mutableListOf(base)

    val excludeTokens = excludeWords.trim()
        .split(Regex("[\\s,]+"))
        .map { it.trim().trimStart('-') }
        .filter { it.isNotBlank() }
    for (ex in excludeTokens) {
        val candidate = "-$ex"
        if (baseLower.none { it == candidate.lowercase() }) {
            tokens.add(candidate)
        }
    }

    val minDigits = minPrice.filter { it.isDigit() }
    val minNumber = minDigits.toLongOrNull() ?: 0L
    val hasMinPrice = baseLower.any { it.startsWith(">=") || it.startsWith("min:") }
    if (minNumber > 0L && !hasMinPrice) {
        tokens.add(">=$minNumber")
    }

    val maxDigits = maxPrice.filter { it.isDigit() }
    val maxNumber = maxDigits.toLongOrNull() ?: 0L
    val hasMaxPrice = baseTokens.any {
        it.startsWith(":") && (it.removePrefix(":").replace(",", "").toLongOrNull() ?: 0L) > 0L
    }
    if (maxNumber > 0L && !hasMaxPrice) {
        tokens.add(":$maxNumber")
    }

    val cleanShop = shopFilter.trim().trimStart('@').replace(Regex("\\s+"), "")
    val hasShop = baseTokens.any { it.startsWith("@") && it.length > 1 }
    if (cleanShop.isNotEmpty() && !hasShop) {
        tokens.add("@$cleanShop")
    }

    val hasHot = baseLower.any { it == "+인기" || it == "+hot" || it == "*hot" || it == "#인기" }
    if (onlyHot && !hasHot) {
        tokens.add("+인기")
    }

    return tokens.joinToString(" ").trim()
}

internal fun parseSmartKeywordBadges(rawKeyword: String): List<SmartKeywordBadge> {
    val tokens = rawKeyword.trim().split(Regex("\\s+")).filter { it.isNotBlank() }
    if (tokens.isEmpty()) return emptyList()
    val numFmt = java.text.NumberFormat.getNumberInstance(java.util.Locale.KOREA)
    val badges = mutableListOf<SmartKeywordBadge>()
    for (tok in tokens) {
        val low = tok.lowercase()
        when {
            low == "+인기" || low == "+hot" || low == "*hot" || low == "#인기" -> {
                badges.add(SmartKeywordBadge(label = "인기만", kind = "hot_only"))
            }
            tok.startsWith(">=") -> {
                val n = tok.removePrefix(">=").replace(",", "").toLongOrNull()
                if (n != null && n > 0L) {
                    badges.add(SmartKeywordBadge(label = "${numFmt.format(n)}원 이상", kind = "min_price"))
                } else {
                    badges.add(SmartKeywordBadge(label = tok, kind = "base"))
                }
            }
            low.startsWith("min:") -> {
                val n = tok.substring(4).replace(",", "").toLongOrNull()
                if (n != null && n > 0L) {
                    badges.add(SmartKeywordBadge(label = "${numFmt.format(n)}원 이상", kind = "min_price"))
                } else {
                    badges.add(SmartKeywordBadge(label = tok, kind = "base"))
                }
            }
            tok.startsWith(":") -> {
                val n = tok.removePrefix(":").replace(",", "").toLongOrNull()
                if (n != null && n > 0L) {
                    badges.add(SmartKeywordBadge(label = "${numFmt.format(n)}원 이하", kind = "max_price"))
                } else {
                    badges.add(SmartKeywordBadge(label = tok, kind = "base"))
                }
            }
            tok.startsWith("@") && tok.length > 1 -> {
                badges.add(SmartKeywordBadge(label = "쇼핑몰: ${tok.substring(1)}", kind = "shop"))
            }
            tok.startsWith("-") && tok.length > 1 -> {
                badges.add(SmartKeywordBadge(label = "제외: ${tok.substring(1)}", kind = "exclude"))
            }
            else -> {
                badges.add(SmartKeywordBadge(label = tok, kind = "base"))
            }
        }
    }
    return badges
}

private fun getDaySetting(
    settings: KeywordManagerViewModel.WeekDndSettings,
    dayKey: String
): KeywordManagerViewModel.DayDndSetting {
    return when (dayKey) {
        "mon" -> settings.mon
        "tue" -> settings.tue
        "wed" -> settings.wed
        "thu" -> settings.thu
        "fri" -> settings.fri
        "sat" -> settings.sat
        "sun" -> settings.sun
        else -> KeywordManagerViewModel.DayDndSetting()
    }
}

private fun updateWeekDndSetting(
    settings: KeywordManagerViewModel.WeekDndSettings,
    dayKey: String,
    newSetting: KeywordManagerViewModel.DayDndSetting
): KeywordManagerViewModel.WeekDndSettings {
    return when (dayKey) {
        "mon" -> settings.copy(mon = newSetting)
        "tue" -> settings.copy(tue = newSetting)
        "wed" -> settings.copy(wed = newSetting)
        "thu" -> settings.copy(thu = newSetting)
        "fri" -> settings.copy(fri = newSetting)
        "sat" -> settings.copy(sat = newSetting)
        "sun" -> settings.copy(sun = newSetting)
        else -> settings
    }
}

private fun getDayNameKor(dayKey: String): String {
    return when (dayKey) {
        "mon" -> "월"
        "tue" -> "화"
        "wed" -> "수"
        "thu" -> "목"
        "fri" -> "금"
        "sat" -> "토"
        "sun" -> "일"
        else -> ""
    }
}
