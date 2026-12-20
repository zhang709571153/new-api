# DC9 Final Preview Field Gap Audit

- Source snapshot: `C:\srv\realyu-dc9-snapshots\dc9-postgres-20261219T074100Z\sub2api_snapshot.json`
- Preview database: `C:\srv\realyu-dc9-preview-1219\dc9-final-preview.db`
- Access mode: read-only SQLite URI (`mode=ro`). No target or source bytes were modified.

## Source inventory

| Source table | Rows | Fields |
| --- | ---: | --- |
| `announcements` | 8 | `content`, `created_at`, `created_by`, `ends_at`, `id`, `notify_mode`, `starts_at`, `status`, `targeting`, `title`, `updated_at`, `updated_by` |
| `announcement_reads` | 521 | `announcement_id`, `created_at`, `id`, `read_at`, `user_id` |
| `realyu_team_members` | 61 | `nickname`, `status`, `team_id`, `user_id`, `weekly_cap_quota`, `weekly_cap_unlimited` |
| `realyu_team_invites` | 6 | `code_encrypted`, `code_hash`, `expires_at`, `team_id`, `updated_at` |
| `payment_orders` | 127 | `amount`, `bonus_amount`, `client_ip`, `completed_at`, `created_at`, `expires_at`, `failed_at`, `failed_reason`, `fee_rate`, `force_refund`, `id`, `order_type`, `out_trade_no`, `paid_at`, `pay_amount`, `pay_url`, `payment_trade_no`, `payment_type`, `plan_id`, `provider_instance_id`, `provider_key`, `provider_snapshot`, `qr_code`, `qr_code_img`, `recharge_code`, `refund_amount`, `refund_at`, `refund_reason`, `refund_request_reason`, `refund_requested_at`, `refund_requested_by`, `src_host`, `src_url`, `status`, `subscription_days`, `subscription_group_id`, `updated_at`, `user_email`, `user_id`, `user_name`, `user_notes` |
| `realyu_key_scopes` | 395 | `access_mode`, `access_mode_managed`, `actor_user_id`, `api_key_id`, `payer_user_id`, `team_id` |
| `realyu_personal_access` | 269 | `default_key_id`, `default_managed`, `funding_group_id`, `funding_managed`, `gemini_key_id`, `gemini_managed`, `gemini_setup_ambiguous`, `user_id` |
| `realyu_legacy_identities` | 276 | `created_at`, `email_verified_at`, `login_name`, `source_user_id`, `user_id` |
| `realyu_legacy_records` | 0 |  |

## Preview native tables

| Target table | Rows | Columns |
| --- | ---: | --- |
| `options` | 51 | `key`, `value` |
| `users` | 493 | `id`, `username`, `password`, `display_name`, `pricing_site`, `registration_site`, `role`, `status`, `email`, `github_id`, `discord_id`, `oidc_id`, `wechat_id`, `telegram_id`, `access_token`, `access_token_created_at`, `quota`, `frozen_balance`, `used_quota`, `request_count`, `group`, `signup_source`, `concurrency`, `last_active_at`, `restrict_public_groups`, `allowed_groups`, `balance_notify_enabled`, `balance_notify_threshold_type`, `balance_notify_threshold`, `balance_notify_extra_emails`, `total_recharged`, `rpm_limit`, `aff_code`, `aff_count`, `aff_quota`, `aff_frozen_quota`, `aff_history`, `aff_rebate_rate_percent`, `inviter_id`, `deleted_at`, `linux_do_id`, `setting`, `remark`, `stripe_customer`, `created_at`, `last_login_at`, `auth_version` |
| `tokens` | 667 | `id`, `user_id`, `workspace_user_id`, `key`, `status`, `name`, `created_time`, `accessed_time`, `expired_time`, `remain_quota`, `unlimited_quota`, `model_limits_enabled`, `model_limits`, `allow_ips`, `used_quota`, `group`, `cross_group_retry`, `auto_groups`, `deleted_at`, `allow_user_quota_query` |
| `workspace_members` | 46 | `user_id`, `team_id`, `token_id`, `status`, `weekly_quota_limit`, `weekly_quota_used`, `weekly_reset_at`, `created_at` |
| `workspace_invites` | 5 | `hash`, `team_id`, `expires_at`, `used_by`, `code_encrypted` |
| `subscription_orders` | 15 | `id`, `user_id`, `plan_id`, `money`, `currency`, `funding_scope`, `seat_limit`, `weekly_amount`, `team_name`, `team_id`, `trade_no`, `payment_method`, `payment_provider`, `status`, `create_time`, `complete_time`, `provider_payload` |
| `top_ups` | 112 | `id`, `user_id`, `amount`, `money`, `trade_no`, `payment_method`, `payment_provider`, `create_time`, `complete_time`, `status` |
| `workspace_personal_keys` | 187 | `user_id`, `token_id` |

## Field-level gaps and safe closure

| Surface | Source rows | Native rows | Gap | Closure |
| --- | ---: | ---: | --- | --- |
| `announcement_reads` | 521 | — | NewAPI stores announcement content in options but has no per-user read table. | Create read-only realyu_dc9_announcement_reads compatibility table. |
| `removed_team_members` | 15 | 46 | workspace_members intentionally serves active/disabled memberships and excludes removed rows. | Preserve all member rows in realyu_dc9_team_member_history, including removed status. |
| `team_invites` | 6 | 5 | Closed-team/expired invite rows are filtered by the native transform. Encrypted code must not be copied. | Preserve safe hash/expiry/update metadata in realyu_dc9_team_invite_history and only record encrypted-code presence. |
| `payment_orders` | 127 | 127 | All orders map to top_ups or subscription_orders, while provider status/refund/trade metadata is lost from native rows. | Preserve an allowlisted non-sensitive order/provider history table in realyu_dc9_order_states. |
| `key_scopes` | 395 | 667 | Scopes influence token/workspace mapping, but access_mode and payer/actor provenance are not queryable after transform. | Preserve safe scope provenance in realyu_dc9_key_scopes. |
| `personal_access` | 269 | 187 | default_key binding is native, but funding group and managed/ambiguous flags are not exposed. | Preserve safe access policy provenance in realyu_dc9_personal_access. |
| `legacy_records` | 0 | — | The public snapshot carries no row payload. The frozen DC9 history bundle has redacted 25,050 source-key/hash rows. | Preserve only source table/key/hash/snapshot hash in realyu_dc9_legacy_record_index. |

## Safety boundary

The compatibility adapter excludes passwords, API key values, invite ciphertext, payment URLs/QR payloads, client IPs, provider snapshots, credentials and arbitrary request bodies. Legacy records retain only immutable source identifiers and hashes. Native runtime tables remain the serving path. Compatibility rows are deterministic source evidence, re-applied by source-keyed upsert, and never used to authorize a request or charge a wallet.
