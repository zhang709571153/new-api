/*
Copyright (C) 2023-2026 QuantumNous

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as
published by the Free Software Foundation, either version 3 of the
License, or (at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program. If not, see <https://www.gnu.org/licenses/>.

For commercial licensing, please contact support@quantumnous.com
*/

export type AffiliateLedgerAction = 'accrue' | 'transfer' | 'withdraw' | string

export interface AffiliateLedgerRow {
  id: number
  user_id: number
  source_user_id?: number
  source_order_id?: number
  source_order_type?: string
  trade_no?: string
  action: AffiliateLedgerAction
  amount: number
  payment_amount?: number
  payment_currency?: string
  rebate_rate_percent?: number
  frozen_until?: number
  balance_after?: number
  aff_quota_after?: number
  aff_frozen_quota_after?: number
  aff_history_quota_after?: number
  created_at?: number
  updated_at?: number
}

export interface AffiliateLedgerPage {
  items: AffiliateLedgerRow[]
  total: number
  page?: number
  page_size?: number
}

export interface AffiliateLedgerQuery {
  page?: number
  pageSize?: number
  action?: string
  userId?: number
  sourceUserId?: number
  admin?: boolean
}
