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
import { Link, useLocation } from '@tanstack/react-router'
import type { TFunction } from 'i18next'
import { BookOpen } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { ConfigDrawer } from '@/components/config-drawer'
import { LanguageSwitcher } from '@/components/language-switcher'
import { NotificationPopover } from '@/components/notification-popover'
import { ProfileDropdown } from '@/components/profile-dropdown'
import { Search } from '@/components/search'
import { ThemeSwitch } from '@/components/theme-switch'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { useNotifications } from '@/hooks/use-notifications'
import { useStatus } from '@/hooks/use-status'
import { useTopNavLinks } from '@/hooks/use-top-nav-links'
import { parseHeaderNavModulesFromStatus } from '@/lib/nav-modules'
import { ROLE } from '@/lib/roles'
import { useAuthStore } from '@/stores/auth-store'

import { defaultTopNavLinks } from '../config/top-nav.config'
import { normalizeHref } from '../lib/url-utils'
import type { TopNavLink } from '../types'
import { Header } from './header'
import { SystemBrand } from './system-brand'
import { TopNav } from './top-nav'

type AppHeaderProps = {
  /**
   * Custom navigation links, only rendered when `showTopNav` is explicitly enabled
   */
  navLinks?: TopNavLink[]
  /**
   * Whether to show top horizontal navigation bar inside the console header
   * @default false
   */
  showTopNav?: boolean
  /**
   * Optional explicit page title; falls back to the current route's title
   */
  pageTitle?: React.ReactNode
  /**
   * Left content, overrides the default page title if provided
   */
  leftContent?: React.ReactNode
  /**
   * Whether to show quick link to `/docs`
   * @default true
   */
  showDocsLink?: boolean
  /**
   * Whether to show search box
   * @default true
   */
  showSearch?: boolean
  /**
   * Custom right content, overrides default right content if provided
   */
  rightContent?: React.ReactNode
  /**
   * Whether to show notification button
   * @default true
   */
  showNotifications?: boolean
  /**
   * Whether to show config drawer
   * @default true
   */
  showConfigDrawer?: boolean
  /**
   * Whether to show profile dropdown
   * @default true
   */
  showProfileDropdown?: boolean
  /**
   * Optional extra className for `<Header>`
   */
  className?: string
}

function resolveConsolePageTitle(
  pathname: string,
  href: string,
  t: TFunction
): string {
  const cleanPath = normalizeHref(pathname)
  const query = href.includes('?') ? href.split('?', 2)[1] : ''
  const searchParams = new URLSearchParams(query)

  if (cleanPath === '/dashboard/models') return t('Operations Overview')
  if (cleanPath === '/dashboard/users') return t('User Analytics')
  if (cleanPath === '/dashboard' || cleanPath === '/dashboard/overview') {
    return t('Workspace')
  }
  if (cleanPath === '/docs' || cleanPath.startsWith('/docs/')) {
    return t('Documentation')
  }
  if (
    cleanPath === '/usage' ||
    (cleanPath === '/usage-logs/common' && searchParams.get('scope') === 'self')
  ) {
    return t('Usage Records')
  }
  if (cleanPath === '/usage-logs/task' || cleanPath === '/usage-logs/drawing') {
    return t('Task Logs')
  }
  if (cleanPath === '/usage-logs/audit') return t('Audit Logs')
  if (cleanPath === '/usage-logs' || cleanPath === '/usage-logs/common') {
    return t('All Usage Logs')
  }
  if (
    cleanPath === '/wallet' ||
    cleanPath === '/purchase' ||
    cleanPath === '/orders'
  ) {
    return t('Top Up')
  }
  if (cleanPath === '/affiliate') return t('Referral Program')
  if (cleanPath === '/pricing' || cleanPath.startsWith('/pricing/')) {
    return t('Model Price Card')
  }
  if (cleanPath === '/team') return t('My Team')
  if (cleanPath === '/keys') return t('API Keys')
  if (cleanPath === '/monitor') return t('Model Availability')
  if (cleanPath === '/playground') return t('Playground')
  if (
    cleanPath === '/chat' ||
    cleanPath.startsWith('/chat/') ||
    cleanPath === '/chat2link'
  ) {
    return t('Chat')
  }
  if (cleanPath === '/profile') return t('Profile')
  if (cleanPath === '/security') return t('Security & Access')
  if (cleanPath === '/users') return t('User Management')
  if (cleanPath === '/supplier') return t('Team Management')
  if (cleanPath === '/channels') return t('Upstream Accounts')
  if (cleanPath === '/models' || cleanPath.startsWith('/models/')) {
    return t('Models & Pricing')
  }
  if (cleanPath === '/subscriptions') return t('Subscription Plans')
  if (cleanPath === '/redemption-codes') return t('Redemption Codes')
  if (cleanPath === '/task-plugins') return t('Task Plugins')
  if (cleanPath === '/request-processing') return t('Request Processing')
  if (cleanPath === '/system-info') return t('System Info')
  if (cleanPath === '/system-settings/billing/group-pricing') {
    return t('Auto Groups')
  }
  if (cleanPath === '/system-settings/operations/alerts') {
    return t('Performance Metrics')
  }
  if (
    cleanPath === '/system-settings' ||
    cleanPath.startsWith('/system-settings/')
  ) {
    return t('System Settings')
  }
  return t('Workspace')
}

export function AppHeader(props: AppHeaderProps) {
  const { t } = useTranslation()
  const { status } = useStatus()
  const userRole = useAuthStore((state) => state.auth.user?.role)
  const location = useLocation({
    select: (loc) => ({ pathname: loc.pathname, href: loc.href }),
  })

  const navLinks = props.navLinks ?? defaultTopNavLinks
  const showTopNav = props.showTopNav === true
  const showDocsLink = props.showDocsLink !== false
  const showSearch = props.showSearch !== false
  const showNotifications = props.showNotifications !== false
  const showConfigDrawer = props.showConfigDrawer !== false
  const showProfileDropdown = props.showProfileDropdown !== false
  const isAdmin = (userRole ?? ROLE.GUEST) >= ROLE.ADMIN

  const modules = parseHeaderNavModulesFromStatus(
    status as Record<string, unknown> | null
  )
  const rawDocsLink =
    typeof status?.docs_link === 'string' ? status.docs_link.trim() : ''
  const isDefaultUpstreamDocs = /^https?:\/\/docs\.newapi\.pro\/?$/i.test(
    rawDocsLink
  )
  const externalDocsLink = isDefaultUpstreamDocs ? '' : rawDocsLink
  const docsAllowed = showDocsLink && modules?.docs !== false

  const dynamicLinks = useTopNavLinks()
  const links =
    props.navLinks ?? (dynamicLinks.length > 0 ? dynamicLinks : navLinks)

  const notifications = useNotifications()
  const resolvedTitle =
    props.pageTitle ??
    resolveConsolePageTitle(location.pathname, location.href, t)

  return (
    <Header className={props.className}>
      <div className='flex min-w-0 flex-1 items-center gap-2'>
        <div
          className='max-w-32 min-w-0 shrink-0 md:hidden'
          data-slot='app-header-mobile-brand'
        >
          <SystemBrand variant='inline' />
        </div>
        {props.leftContent ?? (
          <span
            data-slot='app-header-title'
            className='text-foreground hidden truncate text-base font-semibold tracking-tight sm:block sm:text-lg'
          >
            {resolvedTitle}
          </span>
        )}
      </div>

      {props.rightContent ?? (
        <div className='ms-auto flex shrink-0 items-center gap-1 sm:gap-2'>
          {showTopNav && (
            <div className='me-1 hidden 2xl:block'>
              <TopNav links={links} />
            </div>
          )}
          {showNotifications && (
            <NotificationPopover
              open={notifications.popoverOpen}
              onOpenChange={notifications.setPopoverOpen}
              unreadCount={notifications.unreadCount}
              activeTab={notifications.activeTab}
              onTabChange={notifications.setActiveTab}
              notice={notifications.notice}
              announcements={notifications.announcements}
              loading={notifications.loading}
            />
          )}
          {docsAllowed &&
            (externalDocsLink ? (
              <Button
                variant='ghost'
                size='sm'
                role='link'
                className='text-muted-foreground hover:text-foreground hidden h-9 gap-1.5 rounded-lg px-2.5 text-sm font-medium sm:inline-flex'
                render={
                  <a
                    href={externalDocsLink}
                    target='_blank'
                    rel='noopener noreferrer'
                  />
                }
              >
                <BookOpen className='size-4' aria-hidden='true' />
                <span>{t('Documentation')}</span>
              </Button>
            ) : (
              <Button
                variant='ghost'
                size='sm'
                role='link'
                className='text-muted-foreground hover:text-foreground hidden h-9 gap-1.5 rounded-lg px-2.5 text-sm font-medium sm:inline-flex'
                render={<Link to='/docs' />}
              >
                <BookOpen className='size-4' aria-hidden='true' />
                <span>{t('Documentation')}</span>
              </Button>
            ))}
          {showSearch && (
            <Search className='hidden w-8 flex-none sm:flex [&>span]:hidden sm:[&>span]:inline' />
          )}
          <LanguageSwitcher />
          <ThemeSwitch />
          {showConfigDrawer && (
            <span className='hidden sm:inline-flex'>
              <ConfigDrawer />
            </span>
          )}
          {showProfileDropdown && (
            <div className='flex items-center gap-1.5'>
              {isAdmin && (
                <Badge
                  variant='secondary'
                  className='hidden rounded-md px-1.5 py-0.5 text-[11px] font-medium md:inline-flex'
                >
                  {t('Admin')}
                </Badge>
              )}
              <ProfileDropdown />
            </div>
          )}
        </div>
      )}
    </Header>
  )
}
