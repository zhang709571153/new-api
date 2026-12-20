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
import { api } from '@/lib/api'

import type {
  AffiliateLedgerPage,
  AffiliateLedgerQuery,
  AffiliateSummary,
} from './types'

interface AffiliateLedgerResponse {
  success: boolean
  message?: string
  data?: AffiliateLedgerPage
}

interface AffiliateSummaryResponse {
  success: boolean
  message?: string
  data?: AffiliateSummary
}

export async function getAffiliateSummary(): Promise<AffiliateSummaryResponse> {
  const response = await api.get<AffiliateSummaryResponse>(
    '/api/user/aff/summary'
  )
  return response.data
}

export async function getAffiliateLedger(
  query: AffiliateLedgerQuery = {}
): Promise<AffiliateLedgerResponse> {
  const params = new URLSearchParams({
    p: String(query.page ?? 1),
    page_size: String(query.pageSize ?? 20),
  })
  if (query.action) params.set('action', query.action)
  if (query.admin && query.userId && query.userId > 0) {
    params.set('user_id', String(query.userId))
  }
  if (query.admin && query.sourceUserId && query.sourceUserId > 0) {
    params.set('source_user_id', String(query.sourceUserId))
  }

  const path = query.admin
    ? '/api/user/affiliates/ledger'
    : '/api/user/aff/ledger'
  const response = await api.get<AffiliateLedgerResponse>(
    `${path}?${params.toString()}`
  )
  return response.data
}
