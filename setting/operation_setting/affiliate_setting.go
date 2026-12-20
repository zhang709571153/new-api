package operation_setting

import (
	"fmt"
	"math"

	"github.com/QuantumNous/new-api/setting/config"
)

// AffiliateSetting controls the merchant-payment invitation rebate bridge.
//
// The default keeps the existing NewAPI behaviour unchanged.  A deployment
// that has completed the RealYu reconciliation can enable the bridge and set
// the reviewed percentage and freeze period through the normal option store.
// The legacy invitation quota (QuotaForInviter) remains independent of this
// setting.
type AffiliateSetting struct {
	Enabled           bool    `json:"enabled"`
	RebateRatePercent float64 `json:"rebate_rate_percent"`
	FreezeHours       int     `json:"freeze_hours"`
}

var affiliateSetting = AffiliateSetting{
	Enabled:           false,
	RebateRatePercent: 0,
	FreezeHours:       0,
}

func init() {
	config.GlobalConfig.Register("affiliate_setting", &affiliateSetting)
}

func GetAffiliateSetting() *AffiliateSetting {
	return &affiliateSetting
}

// ValidateAffiliateOption rejects invalid values before they are persisted.
// It is intentionally small because option updates may arrive from both the
// native admin UI and the migration importer.
func ValidateAffiliateOption(key, value string) error {
	switch key {
	case "affiliate_setting.enabled":
		switch value {
		case "true", "false":
		default:
			return fmt.Errorf("affiliate enabled must be true or false")
		}
	case "affiliate_setting.rebate_rate_percent":
		var rate float64
		if _, err := fmt.Sscan(value, &rate); err != nil || math.IsNaN(rate) || math.IsInf(rate, 0) || rate < 0 || rate > 100 {
			return fmt.Errorf("affiliate rebate rate must be between 0 and 100")
		}
	case "affiliate_setting.freeze_hours":
		var hours int
		if _, err := fmt.Sscan(value, &hours); err != nil || hours < 0 || hours > 24*365*10 {
			return fmt.Errorf("affiliate freeze hours must be between 0 and 87600")
		}
	}
	return nil
}
