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
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import i18next from 'i18next'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { api } from '@/lib/api'
import {
  DEFAULT_CURRENCY_CONFIG,
  useSystemConfigStore,
} from '@/stores/system-config-store'

import { getSelfSubscriptionOrders } from '../api'
import { SubscriptionsMutateDrawer } from '../components/subscriptions-mutate-drawer'
import { SubscriptionsProvider } from '../components/subscriptions-provider'
import {
  calculatePlanBalanceQuota,
  calculatePlanValueSummary,
  formatPlanPrice,
  formValuesToPlanPayload,
  getPlanFormSchema,
  normalizePlanCurrency,
  normalizePlanFundingScope,
  PLAN_FORM_DEFAULTS,
  planToFormValues,
} from '../lib'

describe('subscription plan helpers and admin form', () => {
  beforeEach(() => {
    useSystemConfigStore.getState().setConfig({
      currency: {
        ...DEFAULT_CURRENCY_CONFIG,
        quotaDisplayType: 'CNY',
        usdExchangeRate: 7,
        quotaPerUnit: 500000,
      },
    })
  })

  afterEach(() => {
    vi.restoreAllMocks()
    useSystemConfigStore.setState(useSystemConfigStore.getInitialState(), true)
  })

  it('normalizes optional plan scope and currency defaults safely', () => {
    expect(normalizePlanFundingScope(undefined)).toBe('personal')
    expect(normalizePlanFundingScope('')).toBe('personal')
    expect(normalizePlanFundingScope('team')).toBe('team')
    expect(normalizePlanCurrency(undefined)).toBe('USD')
    expect(normalizePlanCurrency('cny')).toBe('CNY')
    expect(formatPlanPrice(98, 'CNY')).toBe('¥98.00')
    expect(formatPlanPrice(19.9, 'USD')).toBe('$19.90')
  })

  it('calculates automatic CNY allowance value without inventing a list price', () => {
    const cnyConfig = useSystemConfigStore.getState().config.currency
    // 100 USD = 700 CNY total quota, paid 98 CNY => ¥14 per ¥100 quota
    const discounted = calculatePlanValueSummary(
      {
        price_amount: 98,
        currency: 'CNY',
        total_amount: 100 * 500000,
      },
      cnyConfig
    )
    expect(discounted).toEqual(
      expect.objectContaining({
        costLabel: '¥14',
        baseLabel: '¥100',
        savePercent: 86,
      })
    )

    // Non-discounted plan (700 CNY for 700 CNY quota) returns null
    expect(
      calculatePlanValueSummary(
        {
          price_amount: 700,
          currency: 'CNY',
          total_amount: 100 * 500000,
        },
        cnyConfig
      )
    ).toBeNull()

    // Unknown CNY exchange rate on a USD-only site returns null
    expect(
      calculatePlanValueSummary(
        {
          price_amount: 98,
          currency: 'CNY',
          total_amount: 100 * 500000,
        },
        DEFAULT_CURRENCY_CONFIG
      )
    ).toBeNull()
  })

  it('computes wallet balance quota cost accurately for CNY and USD plans', () => {
    const cnyConfig = useSystemConfigStore.getState().config.currency
    // ¥98 at rate 7 = 14 USD = 7,000,000 quota units
    expect(
      calculatePlanBalanceQuota(
        { price_amount: 98, currency: 'CNY' },
        cnyConfig
      )
    ).toBe(7000000)
    // $20 = 10,000,000 quota units
    expect(
      calculatePlanBalanceQuota(
        { price_amount: 20, currency: 'USD' },
        cnyConfig
      )
    ).toBe(10000000)
  })

  it('validates team seat bounds and round-trips currency, scope, seats, and weekly quota', () => {
    const schema = getPlanFormSchema(i18next.t.bind(i18next))
    const invalidTeam = schema.safeParse({
      ...PLAN_FORM_DEFAULTS,
      title: 'Team Starter',
      funding_scope: 'team',
      seat_limit: 0,
    })
    expect(invalidTeam.success).toBe(false)

    const invalidWeekly = schema.safeParse({
      ...PLAN_FORM_DEFAULTS,
      title: 'Personal Plan',
      total_amount: 100,
      weekly_amount: 200,
    })
    expect(invalidWeekly.success).toBe(false)

    const payload = formValuesToPlanPayload({
      ...PLAN_FORM_DEFAULTS,
      title: 'Team 10 Seats',
      price_amount: 198,
      currency: 'CNY',
      funding_scope: 'team',
      seat_limit: 10,
      total_amount: 1400,
      weekly_amount: 350,
    })

    expect(payload.plan).toEqual(
      expect.objectContaining({
        title: 'Team 10 Seats',
        price_amount: 198,
        currency: 'CNY',
        funding_scope: 'team',
        seat_limit: 10,
        total_amount: 200 * 500000,
        weekly_amount: 50 * 500000,
      })
    )

    const restored = planToFormValues({
      id: 9,
      title: 'Team 10 Seats',
      price_amount: 198,
      currency: 'CNY',
      funding_scope: 'team',
      seat_limit: 10,
      weekly_amount: 50 * 500000,
      total_amount: 200 * 500000,
      duration_unit: 'day',
      duration_value: 28,
      quota_reset_period: 'never',
      enabled: true,
      sort_order: 1,
      allow_balance_pay: true,
      allow_wallet_overflow: true,
      max_purchase_per_user: 0,
    })
    expect(restored.currency).toBe('CNY')
    expect(restored.funding_scope).toBe('team')
    expect(restored.seat_limit).toBe(10)
    expect(restored.weekly_amount).toBe(350)
    expect(restored.total_amount).toBe(1400)
  })

  it('returns empty array when self subscription orders endpoint returns 404 or empty data', async () => {
    const getSpy = vi.spyOn(api, 'get')
    getSpy.mockRejectedValueOnce({ response: { status: 404 } })
    expect(await getSelfSubscriptionOrders()).toEqual([])

    getSpy.mockResolvedValueOnce({ data: { success: true, data: null } })
    expect(await getSelfSubscriptionOrders()).toEqual([])
  })

  it('submits team funding scope, seat preset, CNY currency, and weekly quota from the admin drawer', async () => {
    const user = userEvent.setup()
    vi.spyOn(api, 'get').mockImplementation(async (url) => {
      if (url === '/api/user/topup/info') {
        return {
          data: {
            success: true,
            data: { payment_compliance_confirmed: true },
          },
        }
      }
      if (url === '/api/group') {
        return { data: { success: true, data: ['default'] } }
      }
      if (
        typeof url === 'string' &&
        url.includes('waffo-pancake/subscription-product-options')
      ) {
        return { data: { message: 'success', data: { products: [] } } }
      }
      return { data: { success: true, data: [] } }
    })
    const postSpy = vi
      .spyOn(api, 'post')
      .mockResolvedValue({ data: { success: true } })

    const queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    })
    const onOpenChange = vi.fn()
    render(
      <QueryClientProvider client={queryClient}>
        <SubscriptionsProvider>
          <SubscriptionsMutateDrawer open onOpenChange={onOpenChange} />
        </SubscriptionsProvider>
      </QueryClientProvider>
    )

    await user.type(await screen.findByLabelText('Plan Title'), 'Team Pro 28d')
    const priceInput = screen.getByLabelText('Plan Price')
    await user.clear(priceInput)
    await user.type(priceInput, '198')

    await user.click(screen.getByLabelText('Currency'))
    await user.click(await screen.findByRole('option', { name: 'CNY' }))

    await user.click(screen.getByLabelText('Funding Scope'))
    await user.click(await screen.findByRole('option', { name: 'Team' }))

    const seatPreset10 = await screen.findByRole('button', {
      name: '10 seats',
    })
    await user.click(seatPreset10)
    expect(screen.getByLabelText('Seat Limit')).toHaveValue(10)

    const totalInput = screen.getByLabelText('Quota (CNY)')
    await user.clear(totalInput)
    await user.type(totalInput, '1400')

    const weeklyInput = screen.getByLabelText('Weekly Quota (CNY)')
    await user.clear(weeklyInput)
    await user.type(weeklyInput, '350')

    await user.click(screen.getByRole('button', { name: 'Save changes' }))

    await waitFor(() =>
      expect(postSpy).toHaveBeenCalledWith(
        '/api/subscription/admin/plans',
        expect.objectContaining({
          plan: expect.objectContaining({
            title: 'Team Pro 28d',
            price_amount: 198,
            currency: 'CNY',
            funding_scope: 'team',
            seat_limit: 10,
            total_amount: 200 * 500000,
            weekly_amount: 50 * 500000,
          }),
        })
      )
    )
  })
})
