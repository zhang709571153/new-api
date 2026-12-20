package controller

import (
	"crypto/md5"
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"path/filepath"
	"slices"
	"strconv"
	"strings"
	"testing"

	"github.com/QuantumNous/new-api/common"
	"github.com/QuantumNous/new-api/i18n"
	"github.com/QuantumNous/new-api/middleware"
	"github.com/QuantumNous/new-api/model"
	"github.com/QuantumNous/new-api/service"
	"github.com/QuantumNous/new-api/service/authz"
	"github.com/QuantumNous/new-api/setting/operation_setting"
	"github.com/gin-gonic/gin"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestWorkspaceProviderFlow(t *testing.T) {
	setupTeamDatabase(t)
	oldBatch := common.BatchUpdateEnabled
	oldDisplay := common.DisplayTokenStatEnabled
	common.BatchUpdateEnabled = false
	common.DisplayTokenStatEnabled = false
	t.Cleanup(func() { common.BatchUpdateEnabled = oldBatch; common.DisplayTokenStatEnabled = oldDisplay })
	users := make([]model.User, 4)
	sessions := make([]string, 4)
	for i := range users {
		pat := fmt.Sprintf("workspace-pat-%d", i)
		users[i] = model.User{Username: fmt.Sprintf("workspace%d", i), DisplayName: fmt.Sprintf("Person %d", i), Role: common.RoleCommonUser, Status: common.UserStatusEnabled, Quota: 5_000_000, Group: "default", AuthVersion: 1, AffCode: fmt.Sprintf("workspace-aff-%d", i), AccessToken: &pat}
		require.NoError(t, model.DB.Create(&users[i]).Error)
		session, err := service.CreateLoginSession(users[i].Id, "password", "127.0.0.1", "workspace-test")
		require.NoError(t, err)
		sessions[i] = session.AccessToken
	}
	owner, member, stranger := users[0].Id, users[1].Id, users[2].Id
	r := gin.New()
	r.Use(middleware.RequestId())
	w := r.Group("/api/workspace", middleware.UserAuth(), WorkspaceSessionRequired)
	w.GET("", GetWorkspace)
	w.GET("/usage", GetWorkspaceUsage)
	w.POST("/key", CreateWorkspaceKey)
	w.POST("/key/reveal", RevealWorkspaceKey)
	w.POST("/key/rotate", RotateWorkspaceKey)
	w.POST("/team", CreateWorkspaceTeam)
	w.GET("/team", GetWorkspaceTeam)
	w.GET("/team/invite", GetWorkspaceInvite)
	w.POST("/team/invites", CreateWorkspaceInvite)
	w.POST("/team/join", JoinWorkspaceTeam)
	w.POST("/team/leave", LeaveWorkspaceTeam)
	w.PATCH("/team/members/:id", UpdateWorkspaceMember)
	w.DELETE("/team/members/:id", RemoveWorkspaceMember)
	w.POST("/team/members/:id/key/reveal", RevealWorkspaceKey)
	w.POST("/team/members/:id/key/rotate", RotateWorkspaceKey)
	tokens := r.Group("/api/token", middleware.UserAuth(), middleware.TokenOperationAudit())
	tokens.POST("/", AddToken)
	tokens.PUT("/", UpdateToken)
	tokens.DELETE("/:id", DeleteToken)
	tokens.POST("/batch", DeleteTokenBatch)
	r.GET("/relay-key", middleware.TokenAuth(), func(c *gin.Context) {
		c.JSON(200, gin.H{"user_id": c.GetInt("id"), "workspace_user_id": c.GetInt("workspace_user_id")})
	})
	r.GET("/dashboard/billing/subscription", middleware.TokenAuth(), GetSubscription)
	r.GET("/dashboard/billing/usage", middleware.TokenAuth(), GetUsage)
	r.GET("/v1/tasks/:key", middleware.TokenAuth(), GetTask)
	call := func(method, path, credential, body string) (*httptest.ResponseRecorder, map[string]any) {
		req := httptest.NewRequest(method, path, strings.NewReader(body))
		req.Header.Set("Content-Type", "application/json")
		if credential != "" {
			req.Header.Set("Authorization", "Bearer "+credential)
		}
		response := httptest.NewRecorder()
		r.ServeHTTP(response, req)
		var result map[string]any
		require.NoError(t, common.Unmarshal(response.Body.Bytes(), &result), response.Body.String())
		return response, result
	}
	for _, credential := range []string{"", "workspace-pat-0", "not-a-session"} {
		response, _ := call("POST", "/api/workspace/key", credential, "{}")
		assert.Contains(t, []int{401, 403}, response.Code)
	}
	csrf := httptest.NewRequest("POST", "/api/workspace/team", strings.NewReader(`{"name":"cross-site"}`))
	csrf.Header.Set("Authorization", "Bearer "+sessions[0])
	csrf.Header.Set("Sec-Fetch-Site", "cross-site")
	csrfResponse := httptest.NewRecorder()
	r.ServeHTTP(csrfResponse, csrf)
	assert.Equal(t, 403, csrfResponse.Code)
	_, personal := call("GET", "/api/workspace", sessions[0], "")
	assert.Equal(t, "personal", personal["data"].(map[string]any)["mode"])
	assert.Nil(t, personal["data"].(map[string]any)["api_key"])
	// Restricted historical keys remain intact and are not advertised as the
	// unrestricted singleton. The new key does not change any existing quota.
	allowedIP := "192.0.2.0/24"
	legacy := model.Token{UserId: owner, Key: strings.Repeat("x", 48), Name: "legacy", AllowIps: &allowedIP, Status: common.TokenStatusEnabled, UnlimitedQuota: true, ExpiredTime: -1}
	require.NoError(t, model.DB.Create(&legacy).Error)
	_, first := call("POST", "/api/workspace/key", sessions[0], "{}")
	require.Equal(t, true, first["success"])
	_, second := call("POST", "/api/workspace/key", sessions[0], "{}")
	assert.Equal(t, first["data"], second["data"], "create is idempotent")
	_, revealed := call("POST", "/api/workspace/key/reveal", sessions[0], "{}")
	ownerKey := revealed["data"].(map[string]any)["api_key"].(string)
	assert.NotEqual(t, "sk-"+legacy.Key, ownerKey)
	response, repeated := call("POST", "/api/workspace/key/reveal", sessions[0], "{}")
	assert.Equal(t, revealed, repeated, "key remains revealable after creation")
	assert.Equal(t, "no-store", response.Header().Get("Cache-Control"))
	_, created := call("POST", "/api/workspace/team", sessions[0], `{"name":"Example team"}`)
	require.Equal(t, true, created["success"])
	teamID := int(created["data"].(map[string]any)["id"].(float64))
	_, invite := call("POST", "/api/workspace/team/invites", sessions[0], "{}")
	require.Equal(t, true, invite["success"])
	code := invite["data"].(map[string]any)["code"].(string)
	var storedInvite model.WorkspaceInvite
	require.NoError(t, model.DB.First(&storedInvite, "team_id = ?", teamID).Error)
	assert.NotEqual(t, code, storedInvite.Hash)
	_, joined := call("POST", "/api/workspace/team/join", sessions[1], fmt.Sprintf(`{"code":%q}`, code))
	require.Equal(t, true, joined["success"])
	_, idempotentJoin := call("POST", "/api/workspace/team/join", sessions[1], fmt.Sprintf(`{"code":%q}`, code))
	require.Equal(t, true, idempotentJoin["success"], "same-team join retry is idempotent")
	inviteResp, revealedInvite := call("GET", "/api/workspace/team/invite", sessions[0], "")
	require.Equal(t, true, revealedInvite["success"])
	assert.Equal(t, "no-store", inviteResp.Header().Get("Cache-Control"))
	assert.Equal(t, code, revealedInvite["data"].(map[string]any)["code"])
	assert.Equal(t, false, revealedInvite["data"].(map[string]any)["has_legacy_hash"])
	_, memberInviteDenied := call("GET", "/api/workspace/team/invite", sessions[1], "")
	assert.Equal(t, false, memberInviteDenied["success"])
	_, rotatedInvite := call("POST", "/api/workspace/team/invites", sessions[0], "{}")
	require.Equal(t, true, rotatedInvite["success"])
	rotatedCode := rotatedInvite["data"].(map[string]any)["code"].(string)
	assert.NotEqual(t, code, rotatedCode)
	_, replay := call("POST", "/api/workspace/team/join", sessions[2], fmt.Sprintf(`{"code":%q}`, code))
	assert.Equal(t, false, replay["success"], "rotating invite immediately invalidates previous code")
	expiredCode := strings.Repeat("e", 48)
	expiredHash := sha256.Sum256([]byte(expiredCode))
	require.NoError(t, model.DB.Create(&model.WorkspaceInvite{Hash: hex.EncodeToString(expiredHash[:]), TeamID: teamID, ExpiresAt: common.GetTimestamp() - 1}).Error)
	_, expired := call("POST", "/api/workspace/team/join", sessions[2], fmt.Sprintf(`{"code":%q}`, expiredCode))
	assert.Equal(t, false, expired["success"])
	_, duplicate := call("POST", "/api/workspace/team", sessions[1], `{"name":"Second team"}`)
	assert.Equal(t, false, duplicate["success"])
	_, forbidden := call("POST", "/api/workspace/team/invites", sessions[1], `{}`)
	assert.Equal(t, false, forbidden["success"])
	memberPath := fmt.Sprintf("/api/workspace/team/members/%d", member)
	for _, credential := range []string{sessions[1], sessions[2]} {
		_, denied := call("PATCH", memberPath, credential, `{"allowance_usd":99}`)
		assert.Equal(t, false, denied["success"])
		_, denied = call("POST", memberPath+"/key/reveal", credential, `{}`)
		assert.Equal(t, false, denied["success"])
	}
	_, own := call("POST", "/api/workspace/key/reveal", sessions[1], `{}`)
	memberKey := own["data"].(map[string]any)["api_key"].(string)
	_, initialSummary := call("GET", "/api/workspace", sessions[1], "")
	assert.EqualValues(t, 0, initialSummary["data"].(map[string]any)["balance_usd"], "new member starts with zero team spending allowance")
	response, _ = call("GET", "/relay-key", memberKey, "")
	assert.Equal(t, 200, response.Code, "team credential remains usable for personal fallback when team allowance is zero")
	_, funded := call("PATCH", memberPath, sessions[0], `{"allowance_usd":2}`)
	require.Equal(t, true, funded["success"])
	_, keyByOwner := call("POST", memberPath+"/key/reveal", sessions[0], `{}`)
	assert.Equal(t, memberKey, keyByOwner["data"].(map[string]any)["api_key"])
	response, identity := call("GET", "/relay-key", memberKey, "")
	require.Equal(t, 200, response.Code, response.Body.String())
	assert.EqualValues(t, owner, identity["user_id"], "billing remains on the owner wallet")
	assert.EqualValues(t, member, identity["workspace_user_id"], "concurrency belongs to the real member")
	// Team members may use media and task APIs. Retrieval is still scoped to the
	// submitting member, so a task created by another workspace member remains
	// invisible even though the shared key is accepted by TokenAuth.
	require.NoError(t, model.DB.Create(&model.Task{
		TaskID:          "member-task",
		UserId:          owner,
		WorkspaceUserId: member,
		Status:          model.TaskStatusSuccess,
		CreatedAt:       common.GetTimestamp(),
	}).Error)
	require.NoError(t, model.DB.Create(&model.Task{
		TaskID:          "another-member-task",
		UserId:          owner,
		WorkspaceUserId: stranger,
		Status:          model.TaskStatusSuccess,
		CreatedAt:       common.GetTimestamp(),
	}).Error)
	response, _ = call("GET", "/v1/tasks/member-task", memberKey, "")
	assert.Equal(t, 200, response.Code, "member keys can reach their own task history")
	response, _ = call("GET", "/v1/tasks/another-member-task", memberKey, "")
	assert.Equal(t, 404, response.Code, "member keys cannot reach another member's task history")
	assert.NotContains(t, response.Body.String(), "another-member-task")
	memberToken, err := model.GetWorkspaceKey(member, false)
	require.NoError(t, err)
	assert.False(t, memberToken.UnlimitedQuota)
	reserved, err := model.TryReserveTokenQuota(memberToken.Id, memberToken.Key, 250_000, false)
	require.NoError(t, err)
	require.True(t, reserved)
	reserved, err = model.TryReserveUserQuota(owner, 250_000)
	require.NoError(t, err)
	require.True(t, reserved)
	require.NoError(t, model.LOG_DB.Create(&model.Log{UserId: owner, TokenId: memberToken.Id, Type: model.LogTypeConsume, CreatedAt: common.GetTimestamp(), Quota: 250_000, ModelName: "gpt-6-luna", PromptTokens: 10, CompletionTokens: 20, Other: `{"admin_info":{"private":true}}`, Ip: "192.0.2.4"}).Error)
	_, summary := call("GET", "/api/workspace", sessions[1], "")
	memberData := summary["data"].(map[string]any)
	assert.Equal(t, "member", memberData["mode"])
	assert.EqualValues(t, 1.5, memberData["balance_usd"])
	assert.EqualValues(t, 0.5, memberData["used_usd"])
	assert.EqualValues(t, 1, memberData["requests"])
	_, detail := call("GET", "/api/workspace/team", sessions[1], "")
	memberDetail := detail["data"].(map[string]any)
	assert.EqualValues(t, 9.5, memberDetail["pool_balance_usd"])
	require.Len(t, memberDetail["members"], 2)
	for _, item := range memberDetail["members"].([]any) {
		row := item.(map[string]any)
		if row["is_owner"] == true {
			assert.Empty(t, row["masked_key"])
		}
	}
	response, usage := call("GET", "/api/workspace/usage?user_id="+strconv.Itoa(owner), sessions[1], "")
	assert.NotContains(t, response.Body.String(), "private")
	assert.NotContains(t, response.Body.String(), "192.0.2.4")
	assert.NotContains(t, response.Body.String(), "channel")
	assert.EqualValues(t, 1, usage["data"].(map[string]any)["total"])
	_, ownerDetail := call("GET", "/api/workspace/team", sessions[0], "")
	assert.Len(t, ownerDetail["data"].(map[string]any)["members"], 2)
	assert.EqualValues(t, 9.5, ownerDetail["data"].(map[string]any)["pool_balance_usd"])
	_, billingSummary := call("GET", "/dashboard/billing/subscription", memberKey, "")
	assert.EqualValues(t, 2, billingSummary["hard_limit_usd"], "compatibility billing must not expose the owner's pool")
	_, billingUsage := call("GET", "/dashboard/billing/usage", memberKey, "")
	assert.EqualValues(t, 50, billingUsage["total_usage"], "native compatibility usage is the member's usage in cents")
	// Neither legacy token APIs nor forged internal fields can change identity,
	// uncap a member key, or delete the mapping's audit history.
	_, changed := call("PUT", "/api/token/", sessions[0], fmt.Sprintf(`{"id":%d,"name":"changed","unlimited_quota":true,"workspace_user_id":%d}`, memberToken.Id, stranger))
	assert.Equal(t, false, changed["success"])
	_, deleted := call("DELETE", fmt.Sprintf("/api/token/%d", memberToken.Id), sessions[0], "")
	assert.Equal(t, false, deleted["success"])
	_, deleted = call("POST", "/api/token/batch", sessions[0], fmt.Sprintf(`{"ids":[%d]}`, memberToken.Id))
	assert.Equal(t, false, deleted["success"])
	for _, status := range []int{2, 1} {
		_, updated := call("PATCH", memberPath, sessions[0], fmt.Sprintf(`{"status":%d}`, status))
		require.Equal(t, true, updated["success"])
		current, err := model.GetTokenById(memberToken.Id)
		require.NoError(t, err)
		assert.Equal(t, 750_000, current.RemainQuota, "status changes cannot replenish spent allowance")
		_, statusSummary := call("GET", "/api/workspace", sessions[1], "")
		response, _ = call("GET", "/relay-key", memberKey, "")
		assert.Equal(t, 200, response.Code, "pausing team funding keeps credential valid for personal fallback")
		if status == 2 {
			assert.EqualValues(t, 0, statusSummary["data"].(map[string]any)["balance_usd"])
		} else {
			assert.EqualValues(t, 1.5, statusSummary["data"].(map[string]any)["balance_usd"])
		}
	}
	require.NoError(t, model.DB.Model(&model.User{}).Where("id = ?", member).Update("status", common.UserStatusDisabled).Error)
	response, _ = call("GET", "/relay-key", memberKey, "")
	assert.Equal(t, 401, response.Code, "disabled member cannot relay through an enabled owner")
	require.NoError(t, model.DB.Model(&model.User{}).Where("id = ?", member).Update("status", common.UserStatusEnabled).Error)
	_, rotated := call("POST", memberPath+"/key/rotate", sessions[0], `{}`)
	require.Equal(t, true, rotated["success"])
	newKey := rotated["data"].(map[string]any)["api_key"].(string)
	assert.NotEqual(t, memberKey, newKey)
	response, _ = call("GET", "/relay-key", memberKey, "")
	assert.Equal(t, 401, response.Code)
	response, _ = call("GET", "/relay-key", newKey, "")
	assert.Equal(t, 200, response.Code)
	current, err := model.GetTokenById(memberToken.Id)
	require.NoError(t, err)
	assert.Equal(t, 750_000, current.RemainQuota)
	assert.Equal(t, 250_000, current.UsedQuota)
	assert.Equal(t, member, current.WorkspaceUserID)
	// Shared pool is the second native admission constraint; member cap is not
	// a separate funded wallet and cannot make an empty owner wallet spendable.
	require.NoError(t, model.DB.Model(&model.User{}).Where("id = ?", owner).Update("quota", 0).Error)
	reserved, err = model.TryReserveUserQuota(owner, 1)
	require.NoError(t, err)
	assert.False(t, reserved)
	_, emptyPool := call("GET", "/api/workspace", sessions[1], "")
	assert.EqualValues(t, 0, emptyPool["data"].(map[string]any)["balance_usd"])
	personalUser, err := model.GetUserById(member, false)
	require.NoError(t, err)
	assert.Equal(t, 5_000_000, personalUser.Quota, "joining never transfers or destroys the member's personal wallet")
	assert.Error(t, model.DB.Create(&model.WorkspaceTeam{OwnerUserID: owner, Name: "duplicate"}).Error)
	assert.Error(t, model.DB.Create(&model.WorkspaceMember{UserID: member, TeamID: teamID, TokenID: legacy.Id}).Error)
	assert.Error(t, model.DB.Create(&model.WorkspacePersonalKey{UserID: owner, TokenID: legacy.Id}).Error)
	assert.Error(t, model.DB.Create(&storedInvite).Error)
	var auditEntries []model.AuditLog
	require.NoError(t, model.LOG_DB.Find(&auditEntries).Error)
	auditJSON, err := common.Marshal(auditEntries)
	require.NoError(t, err)
	for _, secret := range []string{code, rotatedCode, ownerKey, memberKey, newKey, strings.TrimPrefix(memberKey, "sk-")} {
		assert.NotContains(t, string(auditJSON), secret)
	}
	require.NoError(t, model.DB.Delete(&model.User{Id: member}).Error)
	response, _ = call("GET", "/relay-key", newKey, "")
	assert.Equal(t, 401, response.Code)
	history, err := service.GetWorkspaceTeamView(owner, 0)
	require.NoError(t, err)
	require.Len(t, history.Members, 2)
	assert.Equal(t, common.UserStatusDisabled, history.Members[1].Status)
	assert.EqualValues(t, 0.5, history.Members[1].UsedUSD, "deleting an account must not erase team attribution")
	require.NoError(t, model.DB.Delete(&model.User{Id: owner}).Error)
	history, err = service.GetWorkspaceTeamView(stranger, teamID)
	require.NoError(t, err, "supplier report survives a deleted team owner")
	assert.Zero(t, *history.PoolBalanceUSD)
}

func TestWorkspaceDeletedKeyRegistration(t *testing.T) {
	setupTeamDatabase(t)
	old := model.User{Username: "old-workspace", Role: common.RoleCommonUser, Status: common.UserStatusDisabled}
	require.NoError(t, model.DB.Create(&old).Error)
	oldKey, err := model.GetWorkspaceKey(old.Id, true)
	require.NoError(t, err)
	require.NoError(t, model.DB.Unscoped().Delete(oldKey).Error)
	// Reproduce the legacy SQLite rowid-reuse case after a physical cleanup.
	require.NoError(t, model.PreserveWorkspaceTokenIDs())
	require.NoError(t, model.PreserveWorkspaceTokenIDs())
	user := model.User{Username: "new-workspace", Password: "Workspace-test-password-2026", Role: common.RoleCommonUser, Status: common.UserStatusEnabled}
	require.NoError(t, user.Insert(0))
	key, err := model.GetWorkspaceKey(user.Id, false)
	require.NoError(t, err)
	require.NotNil(t, key, "registration provisions its personal key atomically")
	assert.NotEqual(t, oldKey.Id, key.Id)
	assert.Zero(t, key.UsedQuota)
	assert.Equal(t, common.QuotaForNewUser, user.Quota, "provisioning never grants extra balance")
	team, err := model.CreateWorkspaceTeam(user.Id, "白夜后援会")
	require.NoError(t, err)
	assert.Equal(t, "白夜后援会", team.Name)
	repeated, err := model.GetWorkspaceKey(user.Id, true)
	require.NoError(t, err)
	assert.Equal(t, key.Id, repeated.Id, "team creation preserves the automatic key")
}

func TestWorkspaceUsageIsolation(t *testing.T) {
	setupTeamDatabase(t)
	require.NoError(t, model.DB.AutoMigrate(&model.QuotaData{}))
	users := []model.User{
		{Username: "usage-owner", Role: common.RoleCommonUser, Status: common.UserStatusEnabled},
		{Username: "usage-member", Role: common.RoleCommonUser, Status: common.UserStatusEnabled},
		{Username: "usage-stranger", Role: common.RoleCommonUser, Status: common.UserStatusEnabled},
	}
	sessions := make([]string, len(users))
	for i := range users {
		users[i].AffCode = fmt.Sprintf("usage-aff-%d", i)
		require.NoError(t, model.DB.Create(&users[i]).Error)
		session, err := service.CreateLoginSession(users[i].Id, "password", "127.0.0.1", "usage-test")
		require.NoError(t, err)
		sessions[i] = session.AccessToken
	}
	team, err := model.CreateWorkspaceTeam(users[0].Id, "Usage team")
	require.NoError(t, err)
	code, _, err := model.CreateWorkspaceInvite(users[0].Id)
	require.NoError(t, err)
	require.NoError(t, model.JoinWorkspaceTeam(users[1].Id, code))
	ownerKey, err := model.GetWorkspaceKey(users[0].Id, false)
	require.NoError(t, err)
	memberKey, err := model.GetWorkspaceKey(users[1].Id, false)
	require.NoError(t, err)
	now := common.GetTimestamp()
	logs := []model.Log{
		{UserId: users[0].Id, TokenId: ownerKey.Id, Quota: 100, RequestId: "owner-request"},
		{UserId: users[0].Id, TokenId: memberKey.Id, Quota: 200, RequestId: "member-request"},
		{UserId: users[1].Id, TokenId: 0, Quota: 300, RequestId: "pre-team-request"},
		{UserId: users[2].Id, TokenId: 0, Quota: 400, RequestId: "stranger-request"},
	}
	for i := range logs {
		logs[i].Type, logs[i].ModelName, logs[i].CreatedAt = model.LogTypeConsume, "gpt-6-luna", now
		logs[i].PromptTokens, logs[i].CompletionTokens = 10, 2
		logs[i].Other = `{"cache_tokens":0,"admin_info":{"private":"hidden","usage_billing_path":"upstream"}}`
		require.NoError(t, model.LOG_DB.Create(&logs[i]).Error)
		require.NoError(t, model.DB.Create(&model.QuotaData{UserID: logs[i].UserId, TokenID: logs[i].TokenId, UseGroup: "default", ModelName: logs[i].ModelName, CreatedAt: now, Count: 1, Quota: logs[i].Quota, TokenUsed: 12}).Error)
	}
	router := gin.New()
	router.GET("/api/log/self", middleware.UserAuth(), GetUserLogs)
	router.GET("/api/log/self/stat", middleware.UserAuth(), GetLogsSelfStat)
	router.GET("/api/data/self", middleware.UserAuth(), GetUserQuotaDates)
	router.GET("/api/data/flow/self", middleware.UserAuth(), GetUserFlowQuotaDates)
	for i, expected := range []int{100, 500, 400} {
		for _, path := range []string{"/api/log/self", "/api/log/self/stat", "/api/data/self", "/api/data/flow/self"} {
			req := httptest.NewRequest("GET", fmt.Sprintf("%s?start_timestamp=%d&end_timestamp=%d&user_id=%d&username=usage-owner&type=2", path, now-60, now+60, users[0].Id), nil)
			req.Header.Set("Authorization", "Bearer "+sessions[i])
			res := httptest.NewRecorder()
			router.ServeHTTP(res, req)
			var body map[string]any
			require.NoError(t, common.Unmarshal(res.Body.Bytes(), &body))
			require.Equal(t, true, body["success"], path)
			sum := 0
			switch path {
			case "/api/log/self":
				for _, item := range body["data"].(map[string]any)["items"].([]any) {
					sum += int(item.(map[string]any)["quota"].(float64))
				}
				assert.NotContains(t, res.Body.String(), "hidden")
				assert.Contains(t, res.Body.String(), "usage_estimated")
			case "/api/log/self/stat":
				sum = int(body["data"].(map[string]any)["quota"].(float64))
			case "/api/data/self", "/api/data/flow/self":
				for _, item := range body["data"].([]any) {
					row := item.(map[string]any)
					if path == "/api/data/flow/self" {
						assert.NotContains(t, row, "username")
						assert.NotContains(t, row, "channel_name")
						assert.NotContains(t, row, "node_name")
					}
					sum += int(row["quota"].(float64))
				}
			}
			assert.Equal(t, expected, sum, "user %d %s must retain personal history and exclude other members", i, path)
		}
	}
	// A corrupted/reused reference must never disclose another user's credential.
	require.NoError(t, model.DB.Model(memberKey).Update("workspace_user_id", users[2].Id).Error)
	_, err = model.GetWorkspaceKey(users[1].Id, false)
	assert.Error(t, err)
	_, err = model.GetOwnedWorkspaceMemberToken(team.OwnerUserID, users[1].Id)
	assert.Error(t, err)
}

// External runs require dedicated, disposable databases. Keeping logs in a
// separate database also protects against accidentally adding a cross-DB join.
func setupTeamDatabase(t *testing.T) {
	t.Helper()
	require.NoError(t, i18n.Init())
	previousDB, previousLogDB := model.DB, model.LOG_DB
	previousMain, previousLog := common.MainDatabaseType(), common.LogDatabaseType()
	previousRedis, previousMaster := common.RedisEnabled, common.IsMasterNode
	previousSQLite, previousMemory := common.SQLitePath, common.MemoryCacheEnabled
	engine := os.Getenv("TEAM_TEST_DB_ENGINE")
	require.Contains(t, []string{"", "sqlite", "mysql", "postgres"}, engine)
	mainDSN, logDSN := os.Getenv("TEAM_TEST_DSN"), os.Getenv("TEAM_TEST_LOG_DSN")
	if engine == "mysql" || engine == "postgres" {
		require.NotEmpty(t, mainDSN)
		require.NotEmpty(t, logDSN)
	} else {
		mainDSN, logDSN = "local", "local"
	}
	t.Setenv("SQL_DSN", mainDSN)
	t.Setenv("LOG_SQL_DSN", logDSN)
	common.RedisEnabled, common.IsMasterNode, common.MemoryCacheEnabled = false, false, false
	common.SQLitePath = filepath.Join(t.TempDir(), "team.db")
	require.NoError(t, model.InitDB())
	_ = model.PurgeSubscriptionPlanCache()
	common.SQLitePath = filepath.Join(t.TempDir(), "team-logs.db")
	require.NoError(t, model.InitLogDB())
	mainSQL, err := model.DB.DB()
	require.NoError(t, err)
	logSQL, err := model.LOG_DB.DB()
	require.NoError(t, err)
	mainSQL.SetMaxOpenConns(1)
	logSQL.SetMaxOpenConns(1)
	common.IsMasterNode = true
	t.Cleanup(func() {
		_ = model.PurgeSubscriptionPlanCache()
		assert.NoError(t, mainSQL.Close())
		assert.NoError(t, logSQL.Close())
		model.DB, model.LOG_DB = previousDB, previousLogDB
		common.SetDatabaseTypes(previousMain, previousLog)
		common.RedisEnabled, common.IsMasterNode = previousRedis, previousMaster
		common.SQLitePath, common.MemoryCacheEnabled = previousSQLite, previousMemory
	})
	for range 2 {
		require.NoError(t, model.DB.AutoMigrate(&model.Option{}, &model.UserAccessToken{}))
		require.NoError(t, model.DB.AutoMigrate(&model.SubscriptionPlan{}, &model.SubscriptionOrder{}, &model.UserSubscription{}, &model.SubscriptionPreConsumeRecord{}, &model.TopUp{}))
		require.NoError(t, model.DB.AutoMigrate(&model.User{}, &model.Token{}, &model.UserSession{}, &model.AuthzRole{}, &model.CasbinRule{}, &model.Channel{}, &model.Ability{}, &model.Task{}, &model.WorkspaceTeam{}, &model.WorkspaceMember{}, &model.WorkspaceInvite{}, &model.WorkspacePersonalKey{}, &model.WorkspaceUsageAttribution{}))
		require.NoError(t, model.LOG_DB.AutoMigrate(&model.Log{}, &model.AuditLog{}))
		require.NoError(t, authz.Init(model.DB))
	}
	require.NoError(t, model.EnsureLegacyAccessTokenRetireAt(common.GetTimestamp()))
	var count int64
	require.NoError(t, model.DB.Model(&model.User{}).Count(&count).Error)
	require.Zero(t, count, "TEAM_TEST_DSN must reference an empty disposable database")
}

func TestTeamMVP(t *testing.T) {
	setupTeamDatabase(t)
	adminPAT := "team-admin-pat"
	admin := model.User{Username: "team-admin", Role: common.RoleAdminUser, Status: common.UserStatusEnabled, AccessToken: &adminPAT, AffCode: "team-admin"}
	require.NoError(t, model.DB.Create(&admin).Error)
	commonPAT := "team-common-pat"
	member := model.User{Username: "team-existing", Role: common.RoleCommonUser, Status: common.UserStatusEnabled, AccessToken: &commonPAT, AffCode: "team-existing"}
	require.NoError(t, model.DB.Create(&member).Error)
	login, err := service.CreateLoginSession(admin.Id, "password", "127.0.0.1", "team-test")
	require.NoError(t, err)
	router := gin.New()
	router.Use(middleware.RequestId())
	team := router.Group("/api/team", middleware.DisableCache(), middleware.AdminAuth())
	team.GET("/overview", middleware.RequirePermission(authz.TeamRead), GetTeamOverview)
	team.POST("/members", middleware.RequirePermission(authz.TeamWrite), CreateTeamMember)
	router.GET("/relay-key", middleware.TokenAuth(), func(c *gin.Context) { c.JSON(200, gin.H{"user_id": c.GetInt("id")}) })
	call := func(method, path, token, body string) *httptest.ResponseRecorder {
		req := httptest.NewRequest(method, path, strings.NewReader(body))
		req.Header.Set("Content-Type", "application/json")
		if token != "" {
			req.Header.Set("Authorization", "Bearer "+token)
		}
		res := httptest.NewRecorder()
		router.ServeHTTP(res, req)
		return res
	}
	for _, token := range []string{"", "invalid", commonPAT} {
		for _, method := range []string{http.MethodGet, http.MethodPost} {
			path := "/api/team/overview"
			if method == http.MethodPost {
				path = "/api/team/members"
			}
			assert.Contains(t, []int{401, 403}, call(method, path, token, `{}`).Code)
		}
	}
	require.NoError(t, model.DB.Model(&admin).Update("status", common.UserStatusDisabled).Error)
	for _, token := range []string{adminPAT, login.AccessToken} {
		assert.Equal(t, 401, call("GET", "/api/team/overview", token, "").Code)
		assert.Equal(t, 401, call("POST", "/api/team/members", token, `{}`).Code)
	}
	require.NoError(t, model.DB.Model(&admin).Update("status", common.UserStatusEnabled).Error)
	require.NoError(t, authz.SetUserPermissions(admin.Id, authz.PermissionsMap{authz.ResourceTeam: {authz.ActionRead: false, authz.ActionWrite: false}}))
	for _, token := range []string{adminPAT, login.AccessToken} {
		assert.Equal(t, 403, call("GET", "/api/team/overview", token, "").Code)
		assert.Equal(t, 403, call("POST", "/api/team/members", token, `{}`).Code)
	}
	require.NoError(t, authz.SetUserPermissions(admin.Id, authz.PermissionsMap{authz.ResourceTeam: {authz.ActionRead: true, authz.ActionWrite: true}}))
	for _, body := range []string{`{}`, `{"username":"bad name","quota":10}`, `{"username":"team-new","quota":0}`, `{"username":"team-new","quota":2000000001}`, `{"username":"team-new","quota":10,"models":["bad,model"]}`} {
		assert.Contains(t, call("POST", "/api/team/members", login.AccessToken, body).Body.String(), `"success":false`)
	}
	body := `{"username":"team-new","display_name":"New member","quota":500000,"models":["gpt-image-2","gpt-6-luna","gpt-image-2"],"role":100}`
	response := call("POST", "/api/team/members", login.AccessToken, body)
	require.Equal(t, 200, response.Code)
	assert.Contains(t, response.Header().Get("Cache-Control"), "no-store")
	var created struct {
		Success bool
		Data    service.TeamMemberCredentials
	}
	require.NoError(t, common.Unmarshal(response.Body.Bytes(), &created))
	require.True(t, created.Success, response.Body.String())
	assert.NotContains(t, response.Body.String(), `"password"`)
	assert.True(t, strings.HasPrefix(created.Data.APIKey, "sk-"))
	var stored model.User
	require.NoError(t, model.DB.First(&stored, created.Data.User.Id).Error)
	assert.Equal(t, common.RoleCommonUser, stored.Role, "extra request fields cannot escalate roles")
	assert.Equal(t, 500000, stored.Quota)
	assert.Equal(t, "wallet_only", stored.GetSetting().BillingPreference)
	assert.Empty(t, stored.Password, "API-only onboarding must not issue a permanent initial password")
	invalidLogin := model.User{Username: stored.Username, Password: "anything"}
	assert.ErrorIs(t, invalidLogin.ValidateAndFill(), model.ErrInvalidCredentials)
	var key model.Token
	require.NoError(t, model.DB.First(&key, created.Data.TokenId).Error)
	assert.Equal(t, stored.Id, key.UserId)
	assert.True(t, key.UnlimitedQuota, "all member keys share the same native wallet")
	assert.True(t, key.ModelLimitsEnabled)
	assert.Equal(t, "gpt-image-2,gpt-6-luna", key.ModelLimits)
	assert.Equal(t, 200, call("GET", "/relay-key", created.Data.APIKey, "").Code)
	assert.Equal(t, 401, call("GET", "/api/team/overview", created.Data.APIKey, "").Code)
	assert.Contains(t, call("POST", "/api/team/members", login.AccessToken, body).Body.String(), `"success":false`)
	rollback := model.User{Username: "team-rollback", Role: common.RoleCommonUser, Quota: 100000, AffCode: "team-rollback"}
	require.Error(t, model.CreateTeamMember(&rollback, &model.Token{Key: key.Key}))
	var count int64
	require.NoError(t, model.DB.Model(&model.User{}).Where("username = ?", rollback.Username).Count(&count).Error)
	assert.Zero(t, count, "a failed key must roll back its allocated wallet and user")
	for _, entry := range []model.Log{
		{UserId: member.Id, Type: model.LogTypeConsume, CreatedAt: 100, Quota: 10, PromptTokens: 20, CompletionTokens: 3},
		{UserId: stored.Id, Type: model.LogTypeConsume, CreatedAt: 101, Quota: 30, PromptTokens: 40, CompletionTokens: 5},
		{UserId: stored.Id, Type: model.LogTypeManage, CreatedAt: 101, Quota: 500},
		{UserId: stored.Id, Type: model.LogTypeConsume, CreatedAt: 200, Quota: 90},
		{UserId: admin.Id, Type: model.LogTypeConsume, CreatedAt: 101, Quota: 99},
	} {
		require.NoError(t, model.LOG_DB.Create(&entry).Error)
	}
	usage := call("GET", "/api/team/overview?start_timestamp=100&end_timestamp=200", adminPAT, "")
	var overview struct {
		Success bool
		Data    model.TeamOverview
	}
	require.NoError(t, common.Unmarshal(usage.Body.Bytes(), &overview))
	require.True(t, overview.Success)
	require.Len(t, overview.Data.Members, 2)
	assert.Equal(t, stored.Id, overview.Data.Members[0].Id)
	assert.EqualValues(t, 101, overview.Data.Members[0].LastRequestAt)
	assert.Equal(t, model.TeamTotals{Quota: 40, Requests: 2, PromptTokens: 60, CompletionTokens: 8}, overview.Data.Totals)
	for _, query := range []string{"start_timestamp=-1", "start_timestamp=2&end_timestamp=1", "start_timestamp=0&end_timestamp=999999999"} {
		assert.Contains(t, call("GET", "/api/team/overview?"+query, adminPAT, "").Body.String(), `"success":false`)
	}
	var audits []model.AuditLog
	require.NoError(t, model.LOG_DB.Where("action = ?", "user.create").Find(&audits).Error)
	require.Len(t, audits, 1)
	assert.Equal(t, admin.Id, audits[0].UserId)
	encoded, err := common.Marshal(audits)
	require.NoError(t, err)
	for _, secret := range []string{adminPAT, commonPAT, login.AccessToken, created.Data.APIKey, key.Key} {
		assert.NotContains(t, string(encoded), secret)
		assert.NotContains(t, usage.Body.String(), secret)
	}
	assert.Contains(t, string(encoded), fmt.Sprintf(`"target_user_id":%d`, stored.Id))
}

// Disabling enrollment must reject the server action as well as hide the UI.
func TestWorkspaceDisabledAccountVerification(t *testing.T) {
	oldEmail, oldTwoFA, oldRegistration := common.EmailBindingEnabled, common.TwoFAEnrollmentEnabled, common.EmailVerificationEnabled
	common.EmailBindingEnabled, common.TwoFAEnrollmentEnabled, common.EmailVerificationEnabled = false, false, false
	t.Cleanup(func() {
		common.EmailBindingEnabled, common.TwoFAEnrollmentEnabled, common.EmailVerificationEnabled = oldEmail, oldTwoFA, oldRegistration
	})
	for _, handler := range []gin.HandlerFunc{Setup2FA, Enable2FA, EmailBindStart, EmailBindResend, EmailBind, SendEmailVerification} {
		response := httptest.NewRecorder()
		c, _ := gin.CreateTestContext(response)
		c.Request = httptest.NewRequest(http.MethodPost, "/", strings.NewReader("{}"))
		handler(c)
		var result map[string]any
		require.NoError(t, common.Unmarshal(response.Body.Bytes(), &result))
		assert.Equal(t, false, result["success"])
	}
}

func signEpayTestParams(params map[string]string, secret string) string {
	keys := make([]string, 0, len(params))
	for k, v := range params {
		if k == "sign" || k == "sign_type" || v == "" {
			continue
		}
		keys = append(keys, k)
	}
	slices.Sort(keys)
	var b strings.Builder
	for i, k := range keys {
		if i > 0 {
			b.WriteByte('&')
		}
		b.WriteString(k)
		b.WriteByte('=')
		b.WriteString(params[k])
	}
	b.WriteString(secret)
	sum := md5.Sum([]byte(b.String()))
	return hex.EncodeToString(sum[:])
}

func TestTeamSubscriptionPurchaseSeatsAndLifecycle(t *testing.T) {
	setupTeamDatabase(t)

	oldSecret := common.CryptoSecret
	oldRate, oldPrice := operation_setting.USDExchangeRate, operation_setting.Price
	oldPayAddr, oldEpayID, oldEpayKey := operation_setting.PayAddress, operation_setting.EpayId, operation_setting.EpayKey
	oldPayMethods := operation_setting.PayMethods
	paymentSetting := operation_setting.GetPaymentSetting()
	oldSignType := paymentSetting.EpaySignType

	common.CryptoSecret = "realyu-team-invite-test-fixed-secret-20261218"
	operation_setting.USDExchangeRate = 7.0
	operation_setting.Price = 7.0
	mockEpay := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusOK)
	}))
	operation_setting.PayAddress = mockEpay.URL
	operation_setting.EpayId = "10001"
	operation_setting.EpayKey = "epay-test-md5-secret-key"
	operation_setting.PayMethods = []map[string]string{{"name": "微信", "type": "wxpay"}}
	paymentSetting.EpaySignType = operation_setting.EpaySignTypeMD5
	t.Cleanup(func() {
		mockEpay.Close()
		common.CryptoSecret = oldSecret
		operation_setting.USDExchangeRate, operation_setting.Price = oldRate, oldPrice
		operation_setting.PayAddress, operation_setting.EpayId, operation_setting.EpayKey = oldPayAddr, oldEpayID, oldEpayKey
		operation_setting.PayMethods = oldPayMethods
		paymentSetting.EpaySignType = oldSignType
		_ = model.PurgeSubscriptionPlanCache()
	})

	admin := model.User{Username: "sub-admin", Role: common.RoleAdminUser, Status: common.UserStatusEnabled, Group: "default", AuthVersion: 1, AffCode: "sub-admin"}
	require.NoError(t, model.DB.Create(&admin).Error)
	adminSession, err := service.CreateLoginSession(admin.Id, "password", "127.0.0.1", "sub-test")
	require.NoError(t, err)

	// Users:
	// [0] oldOwner (owns oldTeam)
	// [1] buyerA (starts as ordinary member of oldTeam, has personal wallet + personal sub + personal key)
	// [2] buyerB (buys via Epay webhook)
	// [3] joiner1
	// [4] joiner2
	// [5] joiner3
	users := make([]model.User, 6)
	sessions := make([]string, 6)
	for i := range users {
		quota := 2_000_000
		if i == 1 {
			quota = 25_000_000 // $50 wallet
		}
		users[i] = model.User{
			Username:    fmt.Sprintf("teamflow%d", i),
			DisplayName: fmt.Sprintf("Flow %d", i),
			Role:        common.RoleCommonUser,
			Status:      common.UserStatusEnabled,
			Quota:       quota,
			Group:       "default",
			AuthVersion: 1,
			AffCode:     fmt.Sprintf("teamflow-aff-%d", i),
		}
		require.NoError(t, model.DB.Create(&users[i]).Error)
		sess, sessErr := service.CreateLoginSession(users[i].Id, "password", "127.0.0.1", "sub-test")
		require.NoError(t, sessErr)
		sessions[i] = sess.AccessToken
	}

	r := gin.New()
	r.Use(middleware.RequestId())
	w := r.Group("/api/workspace", middleware.UserAuth(), WorkspaceSessionRequired)
	w.GET("", GetWorkspace)
	w.GET("/team", GetWorkspaceTeam)
	w.GET("/team/invite", GetWorkspaceInvite)
	w.POST("/key", CreateWorkspaceKey)
	w.POST("/key/reveal", RevealWorkspaceKey)
	w.POST("/team", CreateWorkspaceTeam)
	w.POST("/team/invites", CreateWorkspaceInvite)
	w.POST("/team/join", JoinWorkspaceTeam)
	w.POST("/team/leave", LeaveWorkspaceTeam)
	w.PATCH("/team/members/:id", UpdateWorkspaceMember)
	w.DELETE("/team/members/:id", RemoveWorkspaceMember)

	subRoute := r.Group("/api/subscription", middleware.UserAuth())
	subRoute.GET("/plans", GetSubscriptionPlans)
	subRoute.GET("/self", GetSubscriptionSelf)
	subRoute.GET("/self/orders", GetSubscriptionSelfOrders)
	subRoute.POST("/balance/pay", SubscriptionRequestBalancePay)
	subRoute.POST("/epay/pay", SubscriptionRequestEpay)

	subAdmin := r.Group("/api/subscription/admin", middleware.AdminAuth())
	subAdmin.POST("/plans", AdminCreateSubscriptionPlan)
	subAdmin.PUT("/plans/:id", AdminUpdateSubscriptionPlan)

	r.POST("/api/subscription/epay/notify", SubscriptionEpayNotify)
	r.GET("/api/subscription/epay/notify", SubscriptionEpayNotify)
	r.GET("/relay-key", middleware.TokenAuth(), func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{"user_id": c.GetInt("id"), "workspace_user_id": c.GetInt("workspace_user_id")})
	})

	call := func(method, path, credential, body string) (*httptest.ResponseRecorder, map[string]any) {
		req := httptest.NewRequest(method, path, strings.NewReader(body))
		req.Header.Set("Content-Type", "application/json")
		if credential != "" {
			req.Header.Set("Authorization", "Bearer "+credential)
		}
		res := httptest.NewRecorder()
		r.ServeHTTP(res, req)
		var out map[string]any
		require.NoError(t, common.Unmarshal(res.Body.Bytes(), &out), res.Body.String())
		return res, out
	}

	// 1. Admin plan validation (currency, funding_scope, seat_limit, weekly_amount).
	for _, invalidBody := range []string{
		`{"plan":{"title":"BadCurrency","price_amount":98,"currency":"EUR","funding_scope":"team","seat_limit":5,"total_amount":1000}}`,
		`{"plan":{"title":"ZeroSeatTeam","price_amount":98,"currency":"CNY","funding_scope":"team","seat_limit":0,"total_amount":1000}}`,
		`{"plan":{"title":"OverSeatTeam","price_amount":98,"currency":"CNY","funding_scope":"team","seat_limit":1001,"total_amount":1000}}`,
		`{"plan":{"title":"WeeklyExceedsTotal","price_amount":98,"currency":"CNY","funding_scope":"team","seat_limit":5,"total_amount":1000,"weekly_amount":2000}}`,
	} {
		_, bad := call("POST", "/api/subscription/admin/plans", adminSession.AccessToken, invalidBody)
		assert.Equal(t, false, bad["success"], invalidBody)
	}

	_, personalPlanCreated := call("POST", "/api/subscription/admin/plans", adminSession.AccessToken,
		`{"plan":{"title":"Personal 28d","price_amount":70,"currency":"CNY","duration_unit":"day","duration_value":28,"enabled":true,"funding_scope":"personal","total_amount":20000000,"weekly_amount":5000000}}`)
	require.Equal(t, true, personalPlanCreated["success"])
	personalPlanID := int(personalPlanCreated["data"].(map[string]any)["id"].(float64))

	_, teamPlanCreated := call("POST", "/api/subscription/admin/plans", adminSession.AccessToken,
		`{"plan":{"title":"Team 3-Seat 28d","price_amount":140,"currency":"CNY","duration_unit":"day","duration_value":28,"enabled":true,"funding_scope":"team","seat_limit":3,"total_amount":40000000,"weekly_amount":10000000}}`)
	require.Equal(t, true, teamPlanCreated["success"])
	teamPlanID := int(teamPlanCreated["data"].(map[string]any)["id"].(float64))

	_, expensiveTeamCreated := call("POST", "/api/subscription/admin/plans", adminSession.AccessToken,
		`{"plan":{"title":"Enterprise Team","price_amount":7000,"currency":"CNY","duration_unit":"day","duration_value":28,"enabled":true,"funding_scope":"team","seat_limit":30,"total_amount":2000000000,"weekly_amount":500000000}}`)
	require.Equal(t, true, expensiveTeamCreated["success"])
	expensivePlanID := int(expensiveTeamCreated["data"].(map[string]any)["id"].(float64))

	// 2. Prepare buyerA: personal key + personal subscription + ordinary membership in oldTeam.
	buyerPersonalToken, err := model.GetWorkspaceKey(users[1].Id, true)
	require.NoError(t, err)
	require.NotNil(t, buyerPersonalToken)
	_, buyPersonalResp := call("POST", "/api/subscription/balance/pay", sessions[1], fmt.Sprintf(`{"plan_id":%d}`, personalPlanID))
	require.Equal(t, true, buyPersonalResp["success"])
	// 70 CNY / 7.0 * 500,000 = 5,000,000 deducted -> 20,000,000 left.
	var buyerAfterPersonal model.User
	require.NoError(t, model.DB.First(&buyerAfterPersonal, users[1].Id).Error)
	require.Equal(t, 20_000_000, buyerAfterPersonal.Quota)

	oldTeam, err := model.CreateWorkspaceTeam(users[0].Id, "Legacy Team")
	require.NoError(t, err)
	oldInvite, _, err := model.CreateWorkspaceInvite(users[0].Id)
	require.NoError(t, err)
	require.NoError(t, model.JoinWorkspaceTeam(users[1].Id, oldInvite))
	_, oldTeamKeyReveal := call("POST", "/api/workspace/key/reveal", sessions[1], `{}`)
	require.Equal(t, true, oldTeamKeyReveal["success"])
	oldMemberTeamKey := oldTeamKeyReveal["data"].(map[string]any)["api_key"].(string)

	// 2a. Insufficient balance rollback: buyerA remains in oldTeam, wallet untouched, no new team created.
	_, failedPurchase := call("POST", "/api/subscription/balance/pay", sessions[1], fmt.Sprintf(`{"plan_id":%d,"team_name":"Should Rollback"}`, expensivePlanID))
	assert.Equal(t, false, failedPurchase["success"])
	require.NoError(t, model.DB.First(&buyerAfterPersonal, users[1].Id).Error)
	assert.Equal(t, 20_000_000, buyerAfterPersonal.Quota)
	ownsAfterFail, err := model.UserOwnsWorkspaceTeam(users[1].Id)
	require.NoError(t, err)
	assert.False(t, ownsAfterFail)
	oldKeyCheck, _ := call("GET", "/relay-key", oldMemberTeamKey, "")
	assert.Equal(t, 200, oldKeyCheck.Code, "failed team purchase must not revoke previous team membership")

	// 2b. Successful CNY balance purchase: exits oldTeam, revokes old team key, preserves personal sub/key/wallet, creates new team + team sub.
	_, teamPurchased := call("POST", "/api/subscription/balance/pay", sessions[1], fmt.Sprintf(`{"plan_id":%d,"team_name":"星海研发组"}`, teamPlanID))
	require.Equal(t, true, teamPurchased["success"])

	require.NoError(t, model.DB.First(&buyerAfterPersonal, users[1].Id).Error)
	// 140 CNY / 7.0 * 500,000 = 10,000,000 deducted -> 10,000,000 remaining.
	assert.Equal(t, 10_000_000, buyerAfterPersonal.Quota)
	oldKeyCheck, _ = call("GET", "/relay-key", oldMemberTeamKey, "")
	assert.Equal(t, 401, oldKeyCheck.Code, "previous team key must be disabled when purchasing own team")
	personalKeyCheck, _ := call("GET", "/relay-key", model.WorkspaceKeyText(buyerPersonalToken), "")
	assert.Equal(t, 200, personalKeyCheck.Code, "personal API key must remain intact")

	_, selfSubs := call("GET", "/api/subscription/self", sessions[1], "")
	require.Equal(t, true, selfSubs["success"])
	personalActiveSubs := selfSubs["data"].(map[string]any)["subscriptions"].([]any)
	require.Len(t, personalActiveSubs, 1, "personal subscriptions endpoint must exclude team_id > 0 subscriptions")

	_, wsTeamResp := call("GET", "/api/workspace/team", sessions[1], "")
	require.Equal(t, true, wsTeamResp["success"])
	wsTeamData := wsTeamResp["data"].(map[string]any)
	teamObj := wsTeamData["team"].(map[string]any)
	newTeamID := int(teamObj["id"].(float64))
	assert.NotEqual(t, oldTeam.ID, newTeamID)
	assert.Equal(t, "星海研发组", teamObj["name"])
	assert.EqualValues(t, 3, teamObj["seat_limit"])
	assert.EqualValues(t, 1, teamObj["seat_used"])
	teamSubs := wsTeamData["subscriptions"].([]any)
	require.Len(t, teamSubs, 1)
	teamSubMap := teamSubs[0].(map[string]any)["subscription"].(map[string]any)
	assert.EqualValues(t, newTeamID, teamSubMap["team_id"])
	assert.EqualValues(t, 40_000_000, teamSubMap["amount_total"])
	assert.EqualValues(t, 10_000_000, teamSubMap["weekly_amount"])

	_, ordersResp := call("GET", "/api/subscription/self/orders", sessions[1], "")
	require.Equal(t, true, ordersResp["success"])
	ordersList := ordersResp["data"].([]any)
	require.Len(t, ordersList, 2)
	latestOrder := ordersList[0].(map[string]any)
	assert.Equal(t, "Team 3-Seat 28d", latestOrder["plan_title"])
	assert.Equal(t, "CNY", latestOrder["currency"])
	assert.Equal(t, "team", latestOrder["funding_scope"])
	assert.EqualValues(t, 3, latestOrder["seat_limit"])
	assert.EqualValues(t, 10_000_000, latestOrder["weekly_amount"])
	assert.EqualValues(t, newTeamID, latestOrder["team_id"])
	assert.Equal(t, "星海研发组", latestOrder["team_name"])
	assert.Equal(t, common.TopUpStatusSuccess, latestOrder["status"])

	// 2c. Existing team owner cannot buy another team (HTTP 400).
	dupBalRes, dupBalBody := call("POST", "/api/subscription/balance/pay", sessions[1], fmt.Sprintf(`{"plan_id":%d}`, teamPlanID))
	assert.Equal(t, http.StatusBadRequest, dupBalRes.Code)
	assert.Equal(t, "You already own a team", dupBalBody["message"])
	dupEpayRes, dupEpayBody := call("POST", "/api/subscription/epay/pay", sessions[1], fmt.Sprintf(`{"plan_id":%d,"payment_method":"wxpay"}`, teamPlanID))
	assert.Equal(t, http.StatusBadRequest, dupEpayRes.Code)
	assert.Equal(t, "You already own a team", dupEpayBody["message"])

	// 3. Epay order snapshot + webhook fulfillment + duplicate callback idempotency.
	epayReqRes, epayReqBody := call("POST", "/api/subscription/epay/pay", sessions[2], fmt.Sprintf(`{"plan_id":%d,"payment_method":"wxpay","team_name":"Epay 团队"}`, teamPlanID))
	require.Equal(t, http.StatusOK, epayReqRes.Code)
	epayParams := epayReqBody["data"].(map[string]any)
	tradeNo := epayParams["out_trade_no"].(string)
	assert.Equal(t, "140.00", epayParams["money"])
	ownsBeforeWebhook, err := model.UserOwnsWorkspaceTeam(users[2].Id)
	require.NoError(t, err)
	assert.False(t, ownsBeforeWebhook, "pending unpaid order must never create a team")

	// Mutate plan seat_limit after order creation; fulfillment must honor the frozen order snapshot (3 seats).
	_, planEdited := call("PUT", fmt.Sprintf("/api/subscription/admin/plans/%d", teamPlanID), adminSession.AccessToken,
		`{"plan":{"title":"Team 3-Seat 28d","price_amount":140,"currency":"CNY","duration_unit":"day","duration_value":28,"enabled":false,"funding_scope":"team","seat_limit":10,"total_amount":40000000,"weekly_amount":10000000}}`)
	require.Equal(t, true, planEdited["success"])

	// Failed trade status must not fulfill.
	closedParams := map[string]string{
		"pid":          operation_setting.EpayId,
		"trade_no":     "EPAY-GW-9001",
		"out_trade_no": tradeNo,
		"type":         "wxpay",
		"name":         "SUB:Team 3-Seat 28d",
		"money":        "140.00",
		"trade_status": "TRADE_CLOSED",
	}
	closedParams["sign"] = signEpayTestParams(closedParams, operation_setting.EpayKey)
	closedParams["sign_type"] = "MD5"
	closedValues := url.Values{}
	for k, v := range closedParams {
		closedValues.Set(k, v)
	}
	closedReq := httptest.NewRequest(http.MethodPost, "/api/subscription/epay/notify", strings.NewReader(closedValues.Encode()))
	closedReq.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	closedRec := httptest.NewRecorder()
	r.ServeHTTP(closedRec, closedReq)
	assert.Equal(t, "fail", closedRec.Body.String())
	ownsAfterClosed, err := model.UserOwnsWorkspaceTeam(users[2].Id)
	require.NoError(t, err)
	assert.False(t, ownsAfterClosed)

	// Valid TRADE_SUCCESS webhook + duplicate webhook replay idempotency.
	okParams := map[string]string{
		"pid":          operation_setting.EpayId,
		"trade_no":     "EPAY-GW-9002",
		"out_trade_no": tradeNo,
		"type":         "wxpay",
		"name":         "SUB:Team 3-Seat 28d",
		"money":        "140.00",
		"trade_status": "TRADE_SUCCESS",
	}
	okParams["sign"] = signEpayTestParams(okParams, operation_setting.EpayKey)
	okParams["sign_type"] = "MD5"
	okValues := url.Values{}
	for k, v := range okParams {
		okValues.Set(k, v)
	}
	for range 3 {
		notifyReq := httptest.NewRequest(http.MethodPost, "/api/subscription/epay/notify", strings.NewReader(okValues.Encode()))
		notifyReq.Header.Set("Content-Type", "application/x-www-form-urlencoded")
		notifyRec := httptest.NewRecorder()
		r.ServeHTTP(notifyRec, notifyReq)
		require.Equal(t, "success", notifyRec.Body.String())
	}

	var epayTeam model.WorkspaceTeam
	require.NoError(t, model.DB.Where("owner_user_id = ?", users[2].Id).First(&epayTeam).Error)
	assert.Equal(t, "Epay 团队", epayTeam.Name)
	assert.Equal(t, 3, epayTeam.SeatLimit, "frozen order snapshot seat_limit must win over post-order plan edits")
	var epaySubCount int64
	require.NoError(t, model.DB.Model(&model.UserSubscription{}).Where("team_id = ?", epayTeam.ID).Count(&epaySubCount).Error)
	assert.EqualValues(t, 1, epaySubCount, "duplicate callbacks must not duplicate team subscriptions")

	// 4. Persistent encrypted invite reveal, legacy hash fallback, and rotation.
	_, emptyInvite := call("GET", "/api/workspace/team/invite", sessions[1], "")
	require.Equal(t, true, emptyInvite["success"])
	assert.Equal(t, "", emptyInvite["data"].(map[string]any)["code"])
	assert.Equal(t, false, emptyInvite["data"].(map[string]any)["has_legacy_hash"])

	// Seed a legacy hash-only invite and verify graceful degradation.
	legacyPlain := strings.Repeat("l", 48)
	legacySum := sha256.Sum256([]byte(legacyPlain))
	require.NoError(t, model.DB.Create(&model.WorkspaceInvite{
		Hash:      hex.EncodeToString(legacySum[:]),
		TeamID:    newTeamID,
		ExpiresAt: common.GetTimestamp() + 3600,
	}).Error)
	_, legacyView := call("GET", "/api/workspace/team/invite", sessions[1], "")
	require.Equal(t, true, legacyView["success"])
	assert.Equal(t, "", legacyView["data"].(map[string]any)["code"])
	assert.Equal(t, true, legacyView["data"].(map[string]any)["has_legacy_hash"])

	// Rotate to a persistent encrypted invite; legacy code immediately expires.
	_, genInvite := call("POST", "/api/workspace/team/invites", sessions[1], "{}")
	require.Equal(t, true, genInvite["success"])
	activeCode := genInvite["data"].(map[string]any)["code"].(string)
	require.NotEmpty(t, activeCode)

	var activeInvRow model.WorkspaceInvite
	activeHash := sha256.Sum256([]byte(activeCode))
	require.NoError(t, model.DB.Where("hash = ?", hex.EncodeToString(activeHash[:])).First(&activeInvRow).Error)
	assert.NotEmpty(t, activeInvRow.CodeEncrypted)
	assert.NotContains(t, activeInvRow.CodeEncrypted, activeCode)

	_, persistentView := call("GET", "/api/workspace/team/invite", sessions[1], "")
	require.Equal(t, true, persistentView["success"])
	assert.Equal(t, activeCode, persistentView["data"].(map[string]any)["code"])
	assert.Equal(t, false, persistentView["data"].(map[string]any)["has_legacy_hash"])

	_, legacyJoinAttempt := call("POST", "/api/workspace/team/join", sessions[3], fmt.Sprintf(`{"code":%q}`, legacyPlain))
	assert.Equal(t, false, legacyJoinAttempt["success"])

	// 5. Multi-use invite up to SeatLimit (3 = owner + 2 members), 409 TEAM_SEATS_FULL, remove & leave lifecycle.
	join1Res, join1Body := call("POST", "/api/workspace/team/join", sessions[3], fmt.Sprintf(`{"code":%q}`, activeCode))
	require.Equal(t, http.StatusOK, join1Res.Code)
	require.Equal(t, true, join1Body["success"])

	join2Res, join2Body := call("POST", "/api/workspace/team/join", sessions[4], fmt.Sprintf(`{"code":%q}`, activeCode))
	require.Equal(t, http.StatusOK, join2Res.Code)
	require.Equal(t, true, join2Body["success"])

	// Verify newly joined members explicitly have WeeklyQuotaLimit == 0 in DB (not GORM default -1).
	for _, uid := range []int{users[3].Id, users[4].Id} {
		var m model.WorkspaceMember
		require.NoError(t, model.DB.Where("team_id = ? AND user_id = ?", newTeamID, uid).First(&m).Error)
		assert.EqualValues(t, 0, m.WeeklyQuotaLimit, "invited members must start with 0 weekly team cap")
	}

	// Existing member retrying join at full capacity is idempotent 200.
	retryFullRes, retryFullBody := call("POST", "/api/workspace/team/join", sessions[4], fmt.Sprintf(`{"code":%q}`, activeCode))
	assert.Equal(t, http.StatusOK, retryFullRes.Code)
	assert.Equal(t, true, retryFullBody["success"])

	// 4th person (users[5]) at 3/3 capacity receives HTTP 409 TEAM_SEATS_FULL.
	fullRes, fullBody := call("POST", "/api/workspace/team/join", sessions[5], fmt.Sprintf(`{"code":%q}`, activeCode))
	assert.Equal(t, http.StatusConflict, fullRes.Code)
	assert.Equal(t, false, fullBody["success"])
	assert.Equal(t, "TEAM_SEATS_FULL", fullBody["code"])
	assert.Equal(t, "Team seats are full", fullBody["message"])

	// Disabling a member (status=2) still occupies the seat -> still 409 TEAM_SEATS_FULL.
	_, paused := call("PATCH", fmt.Sprintf("/api/workspace/team/members/%d", users[3].Id), sessions[1], `{"status":2}`)
	require.Equal(t, true, paused["success"])
	fullWhilePausedRes, _ := call("POST", "/api/workspace/team/join", sessions[5], fmt.Sprintf(`{"code":%q}`, activeCode))
	assert.Equal(t, http.StatusConflict, fullWhilePausedRes.Code)

	// Owner cannot leave or remove self.
	_, ownerLeave := call("POST", "/api/workspace/team/leave", sessions[1], "{}")
	assert.Equal(t, false, ownerLeave["success"])
	_, ownerSelfRemove := call("DELETE", fmt.Sprintf("/api/workspace/team/members/%d", users[1].Id), sessions[1], "")
	assert.Equal(t, false, ownerSelfRemove["success"])

	// Capture joiner1's team key, then owner removes joiner1 -> frees 1 seat & disables team key without touching personal wallet.
	_, j1KeyBody := call("POST", "/api/workspace/key/reveal", sessions[3], "{}")
	require.Equal(t, true, j1KeyBody["success"])
	j1TeamKey := j1KeyBody["data"].(map[string]any)["api_key"].(string)

	_, removed := call("DELETE", fmt.Sprintf("/api/workspace/team/members/%d", users[3].Id), sessions[1], "")
	require.Equal(t, true, removed["success"])
	j1RelayRes, _ := call("GET", "/relay-key", j1TeamKey, "")
	assert.Equal(t, http.StatusUnauthorized, j1RelayRes.Code)
	var j1User model.User
	require.NoError(t, model.DB.First(&j1User, users[3].Id).Error)
	assert.Equal(t, 2_000_000, j1User.Quota, "removing member must preserve personal wallet")

	// Freed seat allows users[5] to join now!
	join3Res, join3Body := call("POST", "/api/workspace/team/join", sessions[5], fmt.Sprintf(`{"code":%q}`, activeCode))
	require.Equal(t, http.StatusOK, join3Res.Code)
	require.Equal(t, true, join3Body["success"])

	// users[5] voluntarily leaves -> frees seat & disables team key.
	_, j3KeyBody := call("POST", "/api/workspace/key/reveal", sessions[5], "{}")
	j3TeamKey := j3KeyBody["data"].(map[string]any)["api_key"].(string)
	_, leftBody := call("POST", "/api/workspace/team/leave", sessions[5], "{}")
	require.Equal(t, true, leftBody["success"])
	j3RelayRes, _ := call("GET", "/relay-key", j3TeamKey, "")
	assert.Equal(t, http.StatusUnauthorized, j3RelayRes.Code)

	_, finalTeamResp := call("GET", "/api/workspace/team", sessions[1], "")
	require.Equal(t, true, finalTeamResp["success"])
	finalTeamObj := finalTeamResp["data"].(map[string]any)["team"].(map[string]any)
	assert.EqualValues(t, 3, finalTeamObj["seat_limit"])
	assert.EqualValues(t, 2, finalTeamObj["seat_used"])
}

type legacySubscriptionPlanRow struct {
	Id            int     `gorm:"primaryKey;autoIncrement"`
	Title         string  `gorm:"type:varchar(128);not null"`
	PriceAmount   float64 `gorm:"type:decimal(10,2);not null;default:0"`
	Currency      string  `gorm:"type:varchar(8);default:'USD'"`
	DurationUnit  string  `gorm:"type:varchar(16);default:'month'"`
	DurationValue int     `gorm:"default:1"`
	TotalAmount   int64   `gorm:"type:bigint;default:0"`
	Enabled       bool
}

func (legacySubscriptionPlanRow) TableName() string { return "subscription_plans" }

type legacySubscriptionOrderRow struct {
	Id            int     `gorm:"primaryKey;autoIncrement"`
	UserId        int     `gorm:"index"`
	PlanId        int     `gorm:"index"`
	Money         float64 `gorm:"type:decimal(10,2)"`
	TradeNo       string  `gorm:"type:varchar(64);uniqueIndex"`
	PaymentMethod string  `gorm:"type:varchar(32)"`
	CreateTime    int64
	Status        string `gorm:"type:varchar(32);default:'pending'"`
}

func (legacySubscriptionOrderRow) TableName() string { return "subscription_orders" }

type legacyUserSubscriptionRow struct {
	Id          int `gorm:"primaryKey;autoIncrement"`
	UserId      int `gorm:"index"`
	PlanId      int `gorm:"index"`
	StartTime   int64
	EndTime     int64  `gorm:"index"`
	Status      string `gorm:"type:varchar(32);default:'active';index"`
	Source      string `gorm:"type:varchar(32);default:'purchase'"`
	AmountTotal int64  `gorm:"type:bigint;default:0"`
	AmountUsed  int64  `gorm:"type:bigint;default:0"`
}

func (legacyUserSubscriptionRow) TableName() string { return "user_subscriptions" }

type legacyWorkspaceTeamRow struct {
	ID          int    `gorm:"primaryKey"`
	OwnerUserID int    `gorm:"uniqueIndex"`
	Name        string `gorm:"size:80"`
	CreatedAt   int64
}

func (legacyWorkspaceTeamRow) TableName() string { return "workspace_teams" }

type legacyWorkspaceMemberRow struct {
	UserID    int `gorm:"primaryKey;autoIncrement:false"`
	TeamID    int `gorm:"index"`
	TokenID   int `gorm:"uniqueIndex"`
	Status    int
	CreatedAt int64
}

func (legacyWorkspaceMemberRow) TableName() string { return "workspace_members" }

type legacyWorkspaceInviteRow struct {
	Hash      string `gorm:"primaryKey;size:64"`
	TeamID    int    `gorm:"index"`
	ExpiresAt int64
	UsedBy    int
}

func (legacyWorkspaceInviteRow) TableName() string { return "workspace_invites" }

func TestWorkspaceTeamSchemaUpgradeAndIdempotency(t *testing.T) {
	require.NoError(t, i18n.Init())
	previousDB, previousLogDB := model.DB, model.LOG_DB
	previousMain, previousLog := common.MainDatabaseType(), common.LogDatabaseType()
	previousRedis, previousMaster := common.RedisEnabled, common.IsMasterNode
	previousSQLite, previousMemory := common.SQLitePath, common.MemoryCacheEnabled
	engine := os.Getenv("TEAM_TEST_DB_ENGINE")
	require.Contains(t, []string{"", "sqlite", "mysql", "postgres"}, engine)
	mainDSN, logDSN := os.Getenv("TEAM_TEST_DSN"), os.Getenv("TEAM_TEST_LOG_DSN")
	if engine == "mysql" || engine == "postgres" {
		require.NotEmpty(t, mainDSN)
		require.NotEmpty(t, logDSN)
	} else {
		mainDSN, logDSN = "local", "local"
	}
	t.Setenv("SQL_DSN", mainDSN)
	t.Setenv("LOG_SQL_DSN", logDSN)
	mainSQLitePath := filepath.Join(t.TempDir(), "upgrade-main.db")
	logSQLitePath := filepath.Join(t.TempDir(), "upgrade-log.db")

	t.Cleanup(func() {
		_ = model.PurgeSubscriptionPlanCache()
		if model.DB != nil {
			if sqlDB, err := model.DB.DB(); err == nil {
				_ = sqlDB.Close()
			}
		}
		if model.LOG_DB != nil && model.LOG_DB != model.DB {
			if sqlDB, err := model.LOG_DB.DB(); err == nil {
				_ = sqlDB.Close()
			}
		}
		model.DB, model.LOG_DB = previousDB, previousLogDB
		common.SetDatabaseTypes(previousMain, previousLog)
		common.RedisEnabled, common.IsMasterNode = previousRedis, previousMaster
		common.SQLitePath, common.MemoryCacheEnabled = previousSQLite, previousMemory
	})

	// Step 1: Open DB without running master startup migrations so we can seed pre-upgrade tables & rows.
	common.RedisEnabled, common.IsMasterNode, common.MemoryCacheEnabled = false, false, false
	common.SQLitePath = mainSQLitePath
	require.NoError(t, model.InitDB())
	common.SQLitePath = logSQLitePath
	require.NoError(t, model.InitLogDB())

	if common.UsingMainDatabase(common.DatabaseTypeSQLite) {
		var sqliteVer string
		require.NoError(t, model.DB.Raw("SELECT sqlite_version()").Scan(&sqliteVer).Error)
		t.Logf("SQLITE_VERSION: %s", sqliteVer)
	}

	require.NoError(t, model.DB.AutoMigrate(
		&model.User{},
		&model.Token{},
		&legacySubscriptionPlanRow{},
		&legacySubscriptionOrderRow{},
		&legacyUserSubscriptionRow{},
		&legacyWorkspaceTeamRow{},
		&legacyWorkspaceMemberRow{},
		&legacyWorkspaceInviteRow{},
	))

	assert.False(t, model.DB.Migrator().HasTable(&model.WorkspaceUsageAttribution{}))
	assert.False(t, model.DB.Migrator().HasColumn("subscription_plans", "funding_scope"))
	assert.False(t, model.DB.Migrator().HasColumn("subscription_orders", "funding_scope"))
	assert.False(t, model.DB.Migrator().HasColumn("user_subscriptions", "team_id"))
	assert.False(t, model.DB.Migrator().HasColumn("workspace_teams", "seat_limit"))
	assert.False(t, model.DB.Migrator().HasColumn("workspace_members", "weekly_quota_limit"))
	assert.False(t, model.DB.Migrator().HasColumn("workspace_invites", "code_encrypted"))

	now := common.GetTimestamp()
	owner := model.User{Username: "legacy-owner", Role: common.RoleCommonUser, Status: common.UserStatusEnabled, Quota: 1_000_000, Group: "default", AuthVersion: 1, AffCode: "legacy-owner"}
	require.NoError(t, model.DB.Create(&owner).Error)
	ownerTok := model.Token{UserId: owner.Id, WorkspaceUserID: owner.Id, Key: strings.Repeat("k", 48), Name: "legacy-owner", Status: common.TokenStatusEnabled, UnlimitedQuota: true, ExpiredTime: -1, CreatedTime: now}
	require.NoError(t, model.DB.Create(&ownerTok).Error)

	seedPlan := legacySubscriptionPlanRow{Title: "Legacy Personal Plan", PriceAmount: 19.9, Currency: "USD", DurationUnit: "month", DurationValue: 1, TotalAmount: 5_000_000, Enabled: true}
	require.NoError(t, model.DB.Create(&seedPlan).Error)
	seedOrder := legacySubscriptionOrderRow{UserId: owner.Id, PlanId: seedPlan.Id, Money: 19.9, TradeNo: "LEGACY-TRADE-001", PaymentMethod: "epay", CreateTime: now, Status: common.TopUpStatusSuccess}
	require.NoError(t, model.DB.Create(&seedOrder).Error)
	seedSub := legacyUserSubscriptionRow{UserId: owner.Id, PlanId: seedPlan.Id, StartTime: now - 60, EndTime: now + 86400, Status: "active", Source: "purchase", AmountTotal: 5_000_000}
	require.NoError(t, model.DB.Create(&seedSub).Error)
	seedTeam := legacyWorkspaceTeamRow{OwnerUserID: owner.Id, Name: "Legacy Workspace Team", CreatedAt: now}
	require.NoError(t, model.DB.Create(&seedTeam).Error)
	seedMember := legacyWorkspaceMemberRow{UserID: owner.Id, TeamID: seedTeam.ID, TokenID: ownerTok.Id, Status: common.UserStatusEnabled, CreatedAt: now}
	require.NoError(t, model.DB.Create(&seedMember).Error)
	inviteHash := sha256.Sum256([]byte(strings.Repeat("h", 48)))
	seedInvite := legacyWorkspaceInviteRow{Hash: hex.EncodeToString(inviteHash[:]), TeamID: seedTeam.ID, ExpiresAt: now + 3600}
	require.NoError(t, model.DB.Create(&seedInvite).Error)

	mainSQL, err := model.DB.DB()
	require.NoError(t, err)
	logSQL, err := model.LOG_DB.DB()
	require.NoError(t, err)
	require.NoError(t, mainSQL.Close())
	require.NoError(t, logSQL.Close())

	// Step 2: Run full master startup migration (InitDB + InitLogDB) twice in a row to prove upgrade + idempotency.
	common.IsMasterNode = true
	for pass := range 2 {
		common.SQLitePath = mainSQLitePath
		require.NoError(t, model.InitDB(), "InitDB pass %d", pass+1)
		_ = model.PurgeSubscriptionPlanCache()
		common.SQLitePath = logSQLitePath
		require.NoError(t, model.InitLogDB(), "InitLogDB pass %d", pass+1)
		if pass == 0 {
			mSQL, err := model.DB.DB()
			require.NoError(t, err)
			lSQL, err := model.LOG_DB.DB()
			require.NoError(t, err)
			require.NoError(t, mSQL.Close())
			require.NoError(t, lSQL.Close())
		}
	}

	assert.True(t, model.DB.Migrator().HasTable(&model.WorkspaceUsageAttribution{}))

	var upgradedPlan model.SubscriptionPlan
	require.NoError(t, model.DB.First(&upgradedPlan, seedPlan.Id).Error)
	assert.Equal(t, "personal", upgradedPlan.FundingScope)
	assert.Equal(t, 0, upgradedPlan.SeatLimit)
	assert.EqualValues(t, 0, upgradedPlan.WeeklyAmount)

	var upgradedOrder model.SubscriptionOrder
	require.NoError(t, model.DB.First(&upgradedOrder, seedOrder.Id).Error)
	assert.Equal(t, "USD", upgradedOrder.Currency)
	assert.Equal(t, "personal", upgradedOrder.FundingScope)
	assert.Equal(t, 0, upgradedOrder.SeatLimit)
	assert.EqualValues(t, 0, upgradedOrder.WeeklyAmount)
	assert.Equal(t, "", upgradedOrder.TeamName)
	assert.Equal(t, 0, upgradedOrder.TeamId)

	var upgradedSub model.UserSubscription
	require.NoError(t, model.DB.First(&upgradedSub, seedSub.Id).Error)
	assert.Equal(t, 0, upgradedSub.TeamId)

	var upgradedTeam model.WorkspaceTeam
	require.NoError(t, model.DB.First(&upgradedTeam, seedTeam.ID).Error)
	assert.Equal(t, 0, upgradedTeam.SeatLimit)

	var upgradedMember model.WorkspaceMember
	require.NoError(t, model.DB.First(&upgradedMember, "user_id = ?", owner.Id).Error)
	assert.EqualValues(t, -1, upgradedMember.WeeklyQuotaLimit)
	assert.EqualValues(t, 0, upgradedMember.WeeklyQuotaUsed)
	assert.EqualValues(t, 0, upgradedMember.WeeklyResetAt)

	invView, err := model.GetWorkspaceInvite(owner.Id)
	require.NoError(t, err)
	assert.Equal(t, "", invView.Code)
	assert.True(t, invView.HasLegacyHash)

	for range 2 {
		require.NoError(t, model.UpsertWorkspaceUsageAttribution(&model.WorkspaceUsageAttribution{
			RequestId:     "req-upgrade-idem-1",
			TokenId:       ownerTok.Id,
			ActorUserId:   owner.Id,
			FundingUserId: owner.Id,
			FundingTeamId: upgradedTeam.ID,
			FundingGroup:  "default",
			FundingSource: model.WorkspaceFundingTeamSubscription,
			Quota:         1234,
			CreatedAt:     now,
		}))
	}
	var attrCount int64
	require.NoError(t, model.DB.Model(&model.WorkspaceUsageAttribution{}).Where("request_id = ?", "req-upgrade-idem-1").Count(&attrCount).Error)
	assert.EqualValues(t, 1, attrCount)
}
