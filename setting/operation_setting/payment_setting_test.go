package operation_setting

import (
	"testing"

	"github.com/stretchr/testify/require"
)

func TestValidateEpayCompatibilityMode(t *testing.T) {
	for _, value := range []string{"", "easypay", "zpay", " ZPAY "} {
		require.NoError(t, ValidateEpaySignOption(EpayCompatibilityModeOptionKey, value))
	}
	require.Error(t, ValidateEpaySignOption(EpayCompatibilityModeOptionKey, "unknown"))
}

func TestPaymentSettingDefaultAmountOptionsMatchDC9(t *testing.T) {
	require.Equal(t, []int{50, 100, 200, 500, 1000}, paymentSetting.AmountOptions)
}

func TestUpdatePayMethodsAcceptsMigratedScalarValues(t *testing.T) {
	old := PayMethods
	t.Cleanup(func() { PayMethods = old })

	require.NoError(t, UpdatePayMethodsByJsonString(`[{"name":"微信支付","type":"wxpay","min_topup":50,"enabled":true}]`))
	require.Equal(t, []map[string]string{{
		"name":      "微信支付",
		"type":      "wxpay",
		"min_topup": "50",
		"enabled":   "true",
	}}, PayMethods)
}
