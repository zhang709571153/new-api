package model

import (
	"crypto/aes"
	"crypto/cipher"
	"crypto/rand"
	"crypto/sha256"
	"encoding/base64"
	"encoding/hex"
	"errors"
	"fmt"
	"io"
	"strings"
	"time"

	"github.com/QuantumNous/new-api/common"
	"gorm.io/gorm"
	"gorm.io/gorm/clause"
)

const (
	WorkspaceFundingTeamSubscription     = "team_subscription"
	WorkspaceFundingPersonalSubscription = "personal_subscription"
	WorkspaceFundingPersonalWallet       = "personal_wallet"
)

// A team reuses its owner's native wallet or team subscription. Member tokens
// and weekly member limits impose spending caps without a second money ledger.
type WorkspaceTeam struct {
	ID          int    `json:"id"`
	OwnerUserID int    `json:"owner_user_id" gorm:"uniqueIndex"`
	Name        string `json:"name" gorm:"size:80"`
	SeatLimit   int    `json:"seat_limit" gorm:"type:int;not null;default:0"`
	// ClosedAt preserves the source team's terminal state. A closed team must
	// remain visible for historical attribution while invite/join/key paths
	// refuse to treat it as an active workspace.
	ClosedAt  int64 `json:"closed_at" gorm:"not null;default:0;index"`
	SeatUsed  int   `json:"seat_used" gorm:"-"`
	CreatedAt int64 `json:"created_at"`
}

type WorkspaceMember struct {
	UserID           int   `json:"user_id" gorm:"primaryKey;autoIncrement:false"`
	TeamID           int   `json:"team_id" gorm:"index"`
	TokenID          int   `json:"token_id" gorm:"uniqueIndex"`
	Status           int   `json:"status"`
	WeeklyQuotaLimit int64 `json:"weekly_quota_limit" gorm:"type:bigint;not null;default:-1"`
	WeeklyQuotaUsed  int64 `json:"weekly_quota_used" gorm:"type:bigint;not null;default:0"`
	WeeklyResetAt    int64 `json:"weekly_reset_at" gorm:"type:bigint;not null;default:0"`
	CreatedAt        int64 `json:"created_at"`
}

func (m *WorkspaceMember) RefreshWeeklyWindow(now int64, teamSubResetAt int64) bool {
	if m == nil {
		return false
	}
	if teamSubResetAt > 0 {
		if m.WeeklyResetAt == 0 {
			m.WeeklyResetAt = teamSubResetAt
			return true
		}
		if now >= m.WeeklyResetAt {
			m.WeeklyResetAt = teamSubResetAt
			m.WeeklyQuotaUsed = 0
			return true
		}
		if m.WeeklyResetAt != teamSubResetAt {
			m.WeeklyResetAt = teamSubResetAt
			return true
		}
		return false
	}
	const week = int64(7 * 24 * 3600)
	changed := false
	if m.WeeklyResetAt == 0 {
		base := m.CreatedAt
		if base <= 0 {
			base = now
		}
		m.WeeklyResetAt = base + week
		changed = true
	}
	if now >= m.WeeklyResetAt {
		m.WeeklyResetAt += ((now-m.WeeklyResetAt)/week + 1) * week
		m.WeeklyQuotaUsed = 0
		changed = true
	}
	return changed
}

type WorkspaceInvite struct {
	Hash          string `gorm:"primaryKey;size:64"`
	TeamID        int    `gorm:"index"`
	ExpiresAt     int64
	UsedBy        int
	CodeEncrypted string `json:"-" gorm:"type:text"`
}

type WorkspaceInviteView struct {
	Code          string `json:"code"`
	ExpiresAt     int64  `json:"expires_at"`
	HasLegacyHash bool   `json:"has_legacy_hash"`
}

type WorkspacePersonalKey struct {
	UserID  int `gorm:"primaryKey;autoIncrement:false"`
	TokenID int `gorm:"uniqueIndex"`
}

type WorkspaceUsageAttribution struct {
	ID            int    `json:"id"`
	RequestId     string `json:"request_id" gorm:"type:varchar(64);uniqueIndex"`
	TokenId       int    `json:"token_id" gorm:"index"`
	ActorUserId   int    `json:"actor_user_id" gorm:"index"`
	FundingUserId int    `json:"funding_user_id" gorm:"index"`
	FundingTeamId int    `json:"funding_team_id" gorm:"index"`
	FundingGroup  string `json:"funding_group" gorm:"type:varchar(64)"`
	FundingSource string `json:"funding_source" gorm:"type:varchar(32);index"`
	Quota         int64  `json:"quota"`
	CreatedAt     int64  `json:"created_at" gorm:"index"`
}

var (
	ErrWorkspaceAccess              = errors.New("无权管理此团队或成员")
	ErrWorkspaceExists              = errors.New("你已加入一个团队")
	ErrWorkspaceInvite              = errors.New("邀请无效、已使用或已过期，请联系团队管理员重新邀请")
	ErrWorkspaceClosed              = errors.New("团队已关闭")
	ErrWorkspaceSeatsFull           = errors.New("Team seats are full")
	ErrWorkspacePricingSiteMismatch = errors.New("不同价格站账号不能加入同一团队")
	ErrWorkspaceNotMember           = errors.New("尚未加入任何团队")
	ErrWorkspaceOwnerStay           = errors.New("团队创建者不能退出或被移除出团队")
)

// PreserveWorkspaceTokenIDs reserves physically deleted SQLite rowids referenced
// by workspace history. Legacy SQLite tables lack AUTOINCREMENT; otherwise a new
// credential can inherit a deleted key's membership and historical usage. MySQL
// and PostgreSQL already retain their generated-ID high-water mark after DELETE.
// Tombstones have random unusable keys, are disabled and soft-deleted. Startup
// runs this before serving traffic; ordinary key deletion remains a soft delete.
func PreserveWorkspaceTokenIDs() error {
	if !common.UsingMainDatabase(common.DatabaseTypeSQLite) {
		return nil
	}
	return DB.Transaction(func(tx *gorm.DB) error {
		var personal []WorkspacePersonalKey
		if err := tx.Find(&personal).Error; err != nil {
			return err
		}
		var members []WorkspaceMember
		if err := tx.Find(&members).Error; err != nil {
			return err
		}
		reserved := make(map[int]Token)
		for _, key := range personal {
			reserved[key.TokenID] = Token{Id: key.TokenID, UserId: key.UserID}
		}
		for _, member := range members {
			var team WorkspaceTeam
			if err := tx.First(&team, member.TeamID).Error; err != nil {
				return err
			}
			reserved[member.TokenID] = Token{Id: member.TokenID, UserId: team.OwnerUserID, WorkspaceUserID: member.UserID}
		}
		for id, token := range reserved {
			if id <= 0 {
				continue
			}
			var count int64
			if err := tx.Unscoped().Model(&Token{}).Where("id = ?", id).Count(&count).Error; err != nil {
				return err
			}
			if count != 0 {
				continue
			}
			key, err := common.GenerateKey()
			if err != nil {
				return err
			}
			token.Key, token.Status, token.Name = key, common.TokenStatusDisabled, "Deleted workspace key"
			token.DeletedAt = gorm.DeletedAt{Time: time.Now(), Valid: true}
			if err := tx.Clauses(clause.OnConflict{DoNothing: true}).Create(&token).Error; err != nil {
				return err
			}
		}
		return nil
	})
}

func FindWorkspaceMembership(userID int) (*WorkspaceMember, *WorkspaceTeam, error) {
	var member WorkspaceMember
	if err := DB.First(&member, "user_id = ?", userID).Error; err != nil {
		if errors.Is(err, gorm.ErrRecordNotFound) {
			return nil, nil, nil
		}
		return nil, nil, err
	}
	var team WorkspaceTeam
	if err := DB.First(&team, member.TeamID).Error; err != nil {
		return nil, nil, err
	}
	var seatUsed int64
	if err := DB.Model(&WorkspaceMember{}).Where("team_id = ?", team.ID).Count(&seatUsed).Error; err != nil {
		return nil, nil, err
	}
	team.SeatUsed = int(seatUsed)
	return &member, &team, nil
}

func UserOwnsWorkspaceTeam(userID int) (bool, error) {
	if userID <= 0 {
		return false, nil
	}
	var count int64
	if err := DB.Model(&WorkspaceTeam{}).Where("owner_user_id = ?", userID).Count(&count).Error; err != nil {
		return false, err
	}
	return count > 0, nil
}

func userOwnsWorkspaceTeamTx(tx *gorm.DB, userID int) (bool, error) {
	var count int64
	if err := tx.Model(&WorkspaceTeam{}).Where("owner_user_id = ?", userID).Count(&count).Error; err != nil {
		return false, err
	}
	return count > 0, nil
}

func workspacePersonalToken(tx *gorm.DB, user *User, create bool) (*Token, error) {
	var mapping WorkspacePersonalKey
	err := tx.First(&mapping, "user_id = ?", user.Id).Error
	if err == nil {
		var token Token
		if err := tx.First(&token, "id = ? AND user_id = ? AND workspace_user_id = 0", mapping.TokenID, user.Id).Error; err == nil {
			return &token, nil
		} else if !errors.Is(err, gorm.ErrRecordNotFound) {
			return nil, err
		}
		if !create {
			return nil, nil
		}
		if err := tx.Delete(&mapping).Error; err != nil {
			return nil, err
		}
	} else if !errors.Is(err, gorm.ErrRecordNotFound) {
		return nil, err
	}
	if !create {
		return nil, nil
	}
	// Reuse a compatible existing key without modifying legacy credentials.
	var token Token
	err = tx.Where("user_id = ? AND workspace_user_id = 0 AND status = ? AND unlimited_quota = ? AND model_limits_enabled = ? AND expired_time = -1 AND (allow_ips IS NULL OR allow_ips = '') AND "+commonGroupCol+" = ''", user.Id, common.TokenStatusEnabled, true, false).Order("id").First(&token).Error
	if errors.Is(err, gorm.ErrRecordNotFound) {
		key, keyErr := common.GenerateKey()
		if keyErr != nil {
			return nil, keyErr
		}
		token = Token{UserId: user.Id, Key: key, Name: "Realyu API", Status: common.TokenStatusEnabled, UnlimitedQuota: true, ExpiredTime: -1, CreatedTime: common.GetTimestamp(), AccessedTime: common.GetTimestamp()}
		if err := tx.Create(&token).Error; err != nil {
			return nil, err
		}
	} else if err != nil {
		return nil, err
	}
	if err := tx.Create(&WorkspacePersonalKey{UserID: user.Id, TokenID: token.Id}).Error; err != nil {
		return nil, err
	}
	return &token, nil
}

func GetWorkspaceKey(userID int, create bool) (*Token, error) {
	var token *Token
	err := DB.Transaction(func(tx *gorm.DB) error {
		var user User
		if err := lockForUpdate(tx).First(&user, userID).Error; err != nil {
			return err
		}
		var member WorkspaceMember
		err := tx.First(&member, "user_id = ?", userID).Error
		if err == nil {
			token = &Token{}
			var team WorkspaceTeam
			if err := tx.First(&team, member.TeamID).Error; err != nil {
				return err
			}
			if team.ClosedAt > 0 {
				return ErrWorkspaceClosed
			}
			return tx.First(token, "id = ? AND user_id = ? AND workspace_user_id = ?", member.TokenID, team.OwnerUserID, userID).Error
		}
		if !errors.Is(err, gorm.ErrRecordNotFound) {
			return err
		}
		token, err = workspacePersonalToken(tx, &user, create)
		return err
	})
	return token, err
}

func CreateWorkspaceTeam(userID int, name string) (*WorkspaceTeam, error) {
	team := &WorkspaceTeam{OwnerUserID: userID, Name: name, CreatedAt: common.GetTimestamp()}
	err := DB.Transaction(func(tx *gorm.DB) error {
		var user User
		if err := lockForUpdate(tx).First(&user, userID).Error; err != nil {
			return err
		}
		var count int64
		if err := tx.Model(&WorkspaceMember{}).Where("user_id = ?", userID).Count(&count).Error; err != nil {
			return err
		}
		if count > 0 {
			return ErrWorkspaceExists
		}
		token, err := workspacePersonalToken(tx, &user, true)
		if err != nil {
			return err
		}
		if err := tx.Create(team).Error; err != nil {
			return err
		}
		if err := invalidateTokenCacheForMutation(token.Key); err != nil {
			return err
		}
		if err := tx.Model(token).Update("workspace_user_id", userID).Error; err != nil {
			return err
		}
		team.SeatUsed = 1
		return tx.Select("UserID", "TeamID", "TokenID", "Status", "WeeklyQuotaLimit", "WeeklyQuotaUsed", "WeeklyResetAt", "CreatedAt").
			Create(&WorkspaceMember{
				UserID:           userID,
				TeamID:           team.ID,
				TokenID:          token.Id,
				Status:           common.UserStatusEnabled,
				WeeklyQuotaLimit: -1,
				CreatedAt:        team.CreatedAt,
			}).Error
	})
	return team, err
}

func encryptWorkspaceInviteCode(teamID int, code string) (string, error) {
	if strings.TrimSpace(common.CryptoSecret) == "" {
		return "", errors.New("crypto secret is empty")
	}
	key := sha256.Sum256([]byte(common.CryptoSecret))
	block, err := aes.NewCipher(key[:])
	if err != nil {
		return "", err
	}
	gcm, err := cipher.NewGCM(block)
	if err != nil {
		return "", err
	}
	nonce := make([]byte, gcm.NonceSize())
	if _, err := io.ReadFull(rand.Reader, nonce); err != nil {
		return "", err
	}
	aad := []byte(fmt.Sprintf("workspace_team:%d", teamID))
	sealed := gcm.Seal(nonce, nonce, []byte(code), aad)
	return base64.StdEncoding.EncodeToString(sealed), nil
}

func decryptWorkspaceInviteCode(teamID int, encoded string, expectedHash string) (string, bool) {
	if encoded == "" || strings.TrimSpace(common.CryptoSecret) == "" {
		return "", false
	}
	raw, err := base64.StdEncoding.DecodeString(encoded)
	if err != nil {
		return "", false
	}
	key := sha256.Sum256([]byte(common.CryptoSecret))
	block, err := aes.NewCipher(key[:])
	if err != nil {
		return "", false
	}
	gcm, err := cipher.NewGCM(block)
	if err != nil || len(raw) <= gcm.NonceSize() {
		return "", false
	}
	nonce := raw[:gcm.NonceSize()]
	ciphertext := raw[gcm.NonceSize():]
	aad := []byte(fmt.Sprintf("workspace_team:%d", teamID))
	plain, err := gcm.Open(nil, nonce, ciphertext, aad)
	if err != nil {
		return "", false
	}
	sum := sha256.Sum256(plain)
	if hex.EncodeToString(sum[:]) != expectedHash {
		return "", false
	}
	return string(plain), true
}

func GetWorkspaceInvite(ownerID int) (*WorkspaceInviteView, error) {
	var team WorkspaceTeam
	if err := DB.First(&team, "owner_user_id = ?", ownerID).Error; err != nil {
		return nil, ErrWorkspaceAccess
	}
	if team.ClosedAt > 0 {
		return nil, ErrWorkspaceClosed
	}
	now := common.GetTimestamp()
	var invites []WorkspaceInvite
	if err := DB.Where("team_id = ? AND expires_at > ?", team.ID, now).
		Order("expires_at DESC").
		Limit(1).
		Find(&invites).Error; err != nil {
		return nil, err
	}
	if len(invites) == 0 {
		return &WorkspaceInviteView{Code: "", ExpiresAt: 0, HasLegacyHash: false}, nil
	}
	inv := invites[0]
	if code, ok := decryptWorkspaceInviteCode(team.ID, inv.CodeEncrypted, inv.Hash); ok {
		return &WorkspaceInviteView{Code: code, ExpiresAt: inv.ExpiresAt, HasLegacyHash: false}, nil
	}
	return &WorkspaceInviteView{Code: "", ExpiresAt: inv.ExpiresAt, HasLegacyHash: true}, nil
}

func CreateWorkspaceInvite(ownerID int) (string, int64, error) {
	var code string
	var expires int64
	err := DB.Transaction(func(tx *gorm.DB) error {
		var team WorkspaceTeam
		if err := lockForUpdate(tx).First(&team, "owner_user_id = ?", ownerID).Error; err != nil {
			return ErrWorkspaceAccess
		}
		if team.ClosedAt > 0 {
			return ErrWorkspaceClosed
		}
		now := common.GetTimestamp()
		if err := tx.Model(&WorkspaceInvite{}).
			Where("team_id = ? AND expires_at > ?", team.ID, now).
			Update("expires_at", now).Error; err != nil {
			return err
		}
		generated, genErr := common.GenerateKey()
		if genErr != nil {
			return genErr
		}
		encrypted, encErr := encryptWorkspaceInviteCode(team.ID, generated)
		if encErr != nil {
			return encErr
		}
		hash := sha256.Sum256([]byte(generated))
		expires = now + 30*86400
		if err := tx.Create(&WorkspaceInvite{
			Hash:          hex.EncodeToString(hash[:]),
			TeamID:        team.ID,
			ExpiresAt:     expires,
			CodeEncrypted: encrypted,
		}).Error; err != nil {
			return err
		}
		code = generated
		return nil
	})
	return code, expires, err
}

func JoinWorkspaceTeam(userID int, code string) error {
	if len(code) < 32 || len(code) > 128 {
		return ErrWorkspaceInvite
	}
	hash := sha256.Sum256([]byte(code))
	hashHex := hex.EncodeToString(hash[:])
	return DB.Transaction(func(tx *gorm.DB) error {
		var user User
		if err := lockForUpdate(tx).First(&user, userID).Error; err != nil {
			return err
		}
		now := common.GetTimestamp()
		var invite WorkspaceInvite
		if err := lockForUpdate(tx).First(&invite, "hash = ? AND expires_at > ?", hashHex, now).Error; err != nil {
			if errors.Is(err, gorm.ErrRecordNotFound) {
				return ErrWorkspaceInvite
			}
			return err
		}
		var team WorkspaceTeam
		if err := lockForUpdate(tx).First(&team, invite.TeamID).Error; err != nil {
			return err
		}
		if team.ClosedAt > 0 {
			return ErrWorkspaceInvite
		}
		var owner User
		if err := tx.First(&owner, "id = ? AND status = ?", team.OwnerUserID, common.UserStatusEnabled).Error; err != nil {
			return ErrWorkspaceInvite
		}
		if !workspacePricingSitesCompatible(&user, &owner) {
			return ErrWorkspacePricingSiteMismatch
		}
		var existing WorkspaceMember
		existingErr := tx.Where("user_id = ?", userID).First(&existing).Error
		if existingErr == nil {
			if existing.TeamID == team.ID {
				return nil
			}
			return ErrWorkspaceExists
		}
		if !errors.Is(existingErr, gorm.ErrRecordNotFound) {
			return existingErr
		}
		ownsTeam, err := userOwnsWorkspaceTeamTx(tx, userID)
		if err != nil {
			return err
		}
		if ownsTeam {
			return ErrWorkspaceExists
		}
		var memberCount int64
		if err := tx.Model(&WorkspaceMember{}).Where("team_id = ?", team.ID).Count(&memberCount).Error; err != nil {
			return err
		}
		if team.SeatLimit > 0 && memberCount >= int64(team.SeatLimit) {
			return ErrWorkspaceSeatsFull
		}
		key, err := common.GenerateKey()
		if err != nil {
			return err
		}
		token := Token{
			UserId:          owner.Id,
			WorkspaceUserID: userID,
			Key:             key,
			Name:            user.Username,
			Status:          common.TokenStatusEnabled,
			UnlimitedQuota:  false,
			ExpiredTime:     -1,
			CreatedTime:     now,
			AccessedTime:    now,
		}
		if err := tx.Create(&token).Error; err != nil {
			return err
		}
		member := WorkspaceMember{
			UserID:           userID,
			TeamID:           team.ID,
			TokenID:          token.Id,
			Status:           common.UserStatusEnabled,
			WeeklyQuotaLimit: 0,
			WeeklyQuotaUsed:  0,
			WeeklyResetAt:    0,
			CreatedAt:        now,
		}
		if err := tx.Select("UserID", "TeamID", "TokenID", "Status", "WeeklyQuotaLimit", "WeeklyQuotaUsed", "WeeklyResetAt", "CreatedAt").
			Create(&member).Error; err != nil {
			return err
		}
		// GORM's Create callback omits zero-value fields carrying a DB default (-1);
		// explicitly persist 0 so newly invited members cannot spend team funding until the owner sets a cap.
		if err := tx.Model(&WorkspaceMember{}).
			Where("team_id = ? AND user_id = ?", team.ID, userID).
			Update("weekly_quota_limit", 0).Error; err != nil {
			return err
		}
		if err := tx.Model(&invite).Where("expires_at > ?", now).Update("used_by", userID).Error; err != nil {
			return err
		}
		return nil
	})
}

func workspacePricingSitesCompatible(member, owner *User) bool {
	if member == nil || owner == nil {
		return false
	}
	memberSite := strings.ToLower(strings.TrimSpace(member.PricingSite))
	ownerSite := strings.ToLower(strings.TrimSpace(owner.PricingSite))
	if memberSite == "" {
		memberSite = "main"
	}
	if ownerSite == "" {
		ownerSite = "main"
	}
	return memberSite == ownerSite
}

func GetOwnedWorkspaceMemberToken(ownerID, memberID int) (*Token, error) {
	var team WorkspaceTeam
	if err := DB.First(&team, "owner_user_id = ?", ownerID).Error; err != nil {
		return nil, ErrWorkspaceAccess
	}
	if team.ClosedAt > 0 {
		return nil, ErrWorkspaceClosed
	}
	var member WorkspaceMember
	if err := DB.First(&member, "user_id = ? AND team_id = ?", memberID, team.ID).Error; err != nil {
		return nil, ErrWorkspaceAccess
	}
	var token Token
	if err := DB.First(&token, "id = ? AND user_id = ? AND workspace_user_id = ?", member.TokenID, ownerID, memberID).Error; err != nil {
		return nil, ErrWorkspaceAccess
	}
	return &token, nil
}

func UpdateWorkspaceMember(ownerID, memberID int, quota *int, status *int, weeklyQuotaLimits ...*int64) error {
	var weeklyQuotaLimit *int64
	if len(weeklyQuotaLimits) > 0 {
		weeklyQuotaLimit = weeklyQuotaLimits[0]
	}
	if ownerID == memberID && (quota != nil || status != nil || weeklyQuotaLimit == nil) {
		return errors.New("团队创建者使用共享余额，无需分配成员额度")
	}
	return DB.Transaction(func(tx *gorm.DB) error {
		var team WorkspaceTeam
		if err := lockForUpdate(tx).First(&team, "owner_user_id = ?", ownerID).Error; err != nil {
			return ErrWorkspaceAccess
		}
		if team.ClosedAt > 0 {
			return ErrWorkspaceClosed
		}
		var member WorkspaceMember
		if err := lockForUpdate(tx).First(&member, "team_id = ? AND user_id = ?", team.ID, memberID).Error; err != nil {
			return ErrWorkspaceAccess
		}
		var token Token
		if err := lockForUpdate(tx).First(&token, "id = ? AND user_id = ?", member.TokenID, ownerID).Error; err != nil {
			return err
		}
		if err := invalidateTokenCacheForMutation(token.Key); err != nil {
			return err
		}
		memberUpdates := map[string]any{}
		if status != nil {
			member.Status = *status
			memberUpdates["status"] = *status
		}
		if weeklyQuotaLimit != nil {
			member.WeeklyQuotaLimit = *weeklyQuotaLimit
			memberUpdates["weekly_quota_limit"] = *weeklyQuotaLimit
		}
		if len(memberUpdates) > 0 {
			if err := tx.Model(&member).Updates(memberUpdates).Error; err != nil {
				return err
			}
		}
		if ownerID == memberID {
			return nil
		}
		values := map[string]any{
			// Keep the team credential enabled while membership exists so disabled
			// team funding can fall back to the member's personal entitlement.
			"status":          common.TokenStatusEnabled,
			"unlimited_quota": false,
		}
		if quota != nil {
			values["remain_quota"] = *quota
		}
		return tx.Model(&token).Updates(values).Error
	})
}

func removeWorkspaceMemberTx(tx *gorm.DB, member *WorkspaceMember) (string, error) {
	if tx == nil || member == nil {
		return "", errors.New("invalid workspace member")
	}
	var tokenKey string
	var token Token
	err := lockForUpdate(tx).Unscoped().Where("id = ?", member.TokenID).First(&token).Error
	if err != nil && !errors.Is(err, gorm.ErrRecordNotFound) {
		return "", err
	}
	if err == nil && token.Id > 0 {
		tokenKey = token.Key
		if err := invalidateTokenCacheForMutation(token.Key); err != nil {
			return "", err
		}
		if err := tx.Model(&Token{}).Unscoped().Where("id = ?", token.Id).Updates(map[string]any{
			"status":          common.TokenStatusDisabled,
			"remain_quota":    0,
			"unlimited_quota": false,
		}).Error; err != nil {
			return "", err
		}
	}
	if err := tx.Where("user_id = ? AND team_id = ?", member.UserID, member.TeamID).Delete(&WorkspaceMember{}).Error; err != nil {
		return "", err
	}
	return tokenKey, nil
}

func RemoveWorkspaceMember(ownerID, memberID int) error {
	if ownerID <= 0 || memberID <= 0 {
		return ErrWorkspaceAccess
	}
	if ownerID == memberID {
		return ErrWorkspaceOwnerStay
	}
	var revokedKey string
	err := DB.Transaction(func(tx *gorm.DB) error {
		var team WorkspaceTeam
		if err := lockForUpdate(tx).First(&team, "owner_user_id = ?", ownerID).Error; err != nil {
			return ErrWorkspaceAccess
		}
		var member WorkspaceMember
		if err := lockForUpdate(tx).First(&member, "team_id = ? AND user_id = ?", team.ID, memberID).Error; err != nil {
			return ErrWorkspaceAccess
		}
		var removeErr error
		revokedKey, removeErr = removeWorkspaceMemberTx(tx, &member)
		return removeErr
	})
	if err != nil {
		return err
	}
	if revokedKey != "" {
		_ = invalidateTokenCacheForMutation(revokedKey)
	}
	return nil
}

func LeaveWorkspaceTeam(userID int) error {
	if userID <= 0 {
		return ErrWorkspaceAccess
	}
	var revokedKey string
	err := DB.Transaction(func(tx *gorm.DB) error {
		var member WorkspaceMember
		if err := lockForUpdate(tx).First(&member, "user_id = ?", userID).Error; err != nil {
			if errors.Is(err, gorm.ErrRecordNotFound) {
				return ErrWorkspaceNotMember
			}
			return err
		}
		var team WorkspaceTeam
		if err := lockForUpdate(tx).First(&team, member.TeamID).Error; err != nil {
			return err
		}
		if team.OwnerUserID == userID {
			return ErrWorkspaceOwnerStay
		}
		var removeErr error
		revokedKey, removeErr = removeWorkspaceMemberTx(tx, &member)
		return removeErr
	})
	if err != nil {
		return err
	}
	if revokedKey != "" {
		_ = invalidateTokenCacheForMutation(revokedKey)
	}
	return nil
}

func RotateWorkspaceToken(token *Token) error {
	key, err := common.GenerateKey()
	if err != nil {
		return err
	}
	if err := invalidateTokenCacheForMutation(token.Key); err != nil {
		return err
	}
	result := DB.Model(&Token{}).Where("id = ? AND user_id = ? AND "+commonKeyCol+" = ?", token.Id, token.UserId, token.Key).Update("key", key)
	if result.Error != nil {
		return result.Error
	}
	if result.RowsAffected != 1 {
		return errors.New("密钥已被更新，请刷新后重试")
	}
	token.Key = key
	return nil
}

// The native UserId remains the billing owner; WorkspaceUserID is solely the
// credential holder. Check it even if the owner renames or edits a native token.
func ValidateWorkspaceToken(token *Token) error {
	_, err := ValidateWorkspaceTokenWithTeam(token)
	return err
}

func ValidateWorkspaceTokenWithTeam(token *Token) (int, error) {
	if token.WorkspaceUserID == 0 {
		return 0, nil
	}
	var member WorkspaceMember
	if err := DB.First(&member, "user_id = ? AND token_id = ?", token.WorkspaceUserID, token.Id).Error; err != nil {
		return 0, ErrTokenInvalid
	}
	var team WorkspaceTeam
	if err := DB.First(&team, "id = ? AND owner_user_id = ?", member.TeamID, token.UserId).Error; err != nil {
		return 0, ErrTokenInvalid
	}
	if team.ClosedAt > 0 {
		return 0, ErrTokenInvalid
	}
	var count int64
	if err := DB.Model(&User{}).Where("id = ? AND status = ?", member.UserID, common.UserStatusEnabled).Count(&count).Error; err != nil {
		return 0, err
	}
	if count != 1 || (member.UserID != team.OwnerUserID && token.UnlimitedQuota) {
		return 0, ErrTokenInvalid
	}
	return team.ID, nil
}

func UpsertWorkspaceUsageAttribution(attr *WorkspaceUsageAttribution) error {
	if attr == nil || strings.TrimSpace(attr.RequestId) == "" {
		return nil
	}
	if attr.CreatedAt == 0 {
		attr.CreatedAt = common.GetTimestamp()
	}
	return DB.Clauses(clause.OnConflict{
		Columns:   []clause.Column{{Name: "request_id"}},
		DoUpdates: clause.AssignmentColumns([]string{"quota", "funding_user_id", "funding_team_id", "funding_group", "funding_source"}),
	}).Create(attr).Error
}

func AddWorkspaceTokenUsedQuota(tokenID int, delta int) error {
	if tokenID <= 0 || delta == 0 {
		return nil
	}
	return DB.Model(&Token{}).Where("id = ?", tokenID).Updates(map[string]any{
		"used_quota":    gorm.Expr("CASE WHEN used_quota + ? < 0 THEN 0 ELSE used_quota + ? END", delta, delta),
		"accessed_time": common.GetTimestamp(),
	}).Error
}

func WorkspaceKeyText(token *Token) string {
	return "sk-" + strings.TrimPrefix(token.Key, "sk-")
}

type WorkspaceUsage struct {
	Requests         int64 `json:"requests"`
	PromptTokens     int64 `json:"prompt_tokens"`
	CompletionTokens int64 `json:"completion_tokens"`
	UsedQuota        int64 `json:"-"`
}

// Historical reports retain member attribution after account deletion. This
// reader is never used for authentication and selects no credential fields.
func GetWorkspaceAccountSnapshot(userID int) (*User, error) {
	var user User
	err := DB.Unscoped().Select("id, username, display_name, status, quota, deleted_at").First(&user, userID).Error
	if errors.Is(err, gorm.ErrRecordNotFound) {
		return &User{Id: userID, Username: "deleted-user", DisplayName: "已删除用户", Status: common.UserStatusDisabled}, nil
	}
	if err != nil {
		return nil, err
	}
	if user.DeletedAt.Valid || user.Status != common.UserStatusEnabled {
		user.Status = common.UserStatusDisabled
		user.Quota = 0
	}
	return &user, nil
}

func GetWorkspaceTeamUsage(teamID int, memberUserID int, tokenID int) (WorkspaceUsage, error) {
	var result WorkspaceUsage
	if teamID <= 0 || memberUserID <= 0 || tokenID <= 0 {
		return result, nil
	}
	var teamRequestIDs []string
	if err := DB.Model(&WorkspaceUsageAttribution{}).
		Where("funding_team_id = ? AND actor_user_id = ?", teamID, memberUserID).
		Pluck("request_id", &teamRequestIDs).Error; err != nil {
		if DB.Migrator().HasTable(&WorkspaceUsageAttribution{}) {
			return result, err
		}
		teamRequestIDs = nil
	}
	query := LOG_DB.Model(&Log{}).Where("type = ?", LogTypeConsume)
	if len(teamRequestIDs) > 0 {
		// Attribution is authoritative for the three-tier billing path. It
		// preserves team-funded history even when a legacy row's token owner
		// differs from the current workspace owner.
		query = query.Where("request_id IN ?", teamRequestIDs)
	} else {
		query = query.Where("token_id = ?", tokenID)
	}
	err := query.Select("COUNT(*) AS requests, COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens, COALESCE(SUM(completion_tokens), 0) AS completion_tokens, COALESCE(SUM(quota), 0) AS used_quota").Scan(&result).Error
	return result, err
}

func GetWorkspaceUsage(tokenID int, userID int) (WorkspaceUsage, error) {
	var result WorkspaceUsage
	query := LOG_DB.Model(&Log{}).Where("type = ?", LogTypeConsume)
	if tokenID > 0 {
		query = query.Where("token_id = ?", tokenID)
	} else {
		query = query.Where("user_id = ?", userID)
	}
	err := query.Select("COUNT(*) AS requests, COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens, COALESCE(SUM(completion_tokens), 0) AS completion_tokens, COALESCE(SUM(quota), 0) AS used_quota").Scan(&result).Error
	return result, err
}

// GetWorkspaceScopedUsage returns the aggregate usage visible to a dashboard
// account. The scope is resolved from membership records, so legacy personal
// keys remain included while another member's team activity stays excluded.
func GetWorkspaceScopedUsage(scope *WorkspaceUsageScope) (WorkspaceUsage, error) {
	var result WorkspaceUsage
	if scope == nil || scope.UserID <= 0 {
		return result, nil
	}
	query := LOG_DB.Model(&Log{}).Where("type = ?", LogTypeConsume)
	query = scope.Apply(query)
	err := query.Select("COUNT(*) AS requests, COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens, COALESCE(SUM(completion_tokens), 0) AS completion_tokens, COALESCE(SUM(quota), 0) AS used_quota").Scan(&result).Error
	return result, err
}

func GetWorkspaceUsageLogs(tokenID int, userID int) ([]Log, int64, error) {
	logs := []Log{}
	var count int64
	query := LOG_DB.Model(&Log{}).Where("type = ?", LogTypeConsume)
	if tokenID > 0 {
		query = query.Where("token_id = ?", tokenID)
	} else {
		query = query.Where("user_id = ?", userID)
	}
	if err := query.Count(&count).Error; err != nil {
		return nil, 0, err
	}
	err := query.Select("id, created_at, model_name, quota, prompt_tokens, completion_tokens").Order("id DESC").Limit(100).Find(&logs).Error
	return logs, count, err
}

// GetWorkspaceScopedUsageLogs keeps request details aligned with the same
// historical membership scope used by the dashboard totals. This includes
// legacy rows recorded under the member account while retaining team-token
// attribution for rows recorded under the owner's account.
func GetWorkspaceScopedUsageLogs(scope *WorkspaceUsageScope) ([]Log, int64, error) {
	logs := []Log{}
	var count int64
	if scope == nil || scope.UserID <= 0 {
		return logs, 0, nil
	}
	query := LOG_DB.Model(&Log{}).Where("type = ?", LogTypeConsume)
	query = scope.Apply(query)
	if err := query.Count(&count).Error; err != nil {
		return nil, 0, err
	}
	err := query.Select("id, created_at, model_name, quota, prompt_tokens, completion_tokens").Order("id DESC").Limit(100).Find(&logs).Error
	return logs, count, err
}

// WorkspaceUsageScope is resolved from trusted membership records in the main
// database, then applied to either main or separately configured log databases.
// Personal usage includes a member's own pre-team keys but excludes team-mates
// paid for by this user's wallet. No user-supplied filter can widen this scope.
type WorkspaceUsageScope struct {
	UserID              int
	BillingUserID       int
	MemberTokenID       int
	OtherMemberTokenIDs []int
}

func ResolveWorkspaceUsageScope(userID int) (*WorkspaceUsageScope, error) {
	scope := &WorkspaceUsageScope{UserID: userID}
	member, team, err := FindWorkspaceMembership(userID)
	if err != nil {
		return nil, err
	}
	if member != nil && team.OwnerUserID != userID {
		scope.BillingUserID, scope.MemberTokenID = team.OwnerUserID, member.TokenID
	}
	var activeMemberTokens []int
	if err := DB.Model(&WorkspaceMember{}).
		Joins("JOIN workspace_teams ON workspace_teams.id = workspace_members.team_id").
		Where("workspace_teams.owner_user_id = ? AND workspace_members.user_id <> ?", userID, userID).
		Pluck("workspace_members.token_id", &activeMemberTokens).Error; err != nil {
		return nil, err
	}
	var historicalMemberTokens []int
	if err := DB.Unscoped().Model(&Token{}).
		Where("user_id = ? AND workspace_user_id > 0 AND workspace_user_id <> ?", userID, userID).
		Pluck("id", &historicalMemberTokens).Error; err != nil {
		if DB.Migrator().HasTable(&Token{}) {
			return nil, err
		}
		historicalMemberTokens = nil
	}
	seen := make(map[int]struct{}, len(activeMemberTokens)+len(historicalMemberTokens))
	for _, tid := range activeMemberTokens {
		if tid > 0 {
			seen[tid] = struct{}{}
			scope.OtherMemberTokenIDs = append(scope.OtherMemberTokenIDs, tid)
		}
	}
	for _, tid := range historicalMemberTokens {
		if tid > 0 {
			if _, ok := seen[tid]; !ok {
				seen[tid] = struct{}{}
				scope.OtherMemberTokenIDs = append(scope.OtherMemberTokenIDs, tid)
			}
		}
	}
	return scope, nil
}

func (scope *WorkspaceUsageScope) Apply(query *gorm.DB) *gorm.DB {
	if scope == nil {
		return query
	}
	condition := "user_id = ?"
	values := []any{scope.UserID}
	if len(scope.OtherMemberTokenIDs) > 0 {
		condition += " AND token_id NOT IN ?"
		values = append(values, scope.OtherMemberTokenIDs)
	}
	if scope.MemberTokenID > 0 {
		condition = "(" + condition + ") OR (user_id = ? AND token_id = ?)"
		values = append(values, scope.BillingUserID, scope.MemberTokenID)
	}
	return query.Where("("+condition+")", values...)
}
