/**
此文件为旧版支付设置文件，如需增加新的参数、变量等，请在 payment_setting.go 中添加
This file is the old version of the payment settings file. If you need to add new parameters, variables, etc., please add them in payment_setting.go
*/

package operation_setting

import (
	"github.com/QuantumNous/new-api/common"
)

var PayAddress = ""
var CustomCallbackAddress = ""
var EpayId = ""
var EpayKey = ""
var Price = 7.3
var MinTopUp = 1
var USDExchangeRate = 7.3

var PayMethods = []map[string]string{
	{
		"name": "支付宝",
		"icon": "SiAlipay",
		"type": "alipay",
	},
	{
		"name": "微信",
		"icon": "SiWechat",
		"type": "wxpay",
	},
	{
		"name":      "自定义1",
		"icon":      "LuCreditCard",
		"type":      "custom1",
		"min_topup": "50",
	},
}

func UpdatePayMethodsByJsonString(jsonString string) error {
	// Historical Sub2API/New API rows used both string and numeric scalar
	// values for fields such as min_topup. Decode through an untyped JSON
	// representation so a migrated payment method cannot poison the periodic
	// option sync merely because one scalar was stored as a number.
	var raw []map[string]any
	if err := common.Unmarshal([]byte(jsonString), &raw); err != nil {
		return err
	}
	methods := make([]map[string]string, 0, len(raw))
	for _, item := range raw {
		method := make(map[string]string, len(item))
		for key, value := range item {
			method[key] = common.Interface2String(value)
		}
		methods = append(methods, method)
	}
	PayMethods = methods
	return nil
}

func PayMethods2JsonString() string {
	jsonBytes, err := common.Marshal(PayMethods)
	if err != nil {
		return "[]"
	}
	return string(jsonBytes)
}

func ContainsPayMethod(method string) bool {
	for _, payMethod := range PayMethods {
		if payMethod["type"] == method {
			return true
		}
	}
	return false
}
