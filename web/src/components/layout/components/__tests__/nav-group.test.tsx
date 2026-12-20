/*
Copyright (C) 2023-2026 QuantumNous

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program. If not, see <https://www.gnu.org/licenses/>.
*/
import {
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  RouterProvider,
} from '@tanstack/react-router'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it } from 'vitest'

import { SidebarProvider } from '@/components/ui/sidebar'

import { NavGroup } from '../nav-group'

function createTestRouter() {
  const rootRoute = createRootRoute({ component: TestSidebarGroup })
  const walletRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: '/wallet',
    component: () => <div>Wallet</div>,
  })
  return createRouter({
    routeTree: rootRoute.addChildren([walletRoute]),
    history: createMemoryHistory({ initialEntries: ['/wallet'] }),
  })
}

function TestSidebarGroup() {
  return (
    <SidebarProvider>
      <NavGroup
        id='admin'
        title='Platform Management'
        items={[{ title: 'Top Up', url: '/wallet' }]}
      />
    </SidebarProvider>
  )
}

afterEach(() => {
  window.localStorage.clear()
})

describe('NavGroup', () => {
  it('restores a collapsed top-level group after the sidebar remounts', async () => {
    const user = userEvent.setup()
    const router = createTestRouter()
    await router.load()
    const first = render(<RouterProvider router={router} />)

    const groupButton = screen.getByRole('button', {
      name: 'Platform Management',
    })
    await user.click(groupButton)
    expect(groupButton).toHaveAttribute('aria-expanded', 'false')

    first.unmount()

    const remountedRouter = createTestRouter()
    await remountedRouter.load()
    render(<RouterProvider router={remountedRouter} />)

    expect(
      screen.getByRole('button', { name: 'Platform Management' })
    ).toHaveAttribute('aria-expanded', 'false')
  })
})
