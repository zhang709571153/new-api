package controller

import (
	"errors"
	"github.com/QuantumNous/new-api/common"
	"github.com/QuantumNous/new-api/model"
	"github.com/gin-gonic/gin"
	"github.com/shopspring/decimal"
	"strconv"
)

func AdminSetWorkspaceSubscription(c *gin.Context) {
	userID, err := strconv.Atoi(c.Param("id"))
	if err != nil || userID <= 0 {
		common.ApiError(c, errors.New("用户无效"))
		return
	}
	target, err := model.GetUserById(userID, false)
	if err != nil || !canManageTargetRole(c.GetInt("role"), target.Role) {
		common.ApiError(c, errors.New("无权修改该用户的额度"))
		return
	}
	var request struct {
		MonthlyUSD decimal.Decimal `json:"monthly_usd"`
		WeeklyUSD  decimal.Decimal `json:"weekly_usd"`
	}
	if err := common.DecodeJson(c.Request.Body, &request); err != nil {
		common.ApiError(c, errors.New("额度参数无效"))
		return
	}
	monthly, err := common.WalletQuotaFromDecimalStrict(request.MonthlyUSD.Mul(decimal.NewFromFloat(common.QuotaPerUnit)))
	if err != nil {
		common.ApiError(c, errors.New("月额度超出范围"))
		return
	}
	weekly, err := common.WalletQuotaFromDecimalStrict(request.WeeklyUSD.Mul(decimal.NewFromFloat(common.QuotaPerUnit)))
	if err != nil {
		common.ApiError(c, errors.New("周限额超出范围"))
		return
	}
	result, err := model.SetWorkspaceSubscription(userID, int64(monthly), int64(weekly))
	if err != nil {
		common.ApiError(c, err)
		return
	}
	recordManageAuditFor(c, userID, "subscription.allowance_update", map[string]any{"subscription_id": result.Id, "monthly_quota": monthly, "weekly_quota": weekly})
	c.Header("Cache-Control", "no-store")
	common.ApiSuccess(c, result)
}
