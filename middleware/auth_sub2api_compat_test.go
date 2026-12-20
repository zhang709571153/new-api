package middleware

import (
	"fmt"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/QuantumNous/new-api/common"
	"github.com/QuantumNous/new-api/i18n"
	"github.com/QuantumNous/new-api/model"
	"github.com/QuantumNous/new-api/service"
	"github.com/gin-gonic/gin"
	"github.com/glebarez/sqlite"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
	"gorm.io/gorm"
)

func setupSub2APITokenAuthTest(t *testing.T) {
	t.Helper()
	gin.SetMode(gin.TestMode)
	require.NoError(t, i18n.Init())

	prevDB := model.DB
	prevLogDB := model.LOG_DB
	prevType := common.MainDatabaseType()
	prevRedis := common.RedisEnabled

	db, err := gorm.Open(sqlite.Open(":memory:"), &gorm.Config{})
	require.NoError(t, err)
	require.NoError(t, db.AutoMigrate(
		&model.User{},
		&model.Token{},
		&model.WorkspaceTeam{},
		&model.WorkspaceMember{},
		&model.WorkspacePersonalKey{},
		&model.Option{},
	))
	model.DB = db
	model.LOG_DB = db
	common.SetMainDatabaseType(common.DatabaseTypeSQLite)
	common.RedisEnabled = false
	t.Setenv("LOG_SQL_DSN", "")
	require.NoError(t, model.InitLogDB())

	t.Cleanup(func() {
		model.DB = prevDB
		model.LOG_DB = prevLogDB
		common.SetMainDatabaseType(prevType)
		common.RedisEnabled = prevRedis
	})
}

func TestTokenAuthAndReadOnlySupport64HexHyphenatedAndChannelPinnedKeys(t *testing.T) {
	setupSub2APITokenAuthTest(t)

	normalUser := &model.User{
		Username: "s2a_member",
		Password: "placeholder-password",
		Role:     common.RoleCommonUser,
		Status:   common.UserStatusEnabled,
		Group:    "default",
		Quota:    500000,
		AffCode:  "aff_m1",
	}
	adminUser := &model.User{
		Username: "s2a_admin",
		Password: "placeholder-password",
		Role:     common.RoleRootUser,
		Status:   common.UserStatusEnabled,
		Group:    "default",
		Quota:    500000,
		AffCode:  "aff_a1",
	}
	require.NoError(t, model.DB.Create(normalUser).Error)
	require.NoError(t, model.DB.Create(adminUser).Error)

	key64Hex := strings.Repeat("0123456789abcdef", 4) // 64 hex chars
	keyHyphenated := "legacy-body-with-hyphens-9876543210abcdef"
	keyNonSk := "plain_legacy_key_without_prefix-42"

	tok64 := &model.Token{
		UserId:         adminUser.Id,
		Key:            key64Hex,
		Name:           "sub2api-64hex",
		Status:         common.TokenStatusEnabled,
		UnlimitedQuota: true,
		ExpiredTime:    -1,
	}
	tokHyphen := &model.Token{
		UserId:         normalUser.Id,
		Key:            keyHyphenated,
		Name:           "sub2api-hyphen",
		Status:         common.TokenStatusEnabled,
		UnlimitedQuota: true,
		ExpiredTime:    -1,
	}
	tokNonSk := &model.Token{
		UserId:         normalUser.Id,
		Key:            keyNonSk,
		Name:           "sub2api-nonsk",
		Status:         common.TokenStatusEnabled,
		UnlimitedQuota: true,
		ExpiredTime:    -1,
	}
	require.NoError(t, model.DB.Create(tok64).Error)
	require.NoError(t, model.DB.Create(tokHyphen).Error)
	require.NoError(t, model.DB.Create(tokNonSk).Error)

	router := gin.New()
	router.GET("/v1/models", TokenAuth(), func(c *gin.Context) {
		pins := service.GetChannelConstraints(c).Pins
		pinId := 0
		if len(pins) > 0 {
			pinId = pins[0].ChannelId
		}
		c.JSON(http.StatusOK, gin.H{
			"token_id":  c.GetInt("token_id"),
			"token_key": c.GetString("token_key"),
			"pin_id":    pinId,
		})
	})
	router.GET("/api/usage/token", TokenAuthReadOnly(), func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{
			"token_id":  c.GetInt("token_id"),
			"token_key": c.GetString("token_key"),
		})
	})

	// 1. 64-hex Sub2API sk-... key works directly
	for _, path := range []string{"/v1/models", "/api/usage/token"} {
		rec := httptest.NewRecorder()
		req := httptest.NewRequest(http.MethodGet, path, nil)
		req.Header.Set("Authorization", "Bearer sk-"+key64Hex)
		router.ServeHTTP(rec, req)
		require.Equal(t, http.StatusOK, rec.Code, path)
		assert.Contains(t, rec.Body.String(), key64Hex)
	}

	// 2. Hyphenated Sub2API sk-... key matches full key and does NOT trigger regular-user channel-select 403
	for _, path := range []string{"/v1/models", "/api/usage/token"} {
		rec := httptest.NewRecorder()
		req := httptest.NewRequest(http.MethodGet, path, nil)
		req.Header.Set("Authorization", "Bearer sk-"+keyHyphenated)
		router.ServeHTTP(rec, req)
		require.Equal(t, http.StatusOK, rec.Code, path)
		assert.Contains(t, rec.Body.String(), keyHyphenated)
	}

	// 3. Non-sk legacy key with hyphen also authenticates cleanly
	for _, path := range []string{"/v1/models", "/api/usage/token"} {
		rec := httptest.NewRecorder()
		req := httptest.NewRequest(http.MethodGet, path, nil)
		req.Header.Set("Authorization", "Bearer "+keyNonSk)
		router.ServeHTTP(rec, req)
		require.Equal(t, http.StatusOK, rec.Code, path)
		assert.Contains(t, rec.Body.String(), keyNonSk)
	}

	// 4. Admin channel-affinity suffix "<64hex>-77" still works as fallback when full key isn't in DB
	recPin := httptest.NewRecorder()
	reqPin := httptest.NewRequest(http.MethodGet, "/v1/models", nil)
	reqPin.Header.Set("Authorization", "Bearer sk-"+key64Hex+"-77")
	router.ServeHTTP(recPin, reqPin)
	require.Equal(t, http.StatusOK, recPin.Code)
	assert.Contains(t, recPin.Body.String(), `"pin_id":77`)
}

func TestWorkspaceMemberKeyCanReachVideoTaskAndResponseRoutes(t *testing.T) {
	setupSub2APITokenAuthTest(t)
	owner := &model.User{Username: "workspace-owner", Password: "placeholder", Role: common.RoleCommonUser, Status: common.UserStatusEnabled, Group: "default", Quota: 1_000_000, AffCode: "aff-owner"}
	member := &model.User{Username: "workspace-member", Password: "placeholder", Role: common.RoleCommonUser, Status: common.UserStatusEnabled, Group: "default", Quota: 1_000_000, AffCode: "aff-member"}
	require.NoError(t, model.DB.Create(owner).Error)
	require.NoError(t, model.DB.Create(member).Error)
	team := &model.WorkspaceTeam{OwnerUserID: owner.Id, Name: "media-team", SeatLimit: 5}
	require.NoError(t, model.DB.Create(team).Error)
	token := &model.Token{UserId: owner.Id, WorkspaceUserID: member.Id, Key: "workspace-member-media-key", Name: "member", Status: common.TokenStatusEnabled, ExpiredTime: -1, UnlimitedQuota: false}
	require.NoError(t, model.DB.Create(token).Error)
	require.NoError(t, model.DB.Create(&model.WorkspaceMember{UserID: member.Id, TeamID: team.ID, TokenID: token.Id, Status: common.UserStatusEnabled, WeeklyQuotaLimit: 1_000_000}).Error)

	router := gin.New()
	accept := func(c *gin.Context) {
		c.JSON(http.StatusOK, gin.H{"user_id": c.GetInt("id"), "workspace_user_id": c.GetInt("workspace_user_id")})
	}
	router.POST("/v1/videos", TokenAuth(), accept)
	router.POST("/v1/tasks/:key", TokenAuth(), accept)
	router.GET("/v1/responses/:response_id", TokenAuth(), accept)

	for _, path := range []string{"/v1/videos", "/v1/tasks/video", "/v1/responses/resp_video"} {
		recorder := httptest.NewRecorder()
		request := httptest.NewRequest(http.MethodPost, path, nil)
		if strings.HasPrefix(path, "/v1/responses/") {
			request = httptest.NewRequest(http.MethodGet, path, nil)
		}
		request.Header.Set("Authorization", "Bearer "+token.Key)
		router.ServeHTTP(recorder, request)
		require.Equal(t, http.StatusOK, recorder.Code, path)
		assert.Contains(t, recorder.Body.String(), `"workspace_user_id":`+fmt.Sprint(member.Id), path)
	}
}
