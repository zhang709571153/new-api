package model

import (
	"testing"

	"github.com/stretchr/testify/require"
)

func TestGetAllLogsKeepsFrozenSourceChannelName(t *testing.T) {
	truncateTables(t)
	require.NoError(t, DB.Create(&Channel{Id: 5, Name: "happywan"}).Error)

	// ChannelName is read-only in the GORM model, so seed the historical
	// snapshot label through SQL. The numeric id intentionally collides with a
	// current runtime channel id.
	require.NoError(t, LOG_DB.Exec(`
		INSERT INTO logs (id, user_id, created_at, type, channel_id, channel_name, request_id)
		VALUES (?, ?, ?, ?, ?, ?, ?)
	`, 1, 1, 1_700_000_000, LogTypeConsume, 5, "DC9 source channel", "dc9-channel-name-test").Error)

	logs, total, err := GetAllLogs(LogFilter{}, 0, 10)
	require.NoError(t, err)
	require.Equal(t, int64(1), total)
	require.Len(t, logs, 1)
	require.Equal(t, "DC9 source channel", logs[0].ChannelName)
}
