from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, TIMESTAMP, TEXT, UniqueConstraint, Float, create_engine, event, text
from sqlalchemy.orm import relationship, declarative_base
from sqlalchemy.sql import func
from datetime import datetime, timezone
import os

# 데이터베이스 Base 선언
Base = declarative_base()

class Community(Base):
    __tablename__ = "communities"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(50), unique=True, nullable=False)
    display_name = Column(String(50), nullable=True) # 안드로이드/iOS 교차 플랫폼 호환 및 프론트엔드 노출용 한글명
    base_url = Column(String(255), nullable=False)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), default=func.now())

    deals = relationship("Deal", back_populates="community")

class Deal(Base):
    __tablename__ = "deals"

    id = Column(Integer, primary_key=True, index=True)
    source_community_id = Column(Integer, ForeignKey("communities.id"), nullable=False, index=True)
    title = Column(TEXT, nullable=False)
    post_link = Column(String(2048), nullable=False, index=True)
    ecommerce_link = Column(String(2048), nullable=True, index=True)
    shop_name = Column(String(100))
    price = Column(String(100))
    shipping_fee = Column(String(100))
    currency = Column(String(10), default="KRW")
    image_url = Column(String(2048))
    category = Column(String(100), default="기타", index=True)
    search_keywords = Column(TEXT, nullable=True) # Contains Chosung and Eng typo for search
    indexed_at = Column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )
    is_closed = Column(Boolean, default=False, nullable=False, index=True)
    deal_type = Column(String(50), default='일반', nullable=False)
    content_html = Column(TEXT, nullable=True)
    group_id = Column(String(32), index=True, nullable=True)
    has_options = Column(Boolean, default=False, nullable=False)
    options_data = Column(TEXT, nullable=True)
    base_product_name = Column(String(500), nullable=True)
    brand = Column(String(100), index=True, nullable=True) # [가격분석] 브랜드명
    model_code = Column(String(100), index=True, nullable=True) # [가격분석] 규격/고유모델번호
    honey_score = Column(Integer, default=0, index=True) # [Phase 11] 추천도 점수
    ai_summary = Column(TEXT, nullable=True) # [Phase 11 Epic 1] AI 핵심 요약 (하위호환 텍스트)
    ai_summary_json = Column(TEXT, nullable=True) # 구조화 AI 요약 JSON [{"k":"체감가","v":"..."}]
    ai_summary_status = Column(String(24), nullable=True) # pending|done|skipped_empty|skipped_simple|skipped_llm|failed
    ai_summary_source_hash = Column(String(32), nullable=True) # 입력 변경 감지 MD5 해시
    view_count = Column(Integer, default=0)
    like_count = Column(Integer, default=0)
    comment_count = Column(Integer, default=0)
    is_super_hotdeal = Column(Boolean, default=False, nullable=False)
    merged_communities = Column(String(255), nullable=True)

    __table_args__ = (UniqueConstraint('post_link', 'title', name='_post_link_title_uc'),)

    community = relationship("Community", back_populates="deals")
    price_history = relationship("PriceHistory", back_populates="deal")
    deal_reactions = relationship("DealReaction", back_populates="deal")


def _build_sqlite_indexed_at_norm_expr(col_expr: str) -> str:
    """SQLite deals.indexed_at 텍스트를 26자 'YYYY-MM-DD HH:MM:SS.ffffff' 포맷으로 정규화하는 SQL 식"""
    cleaned = f"replace(replace(replace({col_expr}, 'T', ' '), 'Z', ''), '+00:00', '')"
    return (
        "CASE "
        f"WHEN length({cleaned}) <= 19 THEN {cleaned} || '.000000' "
        f"WHEN length({cleaned}) < 26 THEN substr({cleaned} || '000000', 1, 26) "
        f"ELSE substr({cleaned}, 1, 26) "
        "END"
    )


def _build_sqlite_indexed_at_need_norm_cond(col_expr: str) -> str:
    """정규화가 필요한 비표준(비-26자 또는 'T'/'Z' 포함) SQLite 타임스탬프 조건식"""
    return (
        f"typeof({col_expr}) = 'text' AND length({col_expr}) >= 19 "
        f"AND (length({col_expr}) != 26 OR instr({col_expr}, 'T') > 0 OR instr({col_expr}, 'Z') > 0)"
    )


def normalize_sqlite_deals_indexed_at(connection) -> None:
    """기존 deals 테이블의 비-26자 indexed_at 행을 26자 포맷으로 일괄 정규화"""
    norm_expr = _build_sqlite_indexed_at_norm_expr("indexed_at")
    need_cond = _build_sqlite_indexed_at_need_norm_cond("indexed_at")
    connection.execute(text(f"UPDATE deals SET indexed_at = {norm_expr} WHERE {need_cond}"))


def ensure_sqlite_deals_indexed_at_triggers(connection) -> None:
    """SQLite raw INSERT/UPDATE 시에도 indexed_at을 즉시 26자 포맷으로 정규화하는 트리거 2종 보장"""
    new_norm_expr = _build_sqlite_indexed_at_norm_expr("NEW.indexed_at")
    new_need_cond = _build_sqlite_indexed_at_need_norm_cond("NEW.indexed_at")
    connection.execute(
        text(
            "CREATE TRIGGER IF NOT EXISTS trg_deals_norm_indexed_at_ins "
            "AFTER INSERT ON deals "
            f"WHEN {new_need_cond} "
            "BEGIN "
            f"    UPDATE deals SET indexed_at = {new_norm_expr} WHERE id = NEW.id; "
            "END"
        )
    )
    connection.execute(
        text(
            "CREATE TRIGGER IF NOT EXISTS trg_deals_norm_indexed_at_upd "
            "AFTER UPDATE OF indexed_at ON deals "
            f"WHEN {new_need_cond} "
            "BEGIN "
            f"    UPDATE deals SET indexed_at = {new_norm_expr} WHERE id = NEW.id; "
            "END"
        )
    )


@event.listens_for(Deal.__table__, "after_create")
def _create_sqlite_deals_indexed_at_triggers(target, connection, **kw):
    """SQLite 테이블 생성 직후(:memory: 테스트 포함) indexed_at 정규화 트리거 자동 부착"""
    if connection.dialect.name == "sqlite":
        ensure_sqlite_deals_indexed_at_triggers(connection)

class PriceHistory(Base):
    __tablename__ = "price_history"

    id = Column(Integer, primary_key=True, index=True)
    deal_id = Column(Integer, ForeignKey("deals.id"), nullable=False, index=True)
    price = Column(String(100), nullable=False)
    checked_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    deal = relationship("Deal", back_populates="price_history")

# [Epic 3] 푸시 알람을 수신할 기기 토큰 테이블 (유저 로그인 없이 기기 기반 매칭)
class DeviceToken(Base):
    __tablename__ = "device_tokens"

    id = Column(Integer, primary_key=True, index=True)
    device_uuid = Column(String(100), unique=True, index=True, nullable=False) # 고유 앱 설치 ID
    fcm_token = Column(String(500), nullable=True) # 파이어베이스 푸시 토큰
    is_active = Column(Boolean, default=True)
    night_push_consent = Column(Boolean, default=False) # 야간 푸시 수신 동의 여부
    dnd_enabled = Column(Boolean, default=False, nullable=False) # [DND] 방해금지 시간대 활성 여부
    dnd_start_time = Column(String(5), default="21:00", nullable=False) # [DND] 방해금지 시작 (ex: "22:00")
    dnd_end_time = Column(String(5), default="08:00", nullable=False) # [DND] 방해금지 종료 (ex: "07:00")
    dnd_settings_json = Column(TEXT, nullable=True) # [DND] 요일별 상세 방해금지 설정 JSON (ex: '{"mon": {"enabled": true, "start": "22:00", "end": "08:00"}, ...}')
    web_push_subscription = Column(TEXT, nullable=True) # [Web Push] 웹 브라우저 구독 정보 JSON (endpoint, keys)
    toss_anon_key = Column(String(255), nullable=True, index=True) # [Apps in Toss] 비로그인 유저 익명 푸시 키 (x-anon-key)
    registered_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    
    keywords = relationship("PushKeyword", back_populates="device_token", cascade="all, delete-orphan")

# [Epic 3] 유저가 등록한 관심 키워드 테이블
class PushKeyword(Base):
    __tablename__ = "push_keywords"

    id = Column(Integer, primary_key=True, index=True)
    device_token_id = Column(Integer, ForeignKey("device_tokens.id"), nullable=False, index=True)
    keyword = Column(String(100), nullable=False, index=True) # ex: '아이패드', '에어팟'
    is_active = Column(Boolean, default=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    device_token = relationship("DeviceToken", back_populates="keywords")
# 새로 추가된 테이블들 (쿠팡 추적 및 FCM 지원)

class Product(Base):
    """쿠팡 상품 추적 테이블 (타이밍/폴센트 기능)"""
    __tablename__ = "products"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(50), default='anonymous', nullable=False)
    product_id = Column(String(50))  # 쿠팡 상품 ID
    url = Column(TEXT, nullable=False)
    title = Column(TEXT, nullable=False)
    brand = Column(String(100))
    image_url = Column(TEXT)
    
    # 가격 정보
    current_price = Column(Integer)
    original_price = Column(Integer)  # 정가
    lowest_price = Column(Integer)
    highest_price = Column(Integer)
    average_price = Column(Float)
    target_price = Column(Integer)  # 사용자 설정 목표 가격
    
    # 추적 설정
    is_tracking = Column(Boolean, default=True)
    alert_enabled = Column(Boolean, default=True)
    
    # 메타 정보
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
    last_checked = Column(TIMESTAMP(timezone=True))
    
    # 관계 설정
    product_price_history = relationship("ProductPriceHistory", back_populates="product")
    price_alerts = relationship("PriceAlert", back_populates="product")
    
    # 유니크 제약 조건
    __table_args__ = (UniqueConstraint('user_id', 'product_id', name='unique_user_product'),)

# 🆕 키워드 기반 관심상품 테이블 (새로 추가)
class KeywordWishlist(Base):
    """
    💎 키워드 기반 관심상품 테이블
    사용자가 키워드로 등록한 관심상품들 (예: '아이폰 15', '갤럭시 S24')
    """
    __tablename__ = "keyword_wishlist"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(50), default="default", nullable=False, index=True)
    keyword = Column(String(100), nullable=False, index=True)  # 검색 키워드
    target_price = Column(Integer, nullable=False)  # 목표 가격
    
    # 현재 상태
    current_lowest_price = Column(Integer, nullable=True)
    current_lowest_platform = Column(String(30), nullable=True)
    current_lowest_product_title = Column(String(200), nullable=True)
    current_lowest_product_url = Column(TEXT, nullable=True)
    
    # 설정
    is_active = Column(Boolean, default=True)
    alert_enabled = Column(Boolean, default=True)
    
    # 메타 정보
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
    last_checked = Column(TIMESTAMP(timezone=True))
    
    # 관계 설정
    keyword_price_history = relationship("KeywordPriceHistory", back_populates="keyword_wishlist")
    keyword_alerts = relationship("KeywordAlert", back_populates="keyword_wishlist")
    
    # 유니크 제약 조건 (같은 사용자가 같은 키워드 중복 등록 방지)
    __table_args__ = (UniqueConstraint('user_id', 'keyword', name='unique_user_keyword'),)

class KeywordPriceHistory(Base):
    """
    📊 키워드 관심상품 가격 히스토리
    키워드 검색 결과의 최저가 변화 추적 (차트용)
    """
    __tablename__ = "keyword_price_history"
    
    id = Column(Integer, primary_key=True, index=True)
    keyword_wishlist_id = Column(Integer, ForeignKey("keyword_wishlist.id"), nullable=False)
    
    # 가격 정보
    lowest_price = Column(Integer, nullable=False)
    platform = Column(String(30), nullable=False)
    product_title = Column(String(200), nullable=True)
    product_url = Column(TEXT, nullable=True)
    
    # 검색 결과 통계
    total_products_found = Column(Integer, default=0)
    platforms_checked = Column(String(200))  # 'naver_shopping,coupang,gmarket'
    
    # 메타 정보
    recorded_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), index=True)
    
    # 관계 설정
    keyword_wishlist = relationship("KeywordWishlist", back_populates="keyword_price_history")

class KeywordAlert(Base):
    """
    🔔 키워드 관심상품 알림 기록
    목표 가격 도달 시 알림 발송 기록
    """
    __tablename__ = "keyword_alerts"
    
    id = Column(Integer, primary_key=True, index=True)
    keyword_wishlist_id = Column(Integer, ForeignKey("keyword_wishlist.id"), nullable=False)
    
    # 알림 정보
    alert_type = Column(String(20), default='price_drop')  # 'price_drop', 'target_reached'
    triggered_price = Column(Integer, nullable=False)
    target_price = Column(Integer, nullable=False)
    platform = Column(String(30), nullable=False)
    product_title = Column(String(200), nullable=True)
    product_url = Column(TEXT, nullable=True)
    
    # 알림 상태
    is_sent = Column(Boolean, default=False)
    sent_at = Column(TIMESTAMP(timezone=True))
    
    # 메타 정보
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    
    # 관계 설정
    keyword_wishlist = relationship("KeywordWishlist", back_populates="keyword_alerts")

class ProductPriceHistory(Base):
    """쿠팡 상품 가격 히스토리 테이블"""
    __tablename__ = "product_price_history"
    
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    price = Column(Integer, nullable=False)
    original_price = Column(Integer)
    discount_rate = Column(Integer)  # 할인율
    is_available = Column(Boolean, default=True)  # 재고 여부
    tracked_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    
    # 관계 설정
    product = relationship("Product", back_populates="product_price_history")
    
    # 유니크 제약 조건 (같은 시간대 중복 방지)
    __table_args__ = (UniqueConstraint('product_id', 'tracked_at', name='unique_product_time'),)

class FCMToken(Base):
    """FCM 푸시 토큰 관리 테이블"""
    __tablename__ = "fcm_tokens"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(50), default='anonymous', nullable=False)
    token = Column(TEXT, unique=True, nullable=False)
    device_info = Column(String(255))  # 기기 정보
    app_version = Column(String(20))   # 앱 버전
    
    # 토큰 상태
    is_active = Column(Boolean, default=True)
    last_used = Column(TIMESTAMP(timezone=True), server_default=func.now())
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    
    # 관계 설정
    price_alerts = relationship("PriceAlert", back_populates="fcm_token")

class PriceAlert(Base):
    """사용자 가격 알림 설정 테이블"""
    __tablename__ = "price_alerts"
    
    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    user_id = Column(String(50), nullable=False)
    fcm_token_id = Column(Integer, ForeignKey("fcm_tokens.id"))
    
    # 알림 조건
    target_price = Column(Integer, nullable=False)
    alert_type = Column(String(20), default='below')  # 'below', 'above', 'change'
    percentage_threshold = Column(Float)  # 가격 변동 % 임계값
    
    # 알림 상태
    is_active = Column(Boolean, default=True)
    last_triggered = Column(TIMESTAMP(timezone=True))
    trigger_count = Column(Integer, default=0)
    
    # 메타 정보
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # 관계 설정
    product = relationship("Product", back_populates="price_alerts")
    fcm_token = relationship("FCMToken", back_populates="price_alerts")

class UserSettings(Base):
    """사용자 개인 설정 테이블"""
    __tablename__ = "user_settings"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(50), unique=True, nullable=False)
    
    # 알림 설정
    push_enabled = Column(Boolean, default=True)
    deal_alerts = Column(Boolean, default=True)
    price_alerts = Column(Boolean, default=True)
    
    # 관심 카테고리 (JSON 형태)
    favorite_categories = Column(TEXT)  # ["전자기기", "의류", "식품"]
    favorite_shops = Column(TEXT)       # ["쿠팡", "G마켓", "11번가"]
    
    # 가격대 필터
    min_price = Column(Integer, default=0)
    max_price = Column(Integer, default=1000000)
    
    # 메타 정보
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())

class UserActivity(Base):
    """사용자 활동 로그 테이블 (AI 추천 알고리즘용)"""
    __tablename__ = "user_activities"
    
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(50), nullable=False)
    
    # 활동 정보
    activity_type = Column(String(20), nullable=False)  # 'view', 'click', 'share', 'favorite'
    target_type = Column(String(20), nullable=False)    # 'deal', 'product', 'category'
    target_id = Column(Integer, nullable=False)
    
    # 활동 상세
    category = Column(String(50))
    shop_name = Column(String(100))
    price_range = Column(String(20))  # '10만원대', '1만원대'
    
    # 메타 정보
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    ip_address = Column(String(45))    # IPv6 지원
    user_agent = Column(TEXT)

class DealReaction(Base):
    """딜 커뮤니티 반응 점수 테이블 (꿀딜 지수)"""
    __tablename__ = "deal_reactions"
    
    id = Column(Integer, primary_key=True, index=True)
    deal_id = Column(Integer, ForeignKey("deals.id"), nullable=False, index=True)
    
    # 반응 데이터
    view_count = Column(Integer, default=0)
    comment_count = Column(Integer, default=0)
    positive_reactions = Column(Integer, default=0)  # 대박, 굿딜, 감사
    negative_reactions = Column(Integer, default=0)  # 비싸, 별로, 재고없음
    
    # 꿀딜 지수 (0-100)
    honey_score = Column(Float, default=0.0)
    confidence_level = Column(String(10), default='low')  # low, medium, high
    
    # 메타 정보
    last_updated = Column(TIMESTAMP(timezone=True), server_default=func.now())
    analyzed_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    
    # 관계 설정
    deal = relationship("Deal", back_populates="deal_reactions")

# 데이터베이스 세션 생성 함수
def get_db_engine():
    """데이터베이스 엔진 반환 (session.db_manager.engine 위임)"""
    from backend.database.session import db_manager
    return db_manager.engine

def create_all_tables():
    """모든 테이블 생성"""
    engine = get_db_engine()
    Base.metadata.create_all(engine)
    print("✅ 모든 데이터베이스 테이블이 생성되었습니다.")
    return engine
class CommunityPost(Base):
    """
    유저 생성 콘텐츠(UGC) 커뮤니티 게시글 테이블
    (핫딜 역경매, 오프라인 핫딜 등)
    """
    __tablename__ = "community_posts"
    
    id = Column(Integer, primary_key=True, index=True)
    post_type = Column(String(50), nullable=False, index=True) # 'REQUEST' (역경매), 'OFFLINE' (오프라인 핫딜) 등
    user_id = Column(String(50), nullable=False, index=True)
    nickname = Column(String(50), nullable=False, default="익명의 사냥꾼")
    
    title = Column(String(200), nullable=False)
    content = Column(TEXT, nullable=False)
    
    # 핫딜 역경매 (REQUEST) 전용 필드
    target_price = Column(Integer, nullable=True)
    bounty_points = Column(Integer, default=0)
    is_resolved = Column(Boolean, default=False)
    
    # 오프라인 핫딜 (OFFLINE) 전용 필드
    location = Column(String(100), nullable=True) # 예: "코스트코 양재점"
    
    # 메타 및 통계
    view_count = Column(Integer, default=0)
    like_count = Column(Integer, default=0)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    updated_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), onupdate=func.now())
    
    # 관계 설정
    comments = relationship("CommunityPostComment", back_populates="post", cascade="all, delete-orphan")


class CommunityPostComment(Base):
    """
    UGC 커뮤니티 게시글의 댓글 및 제안 테이블
    """
    __tablename__ = "community_post_comments"
    
    id = Column(Integer, primary_key=True, index=True)
    post_id = Column(Integer, ForeignKey("community_posts.id"), nullable=False)
    user_id = Column(String(50), nullable=False)
    nickname = Column(String(50), nullable=False, default="익명의 제보자")
    
    content = Column(TEXT, nullable=False)
    
    # 핫딜 역경매 답변용 (제보 URL)
    deal_url = Column(String(2048), nullable=True)
    is_accepted = Column(Boolean, default=False) # 채택 여부
    
    # 대댓글 (댓글의 댓글) 지원
    parent_id = Column(Integer, ForeignKey("community_post_comments.id"), nullable=True)
    
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    
    # 관계 설정
    post = relationship("CommunityPost", back_populates="comments")
    replies = relationship("CommunityPostComment", back_populates="parent", cascade="all, delete-orphan")
    parent = relationship("CommunityPostComment", back_populates="replies", remote_side=[id])

class User(Base):
    __tablename__ = "users"
    __table_args__ = {"sqlite_autoincrement": True}

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False) # 로그인 ID
    password_hash = Column(String(255), nullable=False)
    nickname = Column(String(50), unique=True, nullable=False)
    honey_points = Column(Integer, default=0) # 활동 내공 (채택되면 증가)
    token_version = Column(Integer, default=0, nullable=False)
    
    created_at = Column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )

class NaverPriceHistory(Base):
    """
    📈 네이버 쇼핑 시장 최저가 추이 적재 테이블
    브랜드와 모델 코드를 기준으로 하루 1회 배치 스케줄러가 최저가 수집 후 저장
    """
    __tablename__ = "naver_price_history"
    
    id = Column(Integer, primary_key=True, index=True)
    brand = Column(String(100), index=True, nullable=False)
    model_code = Column(String(100), index=True, nullable=False)
    price = Column(Integer, nullable=False)
    checked_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), index=True)


class NotificationAlert(Base):
    """
    🔔 사용자/디바이스별 알림 수신 내역 적재 테이블
    """
    __tablename__ = "notification_alerts"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(100), index=True, default="default")
    title = Column(TEXT, nullable=False)
    keyword = Column(String(100), nullable=False)
    received_at = Column(TIMESTAMP(timezone=True), server_default=func.now())
    deal_url = Column(String(2048), nullable=True)
    is_read = Column(Boolean, default=False, nullable=False)
    dnd_suppressed = Column(Boolean, default=False, nullable=False)
    digest_sent_at = Column(TIMESTAMP(timezone=True), nullable=True)


class DevicePairingCode(Base):
    """게스트 유지형 6자리 일회성 기기 동기화 코드 테이블"""
    __tablename__ = "device_pairing_codes"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(6), unique=True, index=True, nullable=False)
    source_device_uuid = Column(String(100), index=True, nullable=False)
    expires_at = Column(TIMESTAMP(timezone=True), nullable=False)
    used_at = Column(TIMESTAMP(timezone=True), nullable=True)
    claimed_by_device_uuid = Column(String(100), nullable=True)
    failed_attempts = Column(Integer, default=0, nullable=False)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), default=func.now())


class UserDeviceLink(Base):
    """선택형 계정과 기기 UUID 간 1:N 소유권 매핑 테이블 (하이재킹 차단)"""
    __tablename__ = "user_device_links"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    device_uuid = Column(String(100), unique=True, nullable=False, index=True)
    linked_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), default=func.now())


class DealClosedReport(Base):
    """사용자 원클릭 품절/종료 제보 테이블 (중복 제보 방지)"""
    __tablename__ = "deal_closed_reports"

    id = Column(Integer, primary_key=True, index=True)
    deal_id = Column(Integer, ForeignKey("deals.id", ondelete="CASCADE"), nullable=False, index=True)
    device_uuid = Column(String(100), nullable=False, index=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), default=func.now())

    __table_args__ = (UniqueConstraint("deal_id", "device_uuid", name="uq_deal_closed_report_device"),)


class DealComment(Base):
    """핫딜 개별 게시글 한줄평/댓글 테이블"""
    __tablename__ = "deal_comments"

    id = Column(Integer, primary_key=True, index=True)
    deal_id = Column(Integer, ForeignKey("deals.id"), nullable=False, index=True)
    user_id = Column(String(100), nullable=False, index=True)
    nickname = Column(String(50), nullable=False, default="익명의찰떡이")
    content = Column(TEXT, nullable=False)
    is_deleted = Column(Boolean, default=False)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())


class DealVote(Base):
    """핫딜 개별 게시글 살까/말까(buy/save) 투표 테이블"""
    __tablename__ = "deal_votes"

    id = Column(Integer, primary_key=True, index=True)
    deal_id = Column(Integer, ForeignKey("deals.id"), nullable=False, index=True)
    user_id = Column(String(100), nullable=False, index=True)
    vote_type = Column(String(20), nullable=False)  # "buy" or "save"
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    __table_args__ = (UniqueConstraint('deal_id', 'user_id', name='unique_deal_user_vote'),)


class OutboundClick(Base):
    """💰 쇼핑몰 아웃링크 구매 클릭 & 제휴 수익 트래킹 테이블"""
    __tablename__ = "outbound_clicks"

    id = Column(Integer, primary_key=True, index=True)
    deal_id = Column(Integer, nullable=True, index=True)
    mall_name = Column(String(100), nullable=False, index=True)
    domain = Column(String(255), nullable=False)
    affiliate_network = Column(String(50), nullable=False, default="direct")  # coupang, aliexpress, linkprice, direct
    is_monetized = Column(Boolean, default=False, nullable=False)
    price_krw = Column(Integer, default=0)
    estimated_commission_krw = Column(Float, default=0.0)
    platform = Column(String(30), default="web")  # web, toss, android
    target_url = Column(String(2048), nullable=False)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), index=True)


class ZeroSearchQuery(Base):
    """🔍 검색 결과 0건 키워드 누적 집계 테이블 (동의어 사전 보강용)"""
    __tablename__ = "zero_search_queries"

    id = Column(Integer, primary_key=True, index=True)
    query = Column(String(100), unique=True, nullable=False, index=True)
    hit_count = Column(Integer, default=1, nullable=False)
    last_category = Column(String(50), nullable=True)
    last_platform = Column(String(50), nullable=True)
    last_searched_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), default=func.now(), index=True)
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), default=func.now())


class UserFeedback(Base):
    """📮 사용자 경량 VOC/오류 제보 수신함 테이블"""
    __tablename__ = "user_feedback"

    id = Column(Integer, primary_key=True, index=True)
    device_uuid = Column(String(100), nullable=False, index=True)
    category = Column(String(30), default="general", nullable=False)  # bug, feature, deal_error, general
    message = Column(TEXT, nullable=False)
    contact = Column(String(120), nullable=True)
    platform = Column(String(30), default="web", nullable=False)
    app_version = Column(String(30), nullable=True)
    status = Column(String(20), default="open", nullable=False, index=True)  # open, resolved
    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now(), default=func.now(), index=True)


class TossUserSession(Base):
    """[Apps in Toss] 토스 로그인 userKey 세션 매핑 테이블 (PII 미저장)"""
    __tablename__ = "toss_user_sessions"

    id = Column(Integer, primary_key=True, index=True)
    user_key = Column(String(128), unique=True, index=True, nullable=False)
    device_uuid = Column(String(100), nullable=True, index=True)
    created_at = Column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )
    last_seen_at = Column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        onupdate=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
    )
    unlinked_at = Column(TIMESTAMP(timezone=True), nullable=True)


class TossRewardClaim(Base):
    """[Apps in Toss] 키워드 미션(15원) 및 토스쇼핑 페이백(300원) 리워드 원장 테이블"""
    __tablename__ = "toss_reward_claims"

    id = Column(Integer, primary_key=True, index=True)
    user_key = Column(String(128), index=True, nullable=False)
    claim_type = Column(String(40), nullable=False, index=True)  # "keyword_mission" | "shopping_payback"
    dedup_key = Column(String(255), unique=True, nullable=False)  # e.g. "kw:<user_key>" | "order:<order_id>"
    amount_krw = Column(Integer, nullable=False)
    status = Column(String(32), nullable=False, default="pending", index=True)  # pending|paid|failed|rejected|canceled
    promotion_code = Column(String(128), nullable=True)
    partner_ref_id = Column(String(128), nullable=True, index=True)
    order_id = Column(String(128), nullable=True, index=True)
    order_amount_krw = Column(Integer, nullable=True)
    deal_id = Column(Integer, nullable=True)
    reason = Column(String(255), nullable=True)
    created_at = Column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )
    paid_at = Column(TIMESTAMP(timezone=True), nullable=True)


class TossPaybackClick(Base):
    """[Apps in Toss] 토스쇼핑 페이백 추적 링크 클릭 매핑 테이블"""
    __tablename__ = "toss_payback_clicks"

    id = Column(Integer, primary_key=True, index=True)
    partner_ref_id = Column(String(128), unique=True, nullable=False, index=True)
    user_key = Column(String(128), index=True, nullable=False)
    deal_id = Column(Integer, nullable=True)
    target_url = Column(String(2048), nullable=False)
    tracking_url = Column(String(2048), nullable=False)
    created_at = Column(
        TIMESTAMP(timezone=True),
        server_default=func.now(),
        default=lambda: datetime.now(timezone.utc).replace(tzinfo=None),
        index=True,
    )




