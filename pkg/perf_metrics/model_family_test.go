package perfmetrics

import (
	"testing"

	"github.com/stretchr/testify/assert"
)

func TestCanonicalModelName(t *testing.T) {
	for _, tc := range []struct {
		name string
		want string
	}{
		{name: "gemini-4-carbon", want: "gemini-4-carbon"},
		{name: "gemini-4-carbon-medium", want: "gemini-4-carbon"},
		{name: "gemini-4-neon-low", want: "gemini-4-neon"},
		{name: "gpt-6.3-astra", want: "gpt-6.3-astra"},
	} {
		t.Run(tc.name, func(t *testing.T) {
			assert.Equal(t, tc.want, CanonicalModelName(tc.name))
		})
	}
}

func TestModelFamilyMembers(t *testing.T) {
	assert.Equal(t,
		[]string{
			"gemini-4-carbon",
			"gemini-4-carbon-low",
			"gemini-4-carbon-medium",
			"gemini-4-carbon-high",
			"gemini-4-carbon-max",
			"gemini-4-carbon-xhigh",
			"gemini-4-carbon-minimal",
		},
		ModelFamilyMembers("gemini-4-carbon-medium"),
	)
	assert.Equal(t, []string{"gpt-6.3-astra"}, ModelFamilyMembers("gpt-6.3-astra"))
}
