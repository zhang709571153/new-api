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
  RouterProvider,
} from '@tanstack/react-router'
import { act, render, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { AuthenticatedLayout } from '@/components/layout'
import { DirectionProvider } from '@/context/direction-provider'
import { LayoutProvider } from '@/context/layout-provider'
import { SearchProvider } from '@/context/search-provider'
import { ThemeProvider } from '@/context/theme-provider'
import { WorkspaceOverview } from '@/features/dashboard/components/overview/workspace-overview'
import { SupplierOverview } from '@/features/team'
import { UsageLogs } from '@/features/usage-logs'
import { api } from '@/lib/api'
import { useAuthStore } from '@/stores/auth-store'

import { MyTeam } from '../my-team'
import { SupplierTeams } from '../supplier-teams'
import { MyUsage } from '../usage'

let client: QueryClient
beforeEach(() => {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  useAuthStore.getState().auth.setUser({ id: 1, username: 'owner', role: 100 })
  vi.spyOn(api, 'get').mockImplementation(async (url) => {
    if (!useAuthStore.getState().auth.user) {
      throw new Error('Anonymous request after logout')
    }
    const data: Record<string, unknown> = {
      '/api/workspace': {
        mode: 'personal',
        balance_usd: 0,
        used_usd: 0,
        prompt_tokens: 0,
        completion_tokens: 0,
        requests: 0,
        api_key: null,
        team: null,
      },
      '/api/workspace/team': null,
      '/api/log/self': { items: [], total: 0 },
      '/api/log/self/stat': { quota: 0, rpm: 0, tpm: 0 },
      '/api/user/self/groups': {},
      '/api/subscription/self': { subscriptions: [], all_subscriptions: [] },
      '/api/team/workspaces': { teams: [] },
      '/api/team/overview': {
        members: [],
        totals: { quota: 0, requests: 0 },
        quota_per_unit: 500000,
      },
    }
    return { data: { success: true, data: data[url.split('?')[0]] } }
  })
})
afterEach(() => {
  vi.restoreAllMocks()
  client.clear()
  useAuthStore.setState(useAuthStore.getInitialState(), true)
})
describe('workspace query authentication lifecycle', () => {
  it('redirects My usage to personal consumption and stops fetching logs on logout', async () => {
    const root = createRootRoute()
    const auth = createRoute({
      getParentRoute: () => root,
      id: '_authenticated',
    })
    const usage = createRoute({
      getParentRoute: () => auth,
      path: '/usage',
      component: MyUsage,
    })
    const logs = createRoute({
      getParentRoute: () => auth,
      path: '/usage-logs/$section',
      component: () => (
        <AuthenticatedLayout>
          <UsageLogs />
        </AuthenticatedLayout>
      ),
      validateSearch: (search: Record<string, unknown>) => search,
    })
    const router = createRouter({
      routeTree: root.addChildren([auth.addChildren([usage, logs])]),
      history: createMemoryHistory({ initialEntries: ['/usage'] }),
    })
    await router.load()
    render(
      <QueryClientProvider client={client}>
        <ThemeProvider defaultTheme='light'>
          <DirectionProvider>
            <LayoutProvider>
              <SearchProvider>
                <RouterProvider router={router} />
              </SearchProvider>
            </LayoutProvider>
          </DirectionProvider>
        </ThemeProvider>
      </QueryClientProvider>
    )
    const requests = () => vi.mocked(api.get).mock.calls.map(([url]) => url)
    await waitFor(() =>
      expect(requests().some((url) => url.startsWith('/api/log/self?'))).toBe(
        true
      )
    )
    expect(router.state.location.pathname).toBe('/usage-logs/common')
    expect(router.state.location.search).toMatchObject({
      scope: 'self',
      type: ['2'],
    })
    expect(requests().some((url) => url.startsWith('/api/log?'))).toBe(false)
    await waitFor(() => expect(client.isFetching()).toBe(0))
    vi.mocked(api.get).mockClear()
    await act(async () => useAuthStore.getState().auth.reset())
    await act(async () => client.invalidateQueries())
    await waitFor(() => expect(client.isFetching()).toBe(0))
    expect(api.get).not.toHaveBeenCalled()
  })
  it.each([
    ['workspace', WorkspaceOverview],
    ['team', MyTeam],
    ['supplier teams', SupplierTeams],
    ['supplier accounts', SupplierOverview],
  ])(
    'stops %s queries after logout even while the page remains mounted',
    async (_name, component) => {
      const router = createRouter({
        routeTree: createRootRoute({ component }),
        history: createMemoryHistory({ initialEntries: ['/'] }),
      })
      await router.load()
      render(
        <QueryClientProvider client={client}>
          <RouterProvider router={router} />
        </QueryClientProvider>
      )
      await waitFor(() => expect(api.get).toHaveBeenCalled())
      await waitFor(() => expect(client.isFetching()).toBe(0))
      vi.mocked(api.get).mockClear()
      await act(async () => {
        useAuthStore.getState().auth.reset()
      })
      await act(async () => {
        await client.invalidateQueries()
      })
      await waitFor(() => expect(client.isFetching()).toBe(0))
      expect(api.get).not.toHaveBeenCalled()
    }
  )
})
