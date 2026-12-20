package model

import (
	"errors"
	"fmt"
	"strings"
	"time"

	"github.com/QuantumNous/new-api/common"
	"github.com/QuantumNous/new-api/setting/operation_setting"
	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

const (
	AffiliateLedgerActionAccrue   = "accrue"
	AffiliateLedgerActionTransfer = "transfer"
	AffiliateLedgerActionWithdraw = "withdraw"
)

// AffiliateLedger is the append-only audit trail for invitation rewards.
// Amount is stored in NewAPI quota units.  A nullable operation ID is used so
// historical accruals and normal transfers can coexist without an empty-string
// uniqueness collision.  Payment callbacks use a deterministic operation ID.
type AffiliateLedger struct {
	ID                   int     `json:"id"`
	UserID               int     `json:"user_id" gorm:"index"`
	SourceUserID         int     `json:"source_user_id" gorm:"index"`
	SourceOrderID        int     `json:"source_order_id" gorm:"index"`
	SourceOrderType      string  `json:"source_order_type" gorm:"type:varchar(32);index"`
	TradeNo              string  `json:"trade_no,omitempty" gorm:"type:varchar(255);index"`
	Action               string  `json:"action" gorm:"type:varchar(32);index"`
	Amount               int     `json:"amount" gorm:"type:bigint"`
	PaymentAmount        float64 `json:"payment_amount" gorm:"type:decimal(20,8)"`
	PaymentCurrency      string  `json:"payment_currency" gorm:"type:varchar(8)"`
	RebateRatePercent    float64 `json:"rebate_rate_percent" gorm:"type:decimal(8,4)"`
	FrozenUntil          int64   `json:"frozen_until" gorm:"type:bigint;index"`
	OperationID          *string `json:"operation_id,omitempty" gorm:"type:varchar(128);uniqueIndex"`
	BalanceAfter         int     `json:"balance_after,omitempty" gorm:"type:bigint"`
	AffQuotaAfter        int     `json:"aff_quota_after,omitempty" gorm:"type:bigint"`
	AffFrozenQuotaAfter  int     `json:"aff_frozen_quota_after,omitempty" gorm:"type:bigint"`
	AffHistoryQuotaAfter int     `json:"aff_history_quota_after,omitempty" gorm:"type:bigint"`
	InviterUsername      string  `json:"inviter_username,omitempty" gorm:"-"`
	InviterDisplayName   string  `json:"inviter_display_name,omitempty" gorm:"-"`
	InviteeUsername      string  `json:"invitee_username,omitempty" gorm:"-"`
	InviteeDisplayName   string  `json:"invitee_display_name,omitempty" gorm:"-"`
	CreatedAt            int64   `json:"created_at" gorm:"autoCreateTime;column:created_at"`
	UpdatedAt            int64   `json:"updated_at" gorm:"autoUpdateTime;column:updated_at"`
}

// AffiliateInviteeSummary is the customer-facing summary of one account that
// joined through the current user's invitation code. It deliberately exposes
// only masked contact data and settled payment/rebate aggregates.
type AffiliateInviteeSummary struct {
	UserID            int     `json:"user_id"`
	Username          string  `json:"username"`
	Email             string  `json:"email"`
	CreatedAt         int64   `json:"created_at"`
	RebateCount       int     `json:"rebate_count"`
	TotalPaidAmount   float64 `json:"total_paid_amount"`
	TotalPaidCurrency string  `json:"total_paid_currency,omitempty"`
	TotalRebate       int     `json:"total_rebate"`
	LastPaidAt        int64   `json:"last_paid_at,omitempty"`
}

var (
	ErrAffiliateQuotaEmpty = errors.New("affiliate quota is empty")
)

func affiliateOperationID(sourceOrderType string, sourceOrderID int, tradeNo string) string {
	seed := strings.Join([]string{
		"realyu-affiliate-accrue-v1",
		strings.ToLower(strings.TrimSpace(sourceOrderType)),
		fmt.Sprintf("%d", sourceOrderID),
		strings.TrimSpace(tradeNo),
	}, ":")
	return common.Sha1([]byte(seed))
}

func affiliateTransferOperationID(userID int) string {
	return fmt.Sprintf("transfer:%d:%d", userID, time.Now().UnixNano())
}

// AffiliateRebateEnabled reports whether merchant-payment rewards are enabled.
// The legacy invite quota remains available when this bridge is disabled.
func AffiliateRebateEnabled() bool {
	setting := operation_setting.GetAffiliateSetting()
	return setting != nil && setting.Enabled
}

func affiliateRebateRatePercent() float64 {
	if setting := operation_setting.GetAffiliateSetting(); setting != nil && setting.RebateRatePercent > 0 {
		return setting.RebateRatePercent
	}
	return 0
}

// AffiliateRebateQuota converts a provider-confirmed payment amount to quota.
// RealYu's reviewed merchant currency is CNY, so CNY values are converted with
// the current USDExchangeRate before applying the configured percentage.  USD
// orders are accepted for gateways that settle directly in USD.
func AffiliateRebateQuota(paymentAmount float64, currency string) (int, error) {
	return affiliateRebateQuotaAtRate(paymentAmount, currency, affiliateRebateRatePercent())
}

func affiliateRebateQuotaAtRate(paymentAmount float64, currency string, rate float64) (int, error) {
	if paymentAmount <= 0 || rate <= 0 {
		return 0, nil
	}
	amount := decimal.NewFromFloat(paymentAmount)
	if !strings.EqualFold(strings.TrimSpace(currency), "USD") {
		exchangeRate := operation_setting.USDExchangeRate
		if exchangeRate <= 0 {
			exchangeRate = 7
		}
		amount = amount.Div(decimal.NewFromFloat(exchangeRate))
	}
	quota, err := common.WalletQuotaFromDecimalStrict(
		amount.Mul(decimal.NewFromFloat(rate / 100)).Mul(decimal.NewFromFloat(common.QuotaPerUnit)),
	)
	if err != nil || quota <= 0 {
		return 0, err
	}
	return quota, nil
}

func affiliateTopUpPaymentAmount(topUp *TopUp) float64 {
	if topUp == nil {
		return 0
	}
	if topUp.Money > 0 {
		return topUp.Money
	}
	if topUp.Amount > 0 {
		return float64(topUp.Amount)
	}
	return 0
}

func affiliateTopUpPaymentCurrency(topUp *TopUp) string {
	if topUp != nil && strings.EqualFold(strings.TrimSpace(topUp.PaymentProvider), PaymentProviderEpay) {
		return "CNY"
	}
	// Stripe, Creem and Waffo store their settled amount in the USD-denominated
	// wallet path. Keep their affiliate calculation from applying the CNY/USD
	// conversion a second time.
	return "USD"
}

func affiliatePaymentEligible(paymentProvider string) bool {
	provider := strings.ToLower(strings.TrimSpace(paymentProvider))
	return provider != "" && provider != PaymentProviderBalance
}

// RecordAffiliateRebateTx accrues one invitation reward inside the payment
// settlement transaction.  The deterministic operation ID makes duplicate
// webhook delivery a no-op even if the caller reaches this function twice.
func RecordAffiliateRebateTx(tx *gorm.DB, inviteeID int, paymentProvider string, paymentAmount float64, paymentCurrency string, sourceOrderType string, sourceOrderID int, tradeNo string) (bool, error) {
	if tx == nil || inviteeID <= 0 || !AffiliateRebateEnabled() || !affiliatePaymentEligible(paymentProvider) {
		return false, nil
	}
	opID := affiliateOperationID(sourceOrderType, sourceOrderID, tradeNo)

	var invitee User
	if err := lockForUpdate(tx).Select("id", "inviter_id").First(&invitee, inviteeID).Error; err != nil {
		if errors.Is(err, gorm.ErrRecordNotFound) {
			return false, nil
		}
		return false, err
	}
	if invitee.InviterId <= 0 || invitee.InviterId == invitee.Id {
		return false, nil
	}
	// Lock the inviter before checking and mutating the ledger. This serializes
	// concurrent callbacks for the same inviter, so the deterministic unique
	// operation ID is checked after the lock and cannot race an accrual update.
	var inviter User
	if err := lockForUpdate(tx).Select("id", "quota", "aff_quota", "aff_frozen_quota", "aff_history", "aff_rebate_rate_percent").First(&inviter, invitee.InviterId).Error; err != nil {
		if errors.Is(err, gorm.ErrRecordNotFound) {
			return false, nil
		}
		return false, err
	}
	var existing AffiliateLedger
	err := tx.Where("operation_id = ?", opID).First(&existing).Error
	if err == nil {
		return false, nil
	}
	if !errors.Is(err, gorm.ErrRecordNotFound) {
		return false, err
	}
	rate := affiliateRebateRatePercent()
	if inviter.AffRebateRatePercent != nil {
		if *inviter.AffRebateRatePercent < 0 || *inviter.AffRebateRatePercent > 100 {
			return false, nil
		}
		rate = *inviter.AffRebateRatePercent
	}
	quota, err := affiliateRebateQuotaAtRate(paymentAmount, paymentCurrency, rate)
	if err != nil {
		return false, err
	}
	if quota <= 0 {
		return false, nil
	}

	freezeUntil := int64(0)
	if setting := operation_setting.GetAffiliateSetting(); setting != nil && setting.FreezeHours > 0 {
		freezeUntil = time.Now().Add(time.Duration(setting.FreezeHours) * time.Hour).Unix()
	}
	updates := map[string]any{
		"aff_history": gorm.Expr("aff_history + ?", quota),
	}
	if freezeUntil > 0 {
		updates["aff_frozen_quota"] = gorm.Expr("aff_frozen_quota + ?", quota)
	} else {
		updates["aff_quota"] = gorm.Expr("aff_quota + ?", quota)
	}
	result := tx.Model(&User{}).Where("id = ?", invitee.InviterId).Updates(updates)
	if result.Error != nil {
		return false, result.Error
	}
	if result.RowsAffected == 0 {
		return false, nil
	}

	if err := tx.Select("id", "quota", "aff_quota", "aff_frozen_quota", "aff_history", "aff_rebate_rate_percent").First(&inviter, invitee.InviterId).Error; err != nil {
		return false, err
	}
	ledger := &AffiliateLedger{
		UserID:               inviter.Id,
		SourceUserID:         invitee.Id,
		SourceOrderID:        sourceOrderID,
		SourceOrderType:      strings.TrimSpace(sourceOrderType),
		TradeNo:              strings.TrimSpace(tradeNo),
		Action:               AffiliateLedgerActionAccrue,
		Amount:               quota,
		PaymentAmount:        paymentAmount,
		PaymentCurrency:      strings.ToUpper(strings.TrimSpace(paymentCurrency)),
		RebateRatePercent:    rate,
		FrozenUntil:          freezeUntil,
		OperationID:          &opID,
		BalanceAfter:         inviter.Quota,
		AffQuotaAfter:        inviter.AffQuota,
		AffFrozenQuotaAfter:  inviter.AffFrozenQuota,
		AffHistoryQuotaAfter: inviter.AffHistoryQuota,
	}
	if err := tx.Create(ledger).Error; err != nil {
		return false, err
	}
	return true, nil
}

func RecordAffiliateRebateForTopUpTx(tx *gorm.DB, topUp *TopUp) (bool, error) {
	if topUp == nil {
		return false, nil
	}
	return RecordAffiliateRebateTx(tx, topUp.UserId, topUp.PaymentProvider, affiliateTopUpPaymentAmount(topUp), affiliateTopUpPaymentCurrency(topUp), "topup", topUp.Id, topUp.TradeNo)
}

func thawAffiliateQuotaTx(tx *gorm.DB, userID int, now int64) (int, error) {
	if tx == nil || userID <= 0 {
		return 0, nil
	}
	var inviter User
	if err := lockForUpdate(tx).Select("id", "aff_quota", "aff_frozen_quota").First(&inviter, userID).Error; err != nil {
		if errors.Is(err, gorm.ErrRecordNotFound) {
			return 0, nil
		}
		return 0, err
	}
	var ledgers []AffiliateLedger
	if err := tx.Where("user_id = ? AND action = ? AND frozen_until > 0 AND frozen_until <= ?", userID, AffiliateLedgerActionAccrue, now).Find(&ledgers).Error; err != nil {
		return 0, err
	}
	if len(ledgers) == 0 {
		return 0, nil
	}
	ids := make([]int, 0, len(ledgers))
	total := 0
	for _, row := range ledgers {
		if row.Amount > 0 {
			total += row.Amount
		}
		ids = append(ids, row.ID)
	}
	if total <= 0 {
		return 0, nil
	}
	if err := tx.Model(&AffiliateLedger{}).Where("id IN ?", ids).Updates(map[string]any{"frozen_until": 0}).Error; err != nil {
		return 0, err
	}
	if err := tx.Model(&User{}).Where("id = ?", userID).Updates(map[string]any{
		"aff_quota":        gorm.Expr("aff_quota + ?", total),
		"aff_frozen_quota": gorm.Expr("CASE WHEN aff_frozen_quota >= ? THEN aff_frozen_quota - ? ELSE 0 END", total, total),
	}).Error; err != nil {
		return 0, err
	}
	return total, nil
}

// ThawAffiliateQuota moves all matured entries to the available balance.
func ThawAffiliateQuota(userID int) (int, error) {
	var thawed int
	err := DB.Transaction(func(tx *gorm.DB) error {
		var err error
		thawed, err = thawAffiliateQuotaTx(tx, userID, common.GetTimestamp())
		return err
	})
	return thawed, err
}

func recordAffiliateTransferTx(tx *gorm.DB, user *User, amount int) error {
	if tx == nil || user == nil || amount <= 0 {
		return nil
	}
	opID := affiliateTransferOperationID(user.Id)
	return tx.Create(&AffiliateLedger{
		UserID:               user.Id,
		Action:               AffiliateLedgerActionTransfer,
		Amount:               amount,
		OperationID:          &opID,
		BalanceAfter:         user.Quota,
		AffQuotaAfter:        user.AffQuota,
		AffFrozenQuotaAfter:  user.AffFrozenQuota,
		AffHistoryQuotaAfter: user.AffHistoryQuota,
	}).Error
}

func ListAffiliateLedger(userID int, pageInfo *common.PageInfo, action string) ([]*AffiliateLedger, int64, error) {
	if userID <= 0 {
		return []*AffiliateLedger{}, 0, nil
	}
	query := DB.Model(&AffiliateLedger{}).Where("user_id = ?", userID)
	if action = strings.TrimSpace(action); action != "" {
		query = query.Where("action = ?", action)
	}
	var total int64
	if err := query.Count(&total).Error; err != nil {
		return nil, 0, err
	}
	var rows []*AffiliateLedger
	if err := query.Order("id DESC").Limit(pageInfo.GetPageSize()).Offset(pageInfo.GetStartIdx()).Find(&rows).Error; err != nil {
		return nil, 0, err
	}
	hydrateAffiliateLedgerNames(rows)
	return rows, total, nil
}

// ListAffiliateInvitees returns every account directly attributed to an
// inviter, including invitees that have not paid yet. Rebate rows are
// aggregated in Go to keep the query portable across SQLite, MySQL and
// PostgreSQL deployments.
func ListAffiliateInvitees(inviterID int) ([]*AffiliateInviteeSummary, error) {
	if inviterID <= 0 {
		return []*AffiliateInviteeSummary{}, nil
	}
	var ledgers []AffiliateLedger
	if err := DB.Where("user_id = ? AND action = ?", inviterID, AffiliateLedgerActionAccrue).
		Order("id ASC").Find(&ledgers).Error; err != nil {
		return nil, err
	}
	historicalInviteeIDs := make([]int, 0, len(ledgers))
	seenInviteeIDs := make(map[int]struct{}, len(ledgers))
	for _, row := range ledgers {
		if row.SourceUserID <= 0 {
			continue
		}
		if _, seen := seenInviteeIDs[row.SourceUserID]; seen {
			continue
		}
		seenInviteeIDs[row.SourceUserID] = struct{}{}
		historicalInviteeIDs = append(historicalInviteeIDs, row.SourceUserID)
	}
	var users []User
	query := DB.Select("id, username, email, created_at").Where("inviter_id = ?", inviterID)
	if len(historicalInviteeIDs) > 0 {
		query = query.Or("id IN ?", historicalInviteeIDs)
	}
	if err := query.Order("created_at DESC, id DESC").Find(&users).Error; err != nil {
		return nil, err
	}
	if len(users) == 0 {
		return []*AffiliateInviteeSummary{}, nil
	}
	type aggregate struct {
		count       int
		paid        float64
		currency    string
		rebate      int
		lastPaidAt  int64
		currencySet bool
	}
	aggregates := make(map[int]*aggregate, len(users))
	for _, row := range ledgers {
		if row.SourceUserID <= 0 {
			continue
		}
		a := aggregates[row.SourceUserID]
		if a == nil {
			a = &aggregate{}
			aggregates[row.SourceUserID] = a
		}
		a.count++
		if row.PaymentAmount > 0 {
			a.paid += row.PaymentAmount
		}
		if row.Amount > 0 {
			a.rebate += row.Amount
		}
		if row.CreatedAt > a.lastPaidAt {
			a.lastPaidAt = row.CreatedAt
		}
		currency := strings.ToUpper(strings.TrimSpace(row.PaymentCurrency))
		if currency != "" {
			if !a.currencySet {
				a.currency = currency
				a.currencySet = true
			} else if a.currency != currency {
				a.currency = "MIXED"
			}
		}
	}
	result := make([]*AffiliateInviteeSummary, 0, len(users))
	for _, user := range users {
		a := aggregates[user.Id]
		item := &AffiliateInviteeSummary{
			UserID:    user.Id,
			Username:  user.Username,
			Email:     maskAffiliateEmail(user.Email),
			CreatedAt: user.CreatedAt,
		}
		if a != nil {
			item.RebateCount = a.count
			item.TotalPaidAmount = a.paid
			item.TotalPaidCurrency = a.currency
			item.TotalRebate = a.rebate
			item.LastPaidAt = a.lastPaidAt
		}
		result = append(result, item)
	}
	return result, nil
}

func maskAffiliateEmail(email string) string {
	email = strings.TrimSpace(email)
	parts := strings.SplitN(email, "@", 2)
	if len(parts) != 2 || parts[0] == "" || parts[1] == "" {
		return email
	}
	local := parts[0]
	if len(local) <= 2 {
		return local[:1] + "***@" + parts[1]
	}
	return local[:2] + "***@" + parts[1]
}

func ListAllAffiliateLedger(userID, sourceUserID int, action string, pageInfo *common.PageInfo) ([]*AffiliateLedger, int64, error) {
	query := DB.Model(&AffiliateLedger{})
	if userID > 0 {
		query = query.Where("user_id = ?", userID)
	}
	if sourceUserID > 0 {
		query = query.Where("source_user_id = ?", sourceUserID)
	}
	if action = strings.TrimSpace(action); action != "" {
		query = query.Where("action = ?", action)
	}
	var total int64
	if err := query.Count(&total).Error; err != nil {
		return nil, 0, err
	}
	var rows []*AffiliateLedger
	if err := query.Order("id DESC").Limit(pageInfo.GetPageSize()).Offset(pageInfo.GetStartIdx()).Find(&rows).Error; err != nil {
		return nil, 0, err
	}
	hydrateAffiliateLedgerNames(rows)
	return rows, total, nil
}

func hydrateAffiliateLedgerNames(rows []*AffiliateLedger) {
	if len(rows) == 0 {
		return
	}
	ids := make([]int, 0, len(rows)*2)
	seen := make(map[int]struct{}, len(rows)*2)
	for _, row := range rows {
		for _, id := range []int{row.UserID, row.SourceUserID} {
			if id > 0 {
				if _, ok := seen[id]; !ok {
					seen[id] = struct{}{}
					ids = append(ids, id)
				}
			}
		}
	}
	type identity struct {
		ID          int
		Username    string
		DisplayName string
	}
	var users []identity
	if err := DB.Model(&User{}).Select("id, username, display_name").Where("id IN ?", ids).Find(&users).Error; err != nil {
		return
	}
	byID := make(map[int]identity, len(users))
	for _, user := range users {
		byID[user.ID] = user
	}
	for _, row := range rows {
		if inviter, ok := byID[row.UserID]; ok {
			row.InviterUsername = inviter.Username
			row.InviterDisplayName = inviter.DisplayName
		}
		if invitee, ok := byID[row.SourceUserID]; ok {
			row.InviteeUsername = invitee.Username
			row.InviteeDisplayName = invitee.DisplayName
		}
	}
}
