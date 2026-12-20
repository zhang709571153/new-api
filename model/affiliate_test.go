package model

import (
	"testing"
	"time"

	"github.com/QuantumNous/new-api/common"
	"github.com/QuantumNous/new-api/setting/operation_setting"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
	"gorm.io/gorm"
)

func setupAffiliateLedgerTest(t *testing.T) {
	t.Helper()
	require.NoError(t, DB.AutoMigrate(&User{}, &AffiliateLedger{}, &SubscriptionPlan{}, &SubscriptionOrder{}, &UserSubscription{}, &TopUp{}))
	DB.Exec("DELETE FROM affiliate_ledgers")
	DB.Exec("DELETE FROM users")
	DB.Exec("DELETE FROM subscription_orders")
	DB.Exec("DELETE FROM subscription_plans")
	DB.Exec("DELETE FROM user_subscriptions")
	DB.Exec("DELETE FROM top_ups")
	previous := *operation_setting.GetAffiliateSetting()
	previousRate := operation_setting.USDExchangeRate
	setting := operation_setting.GetAffiliateSetting()
	setting.Enabled = true
	setting.RebateRatePercent = 20
	setting.FreezeHours = 0
	operation_setting.USDExchangeRate = 7
	t.Cleanup(func() {
		*operation_setting.GetAffiliateSetting() = previous
		operation_setting.USDExchangeRate = previousRate
		DB.Exec("DELETE FROM affiliate_ledgers")
		DB.Exec("DELETE FROM users")
		DB.Exec("DELETE FROM subscription_orders")
		DB.Exec("DELETE FROM subscription_plans")
		DB.Exec("DELETE FROM user_subscriptions")
		DB.Exec("DELETE FROM top_ups")
	})
}

func createAffiliateTestUsers(t *testing.T) (*User, *User) {
	t.Helper()
	inviter := &User{Id: 9101, Username: "affiliate-inviter", AffCode: "affiliate-inviter-code", Status: common.UserStatusEnabled}
	invitee := &User{Id: 9102, Username: "affiliate-invitee", AffCode: "affiliate-invitee-code", InviterId: inviter.Id, Status: common.UserStatusEnabled}
	require.NoError(t, DB.Create(inviter).Error)
	require.NoError(t, DB.Create(invitee).Error)
	return inviter, invitee
}

func TestRecordAffiliateRebateFreezeAndIdempotency(t *testing.T) {
	setupAffiliateLedgerTest(t)
	inviter, invitee := createAffiliateTestUsers(t)
	operation_setting.GetAffiliateSetting().FreezeHours = 1

	var applied bool
	err := DB.Transaction(func(tx *gorm.DB) error {
		var err error
		applied, err = RecordAffiliateRebateTx(tx, invitee.Id, PaymentProviderEpay, 70, "CNY", "topup", 1201, "affiliate-topup-1201")
		return err
	})
	require.NoError(t, err)
	assert.True(t, applied)

	var got User
	require.NoError(t, DB.First(&got, inviter.Id).Error)
	assert.Equal(t, 0, got.AffQuota)
	assert.Equal(t, 1_000_000, got.AffFrozenQuota)
	assert.Equal(t, 1_000_000, got.AffHistoryQuota)
	var ledger AffiliateLedger
	require.NoError(t, DB.Where("source_order_id = ?", 1201).First(&ledger).Error)
	assert.Equal(t, AffiliateLedgerActionAccrue, ledger.Action)
	assert.Equal(t, 1_000_000, ledger.Amount)
	assert.Greater(t, ledger.FrozenUntil, common.GetTimestamp())

	err = DB.Transaction(func(tx *gorm.DB) error {
		var err error
		applied, err = RecordAffiliateRebateTx(tx, invitee.Id, PaymentProviderEpay, 70, "CNY", "topup", 1201, "affiliate-topup-1201")
		return err
	})
	require.NoError(t, err)
	assert.False(t, applied)
	var count int64
	require.NoError(t, DB.Model(&AffiliateLedger{}).Where("operation_id = ?", *ledger.OperationID).Count(&count).Error)
	assert.Equal(t, int64(1), count)

	// Balance-funded orders never accrue merchant invitation rewards.
	err = DB.Transaction(func(tx *gorm.DB) error {
		var err error
		applied, err = RecordAffiliateRebateTx(tx, invitee.Id, PaymentProviderBalance, 70, "CNY", "subscription", 1202, "affiliate-balance-1202")
		return err
	})
	require.NoError(t, err)
	assert.False(t, applied)
}

func TestThawAndTransferAffiliateQuotaWritesSnapshots(t *testing.T) {
	setupAffiliateLedgerTest(t)
	inviter, _ := createAffiliateTestUsers(t)
	const amount = 1_000_000
	past := time.Now().Add(-time.Hour).Unix()
	require.NoError(t, DB.Model(&User{}).Where("id = ?", inviter.Id).Updates(map[string]any{
		"aff_frozen_quota": amount,
		"aff_history":      amount,
	}).Error)
	require.NoError(t, DB.Create(&AffiliateLedger{
		UserID:        inviter.Id,
		Action:        AffiliateLedgerActionAccrue,
		Amount:        amount,
		FrozenUntil:   past,
		SourceOrderID: 1301,
	}).Error)

	thawed, err := ThawAffiliateQuota(inviter.Id)
	require.NoError(t, err)
	assert.Equal(t, amount, thawed)
	var thawedUser User
	require.NoError(t, DB.First(&thawedUser, inviter.Id).Error)
	assert.Equal(t, amount, thawedUser.AffQuota)
	assert.Equal(t, 0, thawedUser.AffFrozenQuota)

	require.NoError(t, thawedUser.TransferAffQuotaToQuota(amount))
	var transferred User
	require.NoError(t, DB.First(&transferred, inviter.Id).Error)
	assert.Equal(t, amount, transferred.Quota)
	assert.Equal(t, 0, transferred.AffQuota)
	var transfer AffiliateLedger
	require.NoError(t, DB.Where("user_id = ? AND action = ?", inviter.Id, AffiliateLedgerActionTransfer).First(&transfer).Error)
	assert.Equal(t, amount, transfer.Amount)
	assert.Equal(t, amount, transfer.BalanceAfter)
	assert.Equal(t, 0, transfer.AffQuotaAfter)
}

func TestSubscriptionMerchantCompletionAccruesAffiliateOnce(t *testing.T) {
	setupAffiliateLedgerTest(t)
	_, invitee := createAffiliateTestUsers(t)
	require.NoError(t, DB.Create(&SubscriptionPlan{
		Id:            9201,
		Title:         "Affiliate test plan",
		PriceAmount:   70,
		Currency:      "CNY",
		DurationUnit:  SubscriptionDurationMonth,
		DurationValue: 1,
		Enabled:       true,
		TotalAmount:   10_000_000,
	}).Error)
	order := &SubscriptionOrder{
		UserId:          invitee.Id,
		PlanId:          9201,
		Money:           70,
		Currency:        "CNY",
		FundingScope:    SubscriptionFundingScopePersonal,
		TradeNo:         "affiliate-subscription-9201",
		PaymentMethod:   "wxpay",
		PaymentProvider: PaymentProviderEpay,
		Status:          common.TopUpStatusPending,
		CreateTime:      common.GetTimestamp(),
	}
	require.NoError(t, DB.Create(order).Error)
	require.NoError(t, CompleteSubscriptionOrder(order.TradeNo, "", PaymentProviderEpay, ""))

	var inviter User
	require.NoError(t, DB.First(&inviter, 9101).Error)
	assert.Equal(t, 1_000_000, inviter.AffQuota)
	var ledger AffiliateLedger
	require.NoError(t, DB.Where("source_order_type = ?", "subscription").First(&ledger).Error)
	assert.Equal(t, order.Id, ledger.SourceOrderID)

	// A repeated provider callback is idempotent at the order boundary and does
	// not create another affiliate row.
	require.NoError(t, CompleteSubscriptionOrder(order.TradeNo, "", PaymentProviderEpay, ""))
	var count int64
	require.NoError(t, DB.Model(&AffiliateLedger{}).Where("source_order_type = ?", "subscription").Count(&count).Error)
	assert.Equal(t, int64(1), count)
}

func TestListAffiliateInviteesIncludesPendingUsersAndAggregatesRebates(t *testing.T) {
	setupAffiliateLedgerTest(t)
	inviter, invitee := createAffiliateTestUsers(t)
	second := &User{
		Id:        9103,
		Username:  "affiliate-pending",
		Email:     "pending@example.com",
		InviterId: inviter.Id,
		Status:    common.UserStatusEnabled,
		CreatedAt: 101,
	}
	require.NoError(t, DB.Create(second).Error)
	require.NoError(t, DB.Model(&User{}).Where("id = ?", invitee.Id).Updates(map[string]any{
		"email":      "invitee@example.com",
		"created_at": 100,
	}).Error)
	require.NoError(t, DB.Create(&AffiliateLedger{
		UserID:          inviter.Id,
		SourceUserID:    invitee.Id,
		Action:          AffiliateLedgerActionAccrue,
		Amount:          250,
		PaymentAmount:   70,
		PaymentCurrency: "CNY",
		CreatedAt:       200,
	}).Error)
	replacementInviter := &User{
		Id:       9104,
		Username: "affiliate-reassigned-owner",
		AffCode:  "affiliate-reassigned-owner-code",
		Status:   common.UserStatusEnabled,
	}
	require.NoError(t, DB.Create(replacementInviter).Error)
	require.NoError(t, DB.Model(&User{}).Where("id = ?", invitee.Id).Update("inviter_id", replacementInviter.Id).Error)

	rows, err := ListAffiliateInvitees(inviter.Id)
	require.NoError(t, err)
	require.Len(t, rows, 2)
	assert.Equal(t, second.Id, rows[0].UserID)
	assert.Equal(t, invitee.Id, rows[1].UserID)
	assert.Equal(t, "in***@example.com", rows[1].Email)
	assert.Equal(t, 1, rows[1].RebateCount)
	assert.Equal(t, float64(70), rows[1].TotalPaidAmount)
	assert.Equal(t, "CNY", rows[1].TotalPaidCurrency)
	assert.Equal(t, 250, rows[1].TotalRebate)
}
