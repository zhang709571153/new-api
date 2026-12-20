package operation_setting

import (
	"testing"

	"github.com/stretchr/testify/require"
)

func TestValidateAffiliateOption(t *testing.T) {
	require.NoError(t, ValidateAffiliateOption("affiliate_setting.enabled", "true"))
	require.NoError(t, ValidateAffiliateOption("affiliate_setting.enabled", "false"))
	require.Error(t, ValidateAffiliateOption("affiliate_setting.enabled", "1"))
	require.NoError(t, ValidateAffiliateOption("affiliate_setting.rebate_rate_percent", "20"))
	require.Error(t, ValidateAffiliateOption("affiliate_setting.rebate_rate_percent", "101"))
	require.NoError(t, ValidateAffiliateOption("affiliate_setting.freeze_hours", "72"))
	require.Error(t, ValidateAffiliateOption("affiliate_setting.freeze_hours", "-1"))
}
