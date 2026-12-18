package controller

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"sync/atomic"
	"testing"

	"github.com/QuantumNous/new-api/common"
	"github.com/QuantumNous/new-api/constant"
	"github.com/QuantumNous/new-api/middleware"
	"github.com/QuantumNous/new-api/model"
	"github.com/QuantumNous/new-api/relay"
	relaycommon "github.com/QuantumNous/new-api/relay/common"
	"github.com/QuantumNous/new-api/relaykit/dto"
	"github.com/QuantumNous/new-api/service"
	"github.com/QuantumNous/new-api/setting/operation_setting"
	"github.com/QuantumNous/new-api/setting/ratio_setting"
	"github.com/gin-gonic/gin"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestWorkspaceSubscriptionTokenFunding(t *testing.T) {
	setupTeamDatabase(t)
	oldBatch := common.BatchUpdateEnabled
	common.BatchUpdateEnabled = false
	t.Cleanup(func() { common.BatchUpdateEnabled = oldBatch })
	owner := model.User{Username: "funding-owner", Group: "default", Status: 1, Quota: 5000, AffCode: "funding-owner"}
	member := model.User{Username: "funding-member", Group: "default", Status: 1, Quota: 0, AffCode: "funding-member"}
	require.NoError(t, model.DB.Create(&owner).Error)
	require.NoError(t, model.DB.Create(&member).Error)
	_, err := model.CreateWorkspaceTeam(owner.Id, "Funding test")
	require.NoError(t, err)
	invite, _, err := model.CreateWorkspaceInvite(owner.Id)
	require.NoError(t, err)
	require.NoError(t, model.JoinWorkspaceTeam(member.Id, invite))
	allowance := 1000
	weeklyLimit := int64(1000)
	require.NoError(t, model.UpdateWorkspaceMember(owner.Id, member.Id, &allowance, nil, &weeklyLimit))
	token, err := model.GetWorkspaceKey(member.Id, false)
	require.NoError(t, err)
	sub, err := model.SetWorkspaceSubscription(owner.Id, 200, 50)
	require.NoError(t, err)
	router := gin.New()
	router.POST("/v1/responses", middleware.TokenAuth(), func(c *gin.Context) {
		info := relaycommon.GenRelayInfoResponses(c, &dto.OpenAIResponsesRequest{})
		session, apiErr := service.NewBillingSession(c, info, 10)
		if apiErr != nil {
			c.Status(apiErr.StatusCode)
			return
		}
		require.NoError(t, session.Settle(12))
		require.Equal(t, owner.Id, info.UserId)
		require.Equal(t, sub.Id, info.SubscriptionId, "team token must fund from owner's active subscription")
		c.Status(200)
	})
	call := func() *httptest.ResponseRecorder {
		req := httptest.NewRequest("POST", "/v1/responses", strings.NewReader(`{}`))
		req.Header.Set("Authorization", "Bearer "+model.WorkspaceKeyText(token))
		res := httptest.NewRecorder()
		router.ServeHTTP(res, req)
		return res
	}
	require.Equal(t, 200, call().Code)
	require.NoError(t, model.DB.First(sub, sub.Id).Error)
	require.EqualValues(t, 12, sub.AmountUsed)
	require.EqualValues(t, 12, sub.WeeklyUsed)
	_, err = model.SetWorkspaceSubscription(owner.Id, 200, 10)
	require.NoError(t, err)
	require.Equal(t, 403, call().Code, "exhausted subscription must not fall through to PAYGO")
	require.NoError(t, model.DB.First(&owner, owner.Id).Error)
	require.Equal(t, 5000, owner.Quota, "PAYGO wallet is untouched")
}

func TestWorkspaceSubscriptionBudgets(t *testing.T) {
	setupTeamDatabase(t)
	user := model.User{Username: "budget-owner", Group: "default", Role: common.RoleCommonUser, Status: common.UserStatusEnabled, AuthVersion: 1, AffCode: "budget-owner"}
	require.NoError(t, model.DB.Create(&user).Error)
	sub, err := model.SetWorkspaceSubscription(user.Id, 200, 50)
	require.NoError(t, err)
	require.EqualValues(t, 0, sub.AmountUsed)
	consume := func(id string, amount int64) error {
		_, err := model.PreConsumeUserSubscription(id, user.Id, "gpt-6-sol", 0, amount)
		return err
	}
	require.NoError(t, consume("first", 40))
	require.Error(t, model.ReserveUserSubscriptionDelta(sub.Id, 11, "first"))
	require.NoError(t, model.PostConsumeUserSubscriptionDelta(sub.Id, -10, "first"))
	require.Error(t, consume("weekly-denied", 21))
	require.NoError(t, consume("failed", 20))
	require.NoError(t, model.RefundSubscriptionPreConsume("failed"))
	require.NoError(t, model.RefundSubscriptionPreConsume("failed"))
	require.NoError(t, model.DB.First(sub, sub.Id).Error)
	require.EqualValues(t, 30, sub.AmountUsed)
	require.EqualValues(t, 30, sub.WeeklyUsed)
	require.NoError(t, consume("old-week", 10))
	boundary := common.GetTimestamp() - 1
	require.NoError(t, model.DB.Model(sub).Update("weekly_reset_at", boundary).Error)
	require.NoError(t, model.DB.Model(&model.SubscriptionPreConsumeRecord{}).Where("request_id = ?", "old-week").Update("weekly_reset_at", boundary).Error)
	require.NoError(t, consume("new-week", 40))
	require.NoError(t, model.RefundSubscriptionPreConsume("old-week"))
	require.NoError(t, model.DB.First(sub, sub.Id).Error)
	require.EqualValues(t, 70, sub.AmountUsed)
	require.EqualValues(t, 40, sub.WeeklyUsed, "old-week refund must not refill this week")
	updated, err := model.SetWorkspaceSubscription(user.Id, 60, 50)
	require.NoError(t, err)
	require.Equal(t, sub.Id, updated.Id)
	require.Equal(t, sub.EndTime, updated.EndTime)
	require.EqualValues(t, 70, updated.AmountUsed)
	require.Error(t, consume("month-denied", 1))
	_, err = model.SetWorkspaceSubscription(user.Id, 20, 30)
	require.Error(t, err)
	// A member can inspect allowance, but cannot grant themselves service credit.
	session, err := service.CreateLoginSession(user.Id, "password", "127.0.0.1", "test")
	require.NoError(t, err)
	router := gin.New()
	router.PUT("/allowance/:id", middleware.AdminAuth(), WorkspaceSessionRequired, AdminSetWorkspaceSubscription)
	request := httptest.NewRequest("PUT", fmt.Sprintf("/allowance/%d", user.Id), strings.NewReader(`{"monthly_usd":200,"weekly_usd":50}`))
	request.Header.Set("Authorization", "Bearer "+session.AccessToken)
	recorder := httptest.NewRecorder()
	router.ServeHTTP(recorder, request)
	require.Equal(t, 403, recorder.Code)
	// Concurrent requests reserve the same budget under a database row lock.
	other := model.User{Username: "budget-concurrent", Group: "default", Status: 1, AffCode: "budget-concurrent"}
	require.NoError(t, model.DB.Create(&other).Error)
	_, err = model.SetWorkspaceSubscription(other.Id, 200, 50)
	require.NoError(t, err)
	if !common.UsingMainDatabase(common.DatabaseTypeSQLite) {
		db, _ := model.DB.DB()
		db.SetMaxOpenConns(8)
	}
	var accepted atomic.Int32
	var wg sync.WaitGroup
	for i := range 8 {
		wg.Go(func() {
			if _, err := model.PreConsumeUserSubscription(fmt.Sprintf("parallel-%d", i), other.Id, "gpt-6-sol", 0, 10); err == nil {
				accepted.Add(1)
			}
		})
	}
	wg.Wait()
	require.EqualValues(t, 5, accepted.Load())
	// Actual output can exceed its estimate; never drop the bill or silently
	// make that already-completed upstream work free.
	require.NoError(t, model.PostConsumeUserSubscriptionDelta(sub.Id, 1, "first"))
	require.NoError(t, model.DB.First(sub, sub.Id).Error)
	require.EqualValues(t, 71, sub.AmountUsed)
	require.Error(t, consume("after-actual-overage", 1))
}

func TestWorkspaceThreeTierFundingAndAttribution(t *testing.T) {
	setupTeamDatabase(t)
	confirmPaymentComplianceForTest(t)

	oldBatch, oldLogConsume := common.BatchUpdateEnabled, common.LogConsumeEnabled
	common.BatchUpdateEnabled = false
	common.LogConsumeEnabled = true
	origGroupRatios := ratio_setting.GetGroupRatioCopy()
	require.NoError(t, ratio_setting.UpdateGroupRatioByJSONString(`{"default":1.0,"vip":0.5}`))
	t.Cleanup(func() {
		common.BatchUpdateEnabled = oldBatch
		common.LogConsumeEnabled = oldLogConsume
		raw, err := common.Marshal(origGroupRatios)
		if err == nil {
			_ = ratio_setting.UpdateGroupRatioByJSONString(string(raw))
		}
		_ = model.PurgeSubscriptionPlanCache()
	})

	owner := model.User{
		Username:    "tier-owner",
		DisplayName: "Tier Owner",
		Role:        common.RoleCommonUser,
		Group:       "vip",
		Status:      common.UserStatusEnabled,
		Quota:       5_000_000,
		AuthVersion: 1,
		AffCode:     "tier-owner",
	}
	member := model.User{
		Username:    "tier-member",
		DisplayName: "Tier Member",
		Role:        common.RoleCommonUser,
		Group:       "default",
		Status:      common.UserStatusEnabled,
		Quota:       40,
		AuthVersion: 1,
		AffCode:     "tier-member",
	}
	require.NoError(t, model.DB.Create(&owner).Error)
	require.NoError(t, model.DB.Create(&member).Error)

	// Owner also holds a personal subscription (team_id = 0) to verify isolation from team subscription (team_id > 0).
	personalPlan := model.SubscriptionPlan{
		Title:               "Personal Plan",
		PriceAmount:         0,
		Currency:            "USD",
		DurationUnit:        model.SubscriptionDurationDay,
		DurationValue:       28,
		Enabled:             true,
		FundingScope:        model.SubscriptionFundingScopePersonal,
		TotalAmount:         500,
		WeeklyAmount:        200,
		AllowBalancePay:     common.GetPointer(true),
		AllowWalletOverflow: common.GetPointer(true),
	}
	require.NoError(t, model.DB.Create(&personalPlan).Error)
	require.NoError(t, model.PurchaseSubscriptionWithBalance(owner.Id, personalPlan.Id))

	memberPersonalPlan := model.SubscriptionPlan{
		Title:               "Member Personal Plan",
		PriceAmount:         0,
		Currency:            "USD",
		DurationUnit:        model.SubscriptionDurationDay,
		DurationValue:       28,
		Enabled:             true,
		FundingScope:        model.SubscriptionFundingScopePersonal,
		TotalAmount:         35,
		WeeklyAmount:        35,
		AllowBalancePay:     common.GetPointer(true),
		AllowWalletOverflow: common.GetPointer(true),
	}
	require.NoError(t, model.DB.Create(&memberPersonalPlan).Error)
	require.NoError(t, model.PurchaseSubscriptionWithBalance(member.Id, memberPersonalPlan.Id))

	teamPlan := model.SubscriptionPlan{
		Title:               "Team Plan",
		PriceAmount:         0,
		Currency:            "USD",
		DurationUnit:        model.SubscriptionDurationDay,
		DurationValue:       28,
		Enabled:             true,
		FundingScope:        model.SubscriptionFundingScopeTeam,
		SeatLimit:           5,
		TotalAmount:         200,
		WeeklyAmount:        100,
		AllowBalancePay:     common.GetPointer(true),
		AllowWalletOverflow: common.GetPointer(true),
	}
	require.NoError(t, model.DB.Create(&teamPlan).Error)
	require.NoError(t, model.PurchaseSubscriptionWithBalance(owner.Id, teamPlan.Id, "ThreeTier Team"))

	var team model.WorkspaceTeam
	require.NoError(t, model.DB.Where("owner_user_id = ?", owner.Id).First(&team).Error)

	var teamSub model.UserSubscription
	require.NoError(t, model.DB.Where("team_id = ?", team.ID).First(&teamSub).Error)
	var ownerPersonalSub model.UserSubscription
	require.NoError(t, model.DB.Where("user_id = ? AND team_id = 0", owner.Id).First(&ownerPersonalSub).Error)
	var memberPersonalSub model.UserSubscription
	require.NoError(t, model.DB.Where("user_id = ? AND team_id = 0", member.Id).First(&memberPersonalSub).Error)

	invite, _, err := model.CreateWorkspaceInvite(owner.Id)
	require.NoError(t, err)
	require.NoError(t, model.JoinWorkspaceTeam(member.Id, invite))
	memberToken, err := model.GetWorkspaceKey(member.Id, false)
	require.NoError(t, err)

	// Channels for group isolation verification:
	// - vip-only-model is ONLY available in group "vip"
	// - shared-model is available in both "vip" (vipChannel) and "default" (defaultChannel)
	vipChannel := model.Channel{
		Name:   "vip-chan",
		Type:   constant.ChannelTypeOpenAI,
		Key:    "sk-upstream-vip",
		Status: common.ChannelStatusEnabled,
		Models: "shared-model,vip-only-model",
		Group:  "vip",
	}
	defaultChannel := model.Channel{
		Name:   "default-chan",
		Type:   constant.ChannelTypeOpenAI,
		Key:    "sk-upstream-default",
		Status: common.ChannelStatusEnabled,
		Models: "shared-model",
		Group:  "default",
	}
	require.NoError(t, model.DB.Create(&vipChannel).Error)
	require.NoError(t, vipChannel.AddAbilities(model.DB))
	require.NoError(t, model.DB.Create(&defaultChannel).Error)
	require.NoError(t, defaultChannel.AddAbilities(model.DB))
	model.InitChannelCache()

	origPrices := ratio_setting.ModelPrice2JSONString()
	require.NoError(t, ratio_setting.UpdateModelPriceByJSONString(`{"shared-model":0.00004,"vip-only-model":0.00004}`))
	t.Cleanup(func() {
		_ = ratio_setting.UpdateModelPriceByJSONString(origPrices)
	})
	// Note: 0.00004 * 500,000 = 20 quota at ratio 1.0 ("default"), 10 quota at ratio 0.5 ("vip").

	type relayOutcome struct {
		StatusCode    int
		BilledUserID  int
		UsingGroup    string
		ChannelID     int
		FundingSource string
		ChargedQuota  int
		RequestID     string
	}

	router := gin.New()
	router.Use(middleware.RequestId())
	router.POST("/v1/chat/completions", middleware.TokenAuth(), middleware.Distribute(), func(c *gin.Context) {
		var req dto.GeneralOpenAIRequest
		require.NoError(t, common.UnmarshalBodyReusable(c, &req))
		info := relaycommon.GenRelayInfoOpenAI(c, &req)
		info.InitChannelMeta(c)
		if apiErr := relay.PrepareRequestBilling(c, info); apiErr != nil {
			c.JSON(apiErr.StatusCode, gin.H{"error": apiErr.Error()})
			return
		}
		if c.GetHeader("X-Simulate-Upstream-Fail") == "1" {
			if info.Billing != nil {
				// Refund synchronously via underlying transaction in test to assert immediate state.
				require.NoError(t, model.RefundSubscriptionPreConsume(info.RequestId))
			}
			c.JSON(http.StatusBadGateway, gin.H{"error": "upstream failed"})
			return
		}
		actualQuota := info.FinalPreConsumedQuota + 5
		require.NoError(t, service.SettleBilling(c, info, actualQuota))
		other := model.NewLogOther()
		other.SetPublic("funding_source", info.FundingSource)
		model.RecordConsumeLog(c, info.UserId, model.RecordConsumeLogParams{
			ChannelId:        info.ChannelId,
			PromptTokens:     10,
			CompletionTokens: 5,
			ModelName:        req.Model,
			TokenName:        c.GetString("token_name"),
			Quota:            actualQuota,
			TokenId:          info.TokenId,
			Group:            info.UsingGroup,
			Other:            other,
		})
		c.JSON(http.StatusOK, gin.H{
			"billed_user_id": info.UserId,
			"using_group":    info.UsingGroup,
			"channel_id":     info.ChannelId,
			"funding_source": info.FundingSource,
			"charged_quota":  actualQuota,
			"request_id":     info.RequestId,
		})
	})

	ownerSess, err := service.CreateLoginSession(owner.Id, "password", "127.0.0.1", "tier-test")
	require.NoError(t, err)
	memberSess, err := service.CreateLoginSession(member.Id, "password", "127.0.0.1", "tier-test")
	require.NoError(t, err)
	router.GET("/api/log/self", middleware.UserAuth(), GetUserLogs)

	sendRelay := func(modelName string, failUpstream bool) relayOutcome {
		body := fmt.Sprintf(`{"model":%q,"messages":[{"role":"user","content":"hi"}]}`, modelName)
		req := httptest.NewRequest(http.MethodPost, "/v1/chat/completions", strings.NewReader(body))
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("Authorization", "Bearer "+model.WorkspaceKeyText(memberToken))
		if failUpstream {
			req.Header.Set("X-Simulate-Upstream-Fail", "1")
		}
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)
		out := relayOutcome{StatusCode: rec.Code}
		if rec.Code == http.StatusOK {
			var parsed map[string]any
			require.NoError(t, common.Unmarshal(rec.Body.Bytes(), &parsed))
			out.BilledUserID = int(parsed["billed_user_id"].(float64))
			out.UsingGroup = parsed["using_group"].(string)
			out.ChannelID = int(parsed["channel_id"].(float64))
			out.FundingSource = parsed["funding_source"].(string)
			out.ChargedQuota = int(parsed["charged_quota"].(float64))
			out.RequestID = parsed["request_id"].(string)
		}
		return out
	}

	// 1. Newly joined member has WeeklyQuotaLimit == 0:
	//    - Cannot access vip-only-model on personal fallback (group switched to "default", never borrows team "vip" group!).
	deniedVip := sendRelay("vip-only-model", false)
	assert.Contains(t, []int{http.StatusForbidden, http.StatusNotFound, http.StatusServiceUnavailable}, deniedVip.StatusCode)

	//    - On shared-model, falls back to Tier 2 (member's personal_subscription) using "default" group (preConsume=20, settle=25) and defaultChannel!
	res1 := sendRelay("shared-model", false)
	require.Equal(t, http.StatusOK, res1.StatusCode)
	assert.Equal(t, member.Id, res1.BilledUserID)
	assert.Equal(t, "default", res1.UsingGroup)
	assert.Equal(t, defaultChannel.Id, res1.ChannelID)
	assert.Equal(t, model.WorkspaceFundingPersonalSubscription, res1.FundingSource)
	assert.Equal(t, 25, res1.ChargedQuota)

	require.NoError(t, model.DB.First(&memberPersonalSub, memberPersonalSub.Id).Error)
	assert.EqualValues(t, 25, memberPersonalSub.AmountUsed)
	require.NoError(t, model.DB.First(&teamSub, teamSub.Id).Error)
	assert.Zero(t, teamSub.AmountUsed)

	// 2. Owner grants member weekly limit = 20 quota -> Tier 1 (team_subscription) activates using team "vip" group (preConsume=10, settle=15) and vipChannel!
	cap20 := int64(20)
	require.NoError(t, model.UpdateWorkspaceMember(owner.Id, member.Id, nil, nil, &cap20))

	res2 := sendRelay("vip-only-model", false)
	require.Equal(t, http.StatusOK, res2.StatusCode)
	assert.Equal(t, owner.Id, res2.BilledUserID)
	assert.Equal(t, "vip", res2.UsingGroup)
	assert.Equal(t, vipChannel.Id, res2.ChannelID)
	assert.Equal(t, model.WorkspaceFundingTeamSubscription, res2.FundingSource)
	assert.Equal(t, 15, res2.ChargedQuota)

	require.NoError(t, model.DB.First(&teamSub, teamSub.Id).Error)
	assert.EqualValues(t, 15, teamSub.AmountUsed)
	assert.EqualValues(t, 15, teamSub.WeeklyUsed)
	var memberRow model.WorkspaceMember
	require.NoError(t, model.DB.Where("team_id = ? AND user_id = ?", team.ID, member.Id).First(&memberRow).Error)
	assert.EqualValues(t, 15, memberRow.WeeklyQuotaUsed)

	// Owner's personal subscription (team_id = 0) and personal wallet are 100% untouched!
	require.NoError(t, model.DB.First(&ownerPersonalSub, ownerPersonalSub.Id).Error)
	assert.Zero(t, ownerPersonalSub.AmountUsed)

	// 3. Member remaining weekly limit is 20 - 15 = 5 (< 10 needed for Tier 1), and memberPersonalSub remaining is 35 - 25 = 10 (< 20 needed for "default" Tier 2):
	//    -> Automatically falls through to Tier 3 (member's personal_wallet: 40 -> 40 - 25 = 15)!
	res3 := sendRelay("shared-model", false)
	require.Equal(t, http.StatusOK, res3.StatusCode)
	assert.Equal(t, member.Id, res3.BilledUserID)
	assert.Equal(t, "default", res3.UsingGroup)
	assert.Equal(t, defaultChannel.Id, res3.ChannelID)
	assert.Equal(t, model.WorkspaceFundingPersonalWallet, res3.FundingSource)
	assert.Equal(t, 25, res3.ChargedQuota)

	var memberReloaded model.User
	require.NoError(t, model.DB.First(&memberReloaded, member.Id).Error)
	assert.Equal(t, 15, memberReloaded.Quota)

	// 4. All 3 tiers insufficient (team weekly remain 5 < 10, personal sub remain 10 < 20, personal wallet 15 < 20) -> 403, owner's wallet untouched!
	res4 := sendRelay("shared-model", false)
	assert.Equal(t, http.StatusForbidden, res4.StatusCode)
	var ownerReloaded model.User
	require.NoError(t, model.DB.First(&ownerReloaded, owner.Id).Error)
	assert.Equal(t, 5_000_000, ownerReloaded.Quota, "exhausted 3-tier chain must never touch owner's personal wallet")

	// 5. Owner raises member weekly limit to 60 -> next request automatically switches back to Tier 1 (team_subscription)!
	cap60 := int64(60)
	require.NoError(t, model.UpdateWorkspaceMember(owner.Id, member.Id, nil, nil, &cap60))

	// First verify failed upstream refund restores both team subscription AND member WeeklyQuotaUsed.
	failRes := sendRelay("shared-model", true)
	assert.Equal(t, http.StatusBadGateway, failRes.StatusCode)
	require.NoError(t, model.DB.First(&teamSub, teamSub.Id).Error)
	assert.EqualValues(t, 15, teamSub.AmountUsed, "failed request refund must restore team subscription")
	require.NoError(t, model.DB.Where("team_id = ? AND user_id = ?", team.ID, member.Id).First(&memberRow).Error)
	assert.EqualValues(t, 15, memberRow.WeeklyQuotaUsed, "failed request refund must restore member weekly usage")

	res5 := sendRelay("shared-model", false)
	require.Equal(t, http.StatusOK, res5.StatusCode)
	assert.Equal(t, owner.Id, res5.BilledUserID)
	assert.Equal(t, "vip", res5.UsingGroup)
	assert.Equal(t, model.WorkspaceFundingTeamSubscription, res5.FundingSource)
	assert.Equal(t, 15, res5.ChargedQuota)

	require.NoError(t, model.DB.First(&teamSub, teamSub.Id).Error)
	assert.EqualValues(t, 30, teamSub.AmountUsed)
	require.NoError(t, model.DB.Where("team_id = ? AND user_id = ?", team.ID, member.Id).First(&memberRow).Error)
	assert.EqualValues(t, 30, memberRow.WeeklyQuotaUsed)

	// 6. Verify WorkspaceUsageAttribution ledger rows and consume log other.funding_source.
	var attributions []model.WorkspaceUsageAttribution
	require.NoError(t, model.DB.Order("id asc").Find(&attributions).Error)
	require.Len(t, attributions, 4)
	assert.Equal(t, model.WorkspaceFundingPersonalSubscription, attributions[0].FundingSource)
	assert.Equal(t, 0, attributions[0].FundingTeamId)
	assert.Equal(t, member.Id, attributions[0].FundingUserId)
	assert.Equal(t, model.WorkspaceFundingTeamSubscription, attributions[1].FundingSource)
	assert.Equal(t, team.ID, attributions[1].FundingTeamId)
	assert.Equal(t, owner.Id, attributions[1].FundingUserId)
	assert.Equal(t, model.WorkspaceFundingPersonalWallet, attributions[2].FundingSource)
	assert.Equal(t, 0, attributions[2].FundingTeamId)
	assert.Equal(t, member.Id, attributions[2].FundingUserId)
	assert.Equal(t, model.WorkspaceFundingTeamSubscription, attributions[3].FundingSource)
	assert.Equal(t, team.ID, attributions[3].FundingTeamId)

	var savedLogs []model.Log
	require.NoError(t, model.LOG_DB.Where("type = ?", model.LogTypeConsume).Order("id asc").Find(&savedLogs).Error)
	require.Len(t, savedLogs, 4)
	assert.Contains(t, savedLogs[0].Other, `"funding_source":"personal_subscription"`)
	assert.Contains(t, savedLogs[1].Other, `"funding_source":"team_subscription"`)
	assert.Contains(t, savedLogs[2].Other, `"funding_source":"personal_wallet"`)
	assert.Contains(t, savedLogs[3].Other, `"funding_source":"team_subscription"`)

	// 7. Historical attribution isolation:
	//    - Team view only counts member's team_subscription consumption (15 + 15 = 30), never personal_subscription (25) or personal_wallet (25).
	teamView, err := service.GetWorkspaceTeamView(owner.Id, 0)
	require.NoError(t, err)
	require.Len(t, teamView.Members, 2)
	assert.EqualValues(t, 2, teamView.Members[1].Requests)
	assert.EqualValues(t, float64(30)/common.QuotaPerUnit, teamView.Members[1].UsedUSD)

	//    - Owner's /api/log/self sees 0 of member's requests; member's /api/log/self sees all 4 of member's requests (30 team + 50 personal = 80).
	checkSelfLogTotal := func(token string) int {
		req := httptest.NewRequest(http.MethodGet, "/api/log/self?type=2", nil)
		req.Header.Set("Authorization", "Bearer "+token)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)
		var body map[string]any
		require.NoError(t, common.Unmarshal(rec.Body.Bytes(), &body))
		require.Equal(t, true, body["success"])
		sum := 0
		for _, item := range body["data"].(map[string]any)["items"].([]any) {
			sum += int(item.(map[string]any)["quota"].(float64))
		}
		return sum
	}
	assert.Equal(t, 0, checkSelfLogTotal(ownerSess.AccessToken), "owner personal logs must exclude member team and personal consumption")
	assert.Equal(t, 80, checkSelfLogTotal(memberSess.AccessToken), "member logs retain member consumption")

	// Even after member leaves the team, owner's personal /api/log/self still excludes member's historical team logs!
	require.NoError(t, model.LeaveWorkspaceTeam(member.Id))
	assert.Equal(t, 0, checkSelfLogTotal(ownerSess.AccessToken), "leaving team must not leak historical member logs into owner personal view")
}

func TestTeamOwnerPersonalWorkspaceSubscriptionAndFreeModelEdgeCases(t *testing.T) {
	setupTeamDatabase(t)
	oldBatch := common.BatchUpdateEnabled
	common.BatchUpdateEnabled = false
	t.Cleanup(func() { common.BatchUpdateEnabled = oldBatch })

	require.NoError(t, ratio_setting.UpdateModelRatioByJSONString(`{"free-zero-model":0,"paid-std-model":1}`))
	require.NoError(t, ratio_setting.UpdateGroupRatioByJSONString(`{"default":1}`))

	owner := model.User{Username: "b234-owner", Group: "default", Status: 1, Quota: 100_000, AffCode: "b234-owner"}
	member := model.User{Username: "b234-member", Group: "default", Status: 1, Quota: 0, AffCode: "b234-member"}
	require.NoError(t, model.DB.Create(&owner).Error)
	require.NoError(t, model.DB.Create(&member).Error)

	teamPlan := model.SubscriptionPlan{
		Title:               "Team B234 Plan",
		PriceAmount:         98,
		Currency:            "CNY",
		FundingScope:        model.SubscriptionFundingScopeTeam,
		SeatLimit:           5,
		TotalAmount:         1_000,
		WeeklyAmount:        500,
		DurationUnit:        model.SubscriptionDurationDay,
		DurationValue:       28,
		AllowBalancePay:     common.GetPointer(true),
		AllowWalletOverflow: common.GetPointer(true),
		Enabled:             true,
	}
	require.NoError(t, model.DB.Create(&teamPlan).Error)

	now := model.GetDBTimestamp()
	team := model.WorkspaceTeam{OwnerUserID: owner.Id, Name: "B234 Team", SeatLimit: 5}
	require.NoError(t, model.DB.Create(&team).Error)
	require.NoError(t, model.DB.Create(&model.WorkspaceMember{
		TeamID:           team.ID,
		UserID:           owner.Id,
		Status:           common.UserStatusEnabled,
		WeeklyQuotaLimit: -1,
	}).Error)

	teamSub := model.UserSubscription{
		UserId:              owner.Id,
		TeamId:              team.ID,
		PlanId:              teamPlan.Id,
		StartTime:           now - 60,
		EndTime:             now + 28*86400,
		AmountTotal:         1_000,
		WeeklyAmount:        500,
		WeeklyResetAt:       now + 7*86400,
		Status:              "active",
		Source:              "balance",
		AllowWalletOverflow: true,
	}
	require.NoError(t, model.DB.Create(&teamSub).Error)

	// B2: Owner with an active team subscription (team_id > 0) can still receive and update
	// a personal SetWorkspaceSubscription (team_id = 0) without colliding with the team plan.
	personalGrant, err := model.SetWorkspaceSubscription(owner.Id, 200_000, 50_000)
	require.NoError(t, err)
	assert.Equal(t, 0, personalGrant.TeamId)
	assert.EqualValues(t, 200_000, personalGrant.AmountTotal)

	personalUpdated, err := model.SetWorkspaceSubscription(owner.Id, 300_000, 75_000)
	require.NoError(t, err)
	assert.Equal(t, personalGrant.Id, personalUpdated.Id)
	assert.EqualValues(t, 300_000, personalUpdated.AmountTotal)

	var teamSubCheck model.UserSubscription
	require.NoError(t, model.DB.First(&teamSubCheck, teamSub.Id).Error)
	assert.EqualValues(t, 1_000, teamSubCheck.AmountTotal, "team subscription must remain untouched by personal SetWorkspaceSubscription")

	// Cancel the workspace_admin grant before testing B3/B4 so teamSub is the sole team funding pool.
	require.NoError(t, model.DB.Model(&model.UserSubscription{}).Where("id = ?", personalUpdated.Id).Update("status", "cancelled").Error)

	// Add zero-balance member to team.
	invite, _, err := model.CreateWorkspaceInvite(owner.Id)
	require.NoError(t, err)
	require.NoError(t, model.JoinWorkspaceTeam(member.Id, invite))
	cap500 := int64(500)
	require.NoError(t, model.UpdateWorkspaceMember(owner.Id, member.Id, nil, nil, &cap500))
	memberToken, err := model.GetWorkspaceKey(member.Id, false)
	require.NoError(t, err)

	ch := model.Channel{
		Name:   "FreeModelCh",
		Type:   constant.ChannelTypeOpenAI,
		Key:    "sk-test-free-ch",
		Status: common.ChannelStatusEnabled,
		Models: "free-zero-model,paid-std-model",
		Group:  "default",
	}
	require.NoError(t, model.DB.Create(&ch).Error)
	require.NoError(t, ch.AddAbilities(model.DB))
	model.InitChannelCache()

	origPrices := ratio_setting.ModelPrice2JSONString()
	origFreePreConsume := operation_setting.GetQuotaSetting().EnableFreeModelPreConsume
	operation_setting.GetQuotaSetting().EnableFreeModelPreConsume = false
	require.NoError(t, ratio_setting.UpdateModelPriceByJSONString(`{"free-zero-model":0}`))
	t.Cleanup(func() {
		operation_setting.GetQuotaSetting().EnableFreeModelPreConsume = origFreePreConsume
		_ = ratio_setting.UpdateModelPriceByJSONString(origPrices)
	})

	router := gin.New()
	router.Use(middleware.RequestId())
	router.POST("/v1/chat/completions", middleware.TokenAuth(), middleware.Distribute(), func(c *gin.Context) {
		var reqBody dto.GeneralOpenAIRequest
		require.NoError(t, common.UnmarshalBodyReusable(c, &reqBody))
		info := relaycommon.GenRelayInfoOpenAI(c, &reqBody)
		info.InitChannelMeta(c)
		if apiErr := relay.PrepareRequestBilling(c, info); apiErr != nil {
			c.JSON(apiErr.StatusCode, gin.H{"error": apiErr.Error()})
			return
		}
		require.Nil(t, info.Billing, "free model must not allocate a 1-quota pre-consume session")
		require.NoError(t, service.SettleBilling(c, info, 0))
		c.JSON(http.StatusOK, gin.H{
			"funding_source": info.FundingSource,
			"funding_team":   info.FundingTeamId,
		})
	})

	callFreeModel := func() (*httptest.ResponseRecorder, map[string]any) {
		req := httptest.NewRequest(http.MethodPost, "/v1/chat/completions", strings.NewReader(`{"model":"free-zero-model","messages":[{"role":"user","content":"hi"}]}`))
		req.Header.Set("Content-Type", "application/json")
		req.Header.Set("Authorization", "Bearer sk-"+memberToken.Key)
		rec := httptest.NewRecorder()
		router.ServeHTTP(rec, req)
		var out map[string]any
		_ = common.Unmarshal(rec.Body.Bytes(), &out)
		return rec, out
	}

	// B4: When team pool has balance, calling a free model succeeds without writing any 1-quota pre-consume record.
	rec1, out1 := callFreeModel()
	require.Equal(t, http.StatusOK, rec1.Code, rec1.Body.String())
	assert.Equal(t, model.WorkspaceFundingTeamSubscription, out1["funding_source"])
	var preConsumeCount int64
	require.NoError(t, model.DB.Model(&model.SubscriptionPreConsumeRecord{}).Count(&preConsumeCount).Error)
	assert.EqualValues(t, 0, preConsumeCount, "free model must write zero pre-consume reservation rows")
	require.NoError(t, model.DB.First(&teamSubCheck, teamSub.Id).Error)
	assert.EqualValues(t, 0, teamSubCheck.AmountUsed)

	// B3: Exhaust team subscription completely while member still has 0 personal sub & 0 personal wallet balance.
	require.NoError(t, model.DB.Model(&model.UserSubscription{}).Where("id = ?", teamSub.Id).Updates(map[string]any{
		"amount_used": 1_000,
		"weekly_used": 500,
	}).Error)
	rec2, out2 := callFreeModel()
	require.Equal(t, http.StatusOK, rec2.Code, "0-balance member must not be rejected with 403 on a free model when team pool is exhausted")
	assert.Equal(t, model.WorkspaceFundingPersonalWallet, out2["funding_source"])
	require.NoError(t, model.DB.Model(&model.SubscriptionPreConsumeRecord{}).Count(&preConsumeCount).Error)
	assert.EqualValues(t, 0, preConsumeCount)
}

func TestConcurrentPreConsumeAndSettleTeamSubscriptionLockOrder(t *testing.T) {
	setupTeamDatabase(t)
	if !common.UsingMainDatabase(common.DatabaseTypeSQLite) {
		sqlDB, dbErr := model.DB.DB()
		require.NoError(t, dbErr)
		sqlDB.SetMaxOpenConns(16)
		sqlDB.SetMaxIdleConns(16)
	}
	owner := model.User{Username: "b1-lock-owner", Group: "default", Status: 1, Quota: 0, AffCode: "b1-lock-owner"}
	member := model.User{Username: "b1-lock-member", Group: "default", Status: 1, Quota: 0, AffCode: "b1-lock-member"}
	require.NoError(t, model.DB.Create(&owner).Error)
	require.NoError(t, model.DB.Create(&member).Error)

	plan := model.SubscriptionPlan{
		Title:         "Team Lock Plan",
		PriceAmount:   198,
		Currency:      "CNY",
		FundingScope:  model.SubscriptionFundingScopeTeam,
		SeatLimit:     5,
		TotalAmount:   100_000,
		WeeklyAmount:  50_000,
		DurationUnit:  model.SubscriptionDurationDay,
		DurationValue: 28,
		Enabled:       true,
	}
	require.NoError(t, model.DB.Create(&plan).Error)

	now := model.GetDBTimestamp()
	team := model.WorkspaceTeam{OwnerUserID: owner.Id, Name: "Lock Order Team", SeatLimit: 5}
	require.NoError(t, model.DB.Create(&team).Error)
	require.NoError(t, model.DB.Create(&model.WorkspaceMember{
		TeamID:           team.ID,
		UserID:           member.Id,
		Status:           common.UserStatusEnabled,
		WeeklyQuotaLimit: 50_000,
		WeeklyResetAt:    now + 7*86400,
	}).Error)

	sub := model.UserSubscription{
		UserId:        owner.Id,
		TeamId:        team.ID,
		PlanId:        plan.Id,
		StartTime:     now - 60,
		EndTime:       now + 28*86400,
		AmountTotal:   100_000,
		WeeklyAmount:  50_000,
		WeeklyResetAt: now + 7*86400,
		Status:        "active",
		Source:        "balance",
	}
	require.NoError(t, model.DB.Create(&sub).Error)

	const workers = 16
	var wg sync.WaitGroup
	errCh := make(chan error, workers*2)
	var expectedTotal atomic.Int64

	for i := range workers {
		wg.Add(1)
		go func(idx int) {
			defer wg.Done()
			reqID := fmt.Sprintf("b1-concurrent-req-%d", idx)
			if _, err := model.PreConsumeTeamSubscription(reqID, team.ID, member.Id, 100); err != nil {
				errCh <- fmt.Errorf("pre-consume %d: %w", idx, err)
				return
			}
			if idx%3 == 0 {
				if err := model.RefundSubscriptionPreConsume(reqID); err != nil {
					errCh <- fmt.Errorf("refund %d: %w", idx, err)
					return
				}
				return
			}
			delta := int64(25)
			if idx%2 == 1 {
				delta = -20
			}
			if _, err := model.SettleUserSubscriptionDelta(sub.Id, delta, reqID); err != nil {
				errCh <- fmt.Errorf("settle %d: %w", idx, err)
				return
			}
			expectedTotal.Add(100 + delta)
		}(i)
	}
	wg.Wait()
	close(errCh)
	for err := range errCh {
		require.NoError(t, err)
	}

	var finalSub model.UserSubscription
	require.NoError(t, model.DB.First(&finalSub, sub.Id).Error)
	assert.Equal(t, expectedTotal.Load(), finalSub.AmountUsed)
	assert.Equal(t, expectedTotal.Load(), finalSub.WeeklyUsed)

	var finalMember model.WorkspaceMember
	require.NoError(t, model.DB.Where("team_id = ? AND user_id = ?", team.ID, member.Id).First(&finalMember).Error)
	assert.Equal(t, expectedTotal.Load(), finalMember.WeeklyQuotaUsed)
}
