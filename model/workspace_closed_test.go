package model

import (
	"crypto/sha256"
	"encoding/hex"
	"errors"
	"testing"

	"github.com/QuantumNous/new-api/common"
	"github.com/glebarez/sqlite"
	"github.com/stretchr/testify/require"
	"gorm.io/gorm"
)

func TestClosedWorkspaceRejectsRuntimeOperations(t *testing.T) {
	previousDB := DB
	db, err := gorm.Open(sqlite.Open(":memory:"), &gorm.Config{})
	require.NoError(t, err)
	DB = db
	t.Cleanup(func() { DB = previousDB })
	require.NoError(t, DB.AutoMigrate(
		&User{}, &Token{}, &WorkspaceTeam{}, &WorkspaceMember{}, &WorkspaceInvite{}, &WorkspacePersonalKey{},
	))

	owner := User{Id: 101, Username: "closed-owner", Password: "test", AffCode: "closed-owner-code", Status: common.UserStatusEnabled}
	member := User{Id: 102, Username: "closed-member", Password: "test", AffCode: "closed-member-code", Status: common.UserStatusEnabled}
	require.NoError(t, DB.Create(&owner).Error)
	require.NoError(t, DB.Create(&member).Error)
	require.NoError(t, DB.Create(&WorkspaceTeam{ID: 701, OwnerUserID: owner.Id, Name: "closed", ClosedAt: 1_797_000_000}).Error)
	token := Token{Id: 702, UserId: owner.Id, WorkspaceUserID: member.Id, Key: "closed-token", Status: common.TokenStatusEnabled, UnlimitedQuota: false, ExpiredTime: -1}
	require.NoError(t, DB.Create(&token).Error)
	require.NoError(t, DB.Create(&WorkspaceMember{UserID: member.Id, TeamID: 701, TokenID: token.Id, Status: common.UserStatusEnabled}).Error)

	_, _, err = CreateWorkspaceInvite(owner.Id)
	require.ErrorIs(t, err, ErrWorkspaceClosed)
	_, err = GetWorkspaceInvite(owner.Id)
	require.ErrorIs(t, err, ErrWorkspaceClosed)
	_, err = GetWorkspaceKey(member.Id, false)
	require.ErrorIs(t, err, ErrWorkspaceClosed)
	_, err = GetOwnedWorkspaceMemberToken(owner.Id, member.Id)
	require.ErrorIs(t, err, ErrWorkspaceClosed)
	require.ErrorIs(t, UpdateWorkspaceMember(owner.Id, member.Id, nil, nil, nil), ErrWorkspaceClosed)

	code := "closed-invite-code-012345678901234567890123456789"
	hash := sha256.Sum256([]byte(code))
	require.NoError(t, DB.Create(&WorkspaceInvite{Hash: hex.EncodeToString(hash[:]), TeamID: 701, ExpiresAt: common.GetTimestamp() + 3600}).Error)
	require.ErrorIs(t, JoinWorkspaceTeam(member.Id, code), ErrWorkspaceInvite)

	var loaded Token
	require.NoError(t, DB.First(&loaded, token.Id).Error)
	_, err = ValidateWorkspaceTokenWithTeam(&loaded)
	require.Error(t, err)
	require.True(t, errors.Is(err, ErrTokenInvalid))
}
