package com.ddaeany0919.insightdeal.models

import androidx.compose.runtime.Stable
import com.google.gson.annotations.SerializedName

@Stable
data class PriceHistoryPoint(
    @SerializedName(value = "recordedAt", alternate = ["date"])
    val date: String,
    @SerializedName("price")
    val price: Int,
    @SerializedName("platform")
    val platform: String = "",
    @SerializedName(value = "deal_id", alternate = ["dealId"])
    val dealId: Int? = null,
    @SerializedName(value = "shop_name", alternate = ["shopName"])
    val shopName: String? = null,
    @SerializedName(value = "site_name", alternate = ["siteName"])
    val siteName: String? = null,
    @SerializedName("currency")
    val currency: String? = null
)

data class MallPrice(
    @SerializedName("platform") val platform: String,
    @SerializedName("price") val price: Int,
    @SerializedName("currency") val currency: String? = "KRW",
    @SerializedName("url") val url: String,
    @SerializedName("isLowest") val isLowest: Boolean = false
)
