package service

import (
	"errors"
	"slices"
	"strings"
	"unicode/utf8"

	"github.com/QuantumNous/new-api/common"
	"github.com/QuantumNous/new-api/model"
	"github.com/shopspring/decimal"
	"gorm.io/gorm"
)

type WorkspaceKey struct {
	ID        int    `json:"id"`
	MaskedKey string `json:"masked_key"`
	Status    int    `json:"status"`
}

type WorkspaceSummary struct {
	Mode            string                      `json:"mode"`
	BalanceUSD      float64                     `json:"balance_usd"`
	UsedUSD         float64                     `json:"used_usd"`
	APIKey          *WorkspaceKey               `json:"api_key"`
	Team            *model.WorkspaceTeam        `json:"team"`
	PaygoBalanceUSD float64                     `json:"paygo_balance_usd"`
	Subscriptions   []model.SubscriptionSummary `json:"subscriptions"`
	model.WorkspaceUsage
}

type WorkspaceMemberView struct {
	UserID         int     `json:"user_id"`
	Username       string  `json:"username"`
	DisplayName    string  `json:"display_name"`
	Status         int     `json:"status"`
	IsOwner        bool    `json:"is_owner"`
	BalanceUSD     float64 `json:"balance_usd"`
	AllowanceUSD   float64 `json:"allowance_usd"`
	UsedUSD        float64 `json:"used_usd"`
	WeeklyLimitUSD float64 `json:"weekly_limit_usd"`
	WeeklyUsedUSD  float64 `json:"weekly_used_usd"`
	WeeklyResetAt  int64   `json:"weekly_reset_at"`
	MaskedKey      string  `json:"masked_key"`
	model.WorkspaceUsage
}

type WorkspaceTeamView struct {
	Team           *model.WorkspaceTeam        `json:"team"`
	PoolBalanceUSD *float64                    `json:"pool_balance_usd,omitempty"`
	Members        []WorkspaceMemberView       `json:"members"`
	Subscriptions  []model.SubscriptionSummary `json:"subscriptions"`
}

func GetWorkspaceSummary(userID int) (*WorkspaceSummary, error) {
	user, err := model.GetUserById(userID, false)
	if err != nil {
		return nil, err
	}
	member, team, err := model.FindWorkspaceMembership(userID)
	if err != nil {
		return nil, err
	}
	token, err := model.GetWorkspaceKey(userID, false)
	if err != nil {
		return nil, err
	}
	result := &WorkspaceSummary{Mode: "personal", BalanceUSD: float64(max(0, user.Quota)) / common.QuotaPerUnit, UsedUSD: float64(user.UsedQuota) / common.QuotaPerUnit, Team: team}
	var available float64
	var subscriptions []model.SubscriptionSummary
	if team != nil {
		available, subscriptions, err = model.WorkspaceTeamFunding(team)
	} else {
		available, subscriptions, err = model.WorkspaceFunding(userID)
	}
	if err != nil {
		return nil, err
	}
	result.BalanceUSD, result.Subscriptions = available, subscriptions
	result.PaygoBalanceUSD = float64(max(0, user.Quota)) / common.QuotaPerUnit
	if team != nil {
		result.Mode = "owner"
		if token != nil {
			result.APIKey = &WorkspaceKey{ID: token.Id, MaskedKey: "sk-" + token.GetMaskedKey(), Status: token.Status}
		}
		if team.OwnerUserID != userID {
			result.Mode = "member"
			owner, err := model.GetWorkspaceAccountSnapshot(team.OwnerUserID)
			if err != nil {
				return nil, err
			}
			teamSubMode := len(subscriptions) > 0 || team.SeatLimit > 0
			if teamSubMode {
				var teamResetAt int64
				if len(subscriptions) > 0 && subscriptions[0].Subscription != nil {
					teamResetAt = subscriptions[0].Subscription.WeeklyResetAt
				}
				memberCopy := *member
				memberCopy.RefreshWeeklyWindow(common.GetTimestamp(), teamResetAt)
				switch {
				case memberCopy.WeeklyQuotaLimit == 0:
					result.BalanceUSD = 0
				case memberCopy.WeeklyQuotaLimit > 0:
					remain := float64(max(int64(0), memberCopy.WeeklyQuotaLimit-memberCopy.WeeklyQuotaUsed)) / common.QuotaPerUnit
					result.BalanceUSD = max(0, min(remain, available))
				default:
					result.BalanceUSD = max(0, available)
				}
				if member.Status != common.UserStatusEnabled || token == nil || token.Status == common.TokenStatusDisabled || owner.Status != common.UserStatusEnabled {
					result.BalanceUSD = 0
				}
				if token != nil {
					result.WorkspaceUsage, err = model.GetWorkspaceTeamUsage(team.OwnerUserID, token.Id)
					if err != nil {
						return nil, err
					}
					result.UsedUSD = float64(result.WorkspaceUsage.UsedQuota) / common.QuotaPerUnit
				} else {
					result.UsedUSD = 0
				}
				return result, nil
			}
			tokenRemain := 0
			tokenUsed := 0
			tokenID := 0
			tokenDisabled := true
			if token != nil {
				tokenRemain = token.RemainQuota
				tokenUsed = token.UsedQuota
				tokenID = token.Id
				tokenDisabled = token.Status == common.TokenStatusDisabled
			}
			result.BalanceUSD = max(0, min(float64(tokenRemain)/common.QuotaPerUnit, available))
			result.PaygoBalanceUSD = 0
			if member.Status != common.UserStatusEnabled || tokenDisabled || owner.Status != common.UserStatusEnabled {
				result.BalanceUSD = 0
			}
			result.UsedUSD = float64(tokenUsed) / common.QuotaPerUnit
			result.WorkspaceUsage, err = model.GetWorkspaceTeamUsage(team.OwnerUserID, tokenID)
			return result, err
		}
		if token != nil {
			result.WorkspaceUsage, err = model.GetWorkspaceTeamUsage(team.OwnerUserID, token.Id)
			return result, err
		}
	}
	if token != nil {
		result.APIKey = &WorkspaceKey{ID: token.Id, MaskedKey: "sk-" + token.GetMaskedKey(), Status: token.Status}
	}
	result.WorkspaceUsage, err = model.GetWorkspaceUsage(0, userID)
	return result, err
}

func CreateWorkspaceTeam(userID int, name string) (*model.WorkspaceTeam, error) {
	name = strings.TrimSpace(name)
	if name == "" || utf8.RuneCountInString(name) > 40 {
		return nil, errors.New("团队名称须为 1–40 个字")
	}
	return model.CreateWorkspaceTeam(userID, name)
}

// Membership permits viewing team usage. Key access and writes remain owner-only.
func GetWorkspaceTeamView(userID int, adminTeamID int) (*WorkspaceTeamView, error) {
	var team *model.WorkspaceTeam
	if adminTeamID > 0 {
		team = &model.WorkspaceTeam{}
		if err := model.DB.First(team, adminTeamID).Error; err != nil {
			return nil, err
		}
	} else {
		_, found, err := model.FindWorkspaceMembership(userID)
		if err != nil || found == nil {
			return nil, err
		}
		team = found
	}
	owner, err := model.GetWorkspaceAccountSnapshot(team.OwnerUserID)
	if err != nil {
		return nil, err
	}
	result := &WorkspaceTeamView{Team: team, Members: []WorkspaceMemberView{}}
	query := model.DB.Where("team_id = ?", team.ID)
	balance, subscriptions, err := model.WorkspaceTeamFunding(team)
	if err != nil {
		return nil, err
	}
	result.Subscriptions = subscriptions
	result.PoolBalanceUSD = &balance
	var members []model.WorkspaceMember
	if err := query.Order("created_at, user_id").Find(&members).Error; err != nil {
		return nil, err
	}
	slices.SortStableFunc(members, func(a, b model.WorkspaceMember) int {
		aOwner := a.UserID == team.OwnerUserID
		bOwner := b.UserID == team.OwnerUserID
		if aOwner != bOwner {
			if aOwner {
				return -1
			}
			return 1
		}
		return 0
	})
	team.SeatUsed = len(members)
	var teamSubResetAt int64
	if len(subscriptions) > 0 && subscriptions[0].Subscription != nil {
		teamSubResetAt = subscriptions[0].Subscription.WeeklyResetAt
	}
	teamSubMode := len(subscriptions) > 0 || team.SeatLimit > 0
	now := common.GetTimestamp()
	for _, member := range members {
		user, err := model.GetWorkspaceAccountSnapshot(member.UserID)
		if err != nil {
			return nil, err
		}
		var token model.Token
		err = model.DB.Unscoped().Where("id = ? AND user_id = ? AND workspace_user_id = ?", member.TokenID, owner.Id, member.UserID).First(&token).Error
		if err != nil && !errors.Is(err, gorm.ErrRecordNotFound) {
			return nil, err
		}
		if errors.Is(err, gorm.ErrRecordNotFound) || token.DeletedAt.Valid {
			token = model.Token{Id: member.TokenID, Status: common.TokenStatusDisabled}
		}
		memberCopy := member
		memberCopy.RefreshWeeklyWindow(now, teamSubResetAt)
		weeklyLimitUSD := -1.0
		if memberCopy.WeeklyQuotaLimit >= 0 {
			weeklyLimitUSD = float64(memberCopy.WeeklyQuotaLimit) / common.QuotaPerUnit
		}
		weeklyUsedUSD := float64(max(int64(0), memberCopy.WeeklyQuotaUsed)) / common.QuotaPerUnit
		row := WorkspaceMemberView{
			UserID:         user.Id,
			Username:       user.Username,
			DisplayName:    user.DisplayName,
			Status:         member.Status,
			IsOwner:        user.Id == owner.Id,
			WeeklyLimitUSD: weeklyLimitUSD,
			WeeklyUsedUSD:  weeklyUsedUSD,
			WeeklyResetAt:  memberCopy.WeeklyResetAt,
		}
		if token.Key != "" && (adminTeamID > 0 || userID == owner.Id || userID == member.UserID) {
			row.MaskedKey = "sk-" + token.GetMaskedKey()
		}
		if teamSubMode {
			switch {
			case memberCopy.WeeklyQuotaLimit < 0:
				row.AllowanceUSD = balance
				row.BalanceUSD = balance
			case memberCopy.WeeklyQuotaLimit == 0:
				row.AllowanceUSD = 0
				row.BalanceUSD = 0
			default:
				row.AllowanceUSD = weeklyLimitUSD
				remain := float64(max(int64(0), memberCopy.WeeklyQuotaLimit-memberCopy.WeeklyQuotaUsed)) / common.QuotaPerUnit
				row.BalanceUSD = max(0, min(remain, balance))
			}
		} else {
			capQuota := token.RemainQuota
			row.AllowanceUSD = float64(max(0, capQuota)) / common.QuotaPerUnit
			row.BalanceUSD = max(0, min(float64(capQuota)/common.QuotaPerUnit, balance))
			if row.IsOwner {
				row.AllowanceUSD, row.BalanceUSD = balance, balance
			}
		}
		if member.Status != common.UserStatusEnabled || user.Status != common.UserStatusEnabled || owner.Status != common.UserStatusEnabled || token.Status == common.TokenStatusDisabled {
			row.Status = common.UserStatusDisabled
			row.BalanceUSD = 0
		}
		row.WorkspaceUsage, err = model.GetWorkspaceTeamUsage(owner.Id, token.Id)
		if err != nil {
			return nil, err
		}
		row.UsedUSD = float64(row.UsedQuota) / common.QuotaPerUnit
		result.Members = append(result.Members, row)
	}
	return result, nil
}

type WorkspaceMemberUpdate struct {
	AllowanceUSD   *decimal.Decimal `json:"allowance_usd"`
	WeeklyLimitUSD *decimal.Decimal `json:"weekly_limit_usd"`
	Status         *int             `json:"status"`
}

func UpdateWorkspaceMember(ownerID, memberID int, request WorkspaceMemberUpdate) error {
	if request.AllowanceUSD == nil && request.WeeklyLimitUSD == nil && request.Status == nil {
		return errors.New("请填写成员额度或状态")
	}
	if request.Status != nil && *request.Status != common.UserStatusEnabled && *request.Status != common.UserStatusDisabled {
		return errors.New("成员状态无效")
	}
	var quota *int
	if request.AllowanceUSD != nil {
		if request.AllowanceUSD.IsNegative() || request.AllowanceUSD.GreaterThan(decimal.NewFromInt(1_000_000_000)) {
			return errors.New("额度须为 0–1000000000 美元")
		}
		value, err := common.WalletQuotaFromDecimalStrict(request.AllowanceUSD.Mul(decimal.NewFromFloat(common.QuotaPerUnit)))
		if err != nil {
			return errors.New("额度超出允许范围")
		}
		quota = &value
	}
	var weeklyLimit *int64
	if request.WeeklyLimitUSD != nil {
		switch {
		case request.WeeklyLimitUSD.Equal(decimal.NewFromInt(-1)):
			v := int64(-1)
			weeklyLimit = &v
		case request.WeeklyLimitUSD.IsZero():
			v := int64(0)
			weeklyLimit = &v
		case request.WeeklyLimitUSD.IsPositive():
			if request.WeeklyLimitUSD.GreaterThan(decimal.NewFromInt(1_000_000_000)) {
				return errors.New("周上限须为 0–1000000000 美元（或 -1 表示不限额）")
			}
			value, err := common.WalletQuotaFromDecimalStrict(request.WeeklyLimitUSD.Mul(decimal.NewFromFloat(common.QuotaPerUnit)).Ceil())
			if err != nil || value <= 0 {
				return errors.New("周上限超出允许范围")
			}
			v := int64(value)
			weeklyLimit = &v
		default:
			return errors.New("周上限须为 0–1000000000 美元（或 -1 表示不限额）")
		}
	}
	return model.UpdateWorkspaceMember(ownerID, memberID, quota, request.Status, weeklyLimit)
}
