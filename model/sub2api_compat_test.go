package model

import (
	"encoding/base64"
	"fmt"
	"os"
	"strings"
	"testing"
	"time"

	"github.com/QuantumNous/new-api/common"
	"github.com/glebarez/sqlite"
	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
	"golang.org/x/crypto/argon2"
	"gorm.io/driver/mysql"
	"gorm.io/driver/postgres"
	"gorm.io/gorm"
)

func openSub2APICompatTestDB(t *testing.T, dialect string) *gorm.DB {
	t.Helper()
	switch dialect {
	case "sqlite":
		db, err := gorm.Open(sqlite.Open(":memory:"), &gorm.Config{})
		require.NoError(t, err)
		return db
	case "mysql":
		dsn := strings.TrimSpace(os.Getenv("TEST_MYSQL_DSN"))
		if dsn == "" {
			t.Skip("TEST_MYSQL_DSN is not configured")
		}
		db, err := gorm.Open(mysql.Open(dsn), &gorm.Config{})
		require.NoError(t, err)
		sqlDB, err := db.DB()
		require.NoError(t, err)
		t.Cleanup(func() { _ = sqlDB.Close() })
		return db
	case "postgres":
		dsn := strings.TrimSpace(os.Getenv("TEST_POSTGRES_DSN"))
		if dsn == "" {
			t.Skip("TEST_POSTGRES_DSN is not configured")
		}
		db, err := gorm.Open(postgres.New(postgres.Config{
			DSN:                  dsn,
			PreferSimpleProtocol: true,
		}), &gorm.Config{})
		require.NoError(t, err)
		sqlDB, err := db.DB()
		require.NoError(t, err)
		t.Cleanup(func() { _ = sqlDB.Close() })
		return db
	default:
		t.Fatalf("unknown dialect %s", dialect)
		return nil
	}
}

func TestSub2APITokenKeyWidthAndWideningAcross3DBs(t *testing.T) {
	key64 := strings.Repeat("a1b2c3d4", 8) // 64 hex chars (standard Sub2API key body)
	key68Hyphen := "leg-seg1-" + strings.Repeat("f0e1d2c3", 7) + "-end" // 68 chars with hyphens

	for _, dialect := range []string{"sqlite", "mysql", "postgres"} {
		t.Run(dialect, func(t *testing.T) {
			db := openSub2APICompatTestDB(t, dialect)
			if dialect != "sqlite" {
				t.Cleanup(func() { _ = db.Migrator().DropTable(&Token{}) })
				_ = db.Migrator().DropTable(&Token{})
			}

			// Simulate legacy narrow char(48) table on MySQL/PostgreSQL before widening
			switch dialect {
			case "postgres":
				require.NoError(t, db.Exec(`CREATE TABLE tokens (id SERIAL PRIMARY KEY, user_id INT, workspace_user_id INT NOT NULL DEFAULT 0, "key" CHAR(48), status INT DEFAULT 1)`).Error)
				require.NoError(t, db.Exec(`INSERT INTO tokens (user_id, "key", status) VALUES (1, 'shortlegacykey', 1)`).Error)
			case "mysql":
				require.NoError(t, db.Exec("CREATE TABLE tokens (id INT AUTO_INCREMENT PRIMARY KEY, user_id INT, workspace_user_id INT NOT NULL DEFAULT 0, `key` CHAR(48), status INT DEFAULT 1)").Error)
				require.NoError(t, db.Exec("INSERT INTO tokens (user_id, `key`, status) VALUES (1, 'shortlegacykey', 1)").Error)
			}

			require.NoError(t, EnsureTokenKeyColumnWidth(db))
			require.NoError(t, db.AutoMigrate(&Token{}))

			if dialect != "sqlite" {
				var legacy Token
				col := "`key`"
				if dialect == "postgres" {
					col = `"key"`
				}
				require.NoError(t, db.Where(col+" = ?", "shortlegacykey").First(&legacy).Error)
				assert.Equal(t, "shortlegacykey", legacy.Key)
			}

			require.NoError(t, db.Create(&Token{
				UserId:      10,
				Key:         key64,
				Status:      common.TokenStatusEnabled,
				Name:        "sub2api-64hex",
				ExpiredTime: -1,
				CreatedTime: time.Now().Unix(),
			}).Error)
			require.NoError(t, db.Create(&Token{
				UserId:      11,
				Key:         key68Hyphen,
				Status:      common.TokenStatusEnabled,
				Name:        "sub2api-hyphen-68",
				ExpiredTime: -1,
				CreatedTime: time.Now().Unix(),
			}).Error)

			var loaded64, loaded68 Token
			col := "`key`"
			if dialect == "postgres" {
				col = `"key"`
			}
			require.NoError(t, db.Where(col+" = ?", key64).First(&loaded64).Error)
			assert.Equal(t, key64, loaded64.Key)
			assert.Len(t, loaded64.Key, 64)

			require.NoError(t, db.Where(col+" = ?", key68Hyphen).First(&loaded68).Error)
			assert.Equal(t, key68Hyphen, loaded68.Key)
		})
	}
}

func TestSub2APIUserLoginUsernameEmailAndFieldLengths(t *testing.T) {
	setupUserUpdateTestState(t)

	// Sub2API Argon2id hash for a 7-char historical password
	rawPass := "pass777"
	salt := []byte("fedcba9876543210")
	derived := argon2.IDKey([]byte(rawPass), salt, 2, 19*1024, 1, 32)
	argonHash := fmt.Sprintf(
		"$argon2id$v=19$m=19456,t=2,p=1$%s$%s",
		base64.RawStdEncoding.EncodeToString(salt),
		base64.RawStdEncoding.EncodeToString(derived),
	)

	longUsername := "migrated_legacy_login_name_39_chars_abc"
	longDisplay := "Migrated Display Nickname Exceeding Twenty Characters"
	longEmail := "very.long.migrated.account.identifier.test@sub2api-rehearsal.invalid"

	u := User{
		Username:    longUsername,
		Password:    argonHash,
		DisplayName: longDisplay,
		Email:       longEmail,
		Role:        common.RoleCommonUser,
		Status:      common.UserStatusEnabled,
		AffCode:     "sub2aff01",
	}
	require.NoError(t, DB.Create(&u).Error)

	// Struct validation (used by UpdateUser / UpdateSelf) must accept migrated lengths
	require.NoError(t, common.Validate.StructExcept(&u, "Password"))

	// 1. Login with exact legacy username
	byUsername := User{Username: longUsername, Password: rawPass}
	require.NoError(t, byUsername.ValidateAndFill())
	assert.Equal(t, u.Id, byUsername.Id)

	// 2. Login with email (case-insensitive)
	byEmail := User{Username: strings.ToUpper(longEmail), Password: rawPass}
	require.NoError(t, byEmail.ValidateAndFill())
	assert.Equal(t, u.Id, byEmail.Id)

	// 3. Case-distinct usernames (e.g. "alpha" vs "Alpha") resolve exact match
	uLow := User{
		Username: "alpha",
		Password: argonHash,
		Status:   common.UserStatusEnabled,
		AffCode:  "sub2aff02",
	}
	uCap := User{
		Username: "Alpha",
		Password: argonHash,
		Status:   common.UserStatusEnabled,
		AffCode:  "sub2aff03",
	}
	require.NoError(t, DB.Create(&uLow).Error)
	require.NoError(t, DB.Create(&uCap).Error)

	loginCap := User{Username: "Alpha", Password: rawPass}
	require.NoError(t, loginCap.ValidateAndFill())
	assert.Equal(t, uCap.Id, loginCap.Id)

	loginLow := User{Username: "alpha", Password: rawPass}
	require.NoError(t, loginLow.ValidateAndFill())
	assert.Equal(t, uLow.Id, loginLow.Id)
}
