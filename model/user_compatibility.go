package model

import "gorm.io/gorm"

// UserAllowedGroup preserves the legacy Sub2API user_allowed_groups join rows.
// GroupID is the source group ID. GroupName is the canonical NewAPI group used
// by the auth fast path after the migration has resolved the old catalog.
type UserAllowedGroup struct {
	UserID    int    `json:"user_id" gorm:"primaryKey;autoIncrement:false"`
	GroupID   int    `json:"group_id" gorm:"primaryKey;autoIncrement:false"`
	GroupName string `json:"group_name" gorm:"type:varchar(64);index"`
}

// UserPlatformQuota preserves Sub2API's daily, weekly and monthly USD quota
// windows. Limits are nullable because a NULL source limit means unlimited.
// Values are stored in NewAPI quota units after ETL, while usage windows remain
// Unix seconds for deterministic reconciliation.
type UserPlatformQuota struct {
	UserID             int            `json:"user_id" gorm:"primaryKey;autoIncrement:false"`
	Platform           string         `json:"platform" gorm:"primaryKey;autoIncrement:false;type:varchar(64)"`
	DailyLimit         *int64         `json:"daily_limit,omitempty" gorm:"type:bigint"`
	WeeklyLimit        *int64         `json:"weekly_limit,omitempty" gorm:"type:bigint"`
	MonthlyLimit       *int64         `json:"monthly_limit,omitempty" gorm:"type:bigint"`
	DailyUsage         int64          `json:"daily_usage" gorm:"type:bigint;not null;default:0"`
	WeeklyUsage        int64          `json:"weekly_usage" gorm:"type:bigint;not null;default:0"`
	MonthlyUsage       int64          `json:"monthly_usage" gorm:"type:bigint;not null;default:0"`
	DailyWindowStart   int64          `json:"daily_window_start" gorm:"type:bigint;not null;default:0"`
	WeeklyWindowStart  int64          `json:"weekly_window_start" gorm:"type:bigint;not null;default:0"`
	MonthlyWindowStart int64          `json:"monthly_window_start" gorm:"type:bigint;not null;default:0"`
	DeletedAt          gorm.DeletedAt `json:"-" gorm:"index"`
}
