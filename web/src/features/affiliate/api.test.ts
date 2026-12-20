/*
Copyright (C) 2023-2026 QuantumNous

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.
*/
import { afterEach, expect, test, vi } from 'vitest'

import { api } from '@/lib/api'

import { getAffiliateLedger, getAffiliateSummary } from './api'

afterEach(() => vi.restoreAllMocks())

test('loads the current user ledger with the legacy page query contract', async () => {
  const get = vi.spyOn(api, 'get').mockResolvedValue({
    data: { success: true, data: { items: [], total: 0 } },
  } as never)

  await getAffiliateLedger({ page: 2, pageSize: 10, action: 'accrue' })

  expect(get).toHaveBeenCalledWith(
    '/api/user/aff/ledger?p=2&page_size=10&action=accrue'
  )
})

test('loads the administrator ledger with optional attribution filters', async () => {
  const get = vi.spyOn(api, 'get').mockResolvedValue({
    data: { success: true, data: { items: [], total: 0 } },
  } as never)

  await getAffiliateLedger({
    admin: true,
    page: 1,
    pageSize: 20,
    userId: 42,
    sourceUserId: 84,
  })

  expect(get).toHaveBeenCalledWith(
    '/api/user/affiliates/ledger?p=1&page_size=20&user_id=42&source_user_id=84'
  )
})

test('loads the current user referral summary', async () => {
  const get = vi.spyOn(api, 'get').mockResolvedValue({
    data: { success: true, data: { aff_code: 'invite-code', invitees: [] } },
  } as never)

  await getAffiliateSummary()

  expect(get).toHaveBeenCalledWith('/api/user/aff/summary')
})
