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
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import i18next from 'i18next'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { UserSubscription } from '@/features/subscriptions/types'
import { api } from '@/lib/api'
import {
  DEFAULT_CURRENCY_CONFIG,
  useSystemConfigStore,
} from '@/stores/system-config-store'

import { AllowanceDialog } from '../allowance-dialog'
import { SubscriptionBalance } from '../subscription-balance'

const now = Date.now() / 1000
const day = 86400
const quota = 500000
const initialConfig = useSystemConfigStore.getState().config
let client: QueryClient
let subscriptions: { subscription: UserSubscription }[]
function subscription(input: Partial<UserSubscription> = {}): UserSubscription {
  return {
    id: 5,
    user_id: 3,
    plan_id: 2,
    status: 'active',
    start_time: now - day,
    end_time: now + 29 * day,
    amount_total: 300 * quota,
    amount_used: 100 * quota,
    weekly_amount: 75 * quota,
    weekly_used: 25 * quota,
    weekly_reset_at: now + 6 * day,
    ...input,
  }
}
beforeEach(() => {
  client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  subscriptions = []
  useSystemConfigStore
    .getState()
    .setConfig({ currency: { ...DEFAULT_CURRENCY_CONFIG } })
  vi.spyOn(api, 'get').mockImplementation(async () => ({
    data: { success: true, data: subscriptions },
  }))
})
afterEach(async () => {
  client.clear()
  useSystemConfigStore.getState().setConfig(initialConfig)
  await i18next.changeLanguage('en')
})
function renderDialog() {
  const onClose = vi.fn()
  const onSuccess = vi.fn()
  render(
    <QueryClientProvider client={client}>
      <AllowanceDialog
        user={{ id: 3, username: 'Alice' }}
        onClose={onClose}
        onSuccess={onSuccess}
      />
    </QueryClientProvider>
  )
  return { onClose, onSuccess }
}
describe('admin monthly allowance', () => {
  it('starts a new allowance with $200 monthly and $50 weekly', async () => {
    const user = userEvent.setup()
    const put = vi
      .spyOn(api, 'put')
      .mockResolvedValue({ data: { success: true } })
    const callbacks = renderDialog()
    expect(await screen.findByLabelText('Monthly allowance (USD)')).toHaveValue(
      200
    )
    expect(screen.getByLabelText('Weekly allowance (USD)')).toHaveValue(50)
    await user.click(
      screen.getByRole('button', { name: 'Activate monthly allowance' })
    )
    await waitFor(() => expect(callbacks.onSuccess).toHaveBeenCalledOnce())
    expect(put).toHaveBeenCalledWith(
      '/api/subscription/admin/users/3/allowance',
      { monthly_usd: 200, weekly_usd: 50 }
    )
    expect(callbacks.onClose).toHaveBeenCalledOnce()
  })
  it('displays current limits in CNY and sends edited limits in unchanged USD API units', async () => {
    subscriptions = [{ subscription: subscription() }]
    useSystemConfigStore.getState().setConfig({
      currency: {
        ...DEFAULT_CURRENCY_CONFIG,
        quotaDisplayType: 'CNY',
        usdExchangeRate: 7,
      },
    })
    const user = userEvent.setup()
    const put = vi
      .spyOn(api, 'put')
      .mockResolvedValue({ data: { success: true } })
    renderDialog()
    expect(await screen.findByLabelText('Monthly allowance (CNY)')).toHaveValue(
      2100
    )
    const weekly = screen.getByLabelText('Weekly allowance (CNY)')
    expect(weekly).toHaveValue(525)
    await user.clear(weekly)
    await user.type(weekly, '350')
    await user.click(screen.getByRole('button', { name: 'Save limits' }))
    await waitFor(() =>
      expect(put).toHaveBeenCalledWith(
        '/api/subscription/admin/users/3/allowance',
        { monthly_usd: 300, weekly_usd: 50 }
      )
    )
  })
  it('offers the existing $200 monthly and $50 weekly plan as CNY 1400 and 350', async () => {
    useSystemConfigStore.getState().setConfig({
      currency: {
        ...DEFAULT_CURRENCY_CONFIG,
        quotaDisplayType: 'CNY',
        usdExchangeRate: 7,
      },
    })
    const put = vi
      .spyOn(api, 'put')
      .mockResolvedValue({ data: { success: true } })
    renderDialog()
    expect(await screen.findByLabelText('Monthly allowance (CNY)')).toHaveValue(
      1400
    )
    expect(screen.getByLabelText('Weekly allowance (CNY)')).toHaveValue(350)
    await userEvent.click(
      screen.getByRole('button', { name: 'Activate monthly allowance' })
    )
    await waitFor(() =>
      expect(put).toHaveBeenCalledWith(
        '/api/subscription/admin/users/3/allowance',
        { monthly_usd: 200, weekly_usd: 50 }
      )
    )
  })
  it('keeps edited inputs and the dialog open on a rejected save', async () => {
    const user = userEvent.setup()
    vi.spyOn(api, 'put').mockResolvedValue({
      data: { success: false, message: 'Allowance update rejected' },
    })
    const callbacks = renderDialog()
    const field = await screen.findByLabelText('Weekly allowance (USD)')
    await user.clear(field)
    await user.type(field, '40')
    await user.click(
      screen.getByRole('button', { name: 'Activate monthly allowance' })
    )
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Allowance update rejected'
    )
    expect(field).toHaveValue(40)
    expect(callbacks.onClose).not.toHaveBeenCalled()
  })
  it('prevents close and duplicate submissions until a pending save completes', async () => {
    const user = userEvent.setup()
    let resolve!: (value: { data: { success: boolean } }) => void
    const put = vi.spyOn(api, 'put').mockImplementation(
      () =>
        new Promise((done) => {
          resolve = done
        })
    )
    const callbacks = renderDialog()
    const button = await screen.findByRole('button', {
      name: 'Activate monthly allowance',
    })
    await user.click(button)
    await waitFor(() => expect(button).toBeDisabled())
    await user.keyboard('{Escape}')
    expect(callbacks.onClose).not.toHaveBeenCalled()
    const form = button.closest('form')
    if (!form) throw new Error('Missing allowance form')
    fireEvent.submit(form)
    expect(put).toHaveBeenCalledOnce()
    await act(async () => resolve({ data: { success: true } }))
    await waitFor(() => expect(callbacks.onClose).toHaveBeenCalledOnce())
  })
  it('rejects a weekly limit greater than the monthly limit without sending it', async () => {
    const user = userEvent.setup()
    const put = vi.spyOn(api, 'put')
    renderDialog()
    const field = await screen.findByLabelText('Weekly allowance (USD)')
    await user.clear(field)
    await user.type(field, '201')
    await user.click(
      screen.getByRole('button', { name: 'Activate monthly allowance' })
    )
    expect(
      await screen.findByText(
        'Enter a positive amount. Weekly allowance cannot exceed monthly allowance.'
      )
    ).toBeVisible()
    expect(put).not.toHaveBeenCalled()
  })
  it('requires confirmation before ending an allowance and preserves both dialogs when the server rejects it', async () => {
    subscriptions = [{ subscription: subscription() }]
    const user = userEvent.setup()
    const post = vi.spyOn(api, 'post').mockResolvedValue({
      data: { success: false, message: 'Cannot end allowance' },
    })
    const callbacks = renderDialog()
    await user.click(
      await screen.findByRole('button', { name: 'End monthly allowance' })
    )
    const confirm = await screen.findByRole('alertdialog', {
      name: 'End monthly allowance?',
    })
    expect(post).not.toHaveBeenCalled()
    await user.click(
      within(confirm).getByRole('button', { name: 'End monthly allowance' })
    )
    expect(await within(confirm).findByRole('alert')).toHaveTextContent(
      'Cannot end allowance'
    )
    expect(callbacks.onClose).not.toHaveBeenCalled()
  })
})

describe('subscription balance', () => {
  it('does not offer a new allowance while the subscription lookup has failed', async () => {
    vi.mocked(api.get).mockRejectedValue(new Error('offline'))
    renderDialog()
    expect(await screen.findByRole('button', { name: 'Retry' })).toBeVisible()
    expect(
      screen.queryByRole('button', { name: 'Activate monthly allowance' })
    ).not.toBeInTheDocument()
  })
  it('shows the actual weekly limit and its reset time while both periods remain usable', () => {
    render(
      <SubscriptionBalance subscriptions={[{ subscription: subscription() }]} />
    )
    expect(screen.getByText(/Weekly refresh:/)).toBeVisible()
    expect(screen.getByText('Available now: $50')).toBeVisible()
    expect(
      screen.getByRole('progressbar', { name: 'This month' })
    ).toHaveAttribute('aria-valuenow', '33.33333333333333')
  })
  it('never presents expiry as a weekly refresh at the end of a month', () => {
    render(
      <SubscriptionBalance
        subscriptions={[
          {
            subscription: subscription({
              end_time: now + 2 * day,
              weekly_reset_at: now + 6 * day,
            }),
          },
        ]}
      />
    )
    expect(screen.queryByText(/Weekly refresh:/)).not.toBeInTheDocument()
    expect(screen.getByText(/Expires:/)).toBeVisible()
  })
  it('explains that exhausted quota in the last week cannot refresh before expiry', () => {
    render(
      <SubscriptionBalance
        subscriptions={[
          {
            subscription: subscription({
              end_time: now + 2 * day,
              weekly_reset_at: now + 6 * day,
              weekly_used: 75 * quota,
            }),
          },
        ]}
      />
    )
    expect(
      screen.getByText(
        'Weekly allowance used up. This subscription expires before another weekly refresh.'
      )
    ).toBeVisible()
    expect(screen.queryByText(/Weekly refresh:/)).not.toBeInTheDocument()
  })
  it('treats expired allowances as unusable even if unused quota remains', () => {
    render(
      <SubscriptionBalance
        subscriptions={[{ subscription: subscription({ end_time: now - 1 }) }]}
      />
    )
    expect(screen.getByText('Available now: $0')).toBeVisible()
    expect(screen.getByText('Expired')).toBeVisible()
    expect(screen.queryByText(/Weekly refresh:/)).not.toBeInTheDocument()
  })
  it('explains a weekly limit separately from exhausted monthly allowance', () => {
    render(
      <SubscriptionBalance
        subscriptions={[
          { subscription: subscription({ weekly_used: 75 * quota }) },
        ]}
      />
    )
    expect(
      screen.getByText(
        'Weekly allowance used up. It becomes available at the next weekly refresh.'
      )
    ).toBeVisible()
    expect(screen.getByText('Available now: $0')).toBeVisible()
  })
  it('does not promise weekly replenishment when the monthly allowance is used up', () => {
    render(
      <SubscriptionBalance
        subscriptions={[
          { subscription: subscription({ amount_used: 300 * quota }) },
        ]}
      />
    )
    expect(
      screen.getByText(
        'Monthly allowance used up. Contact your administrator to renew or adjust it.'
      )
    ).toBeVisible()
    expect(screen.getByText('Available now: $0')).toBeVisible()
  })
  it.each(['zhCN', 'zhTW', 'en', 'fr', 'ja', 'vi', 'ru', 'invalid_locale'])(
    'formats dates safely when the interface uses %s',
    async (language) => {
      await i18next.changeLanguage(language)
      expect(() =>
        render(
          <SubscriptionBalance
            subscriptions={[{ subscription: subscription() }]}
          />
        )
      ).not.toThrow()
    }
  )
})
