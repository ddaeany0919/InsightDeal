package com.ddaeany0919.insightdeal.core

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Build
import android.util.Log
import androidx.core.app.NotificationCompat
import com.ddaeany0919.insightdeal.MainActivity
import com.ddaeany0919.insightdeal.R
import com.ddaeany0919.insightdeal.core.security.EncryptedPrefsManager
import com.ddaeany0919.insightdeal.data.KeywordPreferencesDataSource
import com.ddaeany0919.insightdeal.data.LocalDataProvider
import com.ddaeany0919.insightdeal.network.ApiService
import com.ddaeany0919.insightdeal.network.NetworkModule
import com.ddaeany0919.insightdeal.network.RegisterDeviceReq
import com.ddaeany0919.insightdeal.presentation.mypage.history.NotificationHistoryManager
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import retrofit2.HttpException
import java.util.Calendar

internal fun formatNotificationPrice(
    price: Long,
    currency: String? = null,
    titleHint: String? = null
): String {
    val effectiveCurrency = currency?.trim()?.takeIf { it.isNotEmpty() } ?: "KRW"
    return com.ddaeany0919.insightdeal.presentation.formatPrice(
        price = price,
        currency = effectiveCurrency,
        titleHint = titleHint
    )
}

class InsightDealFirebaseMessagingService : FirebaseMessagingService() {

    companion object {
        private const val TAG = "InsightDealFCM"
        private const val CHANNEL_ID = "hotdeal_notifications"
        private const val CHANNEL_NAME = "핫딜 알림"
        private const val CHANNEL_DESCRIPTION = "새로운 핫딜과 가격 변동을 실시간으로 알려드립니다"

        private const val SILENT_CHANNEL_ID = "silent_hotdeal_notifications"
        private const val SILENT_CHANNEL_NAME = "야간 무음 알림"
        private const val SILENT_CHANNEL_DESCRIPTION = "방해금지 시간대(21:00~08:00)에 소리와 진동 없이 수신되는 알림입니다"

        private const val NOTIFICATION_GROUP_KEY = "com.ddaeany0919.insightdeal.DEAL_ALERTS"
        private const val SUMMARY_NOTIFICATION_ID = 9001

        // 알림 카테고리
        private const val TYPE_NEW_HOTDEAL = "new_hotdeal"
        private const val TYPE_PRICE_DROP = "price_drop"
        private const val TYPE_TARGET_ACHIEVED = "target_achieved"
        private const val TYPE_LOWEST_PRICE = "lowest_price"
    }

    override fun onCreate() {
        super.onCreate()
        createNotificationChannel()
        Log.d(TAG, "🚀 InsightDeal FCM Service 시작")
    }

    override fun onNewToken(token: String) {
        Log.d(TAG, "🔄 FCM Token 갱신: ${token.take(20)}...")

        CoroutineScope(Dispatchers.IO).launch {
            try {
                LocalDataProvider.saveFcmToken(token)
                val deviceId = LocalDataProvider.getDeviceUuid()
                Log.d(TAG, "📱 SSOT Device ID: $deviceId")

                val nightPushConsent = runCatching {
                    EncryptedPrefsManager.getEncryptedPrefs(applicationContext)
                        .getBoolean("night_push_consent", false)
                }.getOrDefault(false)

                val keywordPrefs = runCatching { KeywordPreferencesDataSource() }.getOrNull()
                val dndEnabled = runCatching { keywordPrefs?.getDndEnabled() ?: false }.getOrDefault(false)
                val dndStart = runCatching { keywordPrefs?.getDndStartTime() ?: "21:00" }.getOrDefault("21:00")
                val dndEnd = runCatching { keywordPrefs?.getDndEndTime() ?: "08:00" }.getOrDefault("08:00")
                val dndJson = runCatching { keywordPrefs?.getWeekDndJson() }.getOrNull()

                val apiService = NetworkModule.createService<ApiService>()
                val request = RegisterDeviceReq(
                    device_uuid = deviceId,
                    fcm_token = token,
                    night_push_consent = nightPushConsent,
                    dnd_enabled = dndEnabled,
                    dnd_start_time = dndStart,
                    dnd_end_time = dndEnd,
                    dnd_settings_json = dndJson
                )

                Log.d(TAG, "📤 FCM Token 서버 전송 중...")
                val response = apiService.registerFCMToken(request)
                if (response.isSuccessful) {
                    val issuedToken = response.body()?.deviceToken?.trim()?.takeIf { it.isNotBlank() }
                    if (issuedToken != null) {
                        LocalDataProvider.saveDeviceToken(issuedToken, deviceId)
                    }
                    Log.d(TAG, "✅ FCM Token 서버 등록 성공")
                    saveTokenToPrefs(token)
                } else {
                    Log.e(TAG, "❌ FCM Token 서버 등록 실패: ${response.code()}")
                }
            } catch (e: HttpException) {
                Log.e(TAG, "❌ FCM Token 등록 중 네트워크 오류: ${e.message}", e)
            } catch (e: Exception) {
                Log.e(TAG, "❌ FCM Token 등록 중 알 수 없는 오류: ${e.message}", e)
            }
        }
    }

    override fun onMessageReceived(remoteMessage: RemoteMessage) {
        try {
            Log.d(TAG, "📨 FCM 메시지 수신: ${remoteMessage.from}")

            // 데이터 수신 즉시 로컬 보관함에 적재 연동
            val title = remoteMessage.notification?.title
                ?: remoteMessage.data["title"]
                ?: "얼만데 알림"
            val keyword = remoteMessage.data["keyword"]
                ?: remoteMessage.data["category"]
                ?: "핫딜"
            val dealUrl = remoteMessage.data["ecommerce_url"]
                ?: remoteMessage.data["post_url"]
                ?: remoteMessage.data["url"]
                ?: "https://insightdeal.com"

            try {
                NotificationHistoryManager.init(applicationContext)
                NotificationHistoryManager.addAlert(applicationContext, title, keyword, dealUrl)
                Log.d(TAG, "✅ FCM 수신 알림 로컬 보관함 적재 성공")
            } catch (e: Exception) {
                Log.e(TAG, "❌ FCM 수신 알림 로컬 보관함 적재 중 에러", e)
            }

            // 단일 알림 분기 일원화: data 페이로드가 알림을 직접 처리한 경우 notification 블록 재호출 차단
            val handledByData = if (remoteMessage.data.isNotEmpty()) {
                Log.d(TAG, "📊 데이터 페이로드: ${remoteMessage.data}")
                handleDataMessage(remoteMessage.data)
            } else {
                false
            }

            if (!handledByData) {
                remoteMessage.notification?.let { notification ->
                    Log.d(TAG, "🔔 알림 페이로드 단일 표시: ${notification.title}")
                    showSmartNotification(
                        title = notification.title ?: "얼만데",
                        body = notification.body ?: "새로운 알림이 있습니다",
                        data = remoteMessage.data
                    )
                }
            }
        } catch (e: Exception) {
            Log.e(TAG, "❌ FCM 메시지 수신 처리 중 치명적 에러 발생: ${e.message}", e)
        }
    }

    private fun handleDataMessage(data: Map<String, String>): Boolean {
        val notificationType = data["type"] ?: return false

        return when (notificationType) {
            TYPE_NEW_HOTDEAL -> {
                handleNewHotdealNotification(data)
                true
            }
            TYPE_PRICE_DROP -> {
                handlePriceDropNotification(data)
                true
            }
            TYPE_TARGET_ACHIEVED -> {
                handleTargetAchievedNotification(data)
                true
            }
            TYPE_LOWEST_PRICE -> {
                handleLowestPriceNotification(data)
                true
            }
            else -> {
                Log.w(TAG, "⚠️ 알 수 없는 알림 타입: $notificationType")
                false
            }
        }
    }

    private fun handleNewHotdealNotification(data: Map<String, String>) {
        val title = data["title"] ?: "새로운 핫딜"
        val siteName = data["site_name"] ?: "뽐뿌"
        val currency = data["currency"]
        val rawPrice = data["price"]?.toLongOrNull()
        val price = when {
            rawPrice != null && rawPrice > 0L -> formatNotificationPrice(rawPrice, currency, title)
            rawPrice == 0L -> formatNotificationPrice(0L, currency, title).takeIf { it == "무료" }.orEmpty()
            else -> ""
        }
        val discountRate = data["discount_rate"] ?: ""

        val body = buildString {
            append("[$siteName] ")
            if (price.isNotEmpty()) append("$price ")
            if (discountRate.isNotEmpty()) append("($discountRate% 할인)")
            append(" 새로운 핫딜이 등록되었습니다!")
        }

        showSmartNotification(
            title = title,
            body = body,
            data = data,
            icon = R.drawable.ic_notification,
            priority = NotificationCompat.PRIORITY_HIGH
        )
    }

    private fun handlePriceDropNotification(data: Map<String, String>) {
        val productName = data["product_name"] ?: "관심 상품"
        val currency = data["currency"]
        val oldPrice = data["old_price"]?.toLongOrNull() ?: 0L
        val newPrice = data["new_price"]?.toLongOrNull() ?: 0L
        val dropPercent = if (oldPrice > 0L) {
            ((oldPrice - newPrice) * 100L / oldPrice).toInt()
        } else 0

        val title = "가격 하락 알림"
        val body = "$productName\n" +
            "${formatNotificationPrice(oldPrice, currency, productName)} → ${formatNotificationPrice(newPrice, currency, productName)}\n" +
            "${dropPercent}% 할인! 지금이 구매 기회입니다!"

        showSmartNotification(
            title = title,
            body = body,
            data = data,
            icon = R.drawable.ic_notification,
            priority = NotificationCompat.PRIORITY_MAX
        )
    }

    private fun handleTargetAchievedNotification(data: Map<String, String>) {
        val productName = data["product_name"] ?: "관심 상품"
        val currency = data["currency"]
        val targetPrice = data["target_price"]?.toLongOrNull() ?: 0L
        val currentPrice = data["current_price"]?.toLongOrNull() ?: 0L

        val title = "설정한 목표가에 도달했어요"
        val body = "$productName\n" +
            "목표: ${formatNotificationPrice(targetPrice, currency, productName)}\n" +
            "현재: ${formatNotificationPrice(currentPrice, currency, productName)}\n" +
            "지금 바로 구매하세요!"

        showSmartNotification(
            title = title,
            body = body,
            data = data,
            icon = R.drawable.ic_notification,
            priority = NotificationCompat.PRIORITY_MAX,
            autoCancel = false
        )
    }

    private fun handleLowestPriceNotification(data: Map<String, String>) {
        val productName = data["product_name"] ?: "관심 상품"
        val currency = data["currency"]
        val currentPrice = data["current_price"]?.toLongOrNull() ?: 0L
        val period = data["period"] ?: "30일"

        val title = "역대 최저가 달성"
        val body = "$productName\n" +
            "현재가격: ${formatNotificationPrice(currentPrice, currency, productName)}\n" +
            "최근 $period 중 최저가입니다.\n" +
            "특가 정보를 확인해 보세요."

        showSmartNotification(
            title = title,
            body = body,
            data = data,
            icon = R.drawable.ic_notification,
            priority = NotificationCompat.PRIORITY_MAX
        )
    }

    private fun downloadBitmap(context: Context, imageUrl: String): android.graphics.Bitmap? {
        return try {
            val loader = coil.Coil.imageLoader(context)
            val primaryUrl = com.ddaeany0919.insightdeal.data.util.ImageUrlResolver.resolve(imageUrl) ?: return null
            val fallbackUrl = com.ddaeany0919.insightdeal.data.util.ImageUrlResolver.getFallbackBackendProxyUrl(imageUrl)

            val primaryBitmap = executeBitmapRequest(context, loader, primaryUrl)
            if (primaryBitmap != null) return primaryBitmap

            if (fallbackUrl != null && fallbackUrl != primaryUrl) {
                executeBitmapRequest(context, loader, fallbackUrl)
            } else {
                null
            }
        } catch (e: Exception) {
            Log.e(TAG, "❌ FCM Rich 알림 이미지 다운로드 중 에러: ${e.message}", e)
            null
        }
    }

    private fun executeBitmapRequest(
        context: Context,
        loader: coil.ImageLoader,
        url: String
    ): android.graphics.Bitmap? {
        val request = coil.request.ImageRequest.Builder(context)
            .data(url)
            .allowHardware(false)
            .build()
        val result = kotlinx.coroutines.runBlocking {
            loader.execute(request)
        }
        return if (result is coil.request.SuccessResult) {
            (result.drawable as? android.graphics.drawable.BitmapDrawable)?.bitmap
        } else {
            null
        }
    }

    private fun checkTimeInDndRange(
        currentHour: Int,
        currentMinute: Int,
        startTime: String,
        endTime: String
    ): Boolean {
        return try {
            val startParts = startTime.split(":")
            val endParts = endTime.split(":")
            if (startParts.size < 2 || endParts.size < 2) return false

            val startHour = startParts[0].toIntOrNull() ?: 21
            val startMinute = startParts[1].toIntOrNull() ?: 0
            val endHour = endParts[0].toIntOrNull() ?: 8
            val endMinute = endParts[1].toIntOrNull() ?: 0

            val currentTimeMin = currentHour * 60 + currentMinute
            val startTimeMin = startHour * 60 + startMinute
            val endTimeMin = endHour * 60 + endMinute

            if (startTimeMin <= endTimeMin) {
                currentTimeMin in startTimeMin..endTimeMin
            } else {
                currentTimeMin >= startTimeMin || currentTimeMin <= endTimeMin
            }
        } catch (e: Exception) {
            Log.e(TAG, "❌ DND 시간 범위 계산 중 에러: ${e.message}", e)
            val currentTimeMin = currentHour * 60 + currentMinute
            currentTimeMin >= 21 * 60 || currentTimeMin < 8 * 60
        }
    }

    private fun showSmartNotification(
        title: String,
        body: String,
        data: Map<String, String>,
        icon: Int = R.drawable.ic_notification,
        priority: Int = NotificationCompat.PRIORITY_DEFAULT,
        autoCancel: Boolean = true
    ) {
        val prefs = runCatching {
            EncryptedPrefsManager.getEncryptedPrefs(applicationContext)
        }.onFailure { e ->
            Log.w(TAG, "암호화 설정 로드 실패(기본값 적용): ${e.message}")
        }.getOrNull()

        val nightPushConsent = prefs?.getBoolean("night_push_consent", false) ?: false
        val dndStartTime = prefs?.getString("dnd_start_time", "21:00") ?: "21:00"
        val dndEndTime = prefs?.getString("dnd_end_time", "08:00") ?: "08:00"

        // 야간 시간대 체크 (DND 동적 판단 적용)
        val calendar = Calendar.getInstance()
        val hour = calendar.get(Calendar.HOUR_OF_DAY)
        val minute = calendar.get(Calendar.MINUTE)
        val isNightTime = checkTimeInDndRange(hour, minute, dndStartTime, dndEndTime)

        if (isNightTime && !nightPushConsent) {
            Log.d(TAG, "🚫 야간 방해금지($dndStartTime~$dndEndTime) 및 수신 비동의 상태로 시스템 알림 노출 스킵: $title")
            return
        }

        val notificationManager = getSystemService(NOTIFICATION_SERVICE) as NotificationManager

        val intent = createDeepLinkIntent(data)
        val pendingIntent = PendingIntent.getActivity(
            this,
            System.currentTimeMillis().toInt(),
            intent,
            PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE
        )

        val activeChannelId = if (isNightTime) SILENT_CHANNEL_ID else CHANNEL_ID
        val activePriority = if (isNightTime) NotificationCompat.PRIORITY_LOW else priority

        val notificationBuilder = NotificationCompat.Builder(this, activeChannelId)
            .setContentTitle(title)
            .setContentText(body)
            .setSmallIcon(icon)
            .setContentIntent(pendingIntent)
            .setAutoCancel(autoCancel)
            .setPriority(activePriority)
            .setGroup(NOTIFICATION_GROUP_KEY)

        val imageUrl = data["image_url"]
            ?: data["thumbnail_url"]
            ?: data["imageUrl"]
            ?: data["image"]
            ?: data["thumbnail"]

        if (!imageUrl.isNullOrBlank()) {
            val bitmap = downloadBitmap(applicationContext, imageUrl)
            if (bitmap != null) {
                notificationBuilder.setLargeIcon(bitmap)
                notificationBuilder.setStyle(
                    NotificationCompat.BigPictureStyle()
                        .bigPicture(bitmap)
                        .bigLargeIcon(null as android.graphics.Bitmap?)
                        .setSummaryText(body)
                )
                Log.d(TAG, "🖼️ FCM Rich 알림 이미지 연동 성공: $imageUrl")
            } else {
                notificationBuilder.setStyle(NotificationCompat.BigTextStyle().bigText(body))
            }
        } else {
            notificationBuilder.setStyle(NotificationCompat.BigTextStyle().bigText(body))
        }

        if (isNightTime) {
            notificationBuilder.setSound(null)
            notificationBuilder.setVibrate(null)
            notificationBuilder.setDefaults(0)
        } else {
            notificationBuilder.setDefaults(NotificationCompat.DEFAULT_ALL)
        }

        val notification = notificationBuilder.build()
        val notificationId = System.currentTimeMillis().toInt()
        notificationManager.notify(notificationId, notification)

        val summaryNotification = NotificationCompat.Builder(this, activeChannelId)
            .setContentTitle("얼만데 새 핫딜 알림")
            .setContentText(title)
            .setSmallIcon(icon)
            .setContentIntent(pendingIntent)
            .setGroup(NOTIFICATION_GROUP_KEY)
            .setGroupSummary(true)
            .setAutoCancel(true)
            .setPriority(activePriority)
            .build()
        notificationManager.notify(SUMMARY_NOTIFICATION_ID, summaryNotification)

        Log.d(TAG, "🔔 스마트 알림 표시 (채널: $activeChannelId): $title")
    }

    private fun createDeepLinkIntent(data: Map<String, String>): Intent {
        val intent = Intent(this, MainActivity::class.java)
        intent.flags = Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK

        for ((key, value) in data) {
            intent.putExtra(key, value)
        }

        when (data["type"]) {
            TYPE_NEW_HOTDEAL -> {
                if (!data.containsKey("navigate_to")) intent.putExtra("navigate_to", "hotdeal")
                if (!data.containsKey("deal_id")) intent.putExtra("deal_id", data["deal_id"])
            }
            TYPE_PRICE_DROP, TYPE_TARGET_ACHIEVED, TYPE_LOWEST_PRICE -> {
                if (!data.containsKey("navigate_to")) intent.putExtra("navigate_to", "price_tracking")
                if (!data.containsKey("product_id")) intent.putExtra("product_id", data["product_id"])
            }
        }

        return intent
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val defaultChannelId = getString(R.string.default_notification_channel_id)
            val defaultChannelName = getString(R.string.default_notification_channel_name)

            // 0. AndroidManifest 기본 FCM 채널 ("insightdeal_notifications") 생성 보장
            val defaultChannel = NotificationChannel(
                defaultChannelId,
                defaultChannelName,
                NotificationManager.IMPORTANCE_HIGH
            ).apply {
                description = CHANNEL_DESCRIPTION
                enableLights(true)
                enableVibration(true)
                setShowBadge(true)
            }

            // 1. 기본 고음량 알림 채널
            val channel = NotificationChannel(
                CHANNEL_ID,
                CHANNEL_NAME,
                NotificationManager.IMPORTANCE_HIGH
            ).apply {
                description = CHANNEL_DESCRIPTION
                enableLights(true)
                enableVibration(true)
                vibrationPattern = longArrayOf(0, 500, 200, 500)
                setShowBadge(true)
            }

            // 2. 야간 무음 알림 채널
            val silentChannel = NotificationChannel(
                SILENT_CHANNEL_ID,
                SILENT_CHANNEL_NAME,
                NotificationManager.IMPORTANCE_LOW
            ).apply {
                description = SILENT_CHANNEL_DESCRIPTION
                enableLights(true)
                enableVibration(false)
                vibrationPattern = null
                setSound(null, null)
                setShowBadge(true)
            }

            val notificationManager = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
            notificationManager.createNotificationChannel(defaultChannel)
            notificationManager.createNotificationChannel(channel)
            notificationManager.createNotificationChannel(silentChannel)

            Log.d(TAG, "📱 알림 채널 생성 완료 ($defaultChannelId, $CHANNEL_ID, $SILENT_CHANNEL_ID)")
        }
    }

    private fun saveTokenToPrefs(token: String) {
        runCatching {
            LocalDataProvider.saveFcmToken(token)
            val prefs = EncryptedPrefsManager.getEncryptedPrefs(applicationContext)
            prefs.edit()
                .putString("fcm_token", token)
                .putLong("token_saved_at", System.currentTimeMillis())
                .apply()
            Log.d(TAG, "💾 FCM Token 로컬 보안 저장 완료")
        }.onFailure { e ->
            Log.w(TAG, "FCM Token 로컬 보안 저장 실패: ${e.message}")
        }
    }
}
