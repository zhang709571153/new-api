package controller

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"net/url"
	"strconv"
	"strings"
	"time"

	"github.com/QuantumNous/new-api/model"
	"github.com/QuantumNous/new-api/setting/operation_setting"
	"github.com/shopspring/decimal"
)

const (
	zpayHTTPTimeout     = 10 * time.Second
	zpayMaxResponseSize = 1 << 20
)

// sanitizeEpayLogParams keeps operational identifiers while excluding
// signatures, merchant keys, and arbitrary provider fields. In particular,
// never log the full callback query string or the signed purchase map.
func sanitizeEpayLogParams(params map[string]string) map[string]string {
	allowed := map[string]struct{}{
		"pid": {}, "type": {}, "money": {}, "name": {},
		"out_trade_no": {}, "trade_no": {}, "trade_status": {},
		"sign_type": {},
	}
	result := make(map[string]string)
	for key, value := range params {
		if _, ok := allowed[key]; !ok {
			continue
		}
		if len(value) > 256 {
			value = value[:256]
		}
		result[key] = value
	}
	return result
}

// zpayQueryResult is deliberately small. It contains only fields needed to
// establish that the provider's order is the same paid order as the callback.
type zpayQueryResult struct {
	TradeNo     string
	PaymentType string
	Amount      decimal.Decimal
	Paid        bool
}

func isZPayCompatibilityMode() bool {
	mode := strings.ToLower(strings.TrimSpace(operation_setting.GetPaymentSetting().EpayCompatibilityMode))
	return mode == operation_setting.EpayCompatibilityModeZPay
}

// zpayMethod normalizes only the aliases observed on the verified ZPay
// merchant. A suffix on another host is not treated as a ZPay alias.
func zpayMethod(apiBase, value string) string {
	value = strings.TrimSpace(value)
	if value != "alipay9" && value != "wxpay2" {
		return value
	}
	u, err := url.Parse(strings.TrimSpace(apiBase))
	if err != nil || u.Scheme != "https" || u.Host != "zpayz.cn" {
		return value
	}
	if value == "wxpay2" {
		return "wxpay"
	}
	return "alipay"
}

func zpayAmount(raw string) (decimal.Decimal, error) {
	if len(strings.TrimSpace(raw)) > 32 {
		return decimal.Zero, errors.New("invalid ZPay cash amount")
	}
	value, err := decimal.NewFromString(strings.TrimSpace(raw))
	if err != nil || !value.IsPositive() || value.GreaterThan(decimal.NewFromInt(1000000000000)) || !value.Equal(value.Round(2)) {
		return decimal.Zero, errors.New("invalid ZPay cash amount")
	}
	return value, nil
}

func zpayAPIBase() (string, error) {
	base := strings.TrimSpace(operation_setting.PayAddress)
	parsed, err := url.Parse(base)
	if err != nil || parsed.Scheme != "https" || parsed.Host == "" || parsed.User != nil {
		return "", errors.New("invalid ZPay endpoint")
	}
	parsed.RawQuery = ""
	parsed.Fragment = ""
	parsed.RawFragment = ""
	parsed.ForceQuery = false
	path := strings.TrimRight(parsed.Path, "/")
	lower := strings.ToLower(path)
	for _, endpoint := range []string{"/api.php", "/mapi.php", "/submit.php"} {
		if strings.HasSuffix(lower, endpoint) {
			path = strings.TrimRight(path[:len(path)-len(endpoint)], "/")
			break
		}
	}
	parsed.Path = path
	parsed.RawPath = ""
	return strings.TrimRight(parsed.String(), "/"), nil
}

func zpayQueryURL(apiBase string, orderID string) (string, error) {
	base, err := url.Parse(strings.TrimSpace(apiBase))
	if err != nil || base.Scheme != "http" && base.Scheme != "https" || base.Host == "" || base.User != nil {
		return "", errors.New("invalid ZPay query endpoint")
	}
	base.Path = strings.TrimRight(base.Path, "/") + "/api.php"
	base.RawPath = ""
	base.RawQuery = ""
	base.Fragment = ""
	base.RawFragment = ""
	base.ForceQuery = false
	params := base.Query()
	params.Set("act", "order")
	params.Set("pid", operation_setting.EpayId)
	// The secret is required by the provider protocol. It is never logged or
	// included in an error returned to callers.
	params.Set("key", operation_setting.EpayKey)
	params.Set("out_trade_no", orderID)
	base.RawQuery = params.Encode()
	return base.String(), nil
}

func zpayQueryScalar(raw json.RawMessage) string {
	if len(raw) == 0 || bytes.Equal(bytes.TrimSpace(raw), []byte("null")) {
		return ""
	}
	var str string
	if err := json.Unmarshal(raw, &str); err == nil {
		return strings.TrimSpace(str)
	}
	var number json.Number
	if err := json.Unmarshal(raw, &number); err == nil {
		return number.String()
	}
	return ""
}

func zpayQueryInt(raw json.RawMessage) (int, bool) {
	scalar := zpayQueryScalar(raw)
	if scalar == "" {
		return 0, false
	}
	value, err := strconv.Atoi(scalar)
	return value, err == nil
}

func zpayDecodeResponse(body []byte) ([]byte, error) {
	body = bytes.TrimSpace(body)
	if len(body) > 0 && body[0] == '"' {
		var encoded string
		if err := json.Unmarshal(body, &encoded); err != nil {
			return nil, errors.New("invalid ZPay query response")
		}
		body = bytes.TrimSpace([]byte(encoded))
	}
	if len(body) == 0 || body[0] != '{' {
		return nil, errors.New("invalid ZPay query response")
	}
	return body, nil
}

func queryZPayOrder(ctx context.Context, apiBase, orderID string) (*zpayQueryResult, error) {
	if strings.TrimSpace(orderID) == "" {
		return nil, errors.New("ZPay order id is missing")
	}
	queryURL, err := zpayQueryURL(apiBase, orderID)
	if err != nil {
		return nil, err
	}
	request, err := http.NewRequestWithContext(ctx, http.MethodGet, queryURL, nil)
	if err != nil {
		return nil, errors.New("failed to create ZPay query request")
	}
	request.Header.Set("Accept", "application/json")
	client := &http.Client{
		Timeout: zpayHTTPTimeout,
		// The merchant key is in the query string. Never follow a redirect that
		// could send that URL to a different host.
		CheckRedirect: func(_ *http.Request, _ []*http.Request) error {
			return http.ErrUseLastResponse
		},
	}
	response, err := client.Do(request)
	if err != nil {
		// Do not wrap *url.Error because its string contains the full request URL,
		// including the merchant secret query parameter.
		return nil, errors.New("ZPay query request failed")
	}
	defer response.Body.Close()
	if response.StatusCode < http.StatusOK || response.StatusCode >= http.StatusMultipleChoices {
		return nil, fmt.Errorf("ZPay query HTTP status %d", response.StatusCode)
	}
	body, err := io.ReadAll(io.LimitReader(response.Body, zpayMaxResponseSize+1))
	if err != nil {
		return nil, errors.New("ZPay query response read failed")
	}
	if len(body) > zpayMaxResponseSize {
		return nil, errors.New("ZPay query response exceeds size limit")
	}
	body, err = zpayDecodeResponse(body)
	if err != nil {
		return nil, err
	}
	var reply struct {
		Code    json.RawMessage `json:"code"`
		Status  json.RawMessage `json:"status"`
		PID     json.RawMessage `json:"pid"`
		OrderID json.RawMessage `json:"out_trade_no"`
		TradeNo json.RawMessage `json:"trade_no"`
		Method  json.RawMessage `json:"type"`
		Money   json.RawMessage `json:"money"`
	}
	if err := json.Unmarshal(body, &reply); err != nil {
		return nil, errors.New("invalid ZPay query response")
	}
	code, ok := zpayQueryInt(reply.Code)
	status, statusOK := zpayQueryInt(reply.Status)
	pid := zpayQueryScalar(reply.PID)
	echoedOrderID := zpayQueryScalar(reply.OrderID)
	tradeNo := zpayQueryScalar(reply.TradeNo)
	method := zpayQueryScalar(reply.Method)
	if !ok || !statusOK || (status != 0 && status != 1) || code != 1 || pid != operation_setting.EpayId || echoedOrderID != orderID || strings.TrimSpace(tradeNo) == "" || strings.TrimSpace(method) == "" {
		return nil, errors.New("ZPay query identity or status mismatch")
	}
	amount, err := zpayAmount(zpayQueryScalar(reply.Money))
	if err != nil {
		return nil, err
	}
	return &zpayQueryResult{
		TradeNo:     tradeNo,
		PaymentType: zpayMethod(apiBase, method),
		Amount:      amount,
		Paid:        status == 1,
	}, nil
}

// verifyZPayPaid checks callback identity and independently confirms success
// with the merchant's GET order endpoint. A signed browser callback alone is
// never accepted as proof of payment.
func verifyZPayPaid(ctx context.Context, params map[string]string, apiBase string) (*zpayQueryResult, error) {
	if strings.TrimSpace(params["pid"]) == "" || params["pid"] != operation_setting.EpayId || strings.TrimSpace(params["out_trade_no"]) == "" || strings.TrimSpace(params["trade_no"]) == "" || strings.TrimSpace(params["type"]) == "" {
		return nil, errors.New("ZPay notification identity missing or mismatched")
	}
	notifiedAmount, err := zpayAmount(params["money"])
	if err != nil {
		return nil, err
	}
	if params["trade_status"] != "TRADE_SUCCESS" {
		return nil, nil
	}
	queried, err := queryZPayOrder(ctx, apiBase, params["out_trade_no"])
	if err != nil {
		return nil, err
	}
	if !queried.Paid || queried.TradeNo != params["trade_no"] || !queried.Amount.Equal(notifiedAmount) || queried.PaymentType != zpayMethod(apiBase, params["type"]) {
		return nil, errors.New("ZPay notification does not match merchant payment")
	}
	return queried, nil
}

// validateZPayTopUp binds the provider amount and method to the locally
// created order. This prevents a valid provider order from crediting a
// different local order with a different amount or payment method.
func validateZPayTopUp(orderID string, queried *zpayQueryResult) error {
	if queried == nil {
		return nil
	}
	if model.DB == nil {
		return model.ErrTopUpNotFound
	}
	topUp := model.GetTopUpByTradeNo(orderID)
	if topUp == nil {
		return model.ErrTopUpNotFound
	}
	localAmount := decimal.NewFromFloat(topUp.Money).Round(2)
	if !localAmount.Equal(queried.Amount) || strings.TrimSpace(topUp.PaymentMethod) != queried.PaymentType {
		return errors.New("ZPay payment does not match local order")
	}
	return nil
}

func validateZPaySubscriptionOrder(orderID string, queried *zpayQueryResult) error {
	if queried == nil {
		return nil
	}
	if model.DB == nil {
		return model.ErrSubscriptionOrderNotFound
	}
	order := model.GetSubscriptionOrderByTradeNo(orderID)
	if order == nil {
		return model.ErrSubscriptionOrderNotFound
	}
	localAmount := decimal.NewFromFloat(order.Money).Round(2)
	if !localAmount.Equal(queried.Amount) || strings.TrimSpace(order.PaymentMethod) != queried.PaymentType {
		return errors.New("ZPay payment does not match local subscription order")
	}
	return nil
}
