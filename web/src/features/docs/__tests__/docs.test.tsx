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
  createRoute,
  createRouter,
  Outlet,
  RouterProvider,
} from '@tanstack/react-router'
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState, type ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  getWorkspaceTeam,
  joinWorkspaceTeam,
  revealPersonalKey,
} from '@/features/workspace/api'
import { useAuthStore } from '@/stores/auth-store'

import { ApiAddresses } from '../components/api-addresses'
import { SetupPanel } from '../components/setup-panel'
import { VideoDocsGuide } from '../components/video-docs-guide'
import { useSetupCommand } from '../hooks/use-setup-command'
import { DocsPage } from '../index'
import {
  buildDocsSetupCommand,
  getDocsSetupCommandPreview,
} from '../lib/setup-command'
import { TemplateText } from '../lib/template-text'
import type { DocsPlatform, DocsScope, DocsSetupClient } from '../types'

vi.mock('@/components/layout', () => ({
  PublicLayout: (props: { children: ReactNode }) => (
    <main>{props.children}</main>
  ),
}))

vi.mock('@/features/workspace/api', () => ({
  revealPersonalKey: vi.fn(),
  joinWorkspaceTeam: vi.fn(),
  getWorkspaceTeam: vi.fn(),
}))

let client: QueryClient
let writeText: ReturnType<typeof vi.fn>

beforeEach(() => {
  client = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  writeText = vi.fn().mockResolvedValue(undefined)
  Object.defineProperty(navigator, 'clipboard', {
    configurable: true,
    value: { writeText },
  })
  useAuthStore.setState((state) => ({
    ...state,
    auth: { ...state.auth, user: null },
  }))
})

afterEach(() => {
  client.clear()
  vi.clearAllMocks()
})

async function renderWithRouter(ui: ReactNode) {
  const rootRoute = createRootRoute({ component: () => ui })
  const signInRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: '/sign-in',
    component: () => null,
  })
  const dashboardRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: '/dashboard',
    component: () => null,
  })
  const pricingRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: '/pricing',
    component: () => null,
  })
  const router = createRouter({
    routeTree: rootRoute.addChildren([
      signInRoute,
      dashboardRoute,
      pricingRoute,
    ]),
    history: createMemoryHistory({ initialEntries: ['/'] }),
  })
  await router.load()
  return render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  )
}

async function renderDocsPage(initialEntry = '/docs') {
  const rootRoute = createRootRoute({ component: () => <Outlet /> })
  const docsRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: '/docs/',
    validateSearch: (search: Record<string, unknown>) => ({
      client: typeof search.client === 'string' ? search.client : undefined,
      platform:
        typeof search.platform === 'string' ? search.platform : undefined,
      guide: typeof search.guide === 'string' ? search.guide : undefined,
    }),
    component: DocsPage,
  })
  const signInRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: '/sign-in',
    component: () => null,
  })
  const dashboardRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: '/dashboard',
    component: () => null,
  })
  const pricingRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: '/pricing',
    component: () => null,
  })
  const router = createRouter({
    routeTree: rootRoute.addChildren([
      docsRoute,
      signInRoute,
      dashboardRoute,
      pricingRoute,
    ]),
    history: createMemoryHistory({ initialEntries: [initialEntry] }),
  })
  await router.load()
  return render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  )
}

function SetupHarness(props: {
  authenticated: boolean
  setupClient?: DocsSetupClient
  platform?: DocsPlatform
  team?: { id: number; name: string; owner_user_id: number } | null
  teamLoading?: boolean
  teamFailed?: boolean
}) {
  const [scope, setScope] = useState<DocsScope>('personal')
  const setupClient = props.setupClient ?? 'codex'
  const platform = props.platform ?? 'windows'
  const setup = useSetupCommand(platform, setupClient, scope)
  return (
    <SetupPanel
      client={setupClient}
      platform={platform}
      authenticated={props.authenticated}
      loginHref='/docs'
      scope={scope}
      onScopeChange={setScope}
      team={props.team ?? null}
      teamLoading={props.teamLoading ?? false}
      teamFailed={props.teamFailed ?? false}
      onRetryTeam={() => undefined}
      setup={setup}
    />
  )
}

describe('docs template text', () => {
  it('highlights known placeholders and keeps unknown placeholders literal', () => {
    render(
      <TemplateText
        template='Pick {one} and {missing}'
        values={{ one: <em>ONE</em> }}
      />
    )
    expect(screen.getByText('ONE').closest('strong')).not.toBeNull()
    expect(screen.getByText(/Pick/).parentElement).toHaveTextContent(
      'Pick ONE and {missing}'
    )
  })
})

describe('docs multi-client setup command builder', () => {
  const key = 'sk-1234567890abcdef'
  const origin = 'https://gateway.example.com'

  it('builds Windows PowerShell and macOS / Linux commands for all setup clients with dynamic origin', () => {
    expect(
      buildDocsSetupCommand({
        client: 'codex',
        platform: 'windows',
        key,
        origin,
      })
    ).toContain(`${origin}/downloads/realyu/setup.ps1`)
    expect(
      buildDocsSetupCommand({
        client: 'codex',
        platform: 'mac',
        key,
        origin,
      })
    ).toContain('/downloads/realyu/setup.sh')

    const claudeWinTeam = buildDocsSetupCommand({
      client: 'claude',
      platform: 'windows',
      key,
      scope: 'team',
      origin,
    })
    expect(claudeWinTeam).toContain(
      `${origin}/downloads/realyu/setup-claude.ps1`
    )
    expect(claudeWinTeam).toContain("'team'")

    const claudeUnixPersonal = buildDocsSetupCommand({
      client: 'claude',
      platform: 'mac',
      key,
      scope: 'personal',
      origin,
    })
    expect(claudeUnixPersonal).toContain('/downloads/realyu/setup-claude.sh')
    expect(claudeUnixPersonal).toContain("'personal'")

    expect(
      buildDocsSetupCommand({
        client: 'antigravity',
        platform: 'windows',
        key,
        origin,
      })
    ).toContain(`${origin}/downloads/realyu/setup-antigravity.ps1`)
    expect(
      buildDocsSetupCommand({
        client: 'antigravity',
        platform: 'mac',
        key,
        origin,
      })
    ).toContain('/downloads/realyu/setup-antigravity.sh')

    expect(
      buildDocsSetupCommand({
        client: 'workbuddy',
        platform: 'windows',
        key,
        origin,
      })
    ).toContain(`${origin}/downloads/realyu/setup-workbuddy.ps1`)
    expect(
      buildDocsSetupCommand({
        client: 'workbuddy',
        platform: 'mac',
        key,
        origin,
      })
    ).toContain('/downloads/realyu/setup-workbuddy.sh')
  })

  it('masks previews and rejects malformed API keys', () => {
    const preview = getDocsSetupCommandPreview({
      client: 'workbuddy',
      platform: 'windows',
      origin,
    })
    expect(preview).toContain('sk-••••••••••••••••')
    expect(() =>
      buildDocsSetupCommand({
        client: 'codex',
        platform: 'windows',
        key: 'invalid-key',
        origin,
      })
    ).toThrow('Invalid API key format')
  })
})

describe('docs setup panel', () => {
  it('asks signed-out visitors to sign in with a redirect back to the page', async () => {
    await renderWithRouter(<SetupHarness authenticated={false} />)
    expect(
      screen.getByText(
        'Sign in to copy your personal or team setup command here.'
      )
    ).toBeVisible()
    const link = screen.getByRole('link', { name: 'Sign in to copy' })
    expect(link.getAttribute('href')).toContain('/sign-in')
    expect(link.getAttribute('href')).toContain('redirect=%2Fdocs')
  })

  it('copies the personal setup command using the revealed key', async () => {
    const key = 'sk-1234567890abcdef'
    vi.mocked(revealPersonalKey).mockResolvedValue(key)
    await renderWithRouter(<SetupHarness authenticated />)
    expect(screen.getByText(/setup\.ps1/)).toBeVisible()
    fireEvent.click(
      screen.getByRole('button', { name: 'Copy PowerShell command' })
    )
    await waitFor(() => expect(revealPersonalKey).toHaveBeenCalled())
    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith(
        buildDocsSetupCommand({
          client: 'codex',
          platform: 'windows',
          key,
          scope: 'personal',
        })
      )
    )
    expect(
      await screen.findByRole('button', { name: 'Copied' })
    ).toBeVisible()
  })

  it('copies the macOS / Linux team setup command for Claude Code', async () => {
    const user = userEvent.setup()
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: { writeText },
    })
    const key = 'sk-teamclaude1234567890'
    vi.mocked(revealPersonalKey).mockResolvedValue(key)
    await renderWithRouter(
      <SetupHarness
        authenticated
        setupClient='claude'
        platform='mac'
        team={{ id: 7, name: 'Platform team', owner_user_id: 2 }}
      />
    )
    await user.click(screen.getByRole('tab', { name: 'Team use' }))
    expect(screen.getByText(/setup-claude\.sh/)).toBeVisible()
    fireEvent.click(
      screen.getByRole('button', { name: 'Copy macOS / Linux command' })
    )
    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith(
        buildDocsSetupCommand({
          client: 'claude',
          platform: 'mac',
          key,
          scope: 'team',
        })
      )
    )
  })

  it('shows an alert when the key cannot be revealed', async () => {
    vi.mocked(revealPersonalKey).mockRejectedValue(new Error('denied'))
    await renderWithRouter(<SetupHarness authenticated />)
    fireEvent.click(
      screen.getByRole('button', { name: 'Copy PowerShell command' })
    )
    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Unable to copy setup command. Please try again.'
    )
    expect(writeText).not.toHaveBeenCalled()
  })

  it('joins a team with a valid invite code and blocks short codes', async () => {
    const user = userEvent.setup()
    vi.mocked(joinWorkspaceTeam).mockResolvedValue(undefined as never)
    await renderWithRouter(<SetupHarness authenticated />)
    await user.click(screen.getByRole('tab', { name: 'Team use' }))
    expect(
      screen.getByText('Join or create a team before copying its setup command.')
    ).toBeVisible()
    const input = screen.getByLabelText('Invite code')
    await user.type(input, 'short')
    await user.click(screen.getByRole('button', { name: 'Join team' }))
    expect(await screen.findByText('Enter a valid invite code')).toBeVisible()
    expect(joinWorkspaceTeam).not.toHaveBeenCalled()
    const code = 'a'.repeat(32)
    await user.clear(input)
    await user.type(input, code)
    await user.click(screen.getByRole('button', { name: 'Join team' }))
    await waitFor(() => expect(joinWorkspaceTeam).toHaveBeenCalledWith(code))
  })

  it('shows the team name and command preview for team members', async () => {
    const user = userEvent.setup()
    await renderWithRouter(
      <SetupHarness
        authenticated
        team={{ id: 1, name: 'Design studio', owner_user_id: 2 }}
      />
    )
    await user.click(screen.getByRole('tab', { name: 'Team use' }))
    expect(screen.getByText('Design studio')).toBeVisible()
    expect(screen.getByText(/setup\.ps1/)).toBeVisible()
  })
})

describe('docs page client tabs and video API guide', () => {
  it('switches across Codex, Claude Code, Antigravity, WorkBuddy, and Other tabs across Windows and macOS / Linux', async () => {
    const user = userEvent.setup()
    useAuthStore.setState((state) => ({
      ...state,
      auth: {
        ...state.auth,
        user: { id: 42, username: 'tester' } as never,
      },
    }))
    vi.mocked(getWorkspaceTeam).mockResolvedValue({
      team: null,
      members: [],
    })

    await renderDocsPage('/docs?client=codex&platform=windows')

    const appTablist = screen.getByRole('tablist', { name: 'Application' })
    expect(screen.getByText(/setup\.ps1/)).toBeVisible()
    expect(screen.getByText(/config\.toml/)).toBeVisible()

    await user.click(
      within(appTablist).getByRole('tab', { name: 'Claude Code' })
    )
    expect(screen.getByText(/setup-claude\.ps1/)).toBeVisible()
    expect(screen.getAllByText(/ANTHROPIC_BASE_URL/).length).toBeGreaterThan(0)

    const osTablist = screen.getByRole('tablist', { name: 'Operating system' })
    await user.click(
      within(osTablist).getByRole('tab', { name: 'macOS / Linux' })
    )
    expect(screen.getByText(/setup-claude\.sh/)).toBeVisible()

    await user.click(
      within(appTablist).getByRole('tab', { name: 'Antigravity' })
    )
    expect(screen.getByText(/setup-antigravity\.sh/)).toBeVisible()
    expect(screen.getByText(/AGY_LLM_GATEWAY_URL/)).toBeVisible()

    await user.click(within(appTablist).getByRole('tab', { name: 'WorkBuddy' }))
    expect(screen.getByText(/setup-workbuddy\.sh/)).toBeVisible()
    expect(screen.getByText(/models\.json/)).toBeVisible()

    await user.click(
      within(appTablist).getByRole('tab', { name: 'CC Switch / Other' })
    )
    expect(
      screen.queryByRole('tablist', { name: 'Operating system' })
    ).toBeNull()
    expect(screen.getByText('Manual connection details')).toBeVisible()
    expect(
      screen.getByText(`${window.location.origin}/v1beta`)
    ).toBeVisible()
  })

  it('renders VideoDocsGuide with cURL/Python examples, task routes, and billing notice without upstream vendor names', async () => {
    const user = userEvent.setup()
    await renderDocsPage('/docs')

    const modeTablist = screen.getByRole('tablist', {
      name: 'Documentation mode',
    })
    await user.click(
      within(modeTablist).getByRole('tab', { name: 'Video & Task API' })
    )

    expect(
      screen.getByRole('heading', {
        name: 'Video & Multimodal Async Task API',
      })
    ).toBeVisible()
    expect(screen.getByText('seedance-2.5')).toBeVisible()
    expect(screen.getByText('kling-v4.0')).toBeVisible()
    expect(
      screen.getByText(`${window.location.origin}/v1/video/generations`)
    ).toBeVisible()
    expect(
      screen.getByText(
        `${window.location.origin}/v1/video/generations/{task_id}`
      )
    ).toBeVisible()
    expect(
      screen.getByText(`${window.location.origin}/v1/tasks/{task_id}`)
    ).toBeVisible()
    expect(
      screen.getByText(
        `${window.location.origin}/v1/tasks/{task_id}/artifacts`
      )
    ).toBeVisible()
    expect(
      screen.getByText(/settled strictly according to the actual completed/i)
    ).toBeVisible()

    const langTablist = screen.getByRole('tablist', { name: 'Code language' })
    await user.click(within(langTablist).getByRole('tab', { name: 'Python' }))
    expect(screen.getByText(/requests\.post/)).toBeVisible()

    const exampleTablist = screen.getByRole('tablist', {
      name: 'Video API example',
    })
    await user.click(
      within(exampleTablist).getByRole('tab', { name: 'Image-to-Video' })
    )
    expect(screen.getByText(/opening-frame\.jpg/)).toBeVisible()

    await user.click(
      within(exampleTablist).getByRole('tab', { name: 'Task & Artifacts' })
    )
    expect(screen.getByText(/artifacts\["artifacts"\]/)).toBeVisible()

    const fullText = document.body.textContent ?? ''
    expect(fullText).not.toMatch(/vendorBody|upstream_task_id/i)
  })

  it('renders VideoDocsGuide directly when mounted standalone', async () => {
    await renderWithRouter(<VideoDocsGuide />)
    expect(screen.getByText('Supported video models')).toBeVisible()
    expect(screen.getByText('Request parameters')).toBeVisible()
  })

  it('renders local download packages, compatibility mode toggle, in-memory key reveal toggle, and first-message copy card', async () => {
    const user = userEvent.setup()
    Object.defineProperty(navigator, 'clipboard', {
      configurable: true,
      value: { writeText },
    })
    useAuthStore.setState((state) => ({
      ...state,
      auth: {
        ...state.auth,
        user: { id: 99, username: 'docuser' } as never,
      },
    }))
    vi.mocked(getWorkspaceTeam).mockResolvedValue({
      team: null,
      members: [],
    })
    const secretKey = 'sk-docsreveal1234567890abcdef'
    vi.mocked(revealPersonalKey).mockResolvedValue(secretKey)

    await renderDocsPage('/docs?client=codex&platform=windows')

    // Local Windows x64 & ARM64 download buttons + compatibility mode toggle
    const downloadsCard = screen.getByTestId('docs-downloads')
    const initialLinks = within(downloadsCard).getAllByTestId(
      'docs-local-download'
    )
    expect(initialLinks).toHaveLength(2)
    expect(initialLinks[0]).toHaveAttribute(
      'href',
      '/downloads/realyu/Codex-Windows-x64-26.908.4834.0.msix'
    )
    expect(initialLinks[1]).toHaveAttribute(
      'href',
      '/downloads/realyu/Codex-Windows-arm64-26.1201.5006.0.msix'
    )

    await user.click(
      within(downloadsCard).getByRole('button', { name: 'Compatibility mode' })
    )
    const compatLinks = within(downloadsCard).getAllByTestId(
      'docs-local-download'
    )
    expect(compatLinks).toHaveLength(1)
    expect(compatLinks[0]).toHaveAttribute(
      'href',
      '/downloads/realyu/Install-Codex-26.908.4834.0-1.0.2.cmd'
    )

    // In-memory reveal toggle on setup command
    const setupPanel = screen.getByTestId('docs-setup-panel')
    expect(setupPanel).toHaveTextContent('sk-••••••••••••••••')
    await user.click(
      within(setupPanel).getByRole('button', { name: 'Show key in command' })
    )
    await waitFor(() => expect(setupPanel).toHaveTextContent(secretKey))
    expect(JSON.stringify(window.localStorage)).not.toContain(secretKey)
    expect(JSON.stringify(window.sessionStorage)).not.toContain(secretKey)

    await user.click(
      within(setupPanel).getByRole('button', { name: 'Hide key in command' })
    )
    expect(setupPanel).not.toHaveTextContent(secretKey)
    expect(setupPanel).toHaveTextContent('sk-••••••••••••••••')

    // First message copy card
    expect(
      screen.getAllByText('How to write your first message?').length
    ).toBeGreaterThan(0)
    await user.click(screen.getByRole('button', { name: 'Copy first message' }))
    await waitFor(() =>
      expect(writeText).toHaveBeenCalledWith(
        expect.stringContaining('api.realyu.fun/llms.txt')
      )
    )
  })
})

describe('docs api addresses', () => {
  it('lists addresses on the current site origin', () => {
    render(<ApiAddresses />)
    expect(screen.getByText(`${window.location.origin}/v1`)).toBeVisible()
    expect(
      screen.getByText(`${window.location.origin}/v1/chat/completions`)
    ).toBeVisible()
    expect(screen.getByText(`${window.location.origin}/v1/videos`)).toBeVisible()
    expect(screen.getByText(`${window.location.origin}/v1/tasks`)).toBeVisible()
  })
})
