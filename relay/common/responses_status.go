package common

import (
	"encoding/json"
	"strings"
)

// IsNonBillableResponsesStatus reports terminal or transitional response
// states whose usage must not be treated as authoritative completed usage.
// An empty or unrecognized status remains eligible to use the usage supplied
// by the upstream, preserving compatibility with providers that omit status.
func IsNonBillableResponsesStatus(status []byte) bool {
	var value string
	if len(status) == 0 || json.Unmarshal(status, &value) != nil {
		return false
	}
	switch strings.ToLower(strings.TrimSpace(value)) {
	case "failed", "incomplete", "cancelled", "canceled", "queued", "in_progress":
		return true
	default:
		return false
	}
}
