# Wallet top-up readiness review

Date 2026-12-19. This review covers the DC9 source contract from [Sub2API](https://github.com/Wei-Shaw/sub2api), the target runtime on [New API](https://github.com/QuantumNous/new-api), and the [ZPay](https://zpayz.cn) WeChat payment adapter. No real payment was created and no payment credential is stored here.

## DC9 facts

The source snapshot contains these public payment settings.

| Source setting | Value | Target handling |
| --- | --- | --- |
| `payment_enabled` | `true` | Preserved as `realyu_source.payment_enabled` |
| `ENABLED_PAYMENT_TYPES` | `wxpay` | `PayMethods` contains WeChat only |
| `payment_visible_method_wxpay_enabled` | `true` | Preserved as a source compatibility option |
| `payment_visible_method_alipay_enabled` | `false` | Preserved as a source compatibility option |
| `MIN_RECHARGE_AMOUNT` | `5` | Mapped to `MinTopUp` |
| `BALANCE_PAYMENT_DISABLED` | `false` | Preserved as a source compatibility option |

Gateway credentials are intentionally scrubbed by the rehearsal ETL. This keeps a migration rehearsal from sending a live request or exposing a merchant secret.

## Why the wallet was showing disabled

The target has no payment gateway address, merchant ID, or merchant key in the frozen rehearsal database. The wallet therefore reports the native gateway-configuration state and keeps checkout fail-closed. This is the standard [New API](https://github.com/QuantumNous/new-api) payment readiness check.

The migration no longer adds a compliance acknowledgement or another source-specific switch. The Payment Gateway page contains the native Epay/ZPay compatibility mode, payment-method editor, callback URL, and merchant configuration fields. An administrator can enter the approved [ZPay](https://zpayz.cn) configuration there without changing the user-facing wallet layout.

## Changes in this review

- Added stable, non-sensitive readiness fields to `GET /api/user/topup/info`.
  - `payment_ready`
  - `payment_gateway_configured`
  - `payment_methods_configured`
  - `payment_block_reason`
- Added wallet messaging for missing-gateway and missing-method states.
- Kept checkout and webhook paths fail-closed until the native gateway configuration and payment methods are ready.
- Added controller coverage for the native readiness blockers.

## Verification

- `go test ./controller -run 'Test(MigratedPaymentGateReportsConfigurationBlockers|EpayWebhookEnabledRequiresTopUpAndWebhookConfig)' -count=1` passed.
- Wallet Vitest suite passed with 5 files and 17 tests.
- Wallet production-file Oxlint passed.
- No real [ZPay](https://zpayz.cn) order, callback, or balance credit was attempted.

## Required live acceptance

1. Administrator enters the approved [ZPay](https://zpayz.cn) merchant endpoint and credentials through the native Payment Gateway page.
2. The target reports `payment_ready=true` and only the WeChat method.
3. A minimum-value pending order is created through the wallet.
4. The provider marks the order paid and sends the callback.
5. The callback performs provider-side query validation, credits once, and remains idempotent on replay.
6. A changed amount, method, order ID, merchant ID, or unsigned callback returns `fail` without changing the balance.

Until those steps are executed with the real merchant account, native payment readiness remains false in the rehearsal database.
