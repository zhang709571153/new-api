package controller

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"

	"github.com/QuantumNous/new-api/common"
	"github.com/QuantumNous/new-api/model"
	"github.com/gin-gonic/gin"
	"github.com/stretchr/testify/require"
)

func TestRegisterSub2APIUsernameFlowStoresUnverifiedEmailNicknameAndAffiliate(t *testing.T) {
	db := setupManageUserTestDB(t)
	require.NoError(t, db.AutoMigrate(&model.Token{}, &model.WorkspacePersonalKey{}, &model.LegacyLoginAlias{}))
	initRegistrationColumnQuoting(t)
	oldRegister, oldPasswordRegister, oldEmailVerification := common.RegisterEnabled, common.PasswordRegisterEnabled, common.EmailVerificationEnabled
	common.RegisterEnabled, common.PasswordRegisterEnabled, common.EmailVerificationEnabled = true, true, true
	t.Cleanup(func() {
		common.RegisterEnabled, common.PasswordRegisterEnabled, common.EmailVerificationEnabled = oldRegister, oldPasswordRegister, oldEmailVerification
	})

	inviter := model.User{
		Username: "registration-inviter",
		Password: "placeholder",
		AffCode:  "registration-aff",
		Status:   common.UserStatusEnabled,
	}
	require.NoError(t, db.Create(&inviter).Error)

	response := registrationRequest(t, `{"username":"new-registration-user","password":"Test-password-123","email":" NewUser@Example.org ","display_name":" New Nick ","aff_code":"registration-aff"}`, "iplk-api.realyu.fun")
	require.Equal(t, http.StatusOK, response.Code, response.Body.String())

	var created model.User
	require.NoError(t, db.Where("username = ?", "new-registration-user").First(&created).Error)
	require.Equal(t, "newuser@example.org", created.Email)
	require.Equal(t, "New Nick", created.DisplayName)
	require.Equal(t, "realyu_username", created.SignupSource)
	require.Equal(t, "iplk-api.realyu.fun", created.RegistrationSite)
	require.Equal(t, "iplk", created.PricingSite)
	require.Equal(t, "iplk", created.Group)
	require.Equal(t, inviter.Id, created.InviterId)

	// The stored contact email is usable as a password identifier even though
	// registration did not send or consume an email verification code.
	byEmail := model.User{Username: created.Email, Password: "Test-password-123"}
	require.NoError(t, byEmail.ValidateAndFill())
	require.Equal(t, created.Id, byEmail.Id)
}

func TestRegisterRejectsDuplicateNormalizedEmailWithoutVerificationCode(t *testing.T) {
	db := setupManageUserTestDB(t)
	require.NoError(t, db.AutoMigrate(&model.Token{}, &model.WorkspacePersonalKey{}, &model.LegacyLoginAlias{}))
	initRegistrationColumnQuoting(t)
	oldRegister, oldPasswordRegister, oldEmailVerification := common.RegisterEnabled, common.PasswordRegisterEnabled, common.EmailVerificationEnabled
	common.RegisterEnabled, common.PasswordRegisterEnabled, common.EmailVerificationEnabled = true, true, true
	t.Cleanup(func() {
		common.RegisterEnabled, common.PasswordRegisterEnabled, common.EmailVerificationEnabled = oldRegister, oldPasswordRegister, oldEmailVerification
	})

	first := registrationRequest(t, `{"username":"first-registration-user","password":"Test-password-123","email":"first@example.org"}`, "main.realyu.fun")
	require.Equal(t, http.StatusOK, first.Code, first.Body.String())
	second := registrationRequest(t, `{"username":"second-registration-user","password":"Test-password-123","email":" FIRST@EXAMPLE.ORG "}`, "main.realyu.fun")
	require.Contains(t, second.Body.String(), `"success":false`)
	require.Contains(t, second.Body.String(), "Email address is already in use")
}

func TestRegisterUsesUsernameWhenNicknameIsEmpty(t *testing.T) {
	db := setupManageUserTestDB(t)
	require.NoError(t, db.AutoMigrate(&model.Token{}, &model.WorkspacePersonalKey{}, &model.LegacyLoginAlias{}))
	initRegistrationColumnQuoting(t)
	oldRegister, oldPasswordRegister, oldEmailVerification := common.RegisterEnabled, common.PasswordRegisterEnabled, common.EmailVerificationEnabled
	common.RegisterEnabled, common.PasswordRegisterEnabled, common.EmailVerificationEnabled = true, true, true
	t.Cleanup(func() {
		common.RegisterEnabled, common.PasswordRegisterEnabled, common.EmailVerificationEnabled = oldRegister, oldPasswordRegister, oldEmailVerification
	})

	response := registrationRequest(t, `{"username":"nickname-fallback-user","password":"Test-password-123","email":"fallback@example.org"}`, "main.realyu.fun")
	require.Equal(t, http.StatusOK, response.Code, response.Body.String())
	var created model.User
	require.NoError(t, db.Where("username = ?", "nickname-fallback-user").First(&created).Error)
	require.Equal(t, "nickname-fallback-user", created.DisplayName)
	require.Zero(t, created.InviterId)
}

func registrationRequest(t *testing.T, body, host string) *httptest.ResponseRecorder {
	t.Helper()
	gin.SetMode(gin.TestMode)
	recorder := httptest.NewRecorder()
	ctx, _ := gin.CreateTestContext(recorder)
	ctx.Request = httptest.NewRequest(http.MethodPost, "https://"+host+"/api/user/register", strings.NewReader(body))
	ctx.Request.Host = host
	ctx.Request.Header.Set("Content-Type", "application/json")
	Register(ctx)
	return recorder
}
