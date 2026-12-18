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
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { api } from '@/lib/api'
import { useAuthStore } from '@/stores/auth-store'
import {
  DEFAULT_CURRENCY_CONFIG,
  useSystemConfigStore,
} from '@/stores/system-config-store'

import type { WorkspaceTeam } from '../api'
import { MyTeam } from '../my-team'

let client: QueryClient
let data: WorkspaceTeam | null

beforeEach(() => {
  client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  useAuthStore.getState().auth.setUser({ id: 3, username: 'owner', role: 1 })
  data = {
    team: { id: 1, name: 'Design studio', owner_user_id: 3 },
    pool_balance_usd: 10,
    members: [
      {
        user_id: 3,
        username: 'owner',
        display_name: 'Owner',
        is_owner: true,
        status: 1,
        balance_usd: 10,
        allowance_usd: 10,
        used_usd: 1,
        requests: 1,
        prompt_tokens: 10,
        completion_tokens: 5,
        masked_key: 'sk-***own',
      },
      {
        user_id: 4,
        username: 'alice',
        display_name: 'Alice',
        is_owner: false,
        status: 1,
        balance_usd: 2,
        allowance_usd: 2,
        used_usd: 0.5,
        requests: 2,
        prompt_tokens: 20,
        completion_tokens: 10,
        masked_key: 'sk-***mem',
      },
    ],
  }
  vi.spyOn(api, 'get').mockImplementation(async (url) => {
    if (url === '/api/workspace/team/invite') {
      return {
        data: {
          success: true,
          data: { code: null, expires_at: 0, has_legacy_hash: false },
        },
      }
    }
    return { data: { success: true, data } }
  })
})

afterEach(() => {
  useSystemConfigStore.setState(useSystemConfigStore.getInitialState(), true)
  client.clear()
  useAuthStore.setState(useAuthStore.getInitialState(), true)
})

async function renderTeam() {
  const router = createRouter({
    routeTree: createRootRoute({ component: MyTeam }),
    history: createMemoryHistory({ initialEntries: ['/'] }),
  })
  await router.load()
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  )
}

describe('self-service teams', () => {
  it('shows create and join choices when the account has no team', async () => {
    data = null
    const user = userEvent.setup()
    const post = vi
      .spyOn(api, 'post')
      .mockResolvedValue({ data: { success: true } })
    await renderTeam()
    await user.click(await screen.findByRole('button', { name: 'Create team' }))
    const dialog = await screen.findByRole('dialog', { name: 'Create team' })
    await user.type(within(dialog).getByLabelText('Team name'), 'My studio')
    await user.click(
      within(dialog).getByRole('button', { name: 'Create team' })
    )
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith('/api/workspace/team', {
        name: 'My studio',
      })
    )
  })

  it('joins using a supplied invitation code', async () => {
    data = null
    const user = userEvent.setup()
    const post = vi
      .spyOn(api, 'post')
      .mockResolvedValue({ data: { success: true } })
    await renderTeam()
    await user.click(await screen.findByRole('button', { name: 'Join team' }))
    const dialog = await screen.findByRole('dialog', { name: 'Join team' })
    await user.type(
      within(dialog).getByLabelText('Invitation code'),
      'test-invite'
    )
    await user.click(within(dialog).getByRole('button', { name: 'Join team' }))
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith('/api/workspace/team/join', {
        code: 'test-invite',
      })
    )
  })

  it('lets the owner set remaining allowance and pauses via member action menu', async () => {
    const user = userEvent.setup()
    useSystemConfigStore.getState().setConfig({
      currency: {
        ...DEFAULT_CURRENCY_CONFIG,
        quotaDisplayType: 'CNY',
        usdExchangeRate: 7,
      },
    })
    const patch = vi
      .spyOn(api, 'patch')
      .mockResolvedValue({ data: { success: true } })
    await renderTeam()
    await screen.findByText('Alice')

    await user.click(screen.getByTestId('member-actions-4'))
    await user.click(
      await screen.findByRole('menuitem', { name: 'Set allowance' })
    )
    const dialog = await screen.findByRole('dialog', { name: 'Set allowance' })
    const amount = within(dialog).getByLabelText('Remaining allowance (CNY)')
    expect(amount).toHaveValue(14)
    await user.clear(amount)
    await user.type(amount, '36.75')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(patch).toHaveBeenCalledWith('/api/workspace/team/members/4', {
        allowance_usd: 5.25,
      })
    )
    await waitFor(() =>
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    )

    await user.click(screen.getByTestId('member-actions-4'))
    await user.click(await screen.findByRole('menuitem', { name: 'Pause' }))
    await waitFor(() =>
      expect(patch).toHaveBeenCalledWith('/api/workspace/team/members/4', {
        status: 2,
      })
    )
  })

  it('shows team quota, team quick setup, and member rows to members without owner controls', async () => {
    const user = userEvent.setup()
    useAuthStore.getState().auth.setUser({ id: 4, username: 'alice', role: 1 })
    await renderTeam()
    await screen.findByText('Alice')
    expect(screen.getByTestId('team-quota-card')).toBeVisible()
    expect(screen.getByTestId('team-quick-setup')).toBeVisible()
    expect(screen.getByTestId('team-weekly-available')).toHaveTextContent('$10')
    expect(screen.queryByTestId('member-actions-4')).not.toBeInTheDocument()
    expect(screen.getAllByRole('row')).toHaveLength(3)

    // Team usage sub-tab shows shared balance and usage by member
    await user.click(screen.getByRole('tab', { name: 'Team usage' }))
    expect(screen.getByText('Shared balance')).toBeVisible()
    expect(screen.getByText('Team spending')).toBeVisible()
    expect(screen.getByText('Usage by member')).toBeVisible()
    expect(screen.getByText('$1.5')).toBeVisible()
  })

  it('allows repeat viewing of a member key from action menu and clears it when dialog closes', async () => {
    const user = userEvent.setup()
    const post = vi.spyOn(api, 'post').mockResolvedValue({
      data: { success: true, data: { api_key: 'sk-member-secret' } },
    })
    await renderTeam()
    await screen.findByText('Alice')
    await user.click(screen.getByTestId('member-actions-4'))
    await user.click(await screen.findByRole('menuitem', { name: 'API key' }))
    await user.click(screen.getByRole('button', { name: 'Show key' }))
    await waitFor(() =>
      expect(
        screen.getByLabelText('Member API key', { selector: 'input' })
      ).toHaveValue('sk-member-secret')
    )
    await user.keyboard('{Escape}')
    await waitFor(() =>
      expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    )
    await user.click(screen.getByTestId('member-actions-4'))
    await user.click(await screen.findByRole('menuitem', { name: 'API key' }))
    expect(
      screen.getByLabelText('Member API key', { selector: 'input' })
    ).toHaveAttribute('type', 'password')
    await user.click(screen.getByRole('button', { name: 'Show key' }))
    await waitFor(() =>
      expect(
        screen.getByLabelText('Member API key', { selector: 'input' })
      ).toHaveValue('sk-member-secret')
    )
    expect(post).toHaveBeenCalledWith(
      '/api/workspace/team/members/4/key/reveal'
    )
  })

  it('shows failed team loading instead of offering creation on an uncertain membership', async () => {
    vi.mocked(api.get).mockRejectedValue(new Error('offline'))
    await renderTeam()
    expect(await screen.findByRole('button', { name: 'Retry' })).toBeVisible()
    expect(
      screen.queryByRole('button', { name: 'Create team' })
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole('link', { name: 'Buy team plan' })
    ).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Join team' })
    ).not.toBeInTheDocument()
  })

  it('links to /wallet?tab=subscription&scope=team when account has no team and surfaces 409 TEAM_SEATS_FULL on join', async () => {
    data = null
    const user = userEvent.setup()
    vi.spyOn(api, 'post').mockRejectedValue({
      response: {
        status: 409,
        data: { success: false, code: 'TEAM_SEATS_FULL' },
      },
    })
    await renderTeam()

    const buyLink = await screen.findByRole('link', { name: 'Buy team plan' })
    expect(buyLink).toHaveAttribute(
      'href',
      '/wallet?tab=subscription&scope=team'
    )

    await user.click(screen.getByRole('button', { name: 'Join team' }))
    const dialog = await screen.findByRole('dialog', { name: 'Join team' })
    await user.type(
      within(dialog).getByLabelText('Invitation code'),
      'full-team-invite-code'
    )
    await user.click(within(dialog).getByRole('button', { name: 'Join team' }))

    expect(await within(dialog).findByRole('alert')).toHaveTextContent(
      'This team has reached its seat limit. Ask the team owner to free a seat or upgrade the team plan.'
    )
  })

  it('displays persistent invite code for owner without auto-rotating and confirms before rotation', async () => {
    const user = userEvent.setup()
    const getSpy = vi.spyOn(api, 'get').mockImplementation(async (url) => {
      if (url === '/api/workspace/team/invite') {
        return {
          data: {
            success: true,
            data: {
              code: 'INVITE-PERSIST-001',
              expires_at: 1800000000,
              has_legacy_hash: false,
            },
          },
        }
      }
      return { data: { success: true, data } }
    })
    const postSpy = vi.spyOn(api, 'post').mockResolvedValue({
      data: {
        success: true,
        data: { code: 'INVITE-ROTATED-002', expires_at: 1800604800 },
      },
    })

    await renderTeam()
    expect(
      await screen.findByTestId('persistent-invite-code')
    ).toHaveTextContent('INVITE-PERSIST-001')
    expect(getSpy).toHaveBeenCalledWith('/api/workspace/team/invite')
    expect(postSpy).not.toHaveBeenCalled()

    await user.click(
      screen.getByRole('button', { name: 'Regenerate invitation code' })
    )
    const confirmDialog = await screen.findByRole('alertdialog', {
      name: 'Regenerate invitation code?',
    })
    expect(postSpy).not.toHaveBeenCalled()

    await user.click(
      within(confirmDialog).getByRole('button', {
        name: 'Regenerate invitation code',
      })
    )
    await waitFor(() =>
      expect(postSpy).toHaveBeenCalledWith('/api/workspace/team/invites')
    )
    expect(
      await screen.findByTestId('persistent-invite-code')
    ).toHaveTextContent('INVITE-ROTATED-002')
  })

  it('prompts legacy-hash regeneration notice when invite only has a legacy hash', async () => {
    vi.spyOn(api, 'get').mockImplementation(async (url) => {
      if (url === '/api/workspace/team/invite') {
        return {
          data: {
            success: true,
            data: {
              code: null,
              expires_at: 1800000000,
              has_legacy_hash: true,
            },
          },
        }
      }
      return { data: { success: true, data } }
    })
    await renderTeam()
    expect(
      await screen.findByText(
        /An active legacy invitation exists, but its code cannot be displayed/
      )
    ).toBeVisible()
  })

  it('lets owner configure weekly_limit_usd (custom CNY, 0 pause, -1 unlimited) and remove a member', async () => {
    const user = userEvent.setup()
    useSystemConfigStore.getState().setConfig({
      currency: {
        ...DEFAULT_CURRENCY_CONFIG,
        quotaDisplayType: 'CNY',
        usdExchangeRate: 7,
      },
    })
    if (data?.team) {
      data.team.seat_limit = 5
      data.team.seat_used = 2
      data.members = data.members.map((m) =>
        m.is_owner
          ? { ...m, weekly_limit_usd: -1, weekly_used_usd: 1 }
          : { ...m, weekly_limit_usd: 0, weekly_used_usd: 0 }
      )
    }

    const patchSpy = vi
      .spyOn(api, 'patch')
      .mockResolvedValue({ data: { success: true } })
    const deleteSpy = vi
      .spyOn(api, 'delete')
      .mockResolvedValue({ data: { success: true } })

    await renderTeam()
    expect(await screen.findByText('2 / 5 seats used')).toBeVisible()
    expect(screen.getByText('Follows team quota')).toBeVisible()

    // Set positive weekly limit in CNY -> USD
    await user.click(screen.getByTestId('member-actions-4'))
    await user.click(
      await screen.findByRole('menuitem', { name: 'Set weekly limit' })
    )
    let dialog = await screen.findByRole('dialog', { name: 'Set weekly limit' })
    const weeklyInput = within(dialog).getByLabelText('Weekly team limit (CNY)')
    await user.clear(weeklyInput)
    await user.type(weeklyInput, '140')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(patchSpy).toHaveBeenCalledWith('/api/workspace/team/members/4', {
        weekly_limit_usd: 20,
      })
    )

    // Set 0 (pause team funding)
    await user.click(screen.getByTestId('member-actions-4'))
    await user.click(
      await screen.findByRole('menuitem', { name: 'Set weekly limit' })
    )
    dialog = await screen.findByRole('dialog', { name: 'Set weekly limit' })
    await user.click(
      within(dialog).getByRole('button', { name: 'Pause team quota (0)' })
    )
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(patchSpy).toHaveBeenCalledWith('/api/workspace/team/members/4', {
        weekly_limit_usd: 0,
      })
    )

    // Set unlimited (-1)
    await user.click(screen.getByTestId('member-actions-4'))
    await user.click(
      await screen.findByRole('menuitem', { name: 'Set weekly limit' })
    )
    dialog = await screen.findByRole('dialog', { name: 'Set weekly limit' })
    await user.click(
      within(dialog).getByRole('checkbox', {
        name: 'No separate limit (follow team quota)',
      })
    )
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))
    await waitFor(() =>
      expect(patchSpy).toHaveBeenCalledWith('/api/workspace/team/members/4', {
        weekly_limit_usd: -1,
      })
    )

    // Remove member freeing seat
    await user.click(screen.getByTestId('member-actions-4'))
    await user.click(await screen.findByRole('menuitem', { name: 'Remove' }))
    const confirmRemove = await screen.findByRole('alertdialog', {
      name: 'Remove team member?',
    })
    await user.click(
      within(confirmRemove).getByRole('button', { name: 'Remove member' })
    )
    await waitFor(() =>
      expect(deleteSpy).toHaveBeenCalledWith('/api/workspace/team/members/4')
    )
  })

  it('lets an ordinary member leave the team and copy/reveal their own team setup command', async () => {
    const user = userEvent.setup()
    useAuthStore.getState().auth.setUser({ id: 4, username: 'alice', role: 1 })
    if (data?.team) {
      data.team.seat_limit = 10
      data.team.seat_used = 2
    }
    const getSpy = vi.spyOn(api, 'get')
    const postSpy = vi.spyOn(api, 'post').mockImplementation(async (url) => {
      if (url === '/api/workspace/key/reveal') {
        return {
          data: {
            success: true,
            data: { api_key: 'sk-alice-team-key-1234567890' },
          },
        }
      }
      return { data: { success: true } }
    })

    await renderTeam()
    expect(await screen.findByText('2 / 10 seats used')).toBeVisible()
    expect(screen.queryByTestId('team-invite-card')).not.toBeInTheDocument()
    expect(getSpy).not.toHaveBeenCalledWith('/api/workspace/team/invite')
    expect(screen.getByTestId('setup-team-name')).toHaveTextContent(
      'Team · Design studio'
    )

    // Reveal and hide member's own team key inside Team Quick Setup
    await user.click(screen.getByTestId('setup-reveal'))
    await waitFor(() =>
      expect(screen.getByTestId('setup-command')).toHaveTextContent(
        'sk-alice-team-key-1234567890'
      )
    )
    await user.click(screen.getByTestId('setup-reveal'))
    expect(screen.getByTestId('setup-command')).not.toHaveTextContent(
      'sk-alice-team-key-1234567890'
    )

    // Leave team
    await user.click(screen.getByRole('button', { name: 'Leave team' }))
    const confirmLeave = await screen.findByRole('alertdialog', {
      name: 'Leave team?',
    })
    await user.click(
      within(confirmLeave).getByRole('button', { name: 'Leave team' })
    )
    await waitFor(() =>
      expect(postSpy).toHaveBeenCalledWith('/api/workspace/team/leave')
    )
  })
})
