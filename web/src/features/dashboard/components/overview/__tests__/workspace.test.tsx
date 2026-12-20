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
import { act, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import i18next from 'i18next'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import type { WorkspaceInfo } from '@/features/workspace/api'
import { api } from '@/lib/api'
import { useAuthStore } from '@/stores/auth-store'
import { useSystemConfigStore } from '@/stores/system-config-store'

import { buildSetupCommand } from '../setup-command'
import { WorkspaceOverview } from '../workspace-overview'

let client: QueryClient
let data: WorkspaceInfo
let affCode = 'NFQ3YFCMAG2T'

beforeEach(() => {
  client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  useAuthStore.getState().auth.setUser({ id: 3, username: 'alice', role: 1 })
  useSystemConfigStore.setState(useSystemConfigStore.getInitialState(), true)
  affCode = 'NFQ3YFCMAG2T'
  data = {
    mode: 'personal',
    balance_usd: 12.5,
    paygo_balance_usd: 12.5,
    used_usd: 1.25,
    prompt_tokens: 1200,
    completion_tokens: 34,
    requests: 5,
    team: null,
    api_key: { id: 3, masked_key: 'sk-****abc', status: 1 },
  }
  vi.spyOn(api, 'get').mockImplementation(async (url) => {
    if (url === '/api/workspace') return { data: { success: true, data } }
    if (url === '/api/user/aff') {
      return { data: { success: true, data: affCode } }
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
    if (url === '/api/data/self') {
      return {
        data: {
          success: true,
          data: [
            {
              created_at: Math.floor(Date.now() / 1000) - 60,
              count: 2,
              token_used: 500,
              quota: 250000,
            },
          ],
        },
      }
    }
    if (url === '/api/pricing') {
      return {
        data: {
          success: true,
          data: [],
          group_ratio: {},
          usable_group: {},
        },
      }
    }
    if (
      url === '/api/perf-metrics/summary' ||
      url.startsWith('/api/perf-metrics')
    ) {
      return { data: { success: true, data: [] } }
    }
    throw new Error(`Unexpected request: ${url}`)
  })
})

afterEach(async () => {
  client.clear()
  useAuthStore.setState(useAuthStore.getInitialState(), true)
  useSystemConfigStore.setState(useSystemConfigStore.getInitialState(), true)
  for (const language of ['zhCN', 'zhTW', 'fr', 'ja', 'ru', 'vi']) {
    i18next.removeResourceBundle(language, 'translation')
  }
  await i18next.changeLanguage('en')
})

async function renderWorkspace() {
  const router = createRouter({
    routeTree: createRootRoute({ component: WorkspaceOverview }),
    history: createMemoryHistory({ initialEntries: ['/'] }),
  })
  await router.load()
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  )
  await screen.findByTestId('workbench-tokens')
}

describe('RealYu workspace overview 4-row layout', () => {
  it('renders 4 summary cards, personal plan, invitation code, quick setup, usage trend, and availability card', async () => {
    const user = userEvent.setup()
    await renderWorkspace()

    // Row 1: 4 summary cards + Today | Cumulative toggle
    expect(screen.getByTestId('workbench-weekly-available')).toHaveTextContent(
      '$0'
    )
    expect(screen.getByTestId('workbench-paygo-balance')).toHaveTextContent(
      '$12.5'
    )
    expect(screen.getByTestId('workbench-actual-spending')).toHaveTextContent(
      '$1.25'
    )
    expect(screen.getByTestId('workbench-requests')).toHaveTextContent('5')
    expect(screen.getByTestId('workbench-tokens')).toHaveTextContent('1,234')

    await user.click(screen.getByRole('button', { name: 'Today' }))
    expect(screen.getByTestId('workbench-requests')).toHaveTextContent('2')
    expect(screen.getByTestId('workbench-actual-spending')).toHaveTextContent(
      '$0.5'
    )

    // Row 2: Personal plan + Personal invitation code
    expect(screen.getByTestId('entitlements-empty')).toHaveTextContent(
      'No active subscription'
    )
    expect(
      screen.getByText('Balance can be used directly for subscriptions')
    ).toBeVisible()
    expect(
      await screen.findByTestId('personal-invite-code')
    ).toHaveTextContent('NFQ3YFCMAG2T')

    // Row 3 & Row 4: Quick setup, Usage trend, Model availability
    expect(screen.getByTestId('dashboard-setup')).toBeVisible()
    expect(screen.getByTestId('usage-analytics')).toBeVisible()
    expect(screen.getByTestId('workspace-availability-section')).toBeVisible()
  })

  it('shows RMB balance, spending, and Chinese compact token units (79.89亿) without USD labels', async () => {
    const user = userEvent.setup()
    const resource = await import('@/i18n/locales/zh.json')
    i18next.addResourceBundle('zhCN', 'translation', resource.translation)
    await i18next.changeLanguage('zhCN')
    const currency = useSystemConfigStore.getState().config.currency
    useSystemConfigStore.getState().setConfig({
      currency: { ...currency, quotaDisplayType: 'CNY', usdExchangeRate: 7 },
    })
    data.prompt_tokens = 7_989_000_000
    data.completion_tokens = 0
    await renderWorkspace()

    expect(screen.getByText('个人额度')).toBeVisible()
    expect(screen.getByText('本周套餐可用')).toBeVisible()
    expect(screen.getByText('按量余额')).toBeVisible()
    expect(screen.getByTestId('workbench-paygo-balance')).toHaveTextContent(
      '¥87.5'
    )
    expect(screen.getByTestId('workbench-actual-spending')).toHaveTextContent(
      '¥1.25'
    )
    expect(screen.getByTestId('workbench-tokens')).toHaveTextContent('79.89亿')
    await user.click(screen.getByRole('button', { name: '今日' }))
    expect(screen.getByTestId('workbench-actual-spending')).toHaveTextContent(
      '¥0.5'
    )
    expect(screen.queryByText(/美元|\(USD\)/)).not.toBeInTheDocument()
  })

  it.each(['en', 'zh', 'zh-TW', 'fr', 'ja', 'ru', 'vi'])(
    'keeps legacy account labels currency-neutral in %s',
    async (language) => {
      const modules = import.meta.glob<{ translation: Record<string, string> }>(
        '/src/i18n/locales/*.json'
      )
      const resource = await modules[`/src/i18n/locales/${language}.json`]()
      const translator = i18next.createInstance()
      await translator.init({
        lng: language,
        resources: { [language]: resource },
      })
      for (const label of [
        'Available balance',
        'Initial allowance',
        'Monthly allowance',
        'Remaining allowance',
        'Shared balance',
        'Total spent',
        'Weekly allowance',
      ]) {
        expect(translator.t(`${label} (USD)`)).toBe(translator.t(label))
      }
    }
  )

  it('reveals and hides key in Other tab or command eye toggle and keeps secrets out of persistent storage', async () => {
    const user = userEvent.setup()
    const post = vi.spyOn(api, 'post').mockResolvedValue({
      data: {
        success: true,
        data: { api_key: 'sk-private-example-1234567890' },
      },
    })
    await renderWorkspace()

    // Eye toggle on command box
    await user.click(screen.getByTestId('setup-reveal'))
    await waitFor(() =>
      expect(screen.getByTestId('setup-command')).toHaveTextContent(
        'sk-private-example-1234567890'
      )
    )
    await user.click(screen.getByTestId('setup-reveal'))
    expect(screen.getByTestId('setup-command')).not.toHaveTextContent(
      'sk-private-example-1234567890'
    )

    // Switch to Other tab to manage raw key
    await user.click(screen.getByTestId('setup-client-other'))
    expect(screen.getByLabelText('My API key')).toHaveAttribute(
      'type',
      'password'
    )
    await user.click(screen.getByRole('button', { name: 'Show key' }))
    await waitFor(() =>
      expect(screen.getByLabelText('My API key')).toHaveValue(
        'sk-private-example-1234567890'
      )
    )
    await user.click(screen.getByRole('button', { name: 'Hide key' }))
    expect(screen.getByLabelText('My API key')).toHaveAttribute(
      'type',
      'password'
    )
    expect(post).toHaveBeenCalledWith('/api/workspace/key/reveal')
    expect(JSON.stringify(window.localStorage)).not.toContain(
      'sk-private-example-1234567890'
    )
    expect(
      JSON.stringify(
        client
          .getQueryCache()
          .getAll()
          .map((query) => query.state.data)
      )
    ).not.toContain('sk-private-example-1234567890')
  })

  it('requires confirmation before rotating the key under Other tab and displays replacement', async () => {
    const user = userEvent.setup()
    const post = vi.spyOn(api, 'post').mockResolvedValue({
      data: { success: true, data: { api_key: 'sk-replacement-1234567890' } },
    })
    await renderWorkspace()
    await user.click(screen.getByTestId('setup-client-other'))
    await user.click(screen.getByRole('button', { name: 'Reset key' }))
    expect(post).not.toHaveBeenCalled()
    const dialog = await screen.findByRole('alertdialog', {
      name: 'Reset API key?',
    })
    await user.click(within(dialog).getByRole('button', { name: 'Reset key' }))
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith('/api/workspace/key/rotate')
    )
    await waitFor(() =>
      expect(screen.getByLabelText('My API key')).toHaveValue(
        'sk-replacement-1234567890'
      )
    )
  })

  it('does not create a key during page load and creates only after an explicit click', async () => {
    data.api_key = null
    const user = userEvent.setup()
    const post = vi.spyOn(api, 'post').mockImplementation(async () => {
      data = {
        ...data,
        api_key: { id: 4, masked_key: 'sk-****new', status: 1 },
      }
      return { data: { success: true, data: data.api_key } }
    })
    await renderWorkspace()
    expect(post).not.toHaveBeenCalled()
    expect(screen.getByTestId('setup-copy')).toBeDisabled()
    expect(screen.getByText('Create your API key first.')).toBeVisible()

    // Clicking "Create my API key" opens Other tab, then explicit click creates key
    await user.click(
      screen.getByRole('button', { name: 'Create my API key' })
    )
    expect(post).not.toHaveBeenCalled()
    await user.click(
      screen.getByRole('button', { name: 'Create my API key' })
    )
    await waitFor(() =>
      expect(screen.getByLabelText('My API key')).toHaveValue('sk-****new')
    )
  })

  it('switches client tabs (ChatGPT, Claude, Gemini, WorkBuddy) and OS tabs (Windows, macOS)', async () => {
    const user = userEvent.setup()
    await renderWorkspace()

    expect(screen.getByTestId('setup-client-codex')).toHaveAttribute(
      'aria-selected',
      'true'
    )
    expect(screen.getByTestId('setup-command')).toHaveTextContent('setup.ps1')

    await user.click(screen.getByTestId('setup-client-claude'))
    expect(screen.getByTestId('setup-command')).toHaveTextContent(
      'setup-claude.ps1'
    )

    await user.click(screen.getByTestId('setup-client-antigravity'))
    expect(screen.getByTestId('setup-command')).toHaveTextContent(
      'setup-antigravity.ps1'
    )

    await user.click(screen.getByTestId('setup-client-workbuddy'))
    expect(screen.getByTestId('setup-command')).toHaveTextContent(
      'setup-workbuddy.ps1'
    )

    await user.click(screen.getByTestId('setup-platform-unix'))
    expect(screen.getByTestId('setup-command')).toHaveTextContent(
      'setup-workbuddy.sh'
    )
  })

  it.each(['windows', 'unix'] as const)(
    'copies the current %s setup key on every click while keeping the preview and caches masked',
    async (platform) => {
      const user = userEvent.setup()
      const firstKey = 'sk-first-current-key-1234567890'
      const rotatedKey = 'sk-rotated-current-key-1234567890'
      const post = vi
        .spyOn(api, 'post')
        .mockResolvedValueOnce({
          data: { success: true, data: { api_key: firstKey } },
        })
        .mockResolvedValueOnce({
          data: { success: true, data: { api_key: rotatedKey } },
        })
      await renderWorkspace()
      await user.click(screen.getByTestId(`setup-platform-${platform}`))

      const copy = screen.getByTestId('setup-copy')
      expect(post).not.toHaveBeenCalled()
      await user.click(copy)
      await screen.findByRole('button', { name: 'Copied' })
      const firstCommand = await navigator.clipboard.readText()
      expect(post).toHaveBeenCalledWith('/api/workspace/key/reveal')
      expect(firstCommand).toBe(buildSetupCommand(platform, firstKey))
      expect(firstCommand).toContain(
        `setup.${platform === 'windows' ? 'ps1' : 'sh'}?v=2`
      )

      await user.click(screen.getByTestId('setup-copy'))
      await waitFor(async () =>
        expect(await navigator.clipboard.readText()).toContain(rotatedKey)
      )
      expect(document.body.innerHTML).not.toContain(firstKey)
      expect(document.body.innerHTML).not.toContain(rotatedKey)
      expect(JSON.stringify(window.localStorage)).not.toContain(rotatedKey)
      expect(JSON.stringify(window.sessionStorage)).not.toContain(rotatedKey)
    }
  )

  it.each(['reveal', 'invalid-key', 'clipboard'])(
    'reports a %s failure without copying a placeholder or showing the returned key',
    async (failure) => {
      const user = userEvent.setup()
      await navigator.clipboard.writeText('Existing clipboard content')
      const key =
        failure === 'invalid-key'
          ? "sk-invalid'; Write-Output 'injection"
          : 'sk-private-error-key-1234567890'
      const post = vi.spyOn(api, 'post')
      if (failure === 'reveal') {
        post.mockRejectedValue(new Error('Key access unavailable'))
      } else {
        post.mockResolvedValue({
          data: { success: true, data: { api_key: key } },
        })
      }
      const write = vi.spyOn(navigator.clipboard, 'writeText')
      if (failure === 'clipboard') {
        write.mockRejectedValue(new Error('Clipboard blocked'))
      }
      await renderWorkspace()
      await user.click(screen.getByTestId('setup-copy'))
      expect(await screen.findByRole('alert')).toHaveTextContent(
        'Unable to copy setup command. Please try again.'
      )
      expect(document.body.innerHTML).not.toContain(key)
      if (failure !== 'clipboard') expect(write).not.toHaveBeenCalled()
    }
  )

  it('does not copy a pending reveal after the signed-in account changes', async () => {
    const user = userEvent.setup()
    let finishReveal!: (value: unknown) => void
    const post = vi.spyOn(api, 'post').mockReturnValue(
      new Promise((resolve) => {
        finishReveal = resolve
      })
    )
    const write = vi.spyOn(navigator.clipboard, 'writeText')
    await renderWorkspace()
    await user.click(screen.getByTestId('setup-copy'))
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith('/api/workspace/key/reveal')
    )
    expect(screen.getByTestId('setup-copy')).toBeDisabled()
    await act(async () => {
      useAuthStore.getState().auth.setUser({ id: 4, username: 'bob', role: 1 })
      finishReveal({
        data: {
          success: true,
          data: { api_key: 'sk-previous-account-1234567890' },
        },
      })
    })
    expect(write).not.toHaveBeenCalled()
    expect(document.body.innerHTML).not.toContain(
      'sk-previous-account-1234567890'
    )
  })

  it('shows inline team join form when Team use scope is selected without an active team', async () => {
    const user = userEvent.setup()
    const post = vi
      .spyOn(api, 'post')
      .mockResolvedValue({ data: { success: true } })
    await renderWorkspace()
    await user.click(screen.getByTestId('dashboard-scope-team'))
    expect(screen.getByTestId('dashboard-join-team')).toBeVisible()
    expect(screen.getByTestId('dashboard-create-team')).toHaveAttribute(
      'href',
      '/wallet?tab=subscription&scope=team'
    )
    const inviteCode = 'a'.repeat(36)
    await user.type(screen.getByTestId('dashboard-invite-code'), inviteCode)
    await user.click(screen.getByTestId('dashboard-join-submit'))
    await waitFor(() =>
      expect(post).toHaveBeenCalledWith('/api/workspace/team/join', {
        code: inviteCode,
      })
    )
  })

  it('updates number formatting for all supported languages and invalid-language fallback', async () => {
    await renderWorkspace()
    for (const [language, formatted] of Object.entries({
      zhCN: '1,234',
      zhTW: '1,234',
      en: '1,234',
      fr: '1\u202f234',
      ja: '1,234',
      ru: '1\u00a0234',
      vi: '1.234',
      'invalid-locale': '1,234',
    })) {
      await act(async () => {
        await i18next.changeLanguage(language)
      })
      expect(screen.getByTestId('workbench-tokens').textContent).toBe(formatted)
    }
  })
})

describe('setup command validation', () => {
  it.each([
    ['short', 'sk-short'],
    ['too long', `sk-${'a'.repeat(257)}`],
    ['shell quote', "sk-validcharacters123'; echo injected"],
    ['shell substitution', 'sk-$(echo injected)1234567890'],
    ['trailing newline', 'sk-validcharacters123\n'],
    ['masked preview', 'sk-••••••••••••••••'],
  ])(
    'rejects a %s key before producing either shell command',
    (_reason, key) => {
      expect(() => buildSetupCommand('windows', key)).toThrow(
        'Invalid API key format'
      )
      expect(() => buildSetupCommand('unix', key)).toThrow(
        'Invalid API key format'
      )
    }
  )
})
