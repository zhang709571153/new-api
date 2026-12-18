package common

import (
	"encoding/base64"
	"fmt"
	"testing"

	"github.com/stretchr/testify/assert"
	"github.com/stretchr/testify/require"
	"golang.org/x/crypto/argon2"
	"golang.org/x/crypto/bcrypt"
)

func TestValidatePasswordAndHashSub2APICompat(t *testing.T) {
	pw := "CorrectHorse99!"

	// 1. Standard bcrypt ($2a$)
	bHash, err := bcrypt.GenerateFromPassword([]byte(pw), 10)
	require.NoError(t, err)
	assert.True(t, ValidatePasswordAndHash(pw, string(bHash)))
	assert.False(t, ValidatePasswordAndHash("wrong", string(bHash)))

	// 2. $2y$ and $2b$ bcrypt prefix variants
	b2y := "$2y$" + string(bHash)[4:]
	b2b := "$2b$" + string(bHash)[4:]
	assert.True(t, ValidatePasswordAndHash(pw, b2y))
	assert.True(t, ValidatePasswordAndHash(pw, b2b))

	// 3. Sub2API / NewAPI default Argon2id ($argon2id$v=19$m=19456,t=2,p=1$) including 6-char historical password
	shortHistorical := "sixchr"
	salt16 := []byte("0123456789abcdef")
	key32 := argon2.IDKey([]byte(shortHistorical), salt16, 2, 19*1024, 1, 32)
	sub2apiArgon := fmt.Sprintf(
		"$argon2id$v=19$m=19456,t=2,p=1$%s$%s",
		base64.RawStdEncoding.EncodeToString(salt16),
		base64.RawStdEncoding.EncodeToString(key32),
	)
	assert.True(t, ValidatePasswordAndHash(shortHistorical, sub2apiArgon))
	assert.False(t, ValidatePasswordAndHash("sixchx", sub2apiArgon))

	// 4. Bounded external Argon2id parameters ($argon2id$v=19$m=65536,t=3,p=1$)
	customKey := argon2.IDKey([]byte(pw), salt16, 3, 64*1024, 1, 32)
	customArgon := fmt.Sprintf(
		"$argon2id$v=19$m=65536,t=3,p=1$%s$%s",
		base64.RawStdEncoding.EncodeToString(salt16),
		base64.RawStdEncoding.EncodeToString(customKey),
	)
	assert.True(t, ValidatePasswordAndHash(pw, customArgon))
	assert.False(t, ValidatePasswordAndHash("wrong", customArgon))

	// 5. Reject unbounded memory Argon2id (> 256 MiB) and locked/empty hashes
	oversizedArgon := fmt.Sprintf(
		"$argon2id$v=19$m=1048576,t=3,p=1$%s$%s",
		base64.RawStdEncoding.EncodeToString(salt16),
		base64.RawStdEncoding.EncodeToString(customKey),
	)
	assert.False(t, ValidatePasswordAndHash(pw, oversizedArgon))
	assert.False(t, ValidatePasswordAndHash(pw, "!workspace-team:synthetic"))
	assert.False(t, ValidatePasswordAndHash(pw, "!locked-account"))
	assert.False(t, ValidatePasswordAndHash(pw, ""))
	assert.False(t, ValidatePasswordAndHash("", sub2apiArgon))
}
