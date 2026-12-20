/*
Copyright (C) 2023-2026 QuantumNous

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as
published by the Free Software Foundation, either version 3
of the License, or (at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program. If not, see <https://www.gnu.org/licenses/>.
*/
import { render, screen } from '@testing-library/react'
import { createInstance } from 'i18next'
import { I18nextProvider, initReactI18next } from 'react-i18next'
import { beforeEach, expect, it, vi } from 'vitest'

import en from '@/i18n/locales/en.json'

import { getAffiliateLedger, getAffiliateSummary } from '../api'
import { AffiliateDetailsPage } from '../components/affiliate-details-page'

vi.mock('../api', () => ({
  getAffiliateLedger: vi.fn(),
  getAffiliateSummary: vi.fn(),
}))

vi.mock('@/hooks/use-copy-to-clipboard', () => ({
  useCopyToClipboard: () => ({ copyToClipboard: vi.fn() }),
}))

const i18n = createInstance()

beforeEach(async () => {
  vi.clearAllMocks()
  await i18n.use(initReactI18next).init({
    lng: 'en',
    fallbackLng: false,
    nsSeparator: false,
    resources: { en },
    interpolation: { escapeValue: false },
  })
  vi.mocked(getAffiliateSummary).mockResolvedValue({
    success: true,
    data: {
      aff_code: 'INVITE-42',
      aff_count: 1,
      aff_quota: 10,
      aff_frozen_quota: 5,
      aff_history_quota: 15,
      inviter_id: 0,
      affiliate_enabled: true,
      effective_rebate_rate_percent: 20,
      rebated_invitee_count: 1,
      total_rebate_orders: 1,
      total_invitee_paid_amount: 150,
      total_invitee_paid_currency: 'CNY',
      invitees: [
        {
          user_id: 42,
          username: 'alice',
          email: 'al***@example.com',
          created_at: 1_735_689_600,
          rebate_count: 1,
          total_paid_amount: 150,
          total_paid_currency: 'CNY',
          total_rebate: 15,
          last_paid_at: 1_735_776_000,
        },
      ],
    },
  })
  vi.mocked(getAffiliateLedger).mockResolvedValue({
    success: true,
    data: {
      total: 1,
      items: [
        {
          id: 1,
          user_id: 7,
          source_user_id: 42,
          source_order_id: 88,
          source_order_type: 'topup',
          action: 'accrue',
          amount: 15,
          payment_amount: 150,
          payment_currency: 'CNY',
          created_at: 1_735_776_000,
          frozen_until: 0,
        },
      ],
    },
  })
})

it('renders referral details as a page with invitee and rebate tables', async () => {
  render(
    <I18nextProvider i18n={i18n}>
      <AffiliateDetailsPage />
    </I18nextProvider>
  )

  expect(await screen.findByText('alice')).toBeVisible()
  expect(screen.getByText('al***@example.com')).toBeVisible()
  expect(screen.getAllByRole('cell', { name: '150 CNY' })).toHaveLength(2)
  expect(screen.getByText('topup #88')).toBeVisible()
  expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
})
