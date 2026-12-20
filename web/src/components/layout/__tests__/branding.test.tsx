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
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import i18next from 'i18next'
import type { ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { SidebarProvider } from '@/components/ui/sidebar'
import { DirectionProvider } from '@/context/direction-provider'
import { LayoutProvider } from '@/context/layout-provider'
import { SearchProvider } from '@/context/search-provider'
import { ThemeProvider } from '@/context/theme-provider'
import { About } from '@/features/about'
import { AuthLayout } from '@/features/auth/auth-layout'
import { GeneralError } from '@/features/errors/general-error'
import { getOperationsSectionNavItems } from '@/features/system-settings/operations/section-registry'
import zhLocale from '@/i18n/locales/zh.json'
import { DEFAULT_FAVICON, DEFAULT_LOGO } from '@/lib/constants'
import { applyFaviconToDom } from '@/lib/dom-utils'
import { ROLE } from '@/lib/roles'
import { STATUS_QUERY_KEY } from '@/lib/status-query'
import { useAuthStore } from '@/stores/auth-store'
import { useSystemConfigStore } from '@/stores/system-config-store'

import { AppHeader } from '../components/app-header'
import { AuthenticatedLayout } from '../components/authenticated-layout'
import { Footer } from '../components/footer'
import { HeaderLogo } from '../components/header-logo'
import { PublicHeader } from '../components/public-header'
import { PublicLayout } from '../components/public-layout'
import { SystemBrand } from '../components/system-brand'

let client: QueryClient

beforeEach(async () => {
  await i18next.changeLanguage('en')
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  client.setQueryData(STATUS_QUERY_KEY, {
    user_agreement_enabled: true,
    privacy_policy_enabled: true,
    version: 'realyu-private-release',
  })
  client.setQueryData(['notice'], { success: true, data: '' })
  useAuthStore.setState(useAuthStore.getInitialState(), true)
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue({ ok: true, status: 200, json: async () => [] })
  )
  useSystemConfigStore.setState(useSystemConfigStore.getInitialState(), true)
  document.documentElement.classList.remove('dark', 'light')
  useSystemConfigStore.getState().setLoading(false)
})

afterEach(async () => {
  await i18next.changeLanguage('en')
  vi.unstubAllGlobals()
  document
    .querySelectorAll('link[rel~="icon"]')
    .forEach((link) => link.remove())
  client.clear()
  window.localStorage.clear()
  useSystemConfigStore.setState(useSystemConfigStore.getInitialState(), true)
  useAuthStore.setState(useAuthStore.getInitialState(), true)
})

async function renderBrand(content: ReactNode, initialEntry = '/') {
  const router = createRouter({
    routeTree: createRootRoute({ component: () => content }),
    history: createMemoryHistory({ initialEntries: [initialEntry] }),
  })
  await router.load()
  render(
    <QueryClientProvider client={client}>
      <ThemeProvider defaultTheme='light'>
        <DirectionProvider>
          <RouterProvider router={router} />
        </DirectionProvider>
      </ThemeProvider>
    </QueryClientProvider>
  )
}

describe('Realyu site branding and navigation shells', () => {
  it('renders Sub2API public navigation links, language/theme controls, mobile drawer, and cropped RealYu wordmark in PublicHeader', async () => {
    const user = userEvent.setup()
    await renderBrand(<PublicHeader />)
    const header = screen.getByRole('banner')
    const wordmark = within(header).getByRole('img', { name: 'Realyu API' })
    expect(wordmark.tagName.toLowerCase()).toBe('svg')
    expect(wordmark).toHaveAttribute('data-logo-src', DEFAULT_LOGO)
    expect(wordmark).toHaveAttribute('viewBox', '0 0 1505 285')

    expect(within(header).getByRole('navigation')).toHaveClass(
      'max-w-6xl',
      'px-4',
      'py-3',
      'sm:px-8',
      'sm:py-4'
    )
    expect(
      within(header).getByRole('link', { name: 'Models & Pricing' })
    ).toHaveAttribute('href', '/pricing')
    expect(
      within(header).getByRole('link', { name: 'Documentation' })
    ).toHaveAttribute('href', '/docs')
    expect(
      within(header).getByRole('link', { name: 'Buy Plans' })
    ).toHaveAttribute('href', '/wallet?tab=subscription')
    expect(
      within(header).getByRole('link', { name: 'Model Availability' })
    ).toHaveAttribute('href', '/monitor')
    expect(
      within(header).queryByRole('link', { name: 'Home' })
    ).not.toBeInTheDocument()
    expect(
      within(header).queryByRole('link', { name: 'Console' })
    ).not.toBeInTheDocument()

    expect(
      within(header).getByRole('button', { name: 'Change language' })
    ).toBeInTheDocument()
    expect(
      within(header).getByRole('link', { name: 'Sign in' })
    ).toHaveAttribute('href', '/sign-in')
    expect(
      within(header).getByRole('link', { name: 'Sign up' })
    ).toHaveAttribute('href', '/sign-up')

    await user.click(
      within(header).getByRole('button', { name: 'Toggle theme' })
    )
    expect(document.documentElement).toHaveClass('dark')
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    await user.click(
      within(header).getByRole('button', { name: 'Toggle theme' })
    )
    expect(document.documentElement).toHaveClass('light')
    expect(header).toHaveClass('text-foreground', 'bg-background/85')

    const menuToggle = within(header).getByRole('button', {
      name: 'Toggle navigation menu',
    })
    expect(menuToggle).toHaveAttribute('aria-expanded', 'false')
    await user.click(menuToggle)
    expect(menuToggle).toHaveAttribute('aria-expanded', 'true')
    const drawer = screen.getByRole('dialog', {
      name: 'Toggle navigation menu',
    })
    expect(
      within(drawer).getByRole('link', { name: 'Documentation' })
    ).toHaveAttribute('href', '/docs')
    await user.click(within(drawer).getByRole('button', { name: 'Close menu' }))
    expect(
      screen.queryByRole('dialog', { name: 'Toggle navigation menu' })
    ).not.toBeInTheDocument()
  })

  it('opens the sign-in required prompt when an unauthenticated visitor clicks a protected top nav link', async () => {
    const user = userEvent.setup()
    client.setQueryData(STATUS_QUERY_KEY, {
      HeaderNavModules: JSON.stringify({
        home: true,
        console: true,
        pricing: { enabled: true, requireAuth: true },
        rankings: { enabled: false, requireAuth: false },
        docs: true,
        about: false,
      }),
    })
    await renderBrand(<PublicHeader />)
    const header = screen.getByRole('banner')
    expect(
      within(header).queryByRole('link', { name: 'Rankings' })
    ).not.toBeInTheDocument()
    expect(
      within(header).queryByRole('link', { name: 'About' })
    ).not.toBeInTheDocument()

    await user.click(
      within(header).getByRole('link', { name: 'Models & Pricing' })
    )
    const prompt = await screen.findByRole('dialog', {
      name: 'Sign in required',
    })
    expect(
      within(prompt).getByRole('button', { name: 'Sign in now' })
    ).toBeVisible()
    await user.click(within(prompt).getByRole('button', { name: 'Cancel' }))
    expect(
      screen.queryByRole('dialog', { name: 'Sign in required' })
    ).not.toBeInTheDocument()
  })

  it.each(['public', 'authenticated'] as const)(
    'shows the account controls, omits horizontal top nav in console AppHeader, and opens logout confirmation in the %s header',
    async (surface) => {
      const user = userEvent.setup()
      useAuthStore.getState().auth.setUser({
        id: 1,
        username: 'chunhei',
        display_name: 'Team admin',
        role: ROLE.SUPER_ADMIN,
      })
      await renderBrand(
        surface === 'public' ? (
          <PublicHeader />
        ) : (
          <LayoutProvider>
            <SearchProvider>
              <SidebarProvider>
                <AppHeader />
              </SidebarProvider>
            </SearchProvider>
          </LayoutProvider>
        ),
        surface === 'authenticated' ? '/pricing' : '/'
      )
      const header = screen.getByRole('banner')
      if (surface === 'public') {
        expect(
          within(header).getByRole('link', { name: 'My workspace' })
        ).toHaveAttribute('href', '/dashboard/overview')
      } else {
        expect(within(header).getByText('Model Price Card')).toBeVisible()
        const mobileBrand = header.querySelector(
          '[data-slot="app-header-mobile-brand"]'
        )
        expect(mobileBrand).not.toBeNull()
        expect(mobileBrand).toHaveClass('md:hidden')
        expect(
          within(mobileBrand as HTMLElement).getByRole('link', {
            name: 'Realyu API',
          })
        ).toBeInTheDocument()
        expect(
          within(header).queryByRole('link', { name: 'Buy Plans' })
        ).not.toBeInTheDocument()
        expect(
          within(header).queryByRole('link', { name: 'Models & Pricing' })
        ).not.toBeInTheDocument()
        expect(
          within(header).getByRole('link', { name: 'Documentation' })
        ).toHaveAttribute('href', '/docs')
        expect(
          within(header).getByRole('button', { name: 'Notifications' })
        ).toBeInTheDocument()
        expect(
          within(header).getByRole('button', { name: 'Search' })
        ).toBeInTheDocument()
        expect(
          within(header).getByRole('button', { name: 'Open theme settings' })
        ).toBeInTheDocument()
        expect(
          within(header).getByRole('button', { name: 'Change language' })
        ).toBeInTheDocument()
        expect(within(header).getByText('Admin')).toBeInTheDocument()
      }
      const account = within(header).getByRole('button', { name: 'chunhei' })
      expect(account).toHaveClass('h-11')
      expect(within(account).getByText('chunhei')).toHaveClass('truncate')
      expect(
        within(header).queryByRole('button', {
          name: /System updates|Check for updates/,
        })
      ).not.toBeInTheDocument()
      expect(header).not.toHaveTextContent('realyu-private-release')
      expect(fetch).not.toHaveBeenCalled()
      await user.click(account)
      expect(screen.getByRole('menuitem', { name: 'Wallet' })).toBeVisible()
      await user.click(screen.getByRole('menuitem', { name: 'Sign out' }))
      expect(
        screen.getByRole('alertdialog', { name: 'Sign out' })
      ).toBeVisible()
    }
  )

  it('retains the fixed left console sidebar without duplicate PublicHeader on signed-in /docs, /pricing, and /monitor routes', async () => {
    const user = userEvent.setup()
    i18next.addResourceBundle(
      'zhCN',
      'translation',
      zhLocale.translation,
      true,
      true
    )
    await i18next.changeLanguage('zhCN')
    useAuthStore.getState().auth.setUser({
      id: 1,
      username: 'admin-user',
      role: ROLE.SUPER_ADMIN,
    })

    const rootRoute = createRootRoute()
    const docsRoute = createRoute({
      getParentRoute: () => rootRoute,
      path: '/docs',
      component: () => (
        <AuthenticatedLayout>
          <PublicLayout showMainContainer={false}>
            <div>下载与接入指南</div>
          </PublicLayout>
        </AuthenticatedLayout>
      ),
    })
    const pricingRoute = createRoute({
      getParentRoute: () => rootRoute,
      path: '/pricing',
      component: () => (
        <AuthenticatedLayout>
          <PublicLayout showMainContainer={false}>
            <div>模型价卡内容</div>
          </PublicLayout>
        </AuthenticatedLayout>
      ),
    })
    const monitorRoute = createRoute({
      getParentRoute: () => rootRoute,
      path: '/monitor',
      component: () => (
        <AuthenticatedLayout>
          <PublicLayout showMainContainer={false}>
            <div>模型状态一览</div>
          </PublicLayout>
        </AuthenticatedLayout>
      ),
    })

    const router = createRouter({
      routeTree: rootRoute.addChildren([docsRoute, pricingRoute, monitorRoute]),
      history: createMemoryHistory({ initialEntries: ['/docs'] }),
    })
    await router.load()

    render(
      <QueryClientProvider client={client}>
        <ThemeProvider defaultTheme='light'>
          <DirectionProvider>
            <RouterProvider router={router} />
          </DirectionProvider>
        </ThemeProvider>
      </QueryClientProvider>
    )

    // Only one console banner header renders — PublicLayout's inner PublicHeader is suppressed.
    expect(screen.getAllByRole('banner')).toHaveLength(1)
    expect(
      screen.queryByRole('link', { name: '购买套餐' })
    ).not.toBeInTheDocument()

    // Left sidebar shows Sub2API Chinese section headers, home link, and collapse button.
    const brandLinks = screen.getAllByRole('link', { name: 'Realyu API' })
    expect(brandLinks[0]).toHaveAttribute('href', '/')
    expect(screen.getByRole('button', { name: '平台管理' })).toHaveAttribute(
      'aria-expanded',
      'true'
    )
    expect(screen.getByRole('button', { name: '我的账户' })).toHaveAttribute(
      'aria-expanded',
      'true'
    )
    expect(screen.getByRole('button', { name: '收起' })).toBeInTheDocument()
    expect(screen.getByText('下载与接入指南')).toBeVisible()

    // Navigate to /pricing and /monitor via the left sidebar and verify sidebar stays mounted.
    await user.click(screen.getByRole('link', { name: '模型价卡' }))
    expect(await screen.findByText('模型价卡内容')).toBeVisible()
    expect(screen.getAllByRole('banner')).toHaveLength(1)
    expect(
      within(screen.getByRole('banner')).getByText('模型价卡')
    ).toBeVisible()

    await user.click(screen.getByRole('link', { name: '模型可用性' }))
    expect(await screen.findByText('模型状态一览')).toBeVisible()
    expect(screen.getAllByRole('banner')).toHaveLength(1)
    expect(
      within(screen.getByRole('banner')).getByText('模型可用性')
    ).toBeVisible()
  })

  it('restores the system maintenance entry in operations settings navigation', () => {
    const links = getOperationsSectionNavItems(i18next.t)
    expect(links.some((link) => link.url.endsWith('/update-checker'))).toBe(
      true
    )
  })

  it('shows cropped RealYu wordmark, legal links, and upstream project attribution in the default footer', async () => {
    await renderBrand(<Footer />)
    const footer = screen.getByRole('contentinfo')
    expect(
      within(footer).getByRole('link', { name: /Realyu API/ })
    ).toHaveAttribute('href', '/')
    expect(
      within(footer).getByRole('link', { name: 'User Agreement' })
    ).toHaveAttribute('href', '/user-agreement')
    expect(
      within(footer).getByRole('link', { name: 'Privacy Policy' })
    ).toHaveAttribute('href', '/privacy-policy')
    const footerWordmark = within(footer).getByRole('img', {
      name: 'Realyu API',
    })
    expect(footerWordmark).toHaveAttribute('data-logo-src', DEFAULT_LOGO)
    expect(footerWordmark).toHaveAttribute('viewBox', '0 0 1505 285')
    expect(
      within(footer).getByRole('link', { name: 'New API' })
    ).toHaveAttribute('href', 'https://github.com/QuantumNous/new-api')
  })

  it('preserves configured footer content, legal links, and upstream project attribution', async () => {
    useSystemConfigStore
      .getState()
      .setConfig({ footerHtml: '<p>Company support</p>' })
    await renderBrand(<Footer />)
    const footer = screen.getByRole('contentinfo')
    expect(within(footer).getByText('Company support')).toBeVisible()
    expect(
      within(footer).getByRole('link', { name: 'User Agreement' })
    ).toBeVisible()
    expect(
      within(footer).getByRole('link', { name: 'Privacy Policy' })
    ).toBeVisible()
    expect(
      within(footer).getByRole('link', { name: 'New API' })
    ).toHaveAttribute('href', 'https://github.com/QuantumNous/new-api')
  })

  it('renders the site brand header and default empty state on an unconfigured about page', async () => {
    client.setQueryDefaults(['about-content'], { staleTime: Infinity })
    client.setQueryData(['about-content'], { success: true, data: '' })
    client.setQueryData(['notice'], { success: true, data: '' })
    await renderBrand(<About />)
    expect(
      within(screen.getByRole('banner')).getByRole('img', {
        name: 'Realyu API',
      })
    ).toHaveAttribute('data-logo-src', DEFAULT_LOGO)
    expect(
      within(screen.getByRole('main')).getByRole('heading', {
        name: 'No About Content Set',
      })
    ).toBeVisible()
  })

  it('offers navigation after an error without directing users to the upstream project', async () => {
    await renderBrand(<GeneralError />)
    expect(
      screen.queryByRole('link', { name: 'Report an issue' })
    ).not.toBeInTheDocument()
    expect(screen.queryByText(/GitHub Issues/)).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Back to Home' })).toBeVisible()
  })

  it.each(['auth', 'public', 'inline', 'sidebar'] as const)(
    'renders the cropped RealYu wordmark SVG in the %s brand placement and links sidebar brand to /',
    async (placement) => {
      const surfaces = {
        auth: (
          <AuthLayout>
            <p>Sign in form</p>
          </AuthLayout>
        ),
        public: <HeaderLogo src={DEFAULT_LOGO} loading={false} logoLoaded />,
        inline: <SystemBrand variant='inline' />,
        sidebar: (
          <SidebarProvider>
            <SystemBrand />
          </SidebarProvider>
        ),
      }
      await renderBrand(surfaces[placement])
      const logo = screen.getByRole('img', { name: 'Realyu API' })
      expect(logo.tagName.toLowerCase()).toBe('svg')
      expect(logo).toHaveAttribute('data-logo-src', DEFAULT_LOGO)
      expect(logo).toHaveAttribute('viewBox', '0 0 1505 285')
      expect(logo).toBeVisible()

      if (
        placement === 'sidebar' ||
        placement === 'inline' ||
        placement === 'auth'
      ) {
        expect(
          screen.getByRole('link', { name: 'Realyu API' })
        ).toHaveAttribute('href', '/')
      }
    }
  )

  it('shows a configured non-RealYu logo directly as an uncropped img element', async () => {
    useSystemConfigStore.getState().setConfig({ logo: '/custom-wordmark.png' })
    await renderBrand(
      <AuthLayout>
        <p>Sign in form</p>
      </AuthLayout>
    )
    const customLogo = screen.getByRole('img', { name: 'Realyu API' })
    expect(customLogo.tagName.toLowerCase()).toBe('img')
    expect(customLogo).toHaveAttribute('src', '/custom-wordmark.png')
  })

  it('falls back to the cropped RealYu wordmark when a placement has no configured image', () => {
    render(<HeaderLogo src='' loading={false} logoLoaded={false} />)
    const logo = screen.getByRole('img', { name: 'Realyu API' })
    expect(logo.tagName.toLowerCase()).toBe('svg')
    expect(logo).toHaveAttribute('data-logo-src', DEFAULT_LOGO)
  })

  it('applies /brand/favicon.ico as the default browser tab icon', () => {
    expect(DEFAULT_FAVICON).toBe('/brand/favicon.ico')
    const placeholder = document.createElement('link')
    placeholder.rel = 'icon'
    placeholder.href = 'data:,'
    document.head.appendChild(placeholder)

    applyFaviconToDom(DEFAULT_FAVICON)
    expect(document.querySelector('link[rel="icon"]')).toHaveAttribute(
      'href',
      '/brand/favicon.ico'
    )
  })
})
