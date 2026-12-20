package model

import (
	"errors"
	"strings"
	"time"
)

// LegacyLoginAlias preserves a login identifier from the source site when a
// target username had to be suffixed to satisfy NewAPI's unique constraint.
// Multiple source users may share an alias. Authentication resolves the
// candidate by password and fails closed when more than one enabled account
// matches, so an ambiguous source identifier cannot log into the wrong user.
type LegacyLoginAlias struct {
	Id        int64     `json:"-" gorm:"primaryKey"`
	Alias     string    `json:"-" gorm:"type:varchar(128);not null;uniqueIndex:idx_legacy_login_alias_owner,priority:1;index:idx_legacy_login_alias,priority:1"`
	UserId    int       `json:"-" gorm:"not null;uniqueIndex:idx_legacy_login_alias_owner,priority:2;index:idx_legacy_login_alias,priority:2"`
	Source    string    `json:"-" gorm:"type:varchar(32);not null;default:'sub2api'"`
	CreatedAt time.Time `json:"-"`
}

func (LegacyLoginAlias) TableName() string {
	return "legacy_login_aliases"
}

// FindLegacyLoginAliasUsers returns users that retained a source login name.
// The caller is responsible for password and status checks because aliases
// can legitimately be shared by more than one historical row.
func FindLegacyLoginAliasUsers(alias string) ([]User, error) {
	if alias == "" || DB == nil {
		return nil, nil
	}
	var userIDs []int
	if err := DB.Model(&LegacyLoginAlias{}).
		Where("alias = ?", alias).
		Pluck("user_id", &userIDs).Error; err != nil {
		// A few isolated legacy tests and third-party installations migrate only
		// the users table. Treat an absent compatibility table as an empty alias
		// set so ordinary username/email login keeps its old behavior. The main
		// bootstrap always AutoMigrates LegacyLoginAlias.
		if isMissingLegacyLoginAliasTableError(err) {
			return nil, nil
		}
		return nil, err
	}
	if len(userIDs) == 0 {
		return nil, nil
	}
	var users []User
	if err := DB.Where("id IN ?", userIDs).Find(&users).Error; err != nil {
		return nil, err
	}
	return users, nil
}

// isMissingLegacyLoginAliasTableError unwraps the sanitized database error
// used by the project and checks its dialect-specific cause. GORM's SQLite
// translator hides the original "no such table" text from Error(), so a plain
// string check on the outer error is insufficient for older databases.
func isMissingLegacyLoginAliasTableError(err error) bool {
	if err == nil {
		return false
	}
	seen := map[error]struct{}{}
	var visit func(error) bool
	visit = func(current error) bool {
		if current == nil {
			return false
		}
		if _, ok := seen[current]; ok {
			return false
		}
		seen[current] = struct{}{}
		message := strings.ToLower(current.Error())
		if strings.Contains(message, "no such table") || strings.Contains(message, "does not exist") || strings.Contains(message, "doesn't exist") || strings.Contains(message, "sqlite error 1") {
			return true
		}
		if many, ok := current.(interface{ Unwrap() []error }); ok {
			for _, child := range many.Unwrap() {
				if visit(child) {
					return true
				}
			}
			return false
		}
		return visit(errors.Unwrap(current))
	}
	return visit(err)
}
