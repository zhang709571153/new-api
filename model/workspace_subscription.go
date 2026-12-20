package model

import (
	"errors"
	"github.com/QuantumNous/new-api/common"
	"gorm.io/gorm"
)

// SetWorkspaceSubscription reuses upstream subscription funding, expiry and
// settlement. It grants service credit only; it never charges or renews payment.
func SetWorkspaceSubscription(userID int, monthly, weekly int64) (*UserSubscription, error) {
	if userID <= 0 || monthly <= 0 || monthly > common.MaxWalletQuota || weekly <= 0 || weekly > monthly {
		return nil, errors.New("月额度和周限额必须大于零，且周限额不能超过月额度")
	}
	var result UserSubscription
	err := DB.Transaction(func(tx *gorm.DB) error {
		var user User
		if err := lockForUpdate(tx).First(&user, userID).Error; err != nil {
			return err
		}
		var membership WorkspaceMember
		if err := tx.Where("user_id = ?", userID).Limit(1).Find(&membership).Error; err != nil {
			return err
		}
		if membership.TeamID > 0 {
			var team WorkspaceTeam
			if err := tx.First(&team, membership.TeamID).Error; err != nil {
				return err
			}
			if team.OwnerUserID != userID {
				return errors.New("团队共享订阅，请为团队负责人设置额度")
			}
		}
		now := getDBTimestampTx(tx)
		var active []UserSubscription
		if err := lockForUpdate(tx).Where("team_id = 0 AND user_id = ? AND status = ? AND end_time > ?", userID, "active", now).Find(&active).Error; err != nil {
			return err
		}
		if len(active) > 0 {
			if len(active) != 1 || active[0].Source != "workspace_admin" {
				return errors.New("已有其他订阅，请先在订阅管理中处理")
			}
			result = active[0]
			result.RefreshWeeklyWindow(now)
			result.AmountTotal, result.WeeklyAmount = monthly, weekly
			// Preserve consumed amounts, dates and pending request reservations.
			if err := tx.Save(&result).Error; err != nil {
				return err
			}
		} else {
			var plan SubscriptionPlan
			if err := tx.Where("title = ? AND price_amount = ?", "Realyu 月度额度（管理员开通）", 0).Limit(1).Find(&plan).Error; err != nil {
				return err
			}
			if plan.Id == 0 {
				plan = SubscriptionPlan{Title: "Realyu 月度额度（管理员开通）", Currency: "USD", DurationUnit: SubscriptionDurationMonth, DurationValue: 1, QuotaResetPeriod: SubscriptionResetNever, AllowBalancePay: common.GetPointer(false), AllowWalletOverflow: common.GetPointer(false)}
				if err := tx.Create(&plan).Error; err != nil {
					return err
				}
				if err := tx.Model(&plan).Update("enabled", false).Error; err != nil {
					return err
				}
			}
			created, err := CreateUserSubscriptionFromPlanTx(tx, userID, &plan, "workspace_admin")
			if err != nil {
				return err
			}
			result = *created
			result.AmountTotal, result.WeeklyAmount = monthly, weekly
			result.WeeklyResetAt = result.StartTime + 7*24*3600
			if err := tx.Save(&result).Error; err != nil {
				return err
			}
		}
		setting := user.GetSetting()
		setting.BillingPreference = "subscription_first"
		encoded, err := common.Marshal(setting)
		if err != nil {
			return err
		}
		return tx.Model(&user).Update("setting", string(encoded)).Error
	})
	if err != nil {
		return nil, err
	}
	if err := invalidateUserCache(userID); err != nil {
		common.SysError("subscription user cache invalidation failed")
	}
	return &result, nil
}

// WorkspaceFunding reports personal funding for a standalone user.
func WorkspaceFunding(userID int) (float64, []SubscriptionSummary, error) {
	account, err := GetWorkspaceAccountSnapshot(userID)
	if err != nil {
		return 0, nil, err
	}
	subs, err := GetAllActiveUserSubscriptions(userID)
	if err != nil {
		return 0, nil, err
	}
	available := float64(max(0, account.Quota)) / common.QuotaPerUnit
	for _, item := range subs {
		if !item.Subscription.AllowWalletOverflow {
			available = 0
			break
		}
	}
	for _, item := range subs {
		s := item.Subscription
		remaining := max(int64(0), s.AmountTotal-s.AmountUsed)
		if s.WeeklyAmount > 0 {
			remaining = min(remaining, max(int64(0), s.WeeklyAmount-s.WeeklyUsed))
		}
		available += float64(remaining) / common.QuotaPerUnit
	}
	return available, subs, nil
}

// GetActiveTeamSubscriptions prefers active subscriptions bound to team.ID and
// falls back to legacy owner workspace_admin subscriptions.
func GetActiveTeamSubscriptions(team *WorkspaceTeam) ([]SubscriptionSummary, error) {
	if team == nil || team.ID <= 0 {
		return []SubscriptionSummary{}, nil
	}
	now := common.GetTimestamp()
	var subs []UserSubscription
	if err := DB.Where("team_id = ? AND status = ? AND end_time > ?", team.ID, "active", now).
		Order("end_time desc, id desc").
		Find(&subs).Error; err != nil {
		return nil, err
	}
	if len(subs) == 0 && team.OwnerUserID > 0 {
		if err := DB.Where("team_id = 0 AND user_id = ? AND source = ? AND status = ? AND end_time > ?",
			team.OwnerUserID, "workspace_admin", "active", now).
			Order("end_time desc, id desc").
			Find(&subs).Error; err != nil {
			return nil, err
		}
	}
	return buildSubscriptionSummaries(subs), nil
}

// WorkspaceTeamFunding reports a team's shared subscription pool (or legacy
// manual team wallet when seat_limit == 0 and no team subscription exists),
// without exposing the owner's personal subscriptions or personal wallet on
// team-subscription teams.
func WorkspaceTeamFunding(team *WorkspaceTeam) (float64, []SubscriptionSummary, error) {
	if team == nil {
		return 0, []SubscriptionSummary{}, nil
	}
	owner, err := GetWorkspaceAccountSnapshot(team.OwnerUserID)
	if err != nil {
		return 0, nil, err
	}
	subs, err := GetActiveTeamSubscriptions(team)
	if err != nil {
		return 0, nil, err
	}
	if owner.Status != common.UserStatusEnabled {
		return 0, subs, nil
	}
	if len(subs) > 0 || team.SeatLimit > 0 {
		available := 0.0
		for _, item := range subs {
			s := item.Subscription
			// Team packages are weekly pools. AmountTotal and AmountUsed are
			// retained for historical settlement compatibility, but an exhausted
			// legacy monthly field must not zero a still-available weekly pool.
			remaining := max(int64(0), s.AmountTotal-s.AmountUsed)
			if s.WeeklyAmount > 0 {
				remaining = max(int64(0), s.WeeklyAmount-s.WeeklyUsed)
			}
			available += float64(remaining) / common.QuotaPerUnit
		}
		return available, subs, nil
	}
	return float64(max(0, owner.Quota)) / common.QuotaPerUnit, subs, nil
}
