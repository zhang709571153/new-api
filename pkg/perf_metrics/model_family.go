package perfmetrics

import "strings"

// Gemini 4 effort variants are presented as one customer-facing model family
// by the web monitor. Keep the aggregation rule in the API layer as well so
// the backend summary and the frontend status use the same model identity.
var geminiCoreFamilies = [...]string{
	"gemini-4-carbon",
	"gemini-4-neon",
	"gemini-4-hydrogen",
}

var geminiEffortSuffixes = [...]string{
	"low",
	"medium",
	"high",
	"max",
	"xhigh",
	"minimal",
}

// CanonicalModelName returns the customer-facing identity for model metrics.
// Only the Gemini 4 effort variants are folded. All other model names remain
// unchanged so historical and supplier-specific metrics stay addressable.
func CanonicalModelName(modelName string) string {
	trimmed := strings.TrimSpace(modelName)
	normalized := strings.ToLower(trimmed)
	for _, family := range geminiCoreFamilies {
		if normalized == family {
			return family
		}
		for _, suffix := range geminiEffortSuffixes {
			if normalized == family+"-"+suffix {
				return family
			}
		}
	}
	return trimmed
}

// ModelFamilyMembers returns the exact stored names that belong to a
// customer-facing model identity. The base name comes first so callers can
// preserve the normal route and add known effort variants for aggregation.
func ModelFamilyMembers(modelName string) []string {
	canonical := CanonicalModelName(modelName)
	for _, family := range geminiCoreFamilies {
		if canonical != family {
			continue
		}
		members := make([]string, 0, 1+len(geminiEffortSuffixes))
		members = append(members, family)
		for _, suffix := range geminiEffortSuffixes {
			members = append(members, family+"-"+suffix)
		}
		return members
	}
	return []string{strings.TrimSpace(modelName)}
}
