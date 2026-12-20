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
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import i18next from 'i18next'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type {
  PlanRecord,
  SubscriptionSelfOrder,
} from '@/features/subscriptions/types'
import en from '@/i18n/locales/en.json'
import zh from '@/i18n/locales/zh.json'
import { api } from '@/lib/api'
import { useAuthStore } from '@/stores/auth-store'
import {
  DEFAULT_CURRENCY_CONFIG,
  useSystemConfigStore,
} from '@/stores/system-config-store'

import { Wallet } from '..'
import { BillingHistoryDialog } from '../components/dialogs/billing-history-dialog'
import { SubscriptionPlansCard } from '../components/subscription-plans-card'

const quotaPerUnit = 500000

const personalPlan: PlanRecord = {
  plan: {
    id: 11,
    title: 'Personal 28D Starter',
    subtitle: 'For individual developers',
    price_amount: 98,
    currency: 'CNY',
    funding_scope: 'personal',
    seat_limit: 0,
    weekly_amount: 25 * quotaPerUnit,
    total_amount: 100 * quotaPerUnit,
    duration_unit: 'day',
    duration_value: 28,
    quota_reset_period: 'never',
    enabled: true,
    sort_order: 10,
    allow_balance_pay: true,
    allow_wallet_overflow: true,
    max_purchase_per_user: 0,
  },
}

const teamPlan: PlanRecord = {
  plan: {
    id: 22,
    title: 'Team 10 Seats Pro',
    subtitle: 'Shared weekly quota',
    price_amount: 198,
    currency: 'CNY',
    funding_scope: 'team',
    seat_limit: 10,
    weekly_amount: 50 * quotaPerUnit,
    total_amount: 200 * quotaPerUnit,
    duration_unit: 'day',
    duration_value: 28,
    quota_reset_period: 'never',
    enabled: true,
    sort_order: 9,
    allow_balance_pay: true,
    allow_wallet_overflow: true,
    max_purchase_per_user: 0,
  },
}

describe('wallet personal/team plans, orders, and payment return status', () => {
  let queryClient: QueryClient
  let ownedTeamOwnerId: number | null

  beforeEach(() => {
    queryClient = new QueryClient({
      defaultOptions: {
        queries: { retry: false },
        mutations: { retry: false },
      },
    })
    ownedTeamOwnerId = null
    useAuthStore.getState().auth.setUser({ id: 7, username: 'buyer', role: 1 })
    useSystemConfigStore.getState().setConfig({
      currency: {
        ...DEFAULT_CURRENCY_CONFIG,
        quotaDisplayType: 'CNY',
        usdExchangeRate: 7,
        quotaPerUnit,
      },
    })
  })

  afterEach(async () => {
    vi.restoreAllMocks()
    queryClient.clear()
    useSystemConfigStore.setState(useSystemConfigStore.getInitialState(), true)
    useAuthStore.setState(useAuthStore.getInitialState(), true)
    await i18next.changeLanguage('en')
  })

  it('switches between personal and team plan tabs and sends team_name on balance purchase', async () => {
    const user = userEvent.setup()
    vi.spyOn(api, 'get').mockImplementation(async (url) => {
      if (url === '/api/subscription/plans') {
        return { data: { success: true, data: [personalPlan, teamPlan] } }
      }
      if (url === '/api/subscription/self') {
        return {
          data: {
            success: true,
            data: {
              billing_preference: 'subscription_first',
              subscriptions: [],
              all_subscriptions: [],
            },
          },
        }
      }
      if (url === '/api/workspace/team') {
        return { data: { success: true, data: null } }
      }
      return { data: { success: true, data: null } }
    })
    const postSpy = vi
      .spyOn(api, 'post')
      .mockResolvedValue({ data: { success: true } })

    render(
      <QueryClientProvider client={queryClient}>
        <SubscriptionPlansCard
          topupInfo={{
            enable_online_topup: true,
            enable_stripe_topup: false,
            pay_methods: [{ name: 'Alipay', type: 'alipay' }],
            min_topup: 1,
            stripe_min_topup: 1,
            amount_options: [],
            discount: {},
          }}
          userQuota={50 * quotaPerUnit}
        />
      </QueryClientProvider>
    )

    expect(await screen.findByText('Personal 28D Starter')).toBeVisible()
    expect(screen.getByText('Equivalent to ¥14 per ¥100 quota')).toBeVisible()
    expect(screen.queryByText('Team 10 Seats Pro')).not.toBeInTheDocument()

    await user.click(screen.getByRole('tab', { name: 'Team Plans' }))
    expect(await screen.findByText('Team 10 Seats Pro')).toBeVisible()
    expect(
      screen.getAllByText('10 seats (incl. owner)').length
    ).toBeGreaterThan(0)

    await user.click(screen.getByRole('button', { name: 'Buy Team Plan' }))
    const dialog = await screen.findByRole('dialog', {
      name: /Purchase Team Plan/,
    })
    await user.type(
      within(dialog).getByLabelText('Team Name (optional)'),
      'Alpha Studio'
    )
    await user.click(
      within(dialog).getByRole('button', { name: 'Pay with Balance' })
    )

    await waitFor(() =>
      expect(postSpy).toHaveBeenCalledWith('/api/subscription/balance/pay', {
        plan_id: 22,
        team_name: 'Alpha Studio',
      })
    )
  })

  it('submits team_name with Epay payment and renders empty state when a scope has no plans', async () => {
    const user = userEvent.setup()
    vi.spyOn(HTMLFormElement.prototype, 'submit').mockImplementation(() => {})
    vi.spyOn(api, 'get').mockImplementation(async (url) => {
      if (url === '/api/subscription/plans') {
        return { data: { success: true, data: [teamPlan] } }
      }
      if (url === '/api/subscription/self') {
        return {
          data: {
            success: true,
            data: {
              billing_preference: 'subscription_first',
              subscriptions: [],
              all_subscriptions: [],
            },
          },
        }
      }
      return { data: { success: true, data: null } }
    })
    const postSpy = vi.spyOn(api, 'post').mockResolvedValue({
      data: {
        message: 'success',
        url: 'https://pay.example.test/submit',
        data: { pid: '1001', out_trade_no: 'SUB1' },
      },
    })

    render(
      <QueryClientProvider client={queryClient}>
        <SubscriptionPlansCard
          topupInfo={{
            enable_online_topup: true,
            enable_stripe_topup: false,
            pay_methods: [{ name: 'Alipay', type: 'alipay' }],
            min_topup: 1,
            stripe_min_topup: 1,
            amount_options: [],
            discount: {},
          }}
          initialScope='personal'
          userQuota={0}
        />
      </QueryClientProvider>
    )

    expect(await screen.findByText('No personal plans available')).toBeVisible()

    await user.click(screen.getByRole('tab', { name: 'Team Plans' }))
    await user.click(
      await screen.findByRole('button', { name: 'Buy Team Plan' })
    )
    const dialog = await screen.findByRole('dialog', {
      name: /Purchase Team Plan/,
    })
    await user.type(
      within(dialog).getByLabelText('Team Name (optional)'),
      'Epay Team'
    )
    await user.click(within(dialog).getByRole('button', { name: 'Pay' }))

    await waitFor(() =>
      expect(postSpy).toHaveBeenCalledWith('/api/subscription/epay/pay', {
        plan_id: 22,
        payment_method: 'alipay',
        team_name: 'Epay Team',
      })
    )
  })

  it('blocks team plan checkout and directs to /team when the user already owns a team', async () => {
    const user = userEvent.setup()
    ownedTeamOwnerId = 7
    const onNavigateToTeam = vi.fn()

    vi.spyOn(api, 'get').mockImplementation(async (url) => {
      if (url === '/api/subscription/plans') {
        return { data: { success: true, data: [teamPlan] } }
      }
      if (url === '/api/subscription/self') {
        return {
          data: {
            success: true,
            data: {
              billing_preference: 'subscription_first',
              subscriptions: [],
              all_subscriptions: [],
            },
          },
        }
      }
      if (url === '/api/workspace/team') {
        return {
          data: {
            success: true,
            data: ownedTeamOwnerId
              ? {
                  team: {
                    id: 5,
                    name: 'Existing Team',
                    owner_user_id: ownedTeamOwnerId,
                  },
                  members: [],
                }
              : null,
          },
        }
      }
      return { data: { success: true, data: null } }
    })

    render(
      <QueryClientProvider client={queryClient}>
        <SubscriptionPlansCard
          topupInfo={{
            enable_online_topup: true,
            enable_stripe_topup: false,
            pay_methods: [{ name: 'Alipay', type: 'alipay' }],
            min_topup: 1,
            stripe_min_topup: 1,
            amount_options: [],
            discount: {},
          }}
          initialScope='team'
          userQuota={100 * quotaPerUnit}
          onNavigateToTeam={onNavigateToTeam}
        />
      </QueryClientProvider>
    )

    await user.click(
      await screen.findByRole('button', { name: 'Buy Team Plan' })
    )
    const dialog = await screen.findByRole('dialog', {
      name: /Purchase Team Plan/,
    })
    expect(
      within(dialog).getByText(/You already own team "Existing Team"/)
    ).toBeVisible()
    expect(
      within(dialog).getByRole('button', { name: 'Pay with Balance' })
    ).toBeDisabled()
    expect(within(dialog).getByRole('button', { name: 'Pay' })).toBeDisabled()

    await user.click(
      within(dialog).getByRole('button', { name: 'Go to My Team' })
    )
    expect(onNavigateToTeam).toHaveBeenCalledOnce()
  })

  it('displays both recharge orders and subscription orders tabs in BillingHistoryDialog', async () => {
    const user = userEvent.setup()
    const subOrders: SubscriptionSelfOrder[] = [
      {
        id: 101,
        plan_id: 22,
        plan_title: 'Team 10 Seats Pro',
        money: 198,
        currency: 'CNY',
        funding_scope: 'team',
        seat_limit: 10,
        team_id: 3,
        team_name: 'Core Engineering',
        trade_no: 'SUBUSR7NO9988',
        payment_method: 'alipay',
        payment_provider: 'epay',
        status: 'success',
        create_time: 1700000000,
        complete_time: 1700000060,
      },
    ]

    vi.spyOn(api, 'get').mockImplementation(async (url) => {
      if (typeof url === 'string' && url.startsWith('/api/user/topup/self')) {
        return {
          data: {
            success: true,
            data: {
              total: 1,
              items: [
                {
                  id: 1,
                  user_id: 7,
                  amount: 10,
                  money: 70,
                  trade_no: 'TOPUP-001',
                  payment_method: 'wxpay',
                  create_time: 1700000000,
                  status: 'success',
                },
              ],
            },
          },
        }
      }
      if (url === '/api/subscription/self/orders') {
        return { data: { success: true, data: subOrders } }
      }
      return { data: { success: true, data: null } }
    })

    render(
      <QueryClientProvider client={queryClient}>
        <BillingHistoryDialog open onOpenChange={vi.fn()} />
      </QueryClientProvider>
    )

    expect(await screen.findByText('TOPUP-001')).toBeVisible()

    await user.click(screen.getByRole('tab', { name: 'Subscription Orders' }))
    expect(await screen.findByText('SUBUSR7NO9988')).toBeVisible()
    expect(screen.getByText('Team 10 Seats Pro')).toBeVisible()
    expect(screen.getByText('Team: Core Engineering')).toBeVisible()
    expect(screen.getByText('Team · 10 seats')).toBeVisible()
    expect(screen.getByText('¥198.00')).toBeVisible()
  })

  it('shows payment return status banner on /wallet?pay=success and refreshes balance', async () => {
    const user = userEvent.setup()
    let balanceCalls = 0
    vi.spyOn(api, 'get').mockImplementation(async (url) => {
      if (url === '/api/user/self') {
        balanceCalls += 1
        return {
          data: {
            success: true,
            data: {
              id: 7,
              username: 'buyer',
              quota: balanceCalls * 10 * quotaPerUnit,
              used_quota: 0,
              request_count: 5,
              aff_quota: 0,
              aff_history_quota: 0,
              aff_count: 0,
              group: 'default',
            },
          },
        }
      }
      if (url === '/api/user/topup/info') {
        return {
          data: {
            success: true,
            data: {
              enable_online_topup: true,
              enable_stripe_topup: false,
              pay_methods: [],
              min_topup: 1,
              stripe_min_topup: 1,
              amount_options: [],
              discount: {},
            },
          },
        }
      }
      if (url === '/api/subscription/plans') {
        return { data: { success: true, data: [] } }
      }
      if (url === '/api/subscription/self') {
        return {
          data: {
            success: true,
            data: {
              billing_preference: 'subscription_first',
              subscriptions: [],
              all_subscriptions: [],
            },
          },
        }
      }
      if (url === '/api/user/aff') {
        return { data: { success: true, data: 'aff123' } }
      }
      if (url === '/api/status') {
        return { data: { success: true, data: { price: 7 } } }
      }
      return { data: { success: true, data: null } }
    })

    const onClearPayStatus = vi.fn()
    render(
      <QueryClientProvider client={queryClient}>
        <Wallet payStatus='success' onClearPayStatus={onClearPayStatus} />
      </QueryClientProvider>
    )

    const banner = await screen.findByTestId('wallet-pay-banner')
    expect(within(banner).getByText('Payment completed')).toBeVisible()

    await user.click(
      within(banner).getByRole('button', { name: 'Refresh status' })
    )
    await waitFor(() => expect(balanceCalls).toBeGreaterThanOrEqual(2))

    await user.click(within(banner).getByRole('button', { name: 'Dismiss' }))
    expect(onClearPayStatus).toHaveBeenCalledOnce()
  })

  it('renders unified Wallet page with Balance Recharge at top and 3-column Subscription Plans with Recommended and Chinese discount badges below', async () => {
    i18next.addResourceBundle('en', 'translation', en.translation, true, true)
    i18next.addResourceBundle('zh', 'translation', zh.translation, true, true)
    await act(() => i18next.changeLanguage('zh'))

    const threePersonalPlans: PlanRecord[] = [
      {
        plan: {
          ...personalPlan.plan,
          id: 101,
          title: '轻量',
          subtitle: '',
          price_amount: 98,
          weekly_amount: 28 * quotaPerUnit,
          total_amount: 112 * quotaPerUnit, // ¥98 / ¥112 = 8.8 折
        },
      },
      {
        plan: {
          ...personalPlan.plan,
          id: 102,
          title: '标准',
          subtitle: '',
          price_amount: 198,
          weekly_amount: 59.5 * quotaPerUnit,
          total_amount: 238 * quotaPerUnit, // ¥198 / ¥238 = 8.3 折
        },
      },
      {
        plan: {
          ...personalPlan.plan,
          id: 103,
          title: '进阶',
          subtitle: '',
          price_amount: 398,
          weekly_amount: 124.25 * quotaPerUnit,
          total_amount: 497 * quotaPerUnit, // ¥398 / ¥497 = 8.0 折
        },
      },
    ]

    useSystemConfigStore.getState().setConfig({
      currency: {
        ...DEFAULT_CURRENCY_CONFIG,
        quotaDisplayType: 'CNY',
        usdExchangeRate: 1,
        quotaPerUnit,
      },
    })

    vi.spyOn(api, 'get').mockImplementation(async (url) => {
      if (url === '/api/user/self') {
        return {
          data: {
            success: true,
            data: {
              id: 7,
              username: 'buyer',
              quota: 15 * quotaPerUnit,
              used_quota: 0,
              request_count: 2,
              aff_quota: 0,
              aff_history_quota: 0,
              aff_count: 0,
              group: 'default',
            },
          },
        }
      }
      if (url === '/api/user/topup/info') {
        return {
          data: {
            success: true,
            data: {
              enable_online_topup: true,
              enable_stripe_topup: false,
              pay_methods: [
                { name: '微信支付', type: 'wxpay' },
                { name: '支付宝', type: 'alipay' },
              ],
              min_topup: 1,
              stripe_min_topup: 1,
              amount_options: [50, 100, 200, 500, 1000],
              discount: {},
            },
          },
        }
      }
      if (url === '/api/subscription/plans') {
        return { data: { success: true, data: threePersonalPlans } }
      }
      if (url === '/api/subscription/self') {
        return {
          data: {
            success: true,
            data: {
              billing_preference: 'subscription_first',
              subscriptions: [],
              all_subscriptions: [],
            },
          },
        }
      }
      if (url === '/api/status') {
        return {
          data: {
            success: true,
            data: {
              price: 1,
              quota_display_type: 'CNY',
              usd_exchange_rate: 1,
              quota_per_unit: quotaPerUnit,
            },
          },
        }
      }
      return { data: { success: true, data: null } }
    })

    render(
      <QueryClientProvider client={queryClient}>
        <Wallet />
      </QueryClientProvider>
    )

    // Both sections visible simultaneously on the same page
    const rechargeSection = await screen.findByTestId('wallet-recharge-section')
    const subSection = await screen.findByTestId('wallet-subscriptions-section')
    expect(rechargeSection).toBeVisible()
    expect(subSection).toBeVisible()
    const walletContent = rechargeSection.closest('[data-slot="wallet-content"]')
    expect(walletContent).not.toBeNull()
    expect(walletContent).toHaveClass('max-w-7xl')

    // Recharge presets 50 / 100 / 200 / 500 / 1,000 & green Confirm payment button
    for (const amount of ['50', '100', '200', '500', '1,000']) {
      expect(
        within(rechargeSection).getByRole('button', { name: amount })
      ).toBeVisible()
    }
    expect(within(rechargeSection).getByTestId('wallet-confirm-pay')).toBeVisible()
    expect(
      within(rechargeSection).getByRole('button', { name: /微信支付/ })
    ).toHaveClass('w-full', 'min-w-0')

    // 3-column plan cards with Recommended badge & Chinese fold discount badges
    expect(await within(subSection).findByText('轻量')).toBeVisible()
    expect(within(subSection).getByText('标准')).toBeVisible()
    expect(within(subSection).getByText('进阶')).toBeVisible()
    expect(within(subSection).getByText('推荐')).toBeVisible()
    expect(within(subSection).getByText('满额约 8.8 折')).toBeVisible()
    expect(within(subSection).getByText('满额约 8.3 折')).toBeVisible()
    expect(within(subSection).getByText('满额约 8.0 折')).toBeVisible()
    expect(
      within(subSection).getAllByRole('button', { name: '立即开通' })
    ).toHaveLength(3)
  })
})
