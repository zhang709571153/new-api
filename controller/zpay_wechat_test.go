package controller

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/QuantumNous/new-api/setting/operation_setting"
	"github.com/stretchr/testify/require"
)

func TestZPayMethodOnlyNormalizesObservedAliasesOnTrustedOrigin(t *testing.T) {
	cases := []struct {
		base string
		in   string
		want string
	}{
		{base: "https://zpayz.cn", in: "wxpay2", want: "wxpay"},
		{base: "https://zpayz.cn", in: "alipay9", want: "alipay"},
		{base: "https://zpayz.cn", in: "wxpay3", want: "wxpay3"},
		{base: "http://zpayz.cn", in: "wxpay2", want: "wxpay2"},
		{base: "https://zpayz.cn:444", in: "wxpay2", want: "wxpay2"},
		{base: "https://zpayz.cn.example", in: "wxpay2", want: "wxpay2"},
	}
	for _, tc := range cases {
		require.Equal(t, tc.want, zpayMethod(tc.base, tc.in))
	}
}

func TestZPayAmountRejectsInvalidPrecisionAndRange(t *testing.T) {
	for _, raw := range []string{"", "0", "-1", "1.001", "1000000000001", "123456789012345678901234567890123"} {
		_, err := zpayAmount(raw)
		require.Error(t, err, raw)
	}
	amount, err := zpayAmount("1.20")
	require.NoError(t, err)
	require.Equal(t, "1.2", amount.String())
}

func TestQueryZPayOrderUsesGETAndStrictIdentity(t *testing.T) {
	originalID, originalKey := operation_setting.EpayId, operation_setting.EpayKey
	t.Cleanup(func() {
		operation_setting.EpayId, operation_setting.EpayKey = originalID, originalKey
	})
	operation_setting.EpayId = "synthetic-pid"
	operation_setting.EpayKey = "synthetic-secret"

	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		require.Equal(t, http.MethodGet, r.Method)
		require.Empty(t, r.PostForm)
		require.Equal(t, "order", r.URL.Query().Get("act"))
		require.Equal(t, "synthetic-pid", r.URL.Query().Get("pid"))
		require.Equal(t, "synthetic-secret", r.URL.Query().Get("key"))
		require.Equal(t, "synthetic-order", r.URL.Query().Get("out_trade_no"))
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"code":1,"status":"1","pid":"synthetic-pid","out_trade_no":"synthetic-order","trade_no":"synthetic-trade","type":"wxpay","money":"1.00"}`))
	}))
	defer server.Close()

	result, err := queryZPayOrder(t.Context(), server.URL, "synthetic-order")
	require.NoError(t, err)
	require.True(t, result.Paid)
	require.Equal(t, "synthetic-trade", result.TradeNo)
	require.Equal(t, "wxpay", result.PaymentType)
	require.Equal(t, "1", result.Amount.String())
}

func TestQueryZPayOrderAcceptsOneJSONStringEnvelope(t *testing.T) {
	originalID, originalKey := operation_setting.EpayId, operation_setting.EpayKey
	t.Cleanup(func() {
		operation_setting.EpayId, operation_setting.EpayKey = originalID, originalKey
	})
	operation_setting.EpayId = "synthetic-pid"
	operation_setting.EpayKey = "synthetic-secret"
	inner := `{"code":1,"status":1,"pid":"synthetic-pid","out_trade_no":"synthetic-order","trade_no":"synthetic-trade","type":"wxpay","money":"1.00"}`
	encoded, err := json.Marshal(inner)
	require.NoError(t, err)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write(encoded)
	}))
	defer server.Close()
	result, err := queryZPayOrder(t.Context(), server.URL, "synthetic-order")
	require.NoError(t, err)
	require.True(t, result.Paid)
}

func TestVerifyZPayPaidRequiresIndependentPaidOrderAndMatchingAmount(t *testing.T) {
	originalID, originalKey := operation_setting.EpayId, operation_setting.EpayKey
	t.Cleanup(func() {
		operation_setting.EpayId, operation_setting.EpayKey = originalID, originalKey
	})
	operation_setting.EpayId = "synthetic-pid"
	operation_setting.EpayKey = "synthetic-secret"
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		_, _ = w.Write([]byte(`{"code":1,"status":1,"pid":"synthetic-pid","out_trade_no":"synthetic-order","trade_no":"synthetic-trade","type":"wxpay","money":"1.00"}`))
	}))
	defer server.Close()
	params := map[string]string{
		"pid": "synthetic-pid", "out_trade_no": "synthetic-order",
		"trade_no": "synthetic-trade", "type": "wxpay",
		"money": "1.00", "trade_status": "TRADE_SUCCESS",
	}
	_, err := verifyZPayPaid(t.Context(), params, server.URL)
	require.NoError(t, err)
	params["money"] = "2.00"
	_, err = verifyZPayPaid(t.Context(), params, server.URL)
	require.Error(t, err)
}

func TestQueryZPayOrderDoesNotFollowRedirectWithMerchantQuery(t *testing.T) {
	originalID, originalKey := operation_setting.EpayId, operation_setting.EpayKey
	t.Cleanup(func() {
		operation_setting.EpayId, operation_setting.EpayKey = originalID, originalKey
	})
	operation_setting.EpayId = "synthetic-pid"
	operation_setting.EpayKey = "synthetic-secret"
	redirectTargetCalled := false
	target := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		redirectTargetCalled = true
	}))
	defer target.Close()
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		http.Redirect(w, r, target.URL, http.StatusFound)
	}))
	defer server.Close()
	_, err := queryZPayOrder(t.Context(), server.URL, "synthetic-order")
	require.Error(t, err)
	require.False(t, redirectTargetCalled)
}

func TestSanitizeEpayLogParamsExcludesSignedFields(t *testing.T) {
	result := sanitizeEpayLogParams(map[string]string{
		"pid": "merchant", "out_trade_no": "order", "sign": "signature",
		"key": "secret", "trade_status": "TRADE_SUCCESS",
	})
	require.Equal(t, "merchant", result["pid"])
	require.NotContains(t, result, "sign")
	require.NotContains(t, result, "key")
}
