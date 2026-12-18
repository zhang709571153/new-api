package common

import "testing"

func TestIsNonBillableResponsesStatus(t *testing.T) {
	for _, tc := range []struct {
		status string
		want   bool
	}{
		{"\"completed\"", false},
		{"\"failed\"", true},
		{"\"incomplete\"", true},
		{"\"cancelled\"", true},
		{"\"in_progress\"", true},
		{"", false},
		{"null", false},
	} {
		t.Run(tc.status, func(t *testing.T) {
			if got := IsNonBillableResponsesStatus([]byte(tc.status)); got != tc.want {
				t.Fatalf("IsNonBillableResponsesStatus(%q) = %t, want %t", tc.status, got, tc.want)
			}
		})
	}
}
