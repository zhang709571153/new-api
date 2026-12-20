package billing_setting

import (
	"math"
	"strconv"
	"strings"
)

const RealyuIPLKPricingSite = "iplk"

type realyuSitePriceOverride struct {
	InputPrice        float64
	OutputPrice       float64
	CacheReadPrice    *float64
	CacheWritePrice   *float64
	CacheWrite1hPrice *float64
	Intervals         []realyuSitePriceInterval
}

type realyuSitePriceInterval struct {
	MinTokens      int
	MaxTokens      *int
	InputPrice     float64
	OutputPrice    float64
	CacheReadPrice *float64
}

func realyuPricePtr(v float64) *float64 { return &v }

var realyuIPLKPriceOverrides = map[string]realyuSitePriceOverride{
	"claude-fable-5-1": {InputPrice: 3.5, OutputPrice: 17.5, CacheReadPrice: realyuPricePtr(0.0875), CacheWritePrice: realyuPricePtr(4.375), CacheWrite1hPrice: realyuPricePtr(7)}, "claude-fable-5-2": {InputPrice: 2.8, OutputPrice: 14, CacheReadPrice: realyuPricePtr(0.07), CacheWritePrice: realyuPricePtr(3.5), CacheWrite1hPrice: realyuPricePtr(5.6)}, "claude-haiku-4-5-20251001": {InputPrice: 0.35, OutputPrice: 1.75, CacheReadPrice: realyuPricePtr(0.035), CacheWritePrice: realyuPricePtr(0.4375), CacheWrite1hPrice: realyuPricePtr(0.7)}, "claude-opus-5-5": {InputPrice: 1.4, OutputPrice: 7, CacheReadPrice: realyuPricePtr(0.07), CacheWritePrice: realyuPricePtr(1.75), CacheWrite1hPrice: realyuPricePtr(2.8)}, "claude-sonnet-5-5": {InputPrice: 0.7, OutputPrice: 3.5, CacheReadPrice: realyuPricePtr(0.035), CacheWritePrice: realyuPricePtr(0.875), CacheWrite1hPrice: realyuPricePtr(1.4)}, "deepseek-flash": {InputPrice: 0.1928572, OutputPrice: 0.7714286, CacheReadPrice: realyuPricePtr(0.0038572), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "deepseek-v4-pro": {InputPrice: 0.8678572, OutputPrice: 2.6035714, CacheReadPrice: realyuPricePtr(0.0289286), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gemini-4-carbon": {InputPrice: 1.04, OutputPrice: 5.2, CacheReadPrice: realyuPricePtr(0.208), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gemini-4-carbon-high": {InputPrice: 1.04, OutputPrice: 5.2, CacheReadPrice: realyuPricePtr(0.208), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gemini-4-carbon-low": {InputPrice: 1.04, OutputPrice: 5.2, CacheReadPrice: realyuPricePtr(0.208), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gemini-4-carbon-medium": {InputPrice: 1.04, OutputPrice: 5.2, CacheReadPrice: realyuPricePtr(0.208), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gemini-4-hydrogen": {InputPrice: 0.39, OutputPrice: 1.95, CacheReadPrice: realyuPricePtr(0.0195), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gemini-4-hydrogen-high": {InputPrice: 0.39, OutputPrice: 1.95, CacheReadPrice: realyuPricePtr(0.0195), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gemini-4-hydrogen-low": {InputPrice: 0.39, OutputPrice: 1.95, CacheReadPrice: realyuPricePtr(0.0195), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gemini-4-hydrogen-medium": {InputPrice: 0.39, OutputPrice: 1.95, CacheReadPrice: realyuPricePtr(0.0195), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gemini-4-hydrogen-xhigh": {InputPrice: 0.39, OutputPrice: 1.95, CacheReadPrice: realyuPricePtr(0.0195), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gemini-4-neon": {InputPrice: 0.78, OutputPrice: 3.9, CacheReadPrice: realyuPricePtr(0.078), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gemini-4-neon-high": {InputPrice: 0.78, OutputPrice: 3.9, CacheReadPrice: realyuPricePtr(0.078), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gemini-4-neon-low": {InputPrice: 0.78, OutputPrice: 3.9, CacheReadPrice: realyuPricePtr(0.078), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gemini-4-neon-medium": {InputPrice: 0.78, OutputPrice: 3.9, CacheReadPrice: realyuPricePtr(0.078), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gemini-4-neon-xhigh": {InputPrice: 0.78, OutputPrice: 3.9, CacheReadPrice: realyuPricePtr(0.078), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gpt-5.6-luna": {InputPrice: 0.04, OutputPrice: 0.24, CacheReadPrice: realyuPricePtr(0.004), CacheWritePrice: nil, CacheWrite1hPrice: nil, Intervals: []realyuSitePriceInterval{{MinTokens: 0, MaxTokens: func() *int { v := 272000; return &v }(), InputPrice: 0.04, OutputPrice: 0.24, CacheReadPrice: realyuPricePtr(0.004)}, {MinTokens: 272000, MaxTokens: nil, InputPrice: 0.08, OutputPrice: 0.36, CacheReadPrice: realyuPricePtr(0.008)}}}, "gpt-5.6-sol": {InputPrice: 0.8, OutputPrice: 4, CacheReadPrice: realyuPricePtr(0.08), CacheWritePrice: nil, CacheWrite1hPrice: nil, Intervals: []realyuSitePriceInterval{{MinTokens: 0, MaxTokens: func() *int { v := 272000; return &v }(), InputPrice: 0.8, OutputPrice: 4, CacheReadPrice: realyuPricePtr(0.08)}, {MinTokens: 272000, MaxTokens: nil, InputPrice: 1.6, OutputPrice: 6, CacheReadPrice: realyuPricePtr(0.16)}}}, "gpt-5.6-terra": {InputPrice: 0.4, OutputPrice: 2.4, CacheReadPrice: realyuPricePtr(0.04), CacheWritePrice: nil, CacheWrite1hPrice: nil, Intervals: []realyuSitePriceInterval{{MinTokens: 0, MaxTokens: func() *int { v := 272000; return &v }(), InputPrice: 0.4, OutputPrice: 2.4, CacheReadPrice: realyuPricePtr(0.04)}, {MinTokens: 272000, MaxTokens: nil, InputPrice: 0.8, OutputPrice: 3.6, CacheReadPrice: realyuPricePtr(0.08)}}}, "gpt-6-astra": {InputPrice: 2, OutputPrice: 10, CacheReadPrice: realyuPricePtr(0.2), CacheWritePrice: nil, CacheWrite1hPrice: nil, Intervals: []realyuSitePriceInterval{{MinTokens: 0, MaxTokens: func() *int { v := 272000; return &v }(), InputPrice: 2, OutputPrice: 10, CacheReadPrice: realyuPricePtr(0.2)}, {MinTokens: 272000, MaxTokens: nil, InputPrice: 4, OutputPrice: 15, CacheReadPrice: realyuPricePtr(0.4)}}}, "gpt-6-luna": {InputPrice: 0.04, OutputPrice: 0.24, CacheReadPrice: realyuPricePtr(0.004), CacheWritePrice: nil, CacheWrite1hPrice: nil, Intervals: []realyuSitePriceInterval{{MinTokens: 0, MaxTokens: func() *int { v := 272000; return &v }(), InputPrice: 0.04, OutputPrice: 0.24, CacheReadPrice: realyuPricePtr(0.004)}, {MinTokens: 272000, MaxTokens: nil, InputPrice: 0.08, OutputPrice: 0.36, CacheReadPrice: realyuPricePtr(0.008)}}}, "gpt-6-sol": {InputPrice: 0.4, OutputPrice: 2, CacheReadPrice: realyuPricePtr(0.04), CacheWritePrice: nil, CacheWrite1hPrice: nil, Intervals: []realyuSitePriceInterval{{MinTokens: 0, MaxTokens: func() *int { v := 272000; return &v }(), InputPrice: 0.4, OutputPrice: 2, CacheReadPrice: realyuPricePtr(0.04)}, {MinTokens: 272000, MaxTokens: nil, InputPrice: 0.8, OutputPrice: 3, CacheReadPrice: realyuPricePtr(0.08)}}}, "gpt-6.1-sol": {InputPrice: 0.4, OutputPrice: 2, CacheReadPrice: realyuPricePtr(0.02), CacheWritePrice: nil, CacheWrite1hPrice: nil, Intervals: []realyuSitePriceInterval{{MinTokens: 0, MaxTokens: func() *int { v := 272000; return &v }(), InputPrice: 0.4, OutputPrice: 2, CacheReadPrice: realyuPricePtr(0.02)}, {MinTokens: 272000, MaxTokens: nil, InputPrice: 0.8, OutputPrice: 3, CacheReadPrice: realyuPricePtr(0.04)}}}, "gpt-6.1-terra": {InputPrice: 0.4, OutputPrice: 2, CacheReadPrice: realyuPricePtr(0.02), CacheWritePrice: nil, CacheWrite1hPrice: nil, Intervals: []realyuSitePriceInterval{{MinTokens: 0, MaxTokens: func() *int { v := 272000; return &v }(), InputPrice: 0.4, OutputPrice: 2, CacheReadPrice: realyuPricePtr(0.02)}, {MinTokens: 272000, MaxTokens: nil, InputPrice: 0.8, OutputPrice: 3, CacheReadPrice: realyuPricePtr(0.04)}}}, "gpt-6.2-astra": {InputPrice: 1.6, OutputPrice: 8, CacheReadPrice: realyuPricePtr(0.08), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gpt-6.2-sol": {InputPrice: 0.4, OutputPrice: 2, CacheReadPrice: realyuPricePtr(0.02), CacheWritePrice: nil, CacheWrite1hPrice: nil}, "gpt-6.3-astra": {InputPrice: 1.6, OutputPrice: 8, CacheReadPrice: realyuPricePtr(0.08), CacheWritePrice: nil, CacheWrite1hPrice: nil}}

func realyuSitePricingExpression(override realyuSitePriceOverride, groupRatio float64) string {
	if !math.IsNaN(groupRatio) && !math.IsInf(groupRatio, 0) && groupRatio > 0 {
		terms := func(input, output float64, cacheRead, cacheWrite, cacheWrite1h *float64) string {
			entry := realyuSitePriceOverride{InputPrice: input, OutputPrice: output, CacheReadPrice: cacheRead, CacheWritePrice: cacheWrite, CacheWrite1hPrice: cacheWrite1h}
			parts := []string{}
			for _, item := range []struct {
				name  string
				value *float64
			}{{"p", &entry.InputPrice}, {"c", &entry.OutputPrice}, {"cr", entry.CacheReadPrice}, {"cc", entry.CacheWritePrice}, {"cc1h", entry.CacheWrite1hPrice}} {
				if item.value != nil {
					parts = append(parts, item.name+" * "+strconv.FormatFloat(*item.value/groupRatio, 'f', 12, 64))
				}
			}
			return strings.Join(parts, " + ")
		}
		if len(override.Intervals) > 1 {
			first, second := override.Intervals[0], override.Intervals[1]
			boundary := first.MaxTokens
			if boundary == nil {
				boundary = &second.MinTokens
			}
			return `len <= ` + strconv.Itoa(*boundary) + ` ? tier("standard", ` + terms(first.InputPrice, first.OutputPrice, first.CacheReadPrice, override.CacheWritePrice, override.CacheWrite1hPrice) + `) : tier("long_context", ` + terms(second.InputPrice, second.OutputPrice, second.CacheReadPrice, override.CacheWritePrice, override.CacheWrite1hPrice) + `)`
		}
		return `tier("base", ` + terms(override.InputPrice, override.OutputPrice, override.CacheReadPrice, override.CacheWritePrice, override.CacheWrite1hPrice) + `)`
	}
	return ""
}

// GetBillingExprForSite returns the effective billing expression for a registered pricing site.
// The returned expression is a normal native expression and is frozen in the billing snapshot.
func GetBillingExprForSite(site, modelName, baseExpr string, groupRatio float64) string {
	if strings.ToLower(strings.TrimSpace(site)) != RealyuIPLKPricingSite {
		return baseExpr
	}
	override, ok := realyuIPLKPriceOverrides[modelName]
	if !ok {
		return baseExpr
	}
	expr := realyuSitePricingExpression(override, groupRatio)
	if expr == "" {
		return baseExpr
	}
	return expr
}

func HasBillingExprOverrideForSite(site, modelName string) bool {
	if strings.ToLower(strings.TrimSpace(site)) != RealyuIPLKPricingSite {
		return false
	}
	_, ok := realyuIPLKPriceOverrides[modelName]
	return ok
}
