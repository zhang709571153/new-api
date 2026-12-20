package model

import (
	"testing"

	"github.com/QuantumNous/new-api/common"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
)

func TestLegacyLoginAliasResolvesSuffixedSourceUsername(t *testing.T) {
	truncateTables(t)
	firstPassword, err := common.HashAccountPassword("first-password")
	require.NoError(t, err)
	secondPassword, err := common.HashAccountPassword("legacy-password")
	require.NoError(t, err)
	first := User{Username: "same-login", Password: firstPassword, Status: common.UserStatusEnabled, AffCode: "same-login-first"}
	second := User{Username: "same-login_42", Password: secondPassword, Status: common.UserStatusEnabled, AffCode: "same-login-second"}
	require.NoError(t, DB.Create(&first).Error)
	require.NoError(t, DB.Create(&second).Error)
	require.NoError(t, DB.Create(&LegacyLoginAlias{Alias: "same-login", UserId: second.Id, Source: "sub2api_username"}).Error)

	login := User{Username: "same-login", Password: "first-password"}
	require.NoError(t, login.ValidateAndFill())
	assert.Equal(t, first.Id, login.Id, "the exact target username remains preferred")

	require.NoError(t, DB.Delete(&first).Error)
	login = User{Username: "same-login", Password: "legacy-password"}
	require.NoError(t, login.ValidateAndFill())
	assert.Equal(t, second.Id, login.Id, "the source alias reaches the suffixed account")
}

func TestLegacyLoginAliasFailsClosedWhenPasswordMatchesTwoUsers(t *testing.T) {
	truncateTables(t)
	password, err := common.HashAccountPassword("ambiguous-password")
	require.NoError(t, err)
	first := User{Username: "ambiguous-current", Password: password, Status: common.UserStatusEnabled, AffCode: "ambiguous-first"}
	second := User{Username: "ambiguous-current_2", Password: password, Status: common.UserStatusEnabled, AffCode: "ambiguous-second"}
	require.NoError(t, DB.Create(&first).Error)
	require.NoError(t, DB.Create(&second).Error)
	require.NoError(t, DB.Create(&LegacyLoginAlias{Alias: "ambiguous-current", UserId: second.Id, Source: "sub2api_username"}).Error)

	login := User{Username: "ambiguous-current", Password: "ambiguous-password"}
	assert.ErrorIs(t, login.ValidateAndFill(), ErrInvalidCredentials)
}
