package controller

import (
	"strconv"
	"strings"

	"github.com/QuantumNous/new-api/common"
	"github.com/QuantumNous/new-api/model"
	"github.com/QuantumNous/new-api/setting/operation_setting"
	"github.com/gin-gonic/gin"
)

// GetAffiliateSummary exposes the legacy referral totals plus the migrated
// frozen bucket. The existing GET /api/user/aff endpoint remains a string-only
// code response for old clients.
func GetAffiliateSummary(c *gin.Context) {
	if _, err := model.ThawAffiliateQuota(c.GetInt("id")); err != nil {
		common.ApiError(c, err)
		return
	}
	user, err := model.GetSelfUserById(c.GetInt("id"))
	if err != nil {
		common.ApiError(c, err)
		return
	}
	setting := operation_setting.GetAffiliateSetting()
	invitees, err := model.ListAffiliateInvitees(c.GetInt("id"))
	if err != nil {
		common.ApiError(c, err)
		return
	}
	rebatedInvitees := 0
	totalRebateOrders := 0
	var totalInviteePaid float64
	paidCurrency := ""
	for _, invitee := range invitees {
		if invitee.RebateCount > 0 {
			rebatedInvitees++
		}
		totalRebateOrders += invitee.RebateCount
		totalInviteePaid += invitee.TotalPaidAmount
		if invitee.TotalPaidCurrency != "" {
			if paidCurrency == "" {
				paidCurrency = invitee.TotalPaidCurrency
			} else if paidCurrency != invitee.TotalPaidCurrency {
				paidCurrency = "MIXED"
			}
		}
	}
	rate := 0.0
	if user.AffRebateRatePercent != nil {
		rate = *user.AffRebateRatePercent
	} else if setting != nil {
		rate = setting.RebateRatePercent
	}
	data := gin.H{
		"aff_code":                      user.AffCode,
		"aff_count":                     user.AffCount,
		"aff_quota":                     user.AffQuota,
		"aff_frozen_quota":              user.AffFrozenQuota,
		"aff_history_quota":             user.AffHistoryQuota,
		"inviter_id":                    user.InviterId,
		"affiliate_enabled":             setting != nil && setting.Enabled,
		"effective_rebate_rate_percent": rate,
		"rebate_rate_percent":           rate,
		"rebated_invitee_count":         rebatedInvitees,
		"total_rebate_orders":           totalRebateOrders,
		"total_invitee_paid_amount":     totalInviteePaid,
		"total_invitee_paid_currency":   paidCurrency,
		"invitees":                      invitees,
	}
	common.ApiSuccess(c, data)
}

func GetAffiliateLedger(c *gin.Context) {
	userID := c.GetInt("id")
	if _, err := model.ThawAffiliateQuota(userID); err != nil {
		common.ApiError(c, err)
		return
	}
	pageInfo := common.GetPageQuery(c)
	rows, total, err := model.ListAffiliateLedger(userID, pageInfo, c.Query("action"))
	if err != nil {
		common.ApiError(c, err)
		return
	}
	pageInfo.SetTotal(int(total))
	pageInfo.SetItems(rows)
	common.ApiSuccess(c, pageInfo)
}

// GetAllAffiliateLedger is the administrator audit view. It exposes IDs,
// amounts and order attribution only. Provider credentials and route details
// are not stored on or returned by AffiliateLedger.
func GetAllAffiliateLedger(c *gin.Context) {
	pageInfo := common.GetPageQuery(c)
	parseID := func(name string) int {
		value, _ := strconv.Atoi(strings.TrimSpace(c.Query(name)))
		if value < 0 {
			return 0
		}
		return value
	}
	rows, total, err := model.ListAllAffiliateLedger(parseID("user_id"), parseID("source_user_id"), c.Query("action"), pageInfo)
	if err != nil {
		common.ApiError(c, err)
		return
	}
	pageInfo.SetTotal(int(total))
	pageInfo.SetItems(rows)
	common.ApiSuccess(c, pageInfo)
}
