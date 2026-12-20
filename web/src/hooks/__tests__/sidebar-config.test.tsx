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
import {
  act,
  cleanup,
  render,
  renderHook,
  screen,
  waitFor,
} from '@testing-library/react'
import { User, Wallet, ShieldCheck, Key, FileText } from 'lucide-react'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { checkIsActive } from '@/components/layout/lib/url-utils'
import { ApiKeys } from '@/features/keys'
import { invalidateModelPricing } from '@/features/model-pricing/api'
import {
  parseSidebarModulesAdmin,
  serializeSidebarModulesAdmin,
} from '@/features/system-settings/maintenance/config'
import {
  MODEL_PRICING_ISSUES_QUERY_KEY,
  type ModelPricingIssue,
} from '@/features/system-settings/models/pricing-issues'
import { api } from '@/lib/api'
import { ROLE } from '@/lib/roles'
import { Route as KeysRoute } from '@/routes/_authenticated/keys'
import { useAuthStore } from '@/stores/auth-store'

import { useSidebarConfig } from '../use-sidebar-config'
import { useSidebarData } from '../use-sidebar-data'
import { useSidebarView } from '../use-sidebar-view'

beforeEach(() => {
  vi.stubGlobal('localStorage', {
    getItem: () => null,
    setItem: () => undefined,
    removeItem: () => undefined,
  })
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  useAuthStore.getState().auth.reset()
})

function sidebarFor(admin?: object, user?: object, canConfigure = true) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  })
  client.setQueryData(['status'], {
    SidebarModulesAdmin: admin ? JSON.stringify(admin) : '',
  })
  useAuthStore.getState().auth.setUser({
    id: 1,
    username: 'alice',
    role: 1,
    permissions: { sidebar_settings: canConfigure },
    sidebar_modules: user ? JSON.stringify(user) : '',
  })
  function Wrapper(props: { children: ReactNode }) {
    return (
      <QueryClientProvider client={client}>
        {props.children}
      </QueryClientProvider>
    )
  }
  const result = renderHook(
    () =>
      useSidebarConfig([
        {
          id: 'personal',
          title: 'Personal',
          items: [
            { title: 'Wallet', url: '/wallet', icon: Wallet },
            { title: 'Profile', url: '/profile', icon: User },
            { title: 'Security & Access', url: '/security', icon: ShieldCheck },
          ],
        },
        {
          id: 'general',
          title: 'General',
          items: [
            { title: 'API Keys', url: '/keys', icon: Key },
            { title: 'Usage Logs', url: '/usage-logs/common', icon: FileText },
            { title: 'Audit Logs', url: '/usage-logs/audit', icon: FileText },
          ],
        },
      ]),
    { wrapper: Wrapper }
  )
  return result
}

describe('security sidebar visibility', () => {
  it('old configurations show Security & Access immediately after Profile and keep API Keys', () => {
    const { result } = sidebarFor(
      { personal: { enabled: true, personal: true, topup: true } },
      { personal: { enabled: true, personal: true } }
    )
    expect(
      result.current
        .find((group) => group.id === 'personal')
        ?.items.map((item) => item.title)
    ).toEqual(['Wallet', 'Profile', 'Security & Access'])
    expect(
      result.current
        .flatMap((group) => group.items)
        .some((item) => item.title === 'API Keys')
    ).toBe(true)
  })
  it.each([
    [{ personal: { enabled: true, security: false } }, undefined],
    [{ personal: { enabled: false } }, { personal: { security: true } }],
    [undefined, { personal: { enabled: true, security: false } }],
    [undefined, { personal: { enabled: false } }],
  ])(
    'admin or user disablement hides Security & Access (%j, %j)',
    (admin, user) => {
      const { result } = sidebarFor(admin, user)
      expect(
        result.current
          .flatMap((group) => group.items)
          .some((item) => item.title === 'Security & Access')
      ).toBe(false)
    }
  )
  it('users without sidebar configuration permission retain the admin view', () => {
    const { result } = sidebarFor(
      undefined,
      { personal: { security: false } },
      false
    )
    expect(
      result.current
        .flatMap((group) => group.items)
        .some((item) => item.title === 'Security & Access')
    ).toBe(true)
  })
})

describe('audit log sidebar entry', () => {
  it('admin settings default Audit Logs to visible and preserve its independent toggle when saved', () => {
    const config = parseSidebarModulesAdmin(
      '{"console":{"enabled":true,"log":true}}'
    )
    expect(config.console.audit).toBe(true)
    config.console.audit = false
    const saved = parseSidebarModulesAdmin(serializeSidebarModulesAdmin(config))
    const { result } = sidebarFor(saved)
    const titles = result.current
      .flatMap((group) => group.items)
      .map((item) => item.title)
    expect(titles).not.toContain('Audit Logs')
    expect(titles).toContain('Usage Logs')
  })

  it('legacy configurations show a separate Audit Logs link immediately after Usage Logs', () => {
    const { result } = sidebarFor(
      { console: { enabled: true, log: true } },
      { console: { enabled: true, log: true } }
    )
    const items =
      result.current.find((group) => group.id === 'general')?.items ?? []
    const usageIndex = items.findIndex((item) => item.title === 'Usage Logs')
    expect(items[usageIndex + 1]).toMatchObject({
      title: 'Audit Logs',
      url: '/usage-logs/audit',
    })
    const selected = items.filter((item) =>
      checkIsActive('/usage-logs/audit', item)
    )
    expect(selected.map((item) => item.title)).toEqual(['Audit Logs'])
  })

  it.each([
    [{ console: { enabled: true, audit: false } }, undefined],
    [{ console: { enabled: false } }, { console: { audit: true } }],
    [undefined, { console: { enabled: true, audit: false } }],
    [undefined, { console: { enabled: false } }],
  ])(
    'admin and personal visibility rules can hide Audit Logs (%j, %j)',
    (admin, user) => {
      const { result } = sidebarFor(admin, user)
      expect(
        result.current
          .flatMap((group) => group.items)
          .some((item) => item.title === 'Audit Logs')
      ).toBe(false)
    }
  )

  it('hiding Usage Logs does not hide the independently configured Audit Logs entry', () => {
    const { result } = sidebarFor({ console: { enabled: true, log: false } })
    const titles = result.current
      .flatMap((group) => group.items)
      .map((item) => item.title)
    expect(titles).not.toContain('Usage Logs')
    expect(titles).toContain('Audit Logs')
  })
})

describe('full sidebar navigation with Sub2API left-sidebar order', () => {
  it('mounts the native ApiKeys management page on the /keys route', () => {
    expect(KeysRoute.options.component).toBe(ApiKeys)
  })

  it('orders Platform Management at the top for admins followed by My Account in exact Sub2API sequence', () => {
    useAuthStore.getState().auth.setUser({
      id: 1,
      username: 'root',
      role: ROLE.SUPER_ADMIN,
    })
    const { result } = renderHook(() => useSidebarData())
    expect(result.current.navGroups.map((group) => group.id)).toEqual([
      'admin',
      'account',
    ])

    const adminGroup = result.current.navGroups.find(
      (group) => group.id === 'admin'
    )
    expect(adminGroup?.title).toBe('Platform Management')
    expect(adminGroup?.items.map((item) => item.title)).toEqual([
      'Operations Overview',
      'All Usage Logs',
      'Task Logs',
      'User Management',
      'Team Management',
      'Upstream Accounts',
      'Models & Pricing',
      'Subscription Plans',
      'Redemption Codes',
      'Advanced & Diagnostics',
    ])

    const advancedItem = adminGroup?.items.find(
      (item) => item.title === 'Advanced & Diagnostics'
    )
    expect(advancedItem?.items?.map((sub) => sub.title) ?? []).toEqual([
      'Audit Logs',
      'Auto Groups',
      'Task Plugins',
      'Request Processing',
      'Performance Metrics',
      'System Settings',
      'System Info',
    ])

    const accountGroup = result.current.navGroups.find(
      (group) => group.id === 'account'
    )
    expect(accountGroup?.title).toBe('My Account')
    expect(accountGroup?.items.map((item) => item.title)).toEqual([
      'Workspace',
      'Documentation',
      'Usage Records',
      'Top Up',
      'Model Price Card',
      'My Team',
      'API Keys',
      'Model Availability',
      'Playground',
      'Chat',
      'Profile',
      'Security & Access',
    ])
  })

  it('distinguishes personal Usage Records (?scope=self) from admin All Usage Logs and highlights Model Price Card on detail sub-routes', () => {
    useAuthStore.getState().auth.setUser({
      id: 1,
      username: 'root',
      role: ROLE.SUPER_ADMIN,
    })
    const { result } = renderHook(() => useSidebarData())
    const allItems = result.current.navGroups.flatMap((group) => group.items)

    const selfActive = allItems
      .filter((item) =>
        checkIsActive('/usage-logs/common?scope=self&type=2', item)
      )
      .map((item) => item.title)
    expect(selfActive).toEqual(['Usage Records'])

    const adminActive = allItems
      .filter((item) => checkIsActive('/usage-logs/common?page=2', item))
      .map((item) => item.title)
    expect(adminActive).toEqual(['All Usage Logs'])

    const pricingDetailActive = allItems
      .filter((item) => checkIsActive('/pricing/gpt-6.3-astra', item))
      .map((item) => item.title)
    expect(pricingDetailActive).toEqual(['Model Price Card'])
  })

  it('shows Team Management only when a granular admin has team read permission', () => {
    useAuthStore.getState().auth.setUser({
      id: 2,
      username: 'ops',
      role: ROLE.ADMIN,
      permissions: { admin_permissions: { channel: { read: true } } },
    })
    const withoutTeam = renderHook(() => useSidebarData())
    const adminWithoutTeam = withoutTeam.result.current.navGroups.find(
      (group) => group.id === 'admin'
    )
    expect(
      adminWithoutTeam?.items.some((item) => item.title === 'Team Management')
    ).toBe(false)
    const advancedForAdmin = adminWithoutTeam?.items.find(
      (item) => item.title === 'Advanced & Diagnostics'
    )
    expect(advancedForAdmin?.items?.map((sub) => sub.title) ?? []).toEqual([
      'Audit Logs',
    ])

    useAuthStore.getState().auth.setUser({
      id: 3,
      username: 'team-ops',
      role: ROLE.ADMIN,
      permissions: { admin_permissions: { team: { read: true } } },
    })
    const withTeam = renderHook(() => useSidebarData())
    expect(
      withTeam.result.current.navGroups
        .find((group) => group.id === 'admin')
        ?.items.some(
          (item) => item.title === 'Team Management' && item.url === '/supplier'
        )
    ).toBe(true)
  })

  it('keeps My Account entries visible under legacy SidebarModules configs and honors module toggles without reordering', () => {
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    client.setQueryData(['status'], {
      SidebarModulesAdmin: JSON.stringify({
        console: { enabled: true, detail: true, token: true, log: true },
        admin: { enabled: true, user: false, setting: false },
      }),
    })
    useAuthStore.getState().auth.setUser({
      id: 1,
      username: 'root',
      role: ROLE.SUPER_ADMIN,
      permissions: { sidebar_settings: true },
      sidebar_modules: JSON.stringify({
        console: { enabled: true, detail: true },
      }),
    })
    function Wrapper(props: { children: ReactNode }) {
      return (
        <QueryClientProvider client={client}>
          {props.children}
        </QueryClientProvider>
      )
    }

    const { result } = renderHook(
      () => useSidebarConfig(useSidebarData().navGroups),
      { wrapper: Wrapper }
    )
    const accountTitles =
      result.current
        .find((group) => group.id === 'account')
        ?.items.map((item) => item.title) ?? []
    expect(accountTitles).toEqual([
      'Workspace',
      'Documentation',
      'Usage Records',
      'Top Up',
      'Model Price Card',
      'My Team',
      'API Keys',
      'Model Availability',
      'Playground',
      'Chat',
      'Profile',
      'Security & Access',
    ])

    const adminGroup = result.current.find((group) => group.id === 'admin')
    const adminTitles = adminGroup?.items.map((item) => item.title) ?? []
    expect(adminTitles).not.toContain('User Management')
    expect(adminTitles).not.toContain('Team Management')

    const advancedItem = adminGroup?.items.find(
      (item) => item.title === 'Advanced & Diagnostics'
    )
    const advancedTitles = advancedItem?.items?.map((sub) => sub.title) ?? []
    expect(advancedTitles).not.toContain('System Settings')
    expect(advancedTitles).not.toContain('Auto Groups')
    expect(advancedTitles).not.toContain('Performance Metrics')
    expect(advancedTitles).toContain('Audit Logs')
  })
})

describe('model pricing badge', () => {
  function issue(modelName: string, pluginKey: string): ModelPricingIssue {
    return {
      model_name: modelName,
      plugin_key: pluginKey,
      plugin_name: pluginKey,
      reason: 'unconfigured',
    }
  }

  /** Lists the sidebar entries of the current view that carry a badge. */
  function BadgedEntries() {
    const { navGroups } = useSidebarView()
    const entries = navGroups
      .flatMap((group) => group.items)
      .flatMap((item) => [item, ...(item.items ?? [])])
      .filter((item) => item.badge)
    return (
      <ul aria-label='Badged entries'>
        {entries.map((item) => (
          <li key={item.title}>{`${item.title}: ${item.badge}`}</li>
        ))}
      </ul>
    )
  }

  async function renderSidebar(
    path: string,
    role: number,
    issues: () => ModelPricingIssue[]
  ) {
    const get = vi.spyOn(api, 'get').mockImplementation(async (url) => ({
      data: {
        success: true,
        data: url === '/api/option/model_pricing/issues' ? issues() : {},
      },
    }))
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    client.setQueryData(['status'], { SidebarModulesAdmin: '' })
    useAuthStore.getState().auth.setUser({ id: 1, username: 'root', role })
    const router = createRouter({
      routeTree: createRootRoute({ component: BadgedEntries }),
      history: createMemoryHistory({ initialEntries: [path] }),
    })
    await router.load()
    render(
      <QueryClientProvider client={client}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    )
    return { client, get }
  }

  function badgedEntries() {
    return screen
      .getByRole('list', { name: 'Badged entries' })
      .querySelectorAll('li')
  }

  it('counts each task model once on the System Settings entry of the main sidebar', async () => {
    await renderSidebar('/dashboard/overview', ROLE.SUPER_ADMIN, () => [
      issue('kling-v3', 'kling'),
      issue('shared-video', 'alpha'),
      issue('shared-video', 'beta'),
    ])

    expect(await screen.findByText('System Settings: 2')).toBeInTheDocument()
    expect(badgedEntries()).toHaveLength(1)
  })

  it('inside System Settings shows the count on Billing & Payment and Model Pricing', async () => {
    await renderSidebar('/system-settings/site', ROLE.SUPER_ADMIN, () => [
      issue('kling-v3', 'kling'),
    ])

    expect(await screen.findByText('Model Pricing: 1')).toBeInTheDocument()
    expect(screen.getByText('Billing & Payment: 1')).toBeInTheDocument()
    expect(badgedEntries()).toHaveLength(2)
  })

  it('follows plugin changes and saved prices without a page reload', async () => {
    let issues = [issue('kling-v3', 'kling')]
    const { client } = await renderSidebar(
      '/dashboard/overview',
      ROLE.SUPER_ADMIN,
      () => issues
    )
    await screen.findByText('System Settings: 1')

    // A plugin action refreshes the count it may have changed.
    issues = [issue('kling-v3', 'kling'), issue('vidu-q3', 'vidu')]
    await act(() =>
      client.invalidateQueries({ queryKey: MODEL_PRICING_ISSUES_QUERY_KEY })
    )
    expect(await screen.findByText('System Settings: 2')).toBeInTheDocument()

    // Every pricing save runs this invalidation.
    issues = []
    await act(() => invalidateModelPricing(client))
    await waitFor(() => expect(badgedEntries()).toHaveLength(0))
  })

  it('never asks for the count below the super administrator role', async () => {
    const { get } = await renderSidebar(
      '/dashboard/overview',
      ROLE.ADMIN,
      () => [issue('kling-v3', 'kling')]
    )

    expect(
      await screen.findByRole('list', { name: 'Badged entries' })
    ).toBeInTheDocument()
    expect(get).not.toHaveBeenCalledWith('/api/option/model_pricing/issues')
    expect(badgedEntries()).toHaveLength(0)
  })
})
