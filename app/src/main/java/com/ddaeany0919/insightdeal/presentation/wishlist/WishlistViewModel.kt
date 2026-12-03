package com.ddaeany0919.insightdeal.presentation.wishlist

import android.util.Log
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import androidx.paging.PagingData
import androidx.paging.cachedIn
import com.ddaeany0919.insightdeal.data.LocalDataProvider
import com.ddaeany0919.insightdeal.presentation.wishlist.model.Period
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.firstOrNull
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.time.LocalDateTime
import kotlinx.coroutines.flow.Flow

sealed class WishlistUiState {
    object Loading : WishlistUiState()
    object Empty : WishlistUiState()
    data class Success(val items: List<WishlistItem>) : WishlistUiState()
    data class Error(val message: String) : WishlistUiState()
}

class WishlistViewModel(
    private val wishlistRepository: WishlistRepository,
    private val userIdProvider: () -> String,
    private val priceHistoryRepository: com.ddaeany0919.insightdeal.data.PriceHistoryRepository =
        com.ddaeany0919.insightdeal.data.PriceHistoryRepository()
) : ViewModel() {

    private val _itemPriceHistories = MutableStateFlow<Map<Int, com.ddaeany0919.insightdeal.data.PriceHistory>>(emptyMap())
    val itemPriceHistories: StateFlow<Map<Int, com.ddaeany0919.insightdeal.data.PriceHistory>> = _itemPriceHistories

    private val _uiState = MutableStateFlow<WishlistUiState>(WishlistUiState.Loading)
    val uiState: StateFlow<WishlistUiState> = _uiState

    private val _selectedPeriod = MutableStateFlow(Period.THREE_MONTHS)
    val selectedPeriod: StateFlow<Period> = _selectedPeriod

    private val _priceHistory = MutableStateFlow<List<PriceHistoryItem>>(emptyList())
    val priceHistory: StateFlow<List<PriceHistoryItem>> = _priceHistory

    private val _isAlarmOn = MutableStateFlow(false)
    val isAlarmOn: StateFlow<Boolean> = _isAlarmOn

    val wishlistPagedFlow: Flow<PagingData<WishlistItem>> = wishlistRepository.getWishlistPagedFlow()
        .cachedIn(viewModelScope)

    init {
        viewModelScope.launch {
            wishlistRepository.getWishlistFlow().collect { items ->
                if (items.isEmpty()) {
                    _uiState.value = WishlistUiState.Empty
                } else {
                    _uiState.value = WishlistUiState.Success(items)
                }
            }
        }
    }

    val filteredPriceHistory: StateFlow<List<PriceHistoryItem>> = combine(_priceHistory, _selectedPeriod) { list, period ->
        val fromDate = when (period) {
            Period.THREE_MONTHS -> LocalDate.now().minusMonths(3)
            Period.ONE_MONTH -> LocalDate.now().minusMonths(1)
            Period.ONE_WEEK -> LocalDate.now().minusWeeks(1)
            Period.ONE_DAY -> LocalDate.now().minusDays(1)
        }
        list.filter { it.recordedAt.toLocalDate().isAfter(fromDate) || it.recordedAt.toLocalDate().isEqual(fromDate) }
    }.stateIn(scope = viewModelScope, started = SharingStarted.Eagerly, initialValue = emptyList())

    fun setPeriod(period: Period) {
        _selectedPeriod.value = period
        loadPriceHistory()
    }

    fun toggleAlarm(on: Boolean) {
        _isAlarmOn.value = on
        syncAlarmStateToServer(on)
    }

    fun loadWishlist() {
        // init 블록에서 Flow를 collect 중
    }

    fun syncFromServer() {
        viewModelScope.launch {
            try {
                val userId = runCatching { userIdProvider() }
                    .getOrNull()
                    ?.takeIf { it.isNotBlank() }
                    ?: LocalDataProvider.getDeviceUuid()
                wishlistRepository.syncFromServer(userId)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.e("WishlistViewModel", "위시리스트 서버 하이드레이션 실패", e)
            }
        }
    }

    fun checkPrice(item: WishlistItem) {
        viewModelScope.launch {
            try {
                val userId = runCatching { userIdProvider() }
                    .getOrNull()
                    ?.takeIf { it.isNotBlank() }
                    ?: LocalDataProvider.getDeviceUuid()
                val priceResponse = wishlistRepository.checkPrice(item.id, userId) ?: return@launch

                val updatedItem = item.copy(
                    currentLowestPrice = priceResponse.currentPrice ?: item.currentLowestPrice,
                    currentLowestPlatform = priceResponse.platform ?: item.currentLowestPlatform,
                    currentLowestProductTitle = priceResponse.title ?: item.currentLowestProductTitle,
                    isTargetReached = priceResponse.isTargetReached ?: false,
                    latestPriceCheckResult = priceResponse,
                    lastChecked = LocalDateTime.now()
                )
                
                wishlistRepository.updateWishlist(updatedItem, userId)
                
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.e("WishlistViewModel", "가격 확인 실패", e)
            }
        }
    }

    fun addItem(keyword: String, productUrl: String, targetPrice: Int, currentLowestPrice: Int? = null, currentLowestPlatform: String? = null) {
        viewModelScope.launch {
            try {
                val userId = runCatching { userIdProvider() }
                    .getOrNull()
                    ?.takeIf { it.isNotBlank() }
                    ?: LocalDataProvider.getDeviceUuid()
                wishlistRepository.createWishlist(keyword, productUrl, targetPrice, currentLowestPrice, currentLowestPlatform, userId)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.e("WishlistViewModel", "아이템 추가 실패", e)
            }
        }
    }

    fun deleteItem(item: WishlistItem) {
        viewModelScope.launch {
            try {
                val userId = runCatching { userIdProvider() }
                    .getOrNull()
                    ?.takeIf { it.isNotBlank() }
                    ?: LocalDataProvider.getDeviceUuid()
                wishlistRepository.deleteWishlist(item.id, userId)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.e("WishlistViewModel", "아이템 삭제 실패", e)
            }
        }
    }

    fun restoreItem(item: WishlistItem) {
        addItem(item.keyword, item.productUrl, item.targetPrice, item.currentLowestPrice, item.currentLowestPlatform)
    }

    fun retry() {
        viewModelScope.launch {
            _uiState.value = WishlistUiState.Loading
            try {
                val items = wishlistRepository.getWishlistFlow().firstOrNull().orEmpty()
                _uiState.value = if (items.isEmpty()) {
                    WishlistUiState.Empty
                } else {
                    WishlistUiState.Success(items)
                }
                loadPriceHistory()
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.e("WishlistViewModel", "위시리스트 재시도 실패", e)
                _uiState.value = WishlistUiState.Error(e.message ?: "목록을 다시 불러오지 못했습니다.")
            }
        }
    }

    private fun loadPriceHistory() {
        viewModelScope.launch {
            try {
                val userId = userIdProvider()
                val items = wishlistRepository.getPriceHistory(userId)
                _priceHistory.value = items
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.e("WishlistViewModel", "가격 이력 불러오기 오류", e)
            }
        }
    }

    private fun syncAlarmStateToServer(on: Boolean) {
        viewModelScope.launch {
            try {
                val userId = userIdProvider()
                wishlistRepository.updateAlarmState(on, userId)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.e("WishlistViewModel", "알림 동기화 오류", e)
            }
        }
    }

    fun loadItemHistory(item: WishlistItem) {
        viewModelScope.launch {
            try {
                if (_itemPriceHistories.value.containsKey(item.id)) return@launch

                val explicitDealId = com.ddaeany0919.insightdeal.data.PriceHistoryRepository.extractDealIdFromUrl(item.productUrl)
                val history = priceHistoryRepository.getPriceHistoryForKeyword(
                    keyword = item.keyword,
                    explicitDealId = explicitDealId,
                    periodDays = 30
                )
                _itemPriceHistories.value = _itemPriceHistories.value + (item.id to history)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                Log.e("WishlistViewModel", "개별 상품 히스토리 로드 실패", e)
            }
        }
    }
}
