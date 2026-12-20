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
  createMemoryHistory,
  createRootRoute,
  createRouter,
  RouterProvider,
} from '@tanstack/react-router'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, afterEach, describe, expect, it, vi } from 'vitest'

import { api } from '@/lib/api'
import { useAuthStore } from '@/stores/auth-store'
import {
  useSystemConfigStore,
  DEFAULT_CURRENCY_CONFIG,
} from '@/stores/system-config-store'

import { SupplierOverview } from '..'
import type { TeamMember } from '../api'

let client: QueryClient
const alice: TeamMember = {
  id: 3,
  username: 'alice',
  display_name: 'Alice',
  status: 1,
  quota: 500000,
  used_quota: 100,
  request_count: 1,
  period_quota: 100,
  period_requests: 1,
  prompt_tokens: 80,
  completion_tokens: 20,
  last_request_at: 0,
}
const bob: TeamMember = {
  ...alice,
  id: 4,
  username: 'bob',
  display_name: 'Bob',
  period_quota: 300,
}
let members: TeamMember[]
beforeEach(() => {
  client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  members = [alice, bob]
  window.localStorage.clear()
  useAuthStore.getState().auth.setUser({ id: 1, username: 'admin', role: 100 })
  vi.spyOn(api, 'get').mockImplementation(async (url) => {
    if (url === '/api/verify/methods') {
      return {
        data: {
          success: true,
          data: {
            scope: 'admin.user.manage',
            methods: [{ method: '2fa', available: true }],
            oauth_providers: [],
            password_encryption_enabled: false,
          },
        },
      }
    }
    return url === '/api/team/workspaces'
      ? { data: { success: true, data: { teams: [] } } }
      : {
          data: {
            success: true,
            data: {
              members,
              totals: {
                quota: 400,
                requests: 2,
                prompt_tokens: 160,
                completion_tokens: 40,
              },
              start_timestamp: 1,
              end_timestamp: 2,
              quota_per_unit: 500000,
            },
          },
        }
  })
})
afterEach(() => {
  vi.restoreAllMocks()
  useSystemConfigStore.setState(useSystemConfigStore.getInitialState(), true)
  client.clear()
  useAuthStore.setState(useAuthStore.getInitialState(), true)
  window.localStorage.clear()
})
async function renderTeam() {
  const router = createRouter({
    routeTree: createRootRoute({ component: SupplierOverview }),
    history: createMemoryHistory({ initialEntries: ['/'] }),
  })
  await router.load()
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  )
  await screen.findByRole('link', { name: 'Manage users' })
}
describe('team allowance workflow', () => {
  it.each([
    { status: 1, label: 'Pause', action: 'disable' },
    { status: 2, label: 'Resume', action: 'enable' },
  ])('binds $label to the selected member and action', async (entry) => {
    members = [{ ...alice, status: entry.status }]
    const user = userEvent.setup()
    const post = vi.spyOn(api, 'post').mockImplementation(async (url) => {
      if (url === '/api/verify') {
        return {
          data: {
            success: true,
            data: {
              proof_token: 'team-proof',
              scope: 'admin.user.manage',
              method: '2fa',
              expires_at: Math.floor(Date.now() / 1000) + 60,
            },
          },
        }
      }
      if (url === '/api/user/manage') return { data: { success: true } }
      throw new Error(`Unexpected POST ${url}`)
    })
    await renderTeam()
    await user.click(await screen.findByRole('button', { name: entry.label }))
    const code = await screen.findByLabelText(
      'Authenticator code or backup code'
    )
    expect(post).not.toHaveBeenCalled()
    await user.type(code, '123456')
    await user.click(screen.getByRole('button', { name: 'Verify' }))
    await waitFor(() => expect(post).toHaveBeenCalledTimes(2))
    expect(post).toHaveBeenNthCalledWith(
      1,
      '/api/verify',
      expect.objectContaining({
        scope: 'admin.user.manage',
        context: { user_id: alice.id, action: entry.action },
      }),
      expect.anything()
    )
    expect(post).toHaveBeenNthCalledWith(
      2,
      '/api/user/manage',
      { id: alice.id, action: entry.action },
      expect.objectContaining({
        headers: { 'X-Security-Proof': 'team-proof' },
        singleUseAuthorization: true,
      })
    )
  })
  it('cancels a status change without changing the user or refreshing usage', async () => {
    members = [alice]
    const post = vi
      .spyOn(api, 'post')
      .mockResolvedValue({ data: { success: true } })
    const invalidate = vi.spyOn(client, 'invalidateQueries')
    const user = userEvent.setup()
    await renderTeam()
    const pause = await screen.findByRole('button', { name: 'Pause' })
    await user.click(pause)
    await screen.findByLabelText('Authenticator code or backup code')
    await user.keyboard('{Escape}')
    await waitFor(() => expect(pause).toBeEnabled())
    expect(post).not.toHaveBeenCalled()
    expect(invalidate).not.toHaveBeenCalled()
  })
  it('sorts members by usage and opens the native allowance dialog from the page', async () => {
    useSystemConfigStore.getState().setConfig({
      currency: {
        ...DEFAULT_CURRENCY_CONFIG,
        quotaDisplayType: 'CNY',
        usdExchangeRate: 7,
      },
    })
    const user = userEvent.setup()
    const post = vi
      .spyOn(api, 'post')
      .mockResolvedValue({ data: { success: true } })
    await renderTeam()
    await screen.findByText('Alice')
    const rows = screen.getAllByRole('row')
    expect(within(rows[1]).getByText('Bob')).toBeVisible()
    await user.type(
      screen.getByRole('textbox', { name: 'Search members' }),
      'alice'
    )
    expect(screen.queryByText('Bob')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Add allowance' }))
    const dialog = await screen.findByRole('dialog', {
      name: 'Add allowance · Alice',
    })
    const amount = within(dialog).getByRole('spinbutton', {
      name: 'Amount (CNY)',
    })
    await user.clear(amount)
    await user.type(amount, '0')
    expect(
      within(dialog).getByRole('button', { name: 'Add allowance' })
    ).toBeDisabled()
    await user.clear(amount)
    await user.type(amount, '14')
    await user.click(
      within(dialog).getByRole('button', { name: 'Add allowance' })
    )
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith('/api/user/manage', {
        id: 3,
        action: 'add_quota',
        mode: 'add',
        value: 1000000,
      })
    )
    await waitFor(() =>
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    )
  })
  it('shows a failed request without presenting an empty team or enabling provisioning', async () => {
    vi.mocked(api.get).mockRejectedValue(new Error('usage unavailable'))
    await renderTeam()
    expect(await screen.findByText('usage unavailable')).toBeVisible()
    expect(screen.queryByText('No members to display')).not.toBeInTheDocument()
  })
  it('keeps mutation actions disabled for a read-only team administrator', async () => {
    useAuthStore.getState().auth.setUser({
      id: 2,
      username: 'reader',
      role: 10,
      permissions: {
        admin_permissions: { team: { read: true, write: false } },
      },
    })
    await renderTeam()
    await screen.findByText('Alice')
    for (const action of screen.getAllByRole('button', {
      name: /^(Add allowance|Pause)$/,
    })) {
      expect(action).toBeDisabled()
    }
  })
  it('renders an explicit empty state when the member search has no results', async () => {
    const user = userEvent.setup()
    await renderTeam()
    await screen.findByText('Alice')
    await user.type(
      screen.getByRole('textbox', { name: 'Search members' }),
      'missing'
    )
    expect(await screen.findByText('No members to display')).toBeVisible()
  })

  it('displays workspace team seat usage and subscription weekly/monthly progress on /supplier', async () => {
    const nowSec = Math.floor(Date.now() / 1000)
    vi.spyOn(api, 'get').mockImplementation(async (url) => {
      if (url === '/api/team/workspaces') {
        return {
          data: {
            success: true,
            data: {
              teams: [
                {
                  team: {
                    id: 12,
                    name: 'Platform Team',
                    owner_user_id: 1,
                    seat_limit: 10,
                    seat_used: 3,
                  },
                  pool_balance_usd: 25,
                  subscriptions: [
                    {
                      subscription: {
                        id: 88,
                        user_id: 1,
                        plan_id: 22,
                        status: 'active',
                        start_time: nowSec - 86400,
                        end_time: nowSec + 20 * 86400,
                        amount_total: 200 * 500000,
                        amount_used: 50 * 500000,
                        weekly_amount: 50 * 500000,
                        weekly_used: 10 * 500000,
                        weekly_reset_at: nowSec + 5 * 86400,
                      },
                    },
                  ],
                  members: [
                    {
                      user_id: 1,
                      username: 'admin',
                      display_name: 'Admin Owner',
                      status: 1,
                      is_owner: true,
                      balance_usd: 25,
                      allowance_usd: 25,
                      used_usd: 10,
                      prompt_tokens: 100,
                      completion_tokens: 50,
                      requests: 4,
                      masked_key: 'sk-***1',
                      weekly_limit_usd: -1,
                      weekly_used_usd: 10,
                    },
                  ],
                },
              ],
            },
          },
        }
      }
      if (url === '/api/verify/methods') {
        return {
          data: {
            success: true,
            data: {
              scope: 'admin.user.manage',
              methods: [{ method: '2fa', available: true }],
              oauth_providers: [],
              password_encryption_enabled: false,
            },
          },
        }
      }
      return {
        data: {
          success: true,
          data: {
            members,
            totals: {
              quota: 400,
              requests: 2,
              prompt_tokens: 160,
              completion_tokens: 40,
            },
            start_timestamp: 1,
            end_timestamp: 2,
            quota_per_unit: 500000,
          },
        },
      }
    })

    await renderTeam()
    expect(await screen.findByText('Platform Team')).toBeVisible()
    expect(screen.getByText('3 / 10 seats used')).toBeVisible()
    expect(screen.getByText('Team subscription')).toBeVisible()
    expect(screen.getByText('Available now: $40')).toBeVisible()
  })
})
