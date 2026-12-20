package model

import (
	"errors"
	"fmt"
	"math"
	"strconv"
	"strings"
	"sync"
	"time"
	"unicode/utf8"

	"github.com/QuantumNous/new-api/common"
	"github.com/QuantumNous/new-api/pkg/cachex"
	"github.com/QuantumNous/new-api/setting/operation_setting"
	"github.com/samber/hot"
	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

// Subscription duration units
const (
	SubscriptionDurationYear   = "year"
	SubscriptionDurationMonth  = "month"
	SubscriptionDurationDay    = "day"
	SubscriptionDurationHour   = "hour"
	SubscriptionDurationCustom = "custom"
)

// Subscription quota reset period
const (
	SubscriptionResetNever   = "never"
	SubscriptionResetDaily   = "daily"
	SubscriptionResetWeekly  = "weekly"
	SubscriptionResetMonthly = "monthly"
	SubscriptionResetCustom  = "custom"
)

const (
	SubscriptionFundingScopePersonal = "personal"
	SubscriptionFundingScopeTeam     = "team"
)

var (
	ErrSubscriptionOrderNotFound      = errors.New("subscription order not found")
	ErrSubscriptionOrderStatusInvalid = errors.New("subscription order status invalid")
	ErrSubscriptionQuotaUnavailable   = errors.New("subscription quota unavailable")
	ErrTeamSubscriptionUnavailable    = errors.New("team subscription unavailable")
	ErrTeamAlreadyOwned               = common.NewMessage("You already own a team")
)

const (
	subscriptionPlanCacheNamespace     = "new-api:subscription_plan:v1"
	subscriptionPlanInfoCacheNamespace = "new-api:subscription_plan_info:v1"
)

var (
	subscriptionPlanCacheOnce     sync.Once
	subscriptionPlanInfoCacheOnce sync.Once

	subscriptionPlanCache     *cachex.HybridCache[SubscriptionPlan]
	subscriptionPlanInfoCache *cachex.HybridCache[SubscriptionPlanInfo]
)

func subscriptionPlanCacheTTL() time.Duration {
	ttlSeconds := common.GetEnvOrDefault("SUBSCRIPTION_PLAN_CACHE_TTL", 300)
	if ttlSeconds <= 0 {
		ttlSeconds = 300
	}
	return time.Duration(ttlSeconds) * time.Second
}

func subscriptionPlanInfoCacheTTL() time.Duration {
	ttlSeconds := common.GetEnvOrDefault("SUBSCRIPTION_PLAN_INFO_CACHE_TTL", 120)
	if ttlSeconds <= 0 {
		ttlSeconds = 120
	}
	return time.Duration(ttlSeconds) * time.Second
}

func subscriptionPlanCacheCapacity() int {
	capacity := common.GetEnvOrDefault("SUBSCRIPTION_PLAN_CACHE_CAP", 5000)
	if capacity <= 0 {
		capacity = 5000
	}
	return capacity
}

func subscriptionPlanInfoCacheCapacity() int {
	capacity := common.GetEnvOrDefault("SUBSCRIPTION_PLAN_INFO_CACHE_CAP", 10000)
	if capacity <= 0 {
		capacity = 10000
	}
	return capacity
}

func getSubscriptionPlanCache() *cachex.HybridCache[SubscriptionPlan] {
	subscriptionPlanCacheOnce.Do(func() {
		ttl := subscriptionPlanCacheTTL()
		subscriptionPlanCache = cachex.NewHybridCache[SubscriptionPlan](cachex.HybridCacheConfig[SubscriptionPlan]{
			Namespace: cachex.Namespace(subscriptionPlanCacheNamespace),
			Redis:     common.RDB,
			RedisEnabled: func() bool {
				return common.RedisEnabled && common.RDB != nil
			},
			RedisCodec: cachex.JSONCodec[SubscriptionPlan]{},
			Memory: func() *hot.HotCache[string, SubscriptionPlan] {
				return hot.NewHotCache[string, SubscriptionPlan](hot.LRU, subscriptionPlanCacheCapacity()).
					WithTTL(ttl).
					WithJanitor().
					Build()
			},
		})
	})
	return subscriptionPlanCache
}

func getSubscriptionPlanInfoCache() *cachex.HybridCache[SubscriptionPlanInfo] {
	subscriptionPlanInfoCacheOnce.Do(func() {
		ttl := subscriptionPlanInfoCacheTTL()
		subscriptionPlanInfoCache = cachex.NewHybridCache[SubscriptionPlanInfo](cachex.HybridCacheConfig[SubscriptionPlanInfo]{
			Namespace: cachex.Namespace(subscriptionPlanInfoCacheNamespace),
			Redis:     common.RDB,
			RedisEnabled: func() bool {
				return common.RedisEnabled && common.RDB != nil
			},
			RedisCodec: cachex.JSONCodec[SubscriptionPlanInfo]{},
			Memory: func() *hot.HotCache[string, SubscriptionPlanInfo] {
				return hot.NewHotCache[string, SubscriptionPlanInfo](hot.LRU, subscriptionPlanInfoCacheCapacity()).
					WithTTL(ttl).
					WithJanitor().
					Build()
			},
		})
	})
	return subscriptionPlanInfoCache
}

func subscriptionPlanCacheKey(id int) string {
	if id <= 0 {
		return ""
	}
	return strconv.Itoa(id)
}

// InvalidateSubscriptionPlanCache drops a plan written on this node from the
// cache and tells the other nodes to drop their copies.
func InvalidateSubscriptionPlanCache(planId int) {
	if planId <= 0 {
		return
	}
	cache := getSubscriptionPlanCache()
	_, _ = cache.DeleteMany([]string{subscriptionPlanCacheKey(planId)})
	infoCache := getSubscriptionPlanInfoCache()
	_ = infoCache.Purge()
	BumpSyncTopic(SyncTopicSubscriptionPlans)
}

// PurgeSubscriptionPlanCache drops every cached plan, so the next reads load
// them from the database.
func PurgeSubscriptionPlanCache() error {
	if err := getSubscriptionPlanCache().Purge(); err != nil {
		return err
	}
	return getSubscriptionPlanInfoCache().Purge()
}

// Subscription plan
type SubscriptionPlan struct {
	Id int `json:"id"`

	Title    string `json:"title" gorm:"type:varchar(128);not null"`
	Subtitle string `json:"subtitle" gorm:"type:varchar(255);default:''"`

	// Display money amount (follow existing code style: float64 for money)
	PriceAmount float64 `json:"price_amount" gorm:"type:decimal(10,6);not null;default:0"`
	Currency    string  `json:"currency" gorm:"type:varchar(8);not null;default:'USD'"`

	DurationUnit  string `json:"duration_unit" gorm:"type:varchar(16);not null;default:'month'"`
	DurationValue int    `json:"duration_value" gorm:"type:int;not null;default:1"`
	CustomSeconds int64  `json:"custom_seconds" gorm:"type:bigint;not null;default:0"`

	Enabled   bool `json:"enabled" gorm:"default:true"`
	SortOrder int  `json:"sort_order" gorm:"type:int;default:0"`

	AllowBalancePay *bool `json:"allow_balance_pay"`

	// Allow falling back to wallet balance after subscription quota is exhausted (empty = true)
	AllowWalletOverflow *bool `json:"allow_wallet_overflow"`

	StripePriceId         string `json:"stripe_price_id" gorm:"type:varchar(128);default:''"`
	CreemProductId        string `json:"creem_product_id" gorm:"type:varchar(128);default:''"`
	WaffoPancakeProductId string `json:"waffo_pancake_product_id" gorm:"type:varchar(128);default:''"`

	// Max purchases per user (0 = unlimited)
	MaxPurchasePerUser int `json:"max_purchase_per_user" gorm:"type:int;default:0"`

	// Upgrade user group after purchase (empty = no change)
	UpgradeGroup string `json:"upgrade_group" gorm:"type:varchar(64);default:''"`

	// Downgrade user group on expiry (empty = revert to the group held before purchase)
	DowngradeGroup string `json:"downgrade_group" gorm:"type:varchar(64);default:''"`

	// Total quota (amount in quota units, 0 = unlimited)
	TotalAmount int64 `json:"total_amount" gorm:"type:bigint;not null;default:0"`

	// Funding scope ("personal" or "team"), team seat cap and optional weekly quota cap
	FundingScope string `json:"funding_scope" gorm:"type:varchar(16);default:'personal'"`
	SeatLimit    int    `json:"seat_limit" gorm:"type:int;not null;default:0"`
	WeeklyAmount int64  `json:"weekly_amount" gorm:"type:bigint;not null;default:0"`

	// Quota reset period for plan
	QuotaResetPeriod        string `json:"quota_reset_period" gorm:"type:varchar(16);default:'never'"`
	QuotaResetCustomSeconds int64  `json:"quota_reset_custom_seconds" gorm:"type:bigint;default:0"`

	CreatedAt int64 `json:"created_at" gorm:"bigint"`
	UpdatedAt int64 `json:"updated_at" gorm:"bigint"`
}

// SubscriptionPlanPricingSite resolves the registration-bound catalog for a
// plan. Older migrated IPLK plans predate an explicit site column and carry
// their site in the title, while newly maintained plans can bind it through
// their upgrade or downgrade group.
func SubscriptionPlanPricingSite(plan *SubscriptionPlan) string {
	if plan == nil {
		return "main"
	}
	title := strings.ToLower(strings.TrimSpace(plan.Title))
	if strings.HasPrefix(title, "iplk") {
		return "iplk"
	}
	for _, group := range []string{plan.UpgradeGroup, plan.DowngradeGroup} {
		if strings.EqualFold(strings.TrimSpace(group), "iplk") {
			return "iplk"
		}
	}
	return "main"
}

func (p *SubscriptionPlan) BeforeCreate(tx *gorm.DB) error {
	now := common.GetTimestamp()
	p.CreatedAt = now
	p.UpdatedAt = now
	return nil
}

func (p *SubscriptionPlan) BeforeUpdate(tx *gorm.DB) error {
	p.UpdatedAt = common.GetTimestamp()
	return nil
}

func (p *SubscriptionPlan) NormalizeDefaults() {
	if p.AllowBalancePay == nil {
		p.AllowBalancePay = common.GetPointer(true)
	}
	if p.AllowWalletOverflow == nil {
		p.AllowWalletOverflow = common.GetPointer(true)
	}
	scope := strings.ToLower(strings.TrimSpace(p.FundingScope))
	if scope == "" {
		p.FundingScope = SubscriptionFundingScopePersonal
	} else {
		p.FundingScope = scope
	}
	currency := strings.ToUpper(strings.TrimSpace(p.Currency))
	if currency == "" {
		p.Currency = "USD"
	} else {
		p.Currency = currency
	}
}

func (p *SubscriptionPlan) IsTeamScope() bool {
	return p != nil && strings.EqualFold(strings.TrimSpace(p.FundingScope), SubscriptionFundingScopeTeam)
}

// Subscription order (payment -> webhook -> create UserSubscription)
type SubscriptionOrder struct {
	Id     int     `json:"id"`
	UserId int     `json:"user_id" gorm:"index"`
	PlanId int     `json:"plan_id" gorm:"index"`
	Money  float64 `json:"money"`

	Currency     string `json:"currency" gorm:"type:varchar(8);default:'USD'"`
	FundingScope string `json:"funding_scope" gorm:"type:varchar(16);default:'personal'"`
	SeatLimit    int    `json:"seat_limit" gorm:"type:int;not null;default:0"`
	WeeklyAmount int64  `json:"weekly_amount" gorm:"type:bigint;not null;default:0"`
	TeamName     string `json:"team_name" gorm:"type:varchar(80);default:''"`
	TeamId       int    `json:"team_id" gorm:"type:int;not null;default:0;index"`

	TradeNo         string `json:"trade_no" gorm:"unique;type:varchar(255);index"`
	PaymentMethod   string `json:"payment_method" gorm:"type:varchar(50)"`
	PaymentProvider string `json:"payment_provider" gorm:"type:varchar(50);default:''"`
	Status          string `json:"status"`
	CreateTime      int64  `json:"create_time"`
	CompleteTime    int64  `json:"complete_time"`

	ProviderPayload    string  `json:"-" gorm:"type:text"`
	SourceStatus       string  `json:"-" gorm:"type:varchar(32);default:''"`
	SourceOrderType    string  `json:"-" gorm:"type:varchar(32);default:''"`
	SourcePaymentType  string  `json:"-" gorm:"type:varchar(32);default:''"`
	SourcePaidAt       int64   `json:"-" gorm:"default:0"`
	SourceFailedAt     int64   `json:"-" gorm:"default:0"`
	SourceRefundAt     int64   `json:"-" gorm:"default:0"`
	SourceRefundAmount float64 `json:"-" gorm:"default:0"`
	SourceBonusAmount  float64 `json:"-" gorm:"default:0"`
}

func NewSubscriptionOrderSnapshot(userId int, plan *SubscriptionPlan, tradeNo, paymentMethod, paymentProvider, teamName string) *SubscriptionOrder {
	currency := "USD"
	fundingScope := SubscriptionFundingScopePersonal
	seatLimit := 0
	weeklyAmount := int64(0)
	money := 0.0
	planId := 0
	if plan != nil {
		plan.NormalizeDefaults()
		planId = plan.Id
		money = plan.PriceAmount
		currency = plan.Currency
		fundingScope = plan.FundingScope
		if plan.IsTeamScope() {
			seatLimit = plan.SeatLimit
		}
		weeklyAmount = plan.WeeklyAmount
	}
	trimmedTeamName := strings.TrimSpace(teamName)
	if !strings.EqualFold(fundingScope, SubscriptionFundingScopeTeam) {
		trimmedTeamName = ""
	}
	return &SubscriptionOrder{
		UserId:          userId,
		PlanId:          planId,
		Money:           money,
		Currency:        currency,
		FundingScope:    fundingScope,
		SeatLimit:       seatLimit,
		WeeklyAmount:    weeklyAmount,
		TeamName:        trimmedTeamName,
		TeamId:          0,
		TradeNo:         tradeNo,
		PaymentMethod:   paymentMethod,
		PaymentProvider: paymentProvider,
		CreateTime:      common.GetTimestamp(),
		Status:          common.TopUpStatusPending,
	}
}

func getSubscriptionOrders(query *gorm.DB) ([]SubscriptionOrder, map[int]string, error) {
	var orders []SubscriptionOrder
	if err := query.Order("id desc").Find(&orders).Error; err != nil {
		return nil, nil, err
	}
	planIDs := make([]int, 0, len(orders))
	seen := make(map[int]struct{}, len(orders))
	for _, order := range orders {
		if order.PlanId > 0 {
			if _, ok := seen[order.PlanId]; !ok {
				seen[order.PlanId] = struct{}{}
				planIDs = append(planIDs, order.PlanId)
			}
		}
	}
	titles := make(map[int]string, len(planIDs))
	if len(planIDs) > 0 {
		var plans []struct {
			Id    int
			Title string
		}
		if err := DB.Model(&SubscriptionPlan{}).Select("id, title").Where("id IN ?", planIDs).Find(&plans).Error; err != nil {
			return nil, nil, err
		}
		for _, p := range plans {
			titles[p.Id] = p.Title
		}
	}
	return orders, titles, nil
}

func GetUserSubscriptionOrders(userId int) ([]SubscriptionOrder, map[int]string, error) {
	if userId <= 0 {
		return []SubscriptionOrder{}, map[int]string{}, nil
	}
	return getSubscriptionOrders(DB.Where("user_id = ?", userId))
}

func GetAllSubscriptionOrders() ([]SubscriptionOrder, map[int]string, error) {
	return getSubscriptionOrders(DB.Model(&SubscriptionOrder{}))
}

func (o *SubscriptionOrder) Insert() error {
	if o.CreateTime == 0 {
		o.CreateTime = common.GetTimestamp()
	}
	return DB.Create(o).Error
}

func (o *SubscriptionOrder) Update() error {
	return DB.Save(o).Error
}

func GetSubscriptionOrderByTradeNo(tradeNo string) *SubscriptionOrder {
	if tradeNo == "" {
		return nil
	}
	var order SubscriptionOrder
	if err := DB.Where("trade_no = ?", tradeNo).First(&order).Error; err != nil {
		return nil
	}
	return &order
}

// User subscription instance
type UserSubscription struct {
	Id     int `json:"id"`
	UserId int `json:"user_id" gorm:"index;index:idx_user_sub_active,priority:1"`
	TeamId int `json:"team_id" gorm:"type:int;not null;default:0;index"`
	PlanId int `json:"plan_id" gorm:"index"`

	AmountTotal int64 `json:"amount_total" gorm:"type:bigint;not null;default:0"`
	AmountUsed  int64 `json:"amount_used" gorm:"type:bigint;not null;default:0"`
	// Optional independent weekly budget. The total remains the subscription's
	// monthly allowance; a weekly refresh must never refill that total.
	WeeklyAmount  int64 `json:"weekly_amount" gorm:"type:bigint;not null;default:0"`
	WeeklyUsed    int64 `json:"weekly_used" gorm:"type:bigint;not null;default:0"`
	WeeklyResetAt int64 `json:"weekly_reset_at" gorm:"type:bigint;not null;default:0"`

	StartTime int64  `json:"start_time" gorm:"bigint"`
	EndTime   int64  `json:"end_time" gorm:"bigint;index;index:idx_user_sub_active,priority:3"`
	Status    string `json:"status" gorm:"type:varchar(32);index;index:idx_user_sub_active,priority:2"` // active/expired/cancelled

	Source string `json:"source" gorm:"type:varchar(32);default:'order'"` // order/admin

	LastResetTime int64 `json:"last_reset_time" gorm:"type:bigint;default:0"`
	NextResetTime int64 `json:"next_reset_time" gorm:"type:bigint;default:0;index"`

	UpgradeGroup  string `json:"upgrade_group" gorm:"type:varchar(64);default:''"`
	PrevUserGroup string `json:"prev_user_group" gorm:"type:varchar(64);default:''"`

	// Downgrade target group on expiry (snapshot from plan; empty = revert to PrevUserGroup)
	DowngradeGroup string `json:"downgrade_group" gorm:"type:varchar(64);default:''"`

	// Whether wallet fallback is allowed after this subscription's quota is exhausted (snapshot from plan)
	AllowWalletOverflow bool `json:"allow_wallet_overflow"`

	CreatedAt int64 `json:"created_at" gorm:"bigint"`
	UpdatedAt int64 `json:"updated_at" gorm:"bigint"`
}

func (s *UserSubscription) BeforeCreate(tx *gorm.DB) error {
	now := common.GetTimestamp()
	s.CreatedAt = now
	s.UpdatedAt = now
	return nil
}

func (s *UserSubscription) BeforeUpdate(tx *gorm.DB) error {
	s.UpdatedAt = common.GetTimestamp()
	return nil
}

type SubscriptionSummary struct {
	Subscription *UserSubscription `json:"subscription"`
}

type SubscriptionResetResult struct {
	PlanId           int    `json:"plan_id"`
	MatchedCount     int    `json:"matched_count"`
	ResetCount       int    `json:"reset_count"`
	UserCount        int    `json:"user_count"`
	AdvanceResetTime bool   `json:"advance_reset_time"`
	PlanTitle        string `json:"-"`
	AffectedUserIds  []int  `json:"-"`
}

func calcPlanEndTime(start time.Time, plan *SubscriptionPlan) (int64, error) {
	if plan == nil {
		return 0, errors.New("plan is nil")
	}
	if plan.DurationValue <= 0 && plan.DurationUnit != SubscriptionDurationCustom {
		return 0, errors.New("duration_value must be > 0")
	}
	switch plan.DurationUnit {
	case SubscriptionDurationYear:
		return start.AddDate(plan.DurationValue, 0, 0).Unix(), nil
	case SubscriptionDurationMonth:
		return start.AddDate(0, plan.DurationValue, 0).Unix(), nil
	case SubscriptionDurationDay:
		return start.Add(time.Duration(plan.DurationValue) * 24 * time.Hour).Unix(), nil
	case SubscriptionDurationHour:
		return start.Add(time.Duration(plan.DurationValue) * time.Hour).Unix(), nil
	case SubscriptionDurationCustom:
		if plan.CustomSeconds <= 0 {
			return 0, errors.New("custom_seconds must be > 0")
		}
		return start.Add(time.Duration(plan.CustomSeconds) * time.Second).Unix(), nil
	default:
		return 0, fmt.Errorf("invalid duration_unit: %s", plan.DurationUnit)
	}
}

func NormalizeResetPeriod(period string) string {
	switch strings.TrimSpace(period) {
	case SubscriptionResetDaily, SubscriptionResetWeekly, SubscriptionResetMonthly, SubscriptionResetCustom:
		return strings.TrimSpace(period)
	default:
		return SubscriptionResetNever
	}
}

func calcNextResetTime(base time.Time, plan *SubscriptionPlan, endUnix int64) int64 {
	if plan == nil {
		return 0
	}
	period := NormalizeResetPeriod(plan.QuotaResetPeriod)
	if period == SubscriptionResetNever {
		return 0
	}
	var next time.Time
	switch period {
	case SubscriptionResetDaily:
		next = time.Date(base.Year(), base.Month(), base.Day(), 0, 0, 0, 0, base.Location()).
			AddDate(0, 0, 1)
	case SubscriptionResetWeekly:
		// Align to next Monday 00:00
		weekday := int(base.Weekday()) // Sunday=0
		// Convert to Monday=1..Sunday=7
		if weekday == 0 {
			weekday = 7
		}
		daysUntil := 8 - weekday
		next = time.Date(base.Year(), base.Month(), base.Day(), 0, 0, 0, 0, base.Location()).
			AddDate(0, 0, daysUntil)
	case SubscriptionResetMonthly:
		// Align to first day of next month 00:00
		next = time.Date(base.Year(), base.Month(), 1, 0, 0, 0, 0, base.Location()).
			AddDate(0, 1, 0)
	case SubscriptionResetCustom:
		if plan.QuotaResetCustomSeconds <= 0 {
			return 0
		}
		next = base.Add(time.Duration(plan.QuotaResetCustomSeconds) * time.Second)
	default:
		return 0
	}
	if endUnix > 0 && next.Unix() > endUnix {
		return 0
	}
	return next.Unix()
}

func GetSubscriptionPlanById(id int) (*SubscriptionPlan, error) {
	return getSubscriptionPlanByIdTx(nil, id)
}

func getSubscriptionPlanByIdTx(tx *gorm.DB, id int) (*SubscriptionPlan, error) {
	if id <= 0 {
		return nil, errors.New("invalid plan id")
	}
	key := subscriptionPlanCacheKey(id)
	if key != "" {
		if cached, found, err := getSubscriptionPlanCache().Get(key); err == nil && found {
			cached.NormalizeDefaults()
			return &cached, nil
		}
	}
	var plan SubscriptionPlan
	query := DB
	if tx != nil {
		query = tx
	}
	if err := query.Where("id = ?", id).First(&plan).Error; err != nil {
		return nil, err
	}
	plan.NormalizeDefaults()
	_ = getSubscriptionPlanCache().SetWithTTL(key, plan, subscriptionPlanCacheTTL())
	return &plan, nil
}

func CountUserSubscriptionsByPlan(userId int, planId int) (int64, error) {
	if userId <= 0 || planId <= 0 {
		return 0, errors.New("invalid userId or planId")
	}
	var count int64
	if err := DB.Model(&UserSubscription{}).
		Where("user_id = ? AND plan_id = ?", userId, planId).
		Count(&count).Error; err != nil {
		return 0, err
	}
	return count, nil
}

func getUserGroupByIdTx(tx *gorm.DB, userId int) (string, error) {
	if userId <= 0 {
		return "", errors.New("invalid userId")
	}
	if tx == nil {
		tx = DB
	}
	var group string
	if err := lockForUpdate(tx).Model(&User{}).Where("id = ?", userId).Select(commonGroupCol).Find(&group).Error; err != nil {
		return "", err
	}
	return group, nil
}

func downgradeUserGroupForSubscriptionTx(tx *gorm.DB, sub *UserSubscription, now int64) (string, error) {
	if tx == nil || sub == nil {
		return "", errors.New("invalid downgrade args")
	}
	if sub.TeamId > 0 {
		return "", nil
	}
	downgradeGroup := strings.TrimSpace(sub.DowngradeGroup)
	upgradeGroup := strings.TrimSpace(sub.UpgradeGroup)
	// Nothing to do if neither an explicit downgrade target nor an upgrade snapshot exists.
	if downgradeGroup == "" && upgradeGroup == "" {
		return "", nil
	}
	currentGroup, err := getUserGroupByIdTx(tx, sub.UserId)
	if err != nil {
		return "", err
	}
	// If another active upgraded subscription exists, keep the current group.
	var activeSub UserSubscription
	activeQuery := tx.Where("user_id = ? AND team_id = 0 AND status = ? AND end_time > ? AND id <> ? AND upgrade_group <> ''",
		sub.UserId, "active", now, sub.Id).
		Order("end_time desc, id desc").
		Limit(1).
		Find(&activeSub)
	if activeQuery.Error == nil && activeQuery.RowsAffected > 0 {
		return "", nil
	}
	// Determine the downgrade target: an explicit downgrade group takes precedence,
	// otherwise revert to the group held before purchase (legacy behavior).
	target := downgradeGroup
	if target == "" {
		// Legacy behavior: only revert when the subscription actually elevated the user.
		if currentGroup != upgradeGroup {
			return "", nil
		}
		target = strings.TrimSpace(sub.PrevUserGroup)
	}
	if target == "" || target == currentGroup {
		return "", nil
	}
	if err := tx.Model(&User{}).Where("id = ?", sub.UserId).
		Update("group", target).Error; err != nil {
		return "", err
	}
	return target, nil
}

func CreateUserSubscriptionFromPlanTx(tx *gorm.DB, userId int, plan *SubscriptionPlan, source string) (*UserSubscription, error) {
	var weeklyAmount int64
	if plan != nil {
		weeklyAmount = plan.WeeklyAmount
	}
	return createUserSubscriptionWithOptionsTx(tx, userId, 0, plan, weeklyAmount, source)
}

func createUserSubscriptionWithOptionsTx(tx *gorm.DB, userId int, teamId int, plan *SubscriptionPlan, weeklyAmount int64, source string) (*UserSubscription, error) {
	if tx == nil {
		return nil, errors.New("tx is nil")
	}
	if plan == nil || plan.Id == 0 {
		return nil, errors.New("invalid plan")
	}
	if userId <= 0 {
		return nil, errors.New("invalid user id")
	}
	if plan.MaxPurchasePerUser > 0 {
		var count int64
		if err := tx.Model(&UserSubscription{}).
			Where("user_id = ? AND plan_id = ?", userId, plan.Id).
			Count(&count).Error; err != nil {
			return nil, err
		}
		if count >= int64(plan.MaxPurchasePerUser) {
			return nil, common.NewMessage("Purchase limit for this plan has been reached")
		}
	}
	nowUnix := getDBTimestampTx(tx)
	now := time.Unix(nowUnix, 0)
	endUnix, err := calcPlanEndTime(now, plan)
	if err != nil {
		return nil, err
	}
	resetBase := now
	nextReset := calcNextResetTime(resetBase, plan, endUnix)
	lastReset := int64(0)
	if nextReset > 0 {
		lastReset = now.Unix()
	}
	upgradeGroup := strings.TrimSpace(plan.UpgradeGroup)
	prevGroup := ""
	if teamId == 0 && upgradeGroup != "" {
		currentGroup, err := getUserGroupByIdTx(tx, userId)
		if err != nil {
			return nil, err
		}
		if currentGroup != upgradeGroup {
			prevGroup = currentGroup
			if err := tx.Model(&User{}).Where("id = ?", userId).
				Update("group", upgradeGroup).Error; err != nil {
				return nil, err
			}
		}
	}
	allowWalletOverflow := true
	if plan.AllowWalletOverflow != nil {
		allowWalletOverflow = *plan.AllowWalletOverflow
	}
	weeklyResetAt := int64(0)
	if weeklyAmount > 0 {
		weeklyResetAt = now.Unix() + 7*86400
	}
	sub := &UserSubscription{
		UserId:              userId,
		TeamId:              teamId,
		PlanId:              plan.Id,
		AmountTotal:         plan.TotalAmount,
		AmountUsed:          0,
		WeeklyAmount:        max(int64(0), weeklyAmount),
		WeeklyUsed:          0,
		WeeklyResetAt:       weeklyResetAt,
		StartTime:           now.Unix(),
		EndTime:             endUnix,
		Status:              "active",
		Source:              source,
		LastResetTime:       lastReset,
		NextResetTime:       nextReset,
		UpgradeGroup:        upgradeGroup,
		PrevUserGroup:       prevGroup,
		DowngradeGroup:      strings.TrimSpace(plan.DowngradeGroup),
		AllowWalletOverflow: allowWalletOverflow,
		CreatedAt:           common.GetTimestamp(),
		UpdatedAt:           common.GetTimestamp(),
	}
	if err := tx.Create(sub).Error; err != nil {
		return nil, err
	}
	return sub, nil
}

func resolvePurchasedTeamName(user *User, requested string) string {
	name := strings.TrimSpace(requested)
	if name == "" {
		base := ""
		if user != nil {
			base = strings.TrimSpace(user.DisplayName)
			if base == "" {
				base = strings.TrimSpace(user.Username)
			}
		}
		if base == "" && user != nil {
			base = fmt.Sprintf("User %d", user.Id)
		}
		if base == "" {
			base = "Workspace"
		}
		name = base + " Team"
	}
	if utf8.RuneCountInString(name) > 40 {
		runes := []rune(name)
		name = string(runes[:40])
	}
	return name
}

func fulfillTeamSubscriptionTx(tx *gorm.DB, user *User, plan *SubscriptionPlan, source string, requestedTeamName string, seatLimit int, weeklyAmount int64) (*WorkspaceTeam, *UserSubscription, string, error) {
	if tx == nil || user == nil || user.Id <= 0 || plan == nil {
		return nil, nil, "", errors.New("invalid team fulfillment parameters")
	}
	ownsTeam, err := userOwnsWorkspaceTeamTx(tx, user.Id)
	if err != nil {
		return nil, nil, "", err
	}
	if ownsTeam {
		return nil, nil, "", ErrTeamAlreadyOwned
	}
	var revokedOldKey string
	var prevMember WorkspaceMember
	prevErr := lockForUpdate(tx).Where("user_id = ?", user.Id).First(&prevMember).Error
	if prevErr != nil && !errors.Is(prevErr, gorm.ErrRecordNotFound) {
		return nil, nil, "", prevErr
	}
	if prevErr == nil {
		revokedOldKey, err = removeWorkspaceMemberTx(tx, &prevMember)
		if err != nil {
			return nil, nil, "", err
		}
	}
	if seatLimit <= 0 {
		seatLimit = plan.SeatLimit
	}
	if seatLimit <= 0 {
		return nil, nil, "", common.NewMessage("Team plan seat limit must be greater than 0")
	}
	nowUnix := common.GetTimestamp()
	teamName := resolvePurchasedTeamName(user, requestedTeamName)
	team := &WorkspaceTeam{
		OwnerUserID: user.Id,
		Name:        teamName,
		SeatLimit:   seatLimit,
		CreatedAt:   nowUnix,
	}
	if err := tx.Create(team).Error; err != nil {
		return nil, nil, "", err
	}
	key, err := common.GenerateKey()
	if err != nil {
		return nil, nil, "", err
	}
	ownerTeamToken := Token{
		UserId:          user.Id,
		WorkspaceUserID: user.Id,
		Key:             key,
		Name:            team.Name,
		Status:          common.TokenStatusEnabled,
		UnlimitedQuota:  true,
		ExpiredTime:     -1,
		CreatedTime:     nowUnix,
		AccessedTime:    nowUnix,
	}
	if err := tx.Create(&ownerTeamToken).Error; err != nil {
		return nil, nil, "", err
	}
	sub, err := createUserSubscriptionWithOptionsTx(tx, user.Id, team.ID, plan, weeklyAmount, source)
	if err != nil {
		return nil, nil, "", err
	}
	ownerMember := WorkspaceMember{
		UserID:           user.Id,
		TeamID:           team.ID,
		TokenID:          ownerTeamToken.Id,
		Status:           common.UserStatusEnabled,
		WeeklyQuotaLimit: -1,
		WeeklyQuotaUsed:  0,
		WeeklyResetAt:    sub.WeeklyResetAt,
		CreatedAt:        nowUnix,
	}
	if err := tx.Select("UserID", "TeamID", "TokenID", "Status", "WeeklyQuotaLimit", "WeeklyQuotaUsed", "WeeklyResetAt", "CreatedAt").
		Create(&ownerMember).Error; err != nil {
		return nil, nil, "", err
	}
	team.SeatUsed = 1
	return team, sub, revokedOldKey, nil
}

func refreshSubscriptionUserGroupCache(userId int, operation string) {
	if err := RefreshUserGroupCache(userId); err != nil {
		common.SysError(common.LogText("failed to refresh user group cache after %s for user %d: %v", operation, userId, err))
	}
}

// Complete a subscription order (idempotent). Creates a UserSubscription snapshot from the plan.
// expectedPaymentProvider guards against cross-gateway callback attacks (empty skips the check).
// actualPaymentMethod updates the order's PaymentMethod to reflect the real payment type used (empty skips update).
func CompleteSubscriptionOrder(tradeNo string, providerPayload string, expectedPaymentProvider string, actualPaymentMethod string) error {
	if tradeNo == "" {
		return errors.New("tradeNo is empty")
	}
	refCol := "`trade_no`"
	if common.UsingMainDatabase(common.DatabaseTypePostgreSQL) {
		refCol = `"trade_no"`
	}
	var logUserId int
	var logPlanTitle string
	var logMoney float64
	var logPaymentMethod string
	var upgradeGroup string
	var revokedOldKey string
	err := DB.Transaction(func(tx *gorm.DB) error {
		var order SubscriptionOrder
		if err := lockForUpdate(tx).Where(refCol+" = ?", tradeNo).First(&order).Error; err != nil {
			return ErrSubscriptionOrderNotFound
		}
		if expectedPaymentProvider != "" && order.PaymentProvider != expectedPaymentProvider {
			return ErrPaymentMethodMismatch
		}
		if order.Status == common.TopUpStatusSuccess || (strings.EqualFold(strings.TrimSpace(order.FundingScope), SubscriptionFundingScopeTeam) && order.TeamId > 0) {
			return nil
		}
		if order.Status != common.TopUpStatusPending {
			return ErrSubscriptionOrderStatusInvalid
		}
		plan, err := getSubscriptionPlanByIdTx(tx, order.PlanId)
		if err != nil {
			return err
		}
		// 锁定用户行：并发完成同一用户的不同订单（包括多实例部署下）时，
		// 使购买次数检查与团队创建按用户串行。
		var userRow User
		if err := lockForUpdate(tx).Select("id, username, display_name, status, quota").Where("id = ?", order.UserId).First(&userRow).Error; err != nil {
			return err
		}
		scope := strings.ToLower(strings.TrimSpace(order.FundingScope))
		if scope == "" {
			scope = plan.FundingScope
		}
		weeklyAmount := order.WeeklyAmount
		if weeklyAmount <= 0 && plan.WeeklyAmount > 0 {
			weeklyAmount = plan.WeeklyAmount
		}
		if strings.TrimSpace(order.Currency) == "" {
			order.Currency = plan.Currency
		}
		var subscription *UserSubscription
		if scope == SubscriptionFundingScopeTeam {
			seatLimit := order.SeatLimit
			if seatLimit <= 0 {
				seatLimit = plan.SeatLimit
			}
			var team *WorkspaceTeam
			team, subscription, revokedOldKey, err = fulfillTeamSubscriptionTx(tx, &userRow, plan, "order", order.TeamName, seatLimit, weeklyAmount)
			if err != nil {
				return err
			}
			order.FundingScope = SubscriptionFundingScopeTeam
			order.SeatLimit = seatLimit
			order.WeeklyAmount = weeklyAmount
			order.TeamId = team.ID
			order.TeamName = team.Name
		} else {
			order.FundingScope = SubscriptionFundingScopePersonal
			subscription, err = createUserSubscriptionWithOptionsTx(tx, order.UserId, 0, plan, weeklyAmount, "order")
			if err != nil {
				return err
			}
			if subscription.PrevUserGroup != "" {
				upgradeGroup = strings.TrimSpace(subscription.UpgradeGroup)
			}
		}
		if err := upsertSubscriptionTopUpTx(tx, &order); err != nil {
			return err
		}
		order.Status = common.TopUpStatusSuccess
		order.CompleteTime = common.GetTimestamp()
		if providerPayload != "" {
			order.ProviderPayload = providerPayload
		}
		if actualPaymentMethod != "" && order.PaymentMethod != actualPaymentMethod {
			order.PaymentMethod = actualPaymentMethod
		}
		if err := tx.Save(&order).Error; err != nil {
			return err
		}
		// Merchant subscription payments participate in the same invitation
		// rebate transaction. Balance-funded and admin paths are excluded by
		// RecordAffiliateRebateTx's provider guard.
		if _, err := RecordAffiliateRebateTx(tx, order.UserId, order.PaymentProvider, order.Money, order.Currency, "subscription", order.Id, order.TradeNo); err != nil {
			return err
		}
		logUserId = order.UserId
		logPlanTitle = plan.Title
		logMoney = order.Money
		logPaymentMethod = order.PaymentMethod
		return nil
	})
	if err != nil {
		return err
	}
	if revokedOldKey != "" {
		_ = invalidateTokenCacheForMutation(revokedOldKey)
	}
	if upgradeGroup != "" && logUserId > 0 {
		refreshSubscriptionUserGroupCache(logUserId, common.LogText("subscription payment completion"))
	}
	if logUserId > 0 {
		RecordLog(logUserId, LogTypeTopup, common.NewMessage("Subscription purchased, plan: {{plan}}, payment amount: {{amount}}, payment method: {{method}}", map[string]any{
			"plan":   logPlanTitle,
			"amount": fmt.Sprintf("%.2f", logMoney),
			"method": logPaymentMethod,
		}))
	}
	return nil
}

func upsertSubscriptionTopUpTx(tx *gorm.DB, order *SubscriptionOrder) error {
	if tx == nil || order == nil {
		return errors.New("invalid subscription order")
	}
	now := common.GetTimestamp()
	var topup TopUp
	if err := tx.Where("trade_no = ?", order.TradeNo).First(&topup).Error; err != nil {
		if errors.Is(err, gorm.ErrRecordNotFound) {
			topup = TopUp{
				UserId:        order.UserId,
				Amount:        0,
				Money:         order.Money,
				TradeNo:       order.TradeNo,
				PaymentMethod: order.PaymentMethod,
				CreateTime:    order.CreateTime,
				CompleteTime:  now,
				Status:        common.TopUpStatusSuccess,
			}
			return tx.Create(&topup).Error
		}
		return err
	}
	topup.Money = order.Money
	if topup.PaymentMethod == "" {
		topup.PaymentMethod = order.PaymentMethod
	} else if topup.PaymentMethod != order.PaymentMethod {
		return ErrPaymentMethodMismatch
	}
	if topup.CreateTime == 0 {
		topup.CreateTime = order.CreateTime
	}
	topup.CompleteTime = now
	topup.Status = common.TopUpStatusSuccess
	return tx.Save(&topup).Error
}

func ExpireSubscriptionOrder(tradeNo string, expectedPaymentProvider string) error {
	if tradeNo == "" {
		return errors.New("tradeNo is empty")
	}
	refCol := "`trade_no`"
	if common.UsingMainDatabase(common.DatabaseTypePostgreSQL) {
		refCol = `"trade_no"`
	}
	return DB.Transaction(func(tx *gorm.DB) error {
		var order SubscriptionOrder
		if err := lockForUpdate(tx).Where(refCol+" = ?", tradeNo).First(&order).Error; err != nil {
			return ErrSubscriptionOrderNotFound
		}
		if expectedPaymentProvider != "" && order.PaymentProvider != expectedPaymentProvider {
			return ErrPaymentMethodMismatch
		}
		if order.Status != common.TopUpStatusPending {
			return nil
		}
		order.Status = common.TopUpStatusExpired
		order.CompleteTime = common.GetTimestamp()
		return tx.Save(&order).Error
	})
}

// Admin bind (no payment). Creates a UserSubscription from a plan.
func AdminBindSubscription(userId int, planId int, sourceNote string) (*common.Message, error) {
	if userId <= 0 || planId <= 0 {
		return nil, errors.New("invalid userId or planId")
	}
	plan, err := GetSubscriptionPlanById(planId)
	if err != nil {
		return nil, err
	}
	groupChanged := false
	err = DB.Transaction(func(tx *gorm.DB) error {
		// 与 CompleteSubscriptionOrder 一致：先锁用户行，再做购买次数检查。
		var userRow User
		if err := lockForUpdate(tx).Select("id").Where("id = ?", userId).First(&userRow).Error; err != nil {
			return err
		}
		subscription, err := CreateUserSubscriptionFromPlanTx(tx, userId, plan, "admin")
		if err == nil {
			groupChanged = subscription.PrevUserGroup != ""
		}
		return err
	})
	if err != nil {
		return nil, err
	}
	if groupChanged {
		refreshSubscriptionUserGroupCache(userId, common.LogText("admin subscription creation"))
		return common.NewMessage("User group will be upgraded to {{group}}", map[string]any{"group": plan.UpgradeGroup}), nil
	}
	return nil, nil
}

func resolveCNYExchangeRate() float64 {
	if rate := operation_setting.USDExchangeRate; rate > 0 && !math.IsNaN(rate) && !math.IsInf(rate, 0) {
		return rate
	}
	if rate := operation_setting.Price; rate > 0 && !math.IsNaN(rate) && !math.IsInf(rate, 0) {
		return rate
	}
	return 7
}

func calcSubscriptionBalanceQuota(priceAmount float64, currencies ...string) (int, error) {
	if priceAmount <= 0 {
		return 0, nil
	}
	if common.QuotaPerUnit <= 0 {
		return 0, common.NewMessage("Quota unit is misconfigured")
	}
	currency := "USD"
	if len(currencies) > 0 && strings.TrimSpace(currencies[0]) != "" {
		currency = strings.ToUpper(strings.TrimSpace(currencies[0]))
	}
	if currency == "CNY" {
		rate := decimal.NewFromFloat(resolveCNYExchangeRate())
		quota := decimal.NewFromFloat(priceAmount).
			Div(rate).
			Mul(decimal.NewFromFloat(common.QuotaPerUnit)).
			Ceil()
		return common.WalletQuotaFromDecimalStrict(quota)
	}
	quota := decimal.NewFromFloat(priceAmount).
		Mul(decimal.NewFromFloat(common.QuotaPerUnit)).
		Ceil()
	return common.WalletQuotaFromDecimalStrict(quota)
}

// PurchaseSubscriptionWithBalance creates a subscription by deducting the user's wallet quota.
func PurchaseSubscriptionWithBalance(userId int, planId int, teamNames ...string) error {
	if userId <= 0 || planId <= 0 {
		return errors.New("invalid userId or planId")
	}
	requestedTeamName := ""
	if len(teamNames) > 0 {
		requestedTeamName = strings.TrimSpace(teamNames[0])
	}
	if utf8.RuneCountInString(requestedTeamName) > 40 {
		return common.NewMessage("Team name cannot exceed 40 characters")
	}

	var logPlanTitle string
	var logMoney float64
	var chargedQuota int
	var upgradeGroup string
	var revokedOldKey string
	err := DB.Transaction(func(tx *gorm.DB) error {
		plan, err := getSubscriptionPlanByIdTx(tx, planId)
		if err != nil {
			return err
		}
		plan.NormalizeDefaults()
		if !plan.Enabled {
			return common.NewMessage("Subscription plan is not enabled")
		}
		if plan.PriceAmount < 0 {
			return common.NewMessage("Price cannot be negative")
		}
		if plan.AllowBalancePay != nil && !*plan.AllowBalancePay {
			return common.NewMessage("This plan does not allow balance redemption")
		}

		requiredQuota, err := calcSubscriptionBalanceQuota(plan.PriceAmount, plan.Currency)
		if err != nil {
			return err
		}

		var user User
		if err := lockForUpdate(tx).Where("id = ?", userId).First(&user).Error; err != nil {
			return err
		}
		userSite := strings.ToLower(strings.TrimSpace(user.PricingSite))
		if userSite == "" {
			userSite = "main"
		}
		if SubscriptionPlanPricingSite(plan) != userSite {
			return common.NewMessage("Subscription plan is unavailable for this pricing site")
		}
		for _, group := range []string{plan.UpgradeGroup, plan.DowngradeGroup} {
			if strings.TrimSpace(group) != "" && !user.IsGroupAllowed(group) {
				return common.NewMessage("Subscription plan is unavailable for this pricing site")
			}
		}
		if plan.IsTeamScope() {
			ownsTeam, ownErr := userOwnsWorkspaceTeamTx(tx, userId)
			if ownErr != nil {
				return ownErr
			}
			if ownsTeam {
				return ErrTeamAlreadyOwned
			}
		}
		if requiredQuota > 0 && user.Quota < requiredQuota {
			return common.NewMessage("Insufficient balance")
		}
		if requiredQuota > 0 {
			if err := tx.Model(&User{}).Where("id = ?", userId).
				Update("quota", gorm.Expr("quota - ?", requiredQuota)).Error; err != nil {
				return err
			}
		}

		now := common.GetTimestamp()
		tradeNo := fmt.Sprintf("SUBBALUSR%dNO%s%d", userId, common.GetRandomString(6), time.Now().UnixNano())
		order := NewSubscriptionOrderSnapshot(userId, plan, tradeNo, PaymentMethodBalance, PaymentProviderBalance, requestedTeamName)
		order.Status = common.TopUpStatusSuccess
		order.CreateTime = now
		order.CompleteTime = now
		order.ProviderPayload = fmt.Sprintf("charged_quota=%d", requiredQuota)

		if plan.IsTeamScope() {
			team, _, oldKey, fulfillErr := fulfillTeamSubscriptionTx(tx, &user, plan, PaymentMethodBalance, requestedTeamName, plan.SeatLimit, plan.WeeklyAmount)
			if fulfillErr != nil {
				return fulfillErr
			}
			revokedOldKey = oldKey
			order.TeamId = team.ID
			order.TeamName = team.Name
		} else {
			subscription, subErr := CreateUserSubscriptionFromPlanTx(tx, userId, plan, PaymentMethodBalance)
			if subErr != nil {
				return subErr
			}
			if subscription.PrevUserGroup != "" {
				upgradeGroup = strings.TrimSpace(subscription.UpgradeGroup)
			}
		}

		if err := tx.Create(order).Error; err != nil {
			return err
		}

		logPlanTitle = plan.Title
		logMoney = plan.PriceAmount
		chargedQuota = requiredQuota
		return nil
	})
	if err != nil {
		return err
	}
	if revokedOldKey != "" {
		_ = invalidateTokenCacheForMutation(revokedOldKey)
	}

	if chargedQuota > 0 {
		if err := cacheDecrUserQuota(userId, int64(chargedQuota)); err != nil {
			common.SysLog(common.LogText("failed to decrease user quota cache after subscription balance purchase: %s", err.Error()))
		}
	}
	if upgradeGroup != "" {
		refreshSubscriptionUserGroupCache(userId, common.LogText("subscription balance purchase"))
	}
	RecordLog(userId, LogTypeTopup, common.NewMessage("Subscription purchased with balance, plan: {{plan}}, payment amount: {{amount}}, quota deducted: {{quota}}", map[string]any{
		"plan":   logPlanTitle,
		"amount": fmt.Sprintf("%.2f", logMoney),
		"quota":  chargedQuota,
	}))
	return nil
}

// GetAllActiveUserSubscriptions returns all active personal subscriptions (team_id = 0) for a user.
func GetAllActiveUserSubscriptions(userId int) ([]SubscriptionSummary, error) {
	if userId <= 0 {
		return nil, errors.New("invalid userId")
	}
	now := common.GetTimestamp()
	var subs []UserSubscription
	err := DB.Where("user_id = ? AND team_id = 0 AND status = ? AND end_time > ?", userId, "active", now).
		Order("end_time desc, id desc").
		Find(&subs).Error
	if err != nil {
		return nil, err
	}
	return buildSubscriptionSummaries(subs), nil
}

// HasActiveUserSubscription returns whether the user has any active personal subscription (team_id = 0).
// This is a lightweight existence check to avoid heavy pre-consume transactions.
func HasActiveUserSubscription(userId int) (bool, error) {
	if userId <= 0 {
		return false, errors.New("invalid userId")
	}
	now := common.GetTimestamp()
	var count int64
	if err := DB.Model(&UserSubscription{}).
		Where("user_id = ? AND team_id = 0 AND status = ? AND end_time > ?", userId, "active", now).
		Count(&count).Error; err != nil {
		return false, err
	}
	return count > 0, nil
}

// UserActiveSubscriptionsAllowWalletOverflow returns whether wallet balance may be used
// after the user's personal subscription quota is exhausted. A single active personal subscription
// that disallows wallet overflow (allow_wallet_overflow = false) blocks the fallback.
func UserActiveSubscriptionsAllowWalletOverflow(userId int) (bool, error) {
	if userId <= 0 {
		return false, errors.New("invalid userId")
	}
	now := common.GetTimestamp()
	var strictCount int64
	if err := DB.Model(&UserSubscription{}).
		Where("user_id = ? AND team_id = 0 AND status = ? AND end_time > ? AND allow_wallet_overflow = ?",
			userId, "active", now, false).
		Count(&strictCount).Error; err != nil {
		return false, err
	}
	return strictCount == 0, nil
}

// GetAllPersonalUserSubscriptions returns all personal subscriptions (team_id = 0, active and expired) for a user.
func GetAllPersonalUserSubscriptions(userId int) ([]SubscriptionSummary, error) {
	if userId <= 0 {
		return nil, errors.New("invalid userId")
	}
	var subs []UserSubscription
	err := DB.Where("user_id = ? AND team_id = 0", userId).
		Order("end_time desc, id desc").
		Find(&subs).Error
	if err != nil {
		return nil, err
	}
	return buildSubscriptionSummaries(subs), nil
}

// GetAllUserSubscriptions returns all subscriptions (active and expired) for a user.
func GetAllUserSubscriptions(userId int) ([]SubscriptionSummary, error) {
	if userId <= 0 {
		return nil, errors.New("invalid userId")
	}
	var subs []UserSubscription
	err := DB.Where("user_id = ?", userId).
		Order("end_time desc, id desc").
		Find(&subs).Error
	if err != nil {
		return nil, err
	}
	return buildSubscriptionSummaries(subs), nil
}

func buildSubscriptionSummaries(subs []UserSubscription) []SubscriptionSummary {
	if len(subs) == 0 {
		return []SubscriptionSummary{}
	}
	result := make([]SubscriptionSummary, 0, len(subs))
	for _, sub := range subs {
		subCopy := sub
		subCopy.RefreshWeeklyWindow(common.GetTimestamp())
		result = append(result, SubscriptionSummary{
			Subscription: &subCopy,
		})
	}
	return result
}

// AdminInvalidateUserSubscription marks a user subscription as cancelled and ends it immediately.
func AdminInvalidateUserSubscription(userSubscriptionId int) (*common.Message, error) {
	if userSubscriptionId <= 0 {
		return nil, errors.New("invalid userSubscriptionId")
	}
	now := common.GetTimestamp()
	cacheGroup := ""
	downgradeGroup := ""
	var userId int
	err := DB.Transaction(func(tx *gorm.DB) error {
		var sub UserSubscription
		if err := lockForUpdate(tx).
			Where("id = ?", userSubscriptionId).First(&sub).Error; err != nil {
			return err
		}
		userId = sub.UserId
		if err := tx.Model(&sub).Updates(map[string]any{
			"status":     "cancelled",
			"end_time":   now,
			"updated_at": now,
		}).Error; err != nil {
			return err
		}
		target, err := downgradeUserGroupForSubscriptionTx(tx, &sub, now)
		if err != nil {
			return err
		}
		if target != "" {
			cacheGroup = target
			downgradeGroup = target
		}
		return nil
	})
	if err != nil {
		return nil, err
	}
	if cacheGroup != "" && userId > 0 {
		refreshSubscriptionUserGroupCache(userId, common.LogText("admin subscription update"))
	}
	if downgradeGroup != "" {
		return common.NewMessage("User group will be reverted to {{group}}", map[string]any{"group": downgradeGroup}), nil
	}
	return nil, nil
}

// AdminDeleteUserSubscription hard-deletes a user subscription.
func AdminDeleteUserSubscription(userSubscriptionId int) (*common.Message, error) {
	if userSubscriptionId <= 0 {
		return nil, errors.New("invalid userSubscriptionId")
	}
	now := common.GetTimestamp()
	cacheGroup := ""
	downgradeGroup := ""
	var userId int
	err := DB.Transaction(func(tx *gorm.DB) error {
		var sub UserSubscription
		if err := lockForUpdate(tx).
			Where("id = ?", userSubscriptionId).First(&sub).Error; err != nil {
			return err
		}
		userId = sub.UserId
		target, err := downgradeUserGroupForSubscriptionTx(tx, &sub, now)
		if err != nil {
			return err
		}
		if target != "" {
			cacheGroup = target
			downgradeGroup = target
		}
		if err := tx.Where("id = ?", userSubscriptionId).Delete(&UserSubscription{}).Error; err != nil {
			return err
		}
		return nil
	})
	if err != nil {
		return nil, err
	}
	if cacheGroup != "" && userId > 0 {
		refreshSubscriptionUserGroupCache(userId, common.LogText("admin subscription deletion"))
	}
	if downgradeGroup != "" {
		return common.NewMessage("User group will be reverted to {{group}}", map[string]any{"group": downgradeGroup}), nil
	}
	return nil, nil
}

func resetUserSubscriptionTx(tx *gorm.DB, sub *UserSubscription, plan *SubscriptionPlan, now int64, advanceResetTime bool) error {
	if tx == nil || sub == nil || plan == nil {
		return errors.New("invalid reset args")
	}
	sub.AmountUsed = 0
	if advanceResetTime {
		nextReset := calcNextResetTime(time.Unix(now, 0), plan, sub.EndTime)
		sub.NextResetTime = nextReset
		if nextReset > 0 {
			sub.LastResetTime = now
		} else {
			sub.LastResetTime = 0
		}
	}
	return tx.Save(sub).Error
}

func buildSubscriptionResetResult(plan *SubscriptionPlan, subs []UserSubscription, advanceResetTime bool) *SubscriptionResetResult {
	userIds := make([]int, 0, len(subs))
	seenUsers := make(map[int]struct{}, len(subs))
	for _, sub := range subs {
		if _, ok := seenUsers[sub.UserId]; ok {
			continue
		}
		seenUsers[sub.UserId] = struct{}{}
		userIds = append(userIds, sub.UserId)
	}
	return &SubscriptionResetResult{
		PlanId:           plan.Id,
		MatchedCount:     len(subs),
		ResetCount:       len(subs),
		UserCount:        len(userIds),
		AdvanceResetTime: advanceResetTime,
		PlanTitle:        plan.Title,
		AffectedUserIds:  userIds,
	}
}

func adminResetUserSubscriptionsByPlanTx(tx *gorm.DB, userId int, plan *SubscriptionPlan, now int64, advanceResetTime bool) (*SubscriptionResetResult, error) {
	if tx == nil || plan == nil {
		return nil, errors.New("invalid reset args")
	}
	var subs []UserSubscription
	if err := lockForUpdate(tx).
		Where("user_id = ? AND plan_id = ? AND status = ? AND end_time > ?", userId, plan.Id, "active", now).
		Order("end_time asc, id asc").
		Find(&subs).Error; err != nil {
		return nil, err
	}
	if len(subs) == 0 {
		return nil, common.NewMessage("This user has no active subscription to this plan")
	}
	for i := range subs {
		if err := resetUserSubscriptionTx(tx, &subs[i], plan, now, advanceResetTime); err != nil {
			return nil, err
		}
	}
	return buildSubscriptionResetResult(plan, subs, advanceResetTime), nil
}

func adminResetPlanSubscriptionsTx(tx *gorm.DB, plan *SubscriptionPlan, now int64, advanceResetTime bool) (*SubscriptionResetResult, error) {
	if tx == nil || plan == nil {
		return nil, errors.New("invalid reset args")
	}
	var subs []UserSubscription
	if err := lockForUpdate(tx).
		Where("plan_id = ? AND status = ? AND end_time > ?", plan.Id, "active", now).
		Order("user_id asc, end_time asc, id asc").
		Find(&subs).Error; err != nil {
		return nil, err
	}
	for i := range subs {
		if err := resetUserSubscriptionTx(tx, &subs[i], plan, now, advanceResetTime); err != nil {
			return nil, err
		}
	}
	return buildSubscriptionResetResult(plan, subs, advanceResetTime), nil
}

func AdminResetUserSubscriptionsByPlan(userId int, planId int, advanceResetTime bool) (*SubscriptionResetResult, error) {
	if userId <= 0 || planId <= 0 {
		return nil, errors.New("invalid userId or planId")
	}
	var result *SubscriptionResetResult
	now := GetDBTimestamp()
	err := DB.Transaction(func(tx *gorm.DB) error {
		plan, err := getSubscriptionPlanByIdTx(tx, planId)
		if err != nil {
			return err
		}
		result, err = adminResetUserSubscriptionsByPlanTx(tx, userId, plan, now, advanceResetTime)
		return err
	})
	if err != nil {
		return nil, err
	}
	return result, nil
}

func AdminResetPlanSubscriptions(planId int, advanceResetTime bool) (*SubscriptionResetResult, error) {
	if planId <= 0 {
		return nil, errors.New("invalid planId")
	}
	var result *SubscriptionResetResult
	now := GetDBTimestamp()
	err := DB.Transaction(func(tx *gorm.DB) error {
		plan, err := getSubscriptionPlanByIdTx(tx, planId)
		if err != nil {
			return err
		}
		result, err = adminResetPlanSubscriptionsTx(tx, plan, now, advanceResetTime)
		return err
	})
	if err != nil {
		return nil, err
	}
	return result, nil
}

type SubscriptionPreConsumeResult struct {
	UserSubscriptionId int
	PreConsumed        int64
	AmountTotal        int64
	AmountUsedBefore   int64
	AmountUsedAfter    int64
}

// ExpireDueSubscriptions marks expired subscriptions and handles group downgrade.
func ExpireDueSubscriptions(limit int) (int, error) {
	if limit <= 0 {
		limit = 200
	}
	now := GetDBTimestamp()
	var subs []UserSubscription
	if err := DB.Where("status = ? AND end_time > 0 AND end_time <= ?", "active", now).
		Order("end_time asc, id asc").
		Limit(limit).
		Find(&subs).Error; err != nil {
		return 0, err
	}
	if len(subs) == 0 {
		return 0, nil
	}
	expiredCount := 0
	userIds := make(map[int]struct{}, len(subs))
	for _, sub := range subs {
		if sub.UserId > 0 {
			userIds[sub.UserId] = struct{}{}
		}
	}
	for userId := range userIds {
		cacheGroup := ""
		err := DB.Transaction(func(tx *gorm.DB) error {
			res := tx.Model(&UserSubscription{}).
				Where("user_id = ? AND status = ? AND end_time > 0 AND end_time <= ?", userId, "active", now).
				Updates(map[string]any{
					"status":     "expired",
					"updated_at": common.GetTimestamp(),
				})
			if res.Error != nil {
				return res.Error
			}
			expiredCount += int(res.RowsAffected)

			// If there's an active upgraded personal subscription, keep current group.
			var activeSub UserSubscription
			activeQuery := tx.Where("user_id = ? AND team_id = 0 AND status = ? AND end_time > ? AND upgrade_group <> ''",
				userId, "active", now).
				Order("end_time desc, id desc").
				Limit(1).
				Find(&activeSub)
			if activeQuery.Error == nil && activeQuery.RowsAffected > 0 {
				return nil
			}

			// Find the most recently expired personal subscription that defines a group transition
			// (an explicit downgrade target or an upgrade snapshot to revert).
			var lastExpired UserSubscription
			expiredQuery := tx.Where("user_id = ? AND team_id = 0 AND status = ? AND (downgrade_group <> '' OR upgrade_group <> '')",
				userId, "expired").
				Order("end_time desc, id desc").
				Limit(1).
				Find(&lastExpired)
			if expiredQuery.Error != nil || expiredQuery.RowsAffected == 0 {
				return nil
			}
			currentGroup, err := getUserGroupByIdTx(tx, userId)
			if err != nil {
				return err
			}
			// An explicit downgrade group takes precedence; otherwise revert to the
			// group held before purchase (legacy behavior, only when the subscription
			// actually elevated the user).
			target := strings.TrimSpace(lastExpired.DowngradeGroup)
			if target == "" {
				upgradeGroup := strings.TrimSpace(lastExpired.UpgradeGroup)
				prevGroup := strings.TrimSpace(lastExpired.PrevUserGroup)
				if upgradeGroup == "" || prevGroup == "" {
					return nil
				}
				if currentGroup != upgradeGroup {
					return nil
				}
				target = prevGroup
			}
			if target == "" || target == currentGroup {
				return nil
			}
			if err := tx.Model(&User{}).Where("id = ?", userId).
				Update("group", target).Error; err != nil {
				return err
			}
			cacheGroup = target
			return nil
		})
		if err != nil {
			return expiredCount, err
		}
		if cacheGroup != "" {
			refreshSubscriptionUserGroupCache(userId, common.LogText("subscription expiration"))
		}
	}
	return expiredCount, nil
}

// SubscriptionPreConsumeRecord stores idempotent pre-consume operations per request.
type SubscriptionPreConsumeRecord struct {
	Id                  int    `json:"id"`
	RequestId           string `json:"request_id" gorm:"type:varchar(64);uniqueIndex"`
	UserId              int    `json:"user_id" gorm:"index"`
	UserSubscriptionId  int    `json:"user_subscription_id" gorm:"index"`
	TeamId              int    `json:"team_id" gorm:"type:int;not null;default:0;index"`
	ActorUserId         int    `json:"actor_user_id" gorm:"type:int;not null;default:0;index"`
	MemberWeeklyResetAt int64  `json:"member_weekly_reset_at" gorm:"type:bigint;not null;default:0"`
	PreConsumed         int64  `json:"pre_consumed" gorm:"type:bigint;not null;default:0"`
	WeeklyResetAt       int64  `json:"weekly_reset_at" gorm:"type:bigint;not null;default:0"`
	Status              string `json:"status" gorm:"type:varchar(32);index"` // consumed/refunded
	CreatedAt           int64  `json:"created_at" gorm:"bigint"`
	UpdatedAt           int64  `json:"updated_at" gorm:"bigint;index"`
}

func (r *SubscriptionPreConsumeRecord) BeforeCreate(tx *gorm.DB) error {
	now := common.GetTimestamp()
	r.CreatedAt = now
	r.UpdatedAt = now
	return nil
}

func (r *SubscriptionPreConsumeRecord) BeforeUpdate(tx *gorm.DB) error {
	r.UpdatedAt = common.GetTimestamp()
	return nil
}

func maybeResetUserSubscriptionWithPlanTx(tx *gorm.DB, sub *UserSubscription, plan *SubscriptionPlan, now int64) error {
	if tx == nil || sub == nil || plan == nil {
		return errors.New("invalid reset args")
	}
	if sub.NextResetTime > 0 && sub.NextResetTime > now {
		return nil
	}
	if NormalizeResetPeriod(plan.QuotaResetPeriod) == SubscriptionResetNever {
		return nil
	}
	baseUnix := sub.LastResetTime
	if baseUnix <= 0 {
		baseUnix = sub.StartTime
	}
	base := time.Unix(baseUnix, 0)
	next := calcNextResetTime(base, plan, sub.EndTime)
	advanced := false
	for next > 0 && next <= now {
		advanced = true
		base = time.Unix(next, 0)
		next = calcNextResetTime(base, plan, sub.EndTime)
	}
	if !advanced {
		if sub.NextResetTime == 0 && next > 0 {
			sub.NextResetTime = next
			sub.LastResetTime = base.Unix()
			return tx.Save(sub).Error
		}
		return nil
	}
	sub.AmountUsed = 0
	sub.LastResetTime = base.Unix()
	sub.NextResetTime = next
	return tx.Save(sub).Error
}

// PreConsumeUserSubscription pre-consumes from any active subscription total quota.
func PreConsumeUserSubscription(requestId string, userId int, modelName string, quotaType int, amount int64) (*SubscriptionPreConsumeResult, error) {
	if userId <= 0 {
		return nil, errors.New("invalid userId")
	}
	if strings.TrimSpace(requestId) == "" {
		return nil, errors.New("requestId is empty")
	}
	if amount <= 0 || amount > common.MaxWalletQuota {
		return nil, errors.New("amount must be > 0")
	}
	now := GetDBTimestamp()

	returnValue := &SubscriptionPreConsumeResult{}

	err := DB.Transaction(func(tx *gorm.DB) error {
		var existing SubscriptionPreConsumeRecord
		query := tx.Where("request_id = ?", requestId).Limit(1).Find(&existing)
		if query.Error != nil {
			return query.Error
		}
		if query.RowsAffected > 0 {
			if existing.Status == "refunded" {
				return errors.New("subscription pre-consume already refunded")
			}
			var sub UserSubscription
			if err := tx.Where("id = ?", existing.UserSubscriptionId).First(&sub).Error; err != nil {
				return err
			}
			returnValue.UserSubscriptionId = sub.Id
			returnValue.PreConsumed = existing.PreConsumed
			returnValue.AmountTotal = sub.AmountTotal
			returnValue.AmountUsedBefore = sub.AmountUsed
			returnValue.AmountUsedAfter = sub.AmountUsed
			return nil
		}

		var subs []UserSubscription
		if err := lockForUpdate(tx).
			Where("user_id = ? AND team_id = 0 AND status = ? AND end_time > ?", userId, "active", now).
			Order("end_time asc, id asc").
			Find(&subs).Error; err != nil {
			return err
		}
		if len(subs) == 0 {
			return fmt.Errorf("%w: no active subscription", ErrSubscriptionQuotaUnavailable)
		}
		for _, candidate := range subs {
			sub := candidate
			plan, err := getSubscriptionPlanByIdTx(tx, sub.PlanId)
			if err != nil {
				return err
			}
			if err := maybeResetUserSubscriptionWithPlanTx(tx, &sub, plan, now); err != nil {
				return err
			}
			usedBefore := sub.AmountUsed
			sub.RefreshWeeklyWindow(now)
			if sub.WeeklyAmount > 0 && sub.WeeklyAmount-sub.WeeklyUsed < amount {
				continue
			}
			if sub.AmountTotal > 0 {
				remain := sub.AmountTotal - usedBefore
				if remain < amount {
					continue
				}
			}
			record := &SubscriptionPreConsumeRecord{
				RequestId:          requestId,
				UserId:             userId,
				UserSubscriptionId: sub.Id,
				PreConsumed:        amount,
				WeeklyResetAt:      sub.WeeklyResetAt,
				Status:             "consumed",
			}
			if err := tx.Create(record).Error; err != nil {
				var dup SubscriptionPreConsumeRecord
				if err2 := tx.Where("request_id = ?", requestId).First(&dup).Error; err2 == nil {
					if dup.Status == "refunded" {
						return errors.New("subscription pre-consume already refunded")
					}
					returnValue.UserSubscriptionId = sub.Id
					returnValue.PreConsumed = dup.PreConsumed
					returnValue.AmountTotal = sub.AmountTotal
					returnValue.AmountUsedBefore = sub.AmountUsed
					returnValue.AmountUsedAfter = sub.AmountUsed
					return nil
				}
				return err
			}
			sub.AmountUsed += amount
			if sub.WeeklyAmount > 0 {
				sub.WeeklyUsed += amount
			}
			if err := tx.Save(&sub).Error; err != nil {
				return err
			}
			returnValue.UserSubscriptionId = sub.Id
			returnValue.PreConsumed = amount
			returnValue.AmountTotal = sub.AmountTotal
			returnValue.AmountUsedBefore = usedBefore
			returnValue.AmountUsedAfter = sub.AmountUsed
			return nil
		}
		return fmt.Errorf("%w: subscription quota insufficient, need=%d", ErrSubscriptionQuotaUnavailable, amount)
	})
	if err != nil {
		return nil, err
	}
	return returnValue, nil
}

// PreConsumeTeamSubscription atomically pre-consumes from a team's active subscription
// and the acting member's weekly limit. Database errors are returned unwrapped so
// callers never fall back to personal billing on a database failure.
func PreConsumeTeamSubscription(requestId string, teamId int, actorUserId int, amount int64) (*SubscriptionPreConsumeResult, error) {
	if teamId <= 0 || actorUserId <= 0 {
		return nil, fmt.Errorf("%w: invalid team or actor", ErrTeamSubscriptionUnavailable)
	}
	if strings.TrimSpace(requestId) == "" {
		return nil, errors.New("requestId is empty")
	}
	if amount <= 0 || amount > common.MaxWalletQuota {
		return nil, errors.New("amount must be > 0")
	}
	now := GetDBTimestamp()
	returnValue := &SubscriptionPreConsumeResult{}

	err := DB.Transaction(func(tx *gorm.DB) error {
		var existing SubscriptionPreConsumeRecord
		query := tx.Where("request_id = ?", requestId).Limit(1).Find(&existing)
		if query.Error != nil {
			return query.Error
		}
		if query.RowsAffected > 0 {
			if existing.Status == "refunded" {
				return errors.New("subscription pre-consume already refunded")
			}
			var sub UserSubscription
			if err := tx.Where("id = ?", existing.UserSubscriptionId).First(&sub).Error; err != nil {
				return err
			}
			returnValue.UserSubscriptionId = sub.Id
			returnValue.PreConsumed = existing.PreConsumed
			returnValue.AmountTotal = sub.AmountTotal
			returnValue.AmountUsedBefore = sub.AmountUsed
			returnValue.AmountUsedAfter = sub.AmountUsed
			return nil
		}

		var team WorkspaceTeam
		if err := tx.Where("id = ?", teamId).First(&team).Error; err != nil {
			if errors.Is(err, gorm.ErrRecordNotFound) {
				return fmt.Errorf("%w: team not found", ErrTeamSubscriptionUnavailable)
			}
			return err
		}

		// Lock UserSubscription rows BEFORE WorkspaceMember to enforce the exact same
		// global lock order (UserSubscription -> WorkspaceMember) used by settlement
		// and refund transactions, preventing AB-BA deadlocks under concurrency.
		var subs []UserSubscription
		if err := lockForUpdate(tx).
			Where("(team_id = ? OR (team_id = 0 AND user_id = ? AND source = ?)) AND status = ? AND end_time > ?",
				team.ID, team.OwnerUserID, "workspace_admin", "active", now).
			Order("team_id desc, end_time asc, id asc").
			Find(&subs).Error; err != nil {
			return err
		}
		if len(subs) == 0 {
			return fmt.Errorf("%w: no active subscription", ErrTeamSubscriptionUnavailable)
		}

		var member WorkspaceMember
		if err := lockForUpdate(tx).Where("team_id = ? AND user_id = ?", teamId, actorUserId).First(&member).Error; err != nil {
			if errors.Is(err, gorm.ErrRecordNotFound) {
				return fmt.Errorf("%w: member not found", ErrTeamSubscriptionUnavailable)
			}
			return err
		}
		if member.Status != common.UserStatusEnabled || member.WeeklyQuotaLimit == 0 {
			return fmt.Errorf("%w: member team funding disabled", ErrTeamSubscriptionUnavailable)
		}

		for _, candidate := range subs {
			sub := candidate
			plan, err := getSubscriptionPlanByIdTx(tx, sub.PlanId)
			if err != nil {
				return err
			}
			if err := maybeResetUserSubscriptionWithPlanTx(tx, &sub, plan, now); err != nil {
				return err
			}
			usedBefore := sub.AmountUsed
			sub.RefreshWeeklyWindow(now)
			if sub.WeeklyAmount > 0 && sub.WeeklyAmount-sub.WeeklyUsed < amount {
				continue
			}
			teamPool := sub.TeamId == team.ID || sub.Source == "workspace_admin"
			if !teamPool && sub.AmountTotal > 0 && sub.AmountTotal-usedBefore < amount {
				continue
			}

			memberCopy := member
			memberCopy.RefreshWeeklyWindow(now, sub.WeeklyResetAt)
			if memberCopy.WeeklyQuotaLimit > 0 && memberCopy.WeeklyQuotaLimit-memberCopy.WeeklyQuotaUsed < amount {
				continue
			}

			record := &SubscriptionPreConsumeRecord{
				RequestId:           requestId,
				UserId:              sub.UserId,
				UserSubscriptionId:  sub.Id,
				TeamId:              team.ID,
				ActorUserId:         actorUserId,
				MemberWeeklyResetAt: memberCopy.WeeklyResetAt,
				PreConsumed:         amount,
				WeeklyResetAt:       sub.WeeklyResetAt,
				Status:              "consumed",
			}
			if err := tx.Create(record).Error; err != nil {
				var dup SubscriptionPreConsumeRecord
				if err2 := tx.Where("request_id = ?", requestId).First(&dup).Error; err2 == nil {
					if dup.Status == "refunded" {
						return errors.New("subscription pre-consume already refunded")
					}
					returnValue.UserSubscriptionId = sub.Id
					returnValue.PreConsumed = dup.PreConsumed
					returnValue.AmountTotal = sub.AmountTotal
					returnValue.AmountUsedBefore = sub.AmountUsed
					returnValue.AmountUsedAfter = sub.AmountUsed
					return nil
				}
				return err
			}

			sub.AmountUsed += amount
			if sub.WeeklyAmount > 0 {
				sub.WeeklyUsed += amount
			}
			if err := tx.Save(&sub).Error; err != nil {
				return err
			}

			memberCopy.WeeklyQuotaUsed += amount
			if err := tx.Model(&WorkspaceMember{}).
				Where("team_id = ? AND user_id = ?", team.ID, actorUserId).
				Updates(map[string]any{
					"weekly_quota_used": memberCopy.WeeklyQuotaUsed,
					"weekly_reset_at":   memberCopy.WeeklyResetAt,
				}).Error; err != nil {
				return err
			}

			returnValue.UserSubscriptionId = sub.Id
			returnValue.PreConsumed = amount
			returnValue.AmountTotal = sub.AmountTotal
			returnValue.AmountUsedBefore = usedBefore
			returnValue.AmountUsedAfter = sub.AmountUsed
			return nil
		}
		return fmt.Errorf("%w: subscription quota insufficient, need=%d", ErrTeamSubscriptionUnavailable, amount)
	})
	if err != nil {
		return nil, err
	}
	return returnValue, nil
}

// CanTeamMemberUseFreeModel checks without mutating quota or creating pre-consume
// rows whether a team member is currently eligible to execute a zero-price model
// under the team's active subscription tier. Database errors are returned unwrapped.
func CanTeamMemberUseFreeModel(teamId int, actorUserId int) (bool, error) {
	if teamId <= 0 || actorUserId <= 0 {
		return false, nil
	}
	now := GetDBTimestamp()
	var team WorkspaceTeam
	if err := DB.Where("id = ?", teamId).First(&team).Error; err != nil {
		if errors.Is(err, gorm.ErrRecordNotFound) {
			return false, nil
		}
		return false, err
	}
	var member WorkspaceMember
	if err := DB.Where("team_id = ? AND user_id = ?", teamId, actorUserId).First(&member).Error; err != nil {
		if errors.Is(err, gorm.ErrRecordNotFound) {
			return false, nil
		}
		return false, err
	}
	if member.Status != common.UserStatusEnabled || member.WeeklyQuotaLimit == 0 {
		return false, nil
	}
	var subs []UserSubscription
	if err := DB.Where("(team_id = ? OR (team_id = 0 AND user_id = ? AND source = ?)) AND status = ? AND end_time > ?",
		team.ID, team.OwnerUserID, "workspace_admin", "active", now).
		Order("team_id desc, end_time asc, id asc").
		Find(&subs).Error; err != nil {
		return false, err
	}
	for _, candidate := range subs {
		sub := candidate
		sub.RefreshWeeklyWindow(now)
		if sub.WeeklyAmount > 0 && sub.WeeklyAmount-sub.WeeklyUsed <= 0 {
			continue
		}
		teamPool := sub.TeamId == team.ID || sub.Source == "workspace_admin"
		if !teamPool && sub.AmountTotal > 0 && sub.AmountTotal-sub.AmountUsed <= 0 {
			continue
		}
		memberCopy := member
		memberCopy.RefreshWeeklyWindow(now, sub.WeeklyResetAt)
		if memberCopy.WeeklyQuotaLimit > 0 && memberCopy.WeeklyQuotaLimit-memberCopy.WeeklyQuotaUsed <= 0 {
			continue
		}
		return true, nil
	}
	return false, nil
}

// RefundSubscriptionPreConsume is idempotent and refunds pre-consumed subscription quota by requestId.
func RefundSubscriptionPreConsume(requestId string) error {
	if strings.TrimSpace(requestId) == "" {
		return errors.New("requestId is empty")
	}
	return DB.Transaction(func(tx *gorm.DB) error {
		var record SubscriptionPreConsumeRecord
		if err := lockForUpdate(tx).
			Where("request_id = ?", requestId).First(&record).Error; err != nil {
			return err
		}
		if record.Status == "refunded" {
			return nil
		}
		if record.PreConsumed <= 0 {
			record.Status = "refunded"
			return tx.Save(&record).Error
		}
		if err := postConsumeSubscriptionDeltaTx(tx, record.UserSubscriptionId, -record.PreConsumed, record.WeeklyResetAt, true, &record); err != nil {
			return err
		}
		record.Status = "refunded"
		return tx.Save(&record).Error
	})
}

// ResetDueSubscriptions resets subscriptions whose next_reset_time has passed.
func ResetDueSubscriptions(limit int) (int, error) {
	if limit <= 0 {
		limit = 200
	}
	now := GetDBTimestamp()
	var subs []UserSubscription
	if err := DB.Where("next_reset_time > 0 AND next_reset_time <= ? AND status = ?", now, "active").
		Order("next_reset_time asc").
		Limit(limit).
		Find(&subs).Error; err != nil {
		return 0, err
	}
	if len(subs) == 0 {
		return 0, nil
	}
	resetCount := 0
	for _, sub := range subs {
		subCopy := sub
		plan, err := getSubscriptionPlanByIdTx(nil, sub.PlanId)
		if err != nil || plan == nil {
			continue
		}
		err = DB.Transaction(func(tx *gorm.DB) error {
			var locked UserSubscription
			if err := lockForUpdate(tx).
				Where("id = ? AND next_reset_time > 0 AND next_reset_time <= ?", subCopy.Id, now).
				First(&locked).Error; err != nil {
				return nil
			}
			if err := maybeResetUserSubscriptionWithPlanTx(tx, &locked, plan, now); err != nil {
				return err
			}
			resetCount++
			return nil
		})
		if err != nil {
			return resetCount, err
		}
	}
	return resetCount, nil
}

// CleanupSubscriptionPreConsumeRecords removes old idempotency records to keep table small.
func CleanupSubscriptionPreConsumeRecords(olderThanSeconds int64) (int64, error) {
	if olderThanSeconds <= 0 {
		olderThanSeconds = 7 * 24 * 3600
	}
	cutoff := GetDBTimestamp() - olderThanSeconds
	res := DB.Where("updated_at < ?", cutoff).Delete(&SubscriptionPreConsumeRecord{})
	return res.RowsAffected, res.Error
}

type SubscriptionPlanInfo struct {
	PlanId    int
	PlanTitle string
}

func GetSubscriptionPlanInfoByUserSubscriptionId(userSubscriptionId int) (*SubscriptionPlanInfo, error) {
	if userSubscriptionId <= 0 {
		return nil, errors.New("invalid userSubscriptionId")
	}
	cacheKey := fmt.Sprintf("sub:%d", userSubscriptionId)
	if cached, found, err := getSubscriptionPlanInfoCache().Get(cacheKey); err == nil && found {
		return &cached, nil
	}
	var sub UserSubscription
	if err := DB.Where("id = ?", userSubscriptionId).First(&sub).Error; err != nil {
		return nil, err
	}
	plan, err := getSubscriptionPlanByIdTx(nil, sub.PlanId)
	if err != nil {
		return nil, err
	}
	info := &SubscriptionPlanInfo{
		PlanId:    sub.PlanId,
		PlanTitle: plan.Title,
	}
	_ = getSubscriptionPlanInfoCache().SetWithTTL(cacheKey, *info, subscriptionPlanInfoCacheTTL())
	return info, nil
}

// Update subscription used amount by delta (positive consume more, negative refund).
func PostConsumeUserSubscriptionDelta(userSubscriptionId int, delta int64, requestIds ...string) error {
	return adjustSubscriptionQuota(userSubscriptionId, delta, false, requestIds...)
}

func ReserveUserSubscriptionDelta(userSubscriptionId int, delta int64, requestID string) error {
	return adjustSubscriptionQuota(userSubscriptionId, delta, true, requestID)
}

func adjustSubscriptionQuota(userSubscriptionId int, delta int64, reserve bool, requestIds ...string) error {
	if userSubscriptionId <= 0 {
		return errors.New("invalid userSubscriptionId")
	}
	if delta == 0 {
		return nil
	}
	return DB.Transaction(func(tx *gorm.DB) error {
		var record SubscriptionPreConsumeRecord
		hasRequest := len(requestIds) > 0 && requestIds[0] != ""
		if hasRequest {
			if err := tx.Where("request_id = ? AND user_subscription_id = ?", requestIds[0], userSubscriptionId).First(&record).Error; err != nil {
				if !errors.Is(err, gorm.ErrRecordNotFound) {
					return err
				}
				hasRequest = false
			}
		}
		var recordPtr *SubscriptionPreConsumeRecord
		if hasRequest {
			recordPtr = &record
		}
		return postConsumeSubscriptionDeltaTx(tx, userSubscriptionId, delta, record.WeeklyResetAt, hasRequest, recordPtr, reserve)
	})
}

func adjustTeamMemberWeeklyUsedTx(tx *gorm.DB, record *SubscriptionPreConsumeRecord, teamSubResetAt int64, delta int64, reserve bool, now int64) error {
	if tx == nil || record == nil || record.TeamId <= 0 || record.ActorUserId <= 0 || delta == 0 {
		return nil
	}
	var member WorkspaceMember
	if err := lockForUpdate(tx).
		Where("team_id = ? AND user_id = ?", record.TeamId, record.ActorUserId).
		First(&member).Error; err != nil {
		if errors.Is(err, gorm.ErrRecordNotFound) {
			if reserve && delta > 0 {
				return errors.New("subscription quota insufficient: member removed from team")
			}
			return nil
		}
		return err
	}
	member.RefreshWeeklyWindow(now, teamSubResetAt)
	if reserve && delta > 0 {
		if member.Status != common.UserStatusEnabled || member.WeeklyQuotaLimit == 0 {
			return errors.New("subscription quota insufficient: member team funding disabled")
		}
		if member.WeeklyQuotaLimit > 0 && (record.MemberWeeklyResetAt != member.WeeklyResetAt || member.WeeklyQuotaLimit-member.WeeklyQuotaUsed < delta) {
			return errors.New("subscription quota insufficient: member weekly allowance exhausted")
		}
	}
	if record.MemberWeeklyResetAt == 0 || record.MemberWeeklyResetAt == member.WeeklyResetAt {
		member.WeeklyQuotaUsed = max(int64(0), member.WeeklyQuotaUsed+delta)
	}
	return tx.Model(&WorkspaceMember{}).
		Where("team_id = ? AND user_id = ?", record.TeamId, record.ActorUserId).
		Updates(map[string]any{
			"weekly_quota_used": member.WeeklyQuotaUsed,
			"weekly_reset_at":   member.WeeklyResetAt,
		}).Error
}

// RefreshWeeklyWindow is also applied to read snapshots so a quiet account
// shows the refreshed balance without waiting for its next API request.
func (s *UserSubscription) RefreshWeeklyWindow(now int64) {
	if s.WeeklyAmount <= 0 {
		return
	}
	const week = int64(7 * 24 * 3600)
	if s.WeeklyResetAt == 0 {
		s.WeeklyResetAt = s.StartTime + week
	}
	if now >= s.WeeklyResetAt {
		s.WeeklyResetAt += ((now-s.WeeklyResetAt)/week + 1) * week
		s.WeeklyUsed = 0
	}
}

func postConsumeSubscriptionDeltaTx(tx *gorm.DB, id int, delta, requestWeek int64, hasRequest bool, record *SubscriptionPreConsumeRecord, reserveOptions ...bool) error {
	var sub UserSubscription
	if err := lockForUpdate(tx).First(&sub, id).Error; err != nil {
		return err
	}
	if delta > common.MaxWalletQuota || delta < -common.MaxWalletQuota {
		return errors.New("subscription adjustment out of range")
	}
	newUsed := max(sub.AmountUsed+delta, 0)
	reserve := len(reserveOptions) > 0 && reserveOptions[0]
	now := getDBTimestampTx(tx)
	sub.RefreshWeeklyWindow(now)
	teamPool := sub.TeamId > 0 || (sub.Source == "workspace_admin" && record != nil && record.TeamId > 0)
	if reserve && delta > 0 && ((!teamPool && sub.AmountTotal > 0 && newUsed > sub.AmountTotal) || (sub.WeeklyAmount > 0 && (requestWeek != sub.WeeklyResetAt || sub.WeeklyAmount-sub.WeeklyUsed < delta))) {
		return errors.New("subscription quota insufficient: month or week allowance exhausted")
	}
	if !teamPool && sub.WeeklyAmount == 0 && sub.AmountTotal > 0 && newUsed > sub.AmountTotal {
		return fmt.Errorf("subscription used exceeds total, used=%d total=%d", newUsed, sub.AmountTotal)
	}
	if err := adjustTeamMemberWeeklyUsedTx(tx, record, sub.WeeklyResetAt, delta, reserve, now); err != nil {
		return err
	}
	// Completed in-flight work must be recorded, even when actual output exceeds
	// the estimate. Subsequent reservations then fail instead of losing the charge.
	sub.AmountUsed = newUsed
	if sub.WeeklyAmount > 0 {
		if !hasRequest {
			return errors.New("weekly subscription settlement requires request identity")
		}
		if requestWeek == sub.WeeklyResetAt {
			sub.WeeklyUsed = max(sub.WeeklyUsed+delta, 0)
		}
	}
	return tx.Save(&sub).Error
}

// SettleUserSubscriptionDelta applies a post-request settlement delta and
// returns the amount actually applied to AmountUsed. Unlike
// PostConsumeUserSubscriptionDelta, which refuses overruns during reservation,
// a positive delta that exceeds the remaining allowance fills the subscription
// to AmountTotal and logs the uncovered part so subsequent requests do not keep
// passing small pre-consumes on an unexhausted plan.
func SettleUserSubscriptionDelta(userSubscriptionId int, delta int64, requestIDs ...string) (applied int64, err error) {
	if userSubscriptionId <= 0 {
		return 0, errors.New("invalid userSubscriptionId")
	}
	if delta == 0 {
		return 0, nil
	}
	err = DB.Transaction(func(tx *gorm.DB) error {
		var sub UserSubscription
		if err := lockForUpdate(tx).
			Where("id = ?", userSubscriptionId).
			First(&sub).Error; err != nil {
			return err
		}
		if delta > common.MaxWalletQuota || delta < -common.MaxWalletQuota {
			// Keep the upstream unlimited-plan saturation behavior, while rejecting
			// deltas outside the service's normal quota range.
			if delta != math.MaxInt64 {
				return errors.New("subscription adjustment out of range")
			}
		}
		now := getDBTimestampTx(tx)
		sub.RefreshWeeklyWindow(now)
		requestWeek := int64(0)
		var recordPtr *SubscriptionPreConsumeRecord
		hasRequest := len(requestIDs) > 0 && strings.TrimSpace(requestIDs[0]) != ""
		if hasRequest {
			var record SubscriptionPreConsumeRecord
			if err := tx.Where("request_id = ? AND user_subscription_id = ?", requestIDs[0], userSubscriptionId).First(&record).Error; err != nil {
				if !errors.Is(err, gorm.ErrRecordNotFound) {
					return err
				}
				hasRequest = false
			} else {
				requestWeek = record.WeeklyResetAt
				recordPtr = &record
			}
		}
		if sub.WeeklyAmount > 0 && !hasRequest {
			return errors.New("weekly subscription settlement requires request identity")
		}
		currentUsed := max(sub.AmountUsed, 0)
		newUsed := currentUsed
		teamPool := sub.TeamId > 0 || (sub.Source == "workspace_admin" && recordPtr != nil && recordPtr.TeamId > 0)
		if delta > 0 {
			limit := int64(math.MaxInt64)
			if !teamPool && sub.AmountTotal > 0 {
				limit = sub.AmountTotal
			}
			newUsed += min(delta, max(limit-currentUsed, 0))
		} else if delta < 0 {
			if delta < -currentUsed {
				newUsed = 0
			} else {
				newUsed = currentUsed + delta
			}
		}
		applied = newUsed - currentUsed
		sub.AmountUsed = newUsed
		if sub.WeeklyAmount > 0 && requestWeek == sub.WeeklyResetAt {
			sub.WeeklyUsed = max(sub.WeeklyUsed+applied, 0)
		}
		if err := adjustTeamMemberWeeklyUsedTx(tx, recordPtr, sub.WeeklyResetAt, applied, false, now); err != nil {
			return err
		}
		return tx.Save(&sub).Error
	})
	if err != nil {
		return 0, err
	}
	if delta > 0 && applied < delta {
		common.SysLog(common.LogText("subscription %d exhausted at settlement, %d quota of the final delta uncovered", userSubscriptionId, delta-applied))
	}
	return applied, nil
}
