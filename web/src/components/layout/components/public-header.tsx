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
import { Link, useNavigate, useRouterState } from '@tanstack/react-router'
import { X } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Dialog } from '@/components/dialog'
import { LanguageSwitcher } from '@/components/language-switcher'
import { NotificationPopover } from '@/components/notification-popover'
import { ProfileDropdown } from '@/components/profile-dropdown'
import { ThemeSwitch } from '@/components/theme-switch'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { useNotifications } from '@/hooks/use-notifications'
import { useStatus } from '@/hooks/use-status'
import { useSystemConfig } from '@/hooks/use-system-config'
import { useTopNavLinks } from '@/hooks/use-top-nav-links'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth-store'

import { defaultTopNavLinks } from '../config/top-nav.config'
import { splitNavHref } from '../lib/url-utils'
import type { TopNavLink } from '../types'
import { HeaderLogo } from './header-logo'

const AUTH_PROMPT_SECONDS = 5

type AuthPromptTarget = {
  title: string
  href: string
}

export interface PublicHeaderProps {
  navLinks?: TopNavLink[]
  mobileLinks?: TopNavLink[]
  navContent?: React.ReactNode
  showThemeSwitch?: boolean
  showLanguageSwitcher?: boolean
  logo?: React.ReactNode
  siteName?: string
  homeUrl?: string
  leftContent?: React.ReactNode
  rightContent?: React.ReactNode
  showNavigation?: boolean
  showAuthButtons?: boolean
  showNotifications?: boolean
  className?: string
}

export function PublicHeader(props: PublicHeaderProps) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { status } = useStatus()
  const { systemName, logo, loading, logoLoaded } = useSystemConfig()
  const user = useAuthStore((state) => state.auth.user)
  const dynamicLinks = useTopNavLinks()
  const notifications = useNotifications()
  const pathname = useRouterState({
    select: (state) => state.location.pathname,
  })

  const [mobileOpen, setMobileOpen] = useState(false)
  const [authPromptTarget, setAuthPromptTarget] =
    useState<AuthPromptTarget | null>(null)
  const [authPromptSecondsLeft, setAuthPromptSecondsLeft] =
    useState(AUTH_PROMPT_SECONDS)

  const homeUrl = props.homeUrl || '/'
  const displaySiteName = props.siteName || systemName
  const isAuthenticated = Boolean(user)
  const canRegister =
    status?.register_enabled !== false && !status?.self_use_mode_enabled
  const showNavigation = props.showNavigation !== false
  const showLanguageSwitcher = props.showLanguageSwitcher !== false
  const showThemeSwitch = props.showThemeSwitch !== false
  const showNotifications = props.showNotifications === true
  const showAuthButtons = props.showAuthButtons !== false

  const fallbackLinks =
    dynamicLinks.length > 0 ? dynamicLinks : defaultTopNavLinks
  const links = props.navLinks ?? fallbackLinks
  const mobileLinks = props.mobileLinks ?? links

  useEffect(() => {
    if (!mobileOpen) {
      document.body.style.overflow = ''
      return
    }
    document.body.style.overflow = 'hidden'
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setMobileOpen(false)
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => {
      document.body.style.overflow = ''
      window.removeEventListener('keydown', onKeyDown)
    }
  }, [mobileOpen])

  useEffect(() => {
    if (!authPromptTarget) return

    const intervalId = window.setInterval(() => {
      setAuthPromptSecondsLeft((seconds) => Math.max(seconds - 1, 0))
    }, 1000)

    const timeoutId = window.setTimeout(() => {
      const redirect = authPromptTarget.href
      setAuthPromptTarget(null)
      void navigate({ to: '/sign-in', search: { redirect } })
    }, AUTH_PROMPT_SECONDS * 1000)

    return () => {
      window.clearInterval(intervalId)
      window.clearTimeout(timeoutId)
    }
  }, [authPromptTarget, navigate])

  const closeAuthPrompt = useCallback(() => {
    setAuthPromptTarget(null)
    setAuthPromptSecondsLeft(AUTH_PROMPT_SECONDS)
  }, [])

  const navigateToSignIn = useCallback(() => {
    const redirect = authPromptTarget?.href || '/'
    setAuthPromptTarget(null)
    void navigate({ to: '/sign-in', search: { redirect } })
  }, [authPromptTarget?.href, navigate])

  const handleNavLinkClick = useCallback(
    (
      event: React.MouseEvent<HTMLAnchorElement>,
      link: TopNavLink,
      closeMobile = false
    ) => {
      if (link.disabled) {
        event.preventDefault()
        return
      }

      if (link.requiresAuth) {
        event.preventDefault()
        if (closeMobile) {
          setMobileOpen(false)
        }
        setAuthPromptSecondsLeft(AUTH_PROMPT_SECONDS)
        setAuthPromptTarget({
          title: t(link.title),
          href: link.href,
        })
        return
      }

      if (closeMobile) {
        setMobileOpen(false)
      }
    },
    [t]
  )

  return (
    <>
      <header
        className={cn(
          'bg-background/85 text-foreground border-border/50 fixed inset-x-0 top-0 z-50 border-b pt-[max(0.75rem,env(safe-area-inset-top,0px))] backdrop-blur-xl sm:pt-0',
          props.className
        )}
      >
        <nav className='mx-auto flex w-full max-w-6xl items-center justify-between gap-1 px-4 py-3 sm:gap-2 sm:px-8 sm:py-4'>
          <div className='flex min-w-0 items-center gap-3'>
            <Link
              to={homeUrl}
              aria-label={displaySiteName}
              className='focus-visible:ring-ring shrink-0 rounded-md outline-none focus-visible:ring-2'
            >
              {loading ? (
                <Skeleton className='h-7 w-32 sm:h-8 sm:w-36' />
              ) : (
                props.logo || (
                  <HeaderLogo
                    src={logo}
                    alt={displaySiteName}
                    loading={loading}
                    logoLoaded={logoLoaded}
                    className='h-7 w-auto sm:h-8'
                  />
                )
              )}
            </Link>
            {props.leftContent}
          </div>

          {showNavigation && (
            <div className='hidden min-w-0 items-center gap-1 lg:flex'>
              {props.navContent ??
                links.map((link) => {
                  const target = splitNavHref(link.href)
                  const isActive =
                    pathname === target.to ||
                    (target.to !== '/' && pathname.startsWith(`${target.to}/`))
                  if (link.external) {
                    return (
                      <a
                        key={`${link.title}:${link.href}`}
                        href={link.href}
                        title={t(link.title)}
                        target='_blank'
                        rel='noopener noreferrer'
                        aria-disabled={link.disabled}
                        tabIndex={link.disabled ? -1 : undefined}
                        onClick={(event) => handleNavLinkClick(event, link)}
                        className={cn(
                          'text-muted-foreground hover:text-foreground min-w-0 truncate rounded-lg px-3 py-1.5 text-sm font-medium transition-colors',
                          link.disabled && 'pointer-events-none opacity-50'
                        )}
                      >
                        {t(link.title)}
                      </a>
                    )
                  }
                  return (
                    <Link
                      key={`${link.title}:${link.href}`}
                      to={target.to}
                      search={target.search}
                      title={t(link.title)}
                      disabled={link.disabled}
                      aria-current={isActive ? 'page' : undefined}
                      onClick={(event) => handleNavLinkClick(event, link)}
                      className={cn(
                        'min-w-0 truncate rounded-lg px-3 py-1.5 text-sm font-medium transition-colors',
                        isActive
                          ? 'text-foreground bg-accent/60'
                          : 'text-muted-foreground hover:text-foreground',
                        link.disabled && 'pointer-events-none opacity-50'
                      )}
                    >
                      {t(link.title)}
                    </Link>
                  )
                })}
            </div>
          )}

          <div className='flex min-w-0 shrink-0 items-center gap-1 sm:gap-2'>
            {showLanguageSwitcher && <LanguageSwitcher />}
            {showThemeSwitch && <ThemeSwitch direct />}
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
            {props.rightContent}
            {showAuthButtons && (
              <>
                {loading && <Skeleton className='h-9 w-24 rounded-full' />}
                {!loading && isAuthenticated && (
                  <>
                    <Button
                      variant='outline'
                      size='sm'
                      className='hidden h-9 rounded-full px-4 text-sm font-medium sm:inline-flex'
                      role='link'
                      render={
                        <Link
                          to='/dashboard/$section'
                          params={{ section: 'overview' }}
                        />
                      }
                    >
                      {t('My workspace')}
                    </Button>
                    <ProfileDropdown />
                  </>
                )}
                {!loading && !isAuthenticated && (
                  <>
                    <Button
                      variant='ghost'
                      className='h-9 rounded-full px-3.5 text-sm font-medium'
                      role='link'
                      render={<Link to='/sign-in' />}
                    >
                      {t('Sign in')}
                    </Button>
                    {canRegister && (
                      <Button
                        className='hidden h-9 rounded-full bg-[#22b8df] px-4 text-sm font-semibold text-slate-950 hover:bg-[#50bfdc] sm:inline-flex'
                        role='link'
                        render={<Link to='/sign-up' />}
                      >
                        {t('Sign up')}
                      </Button>
                    )}
                  </>
                )}
              </>
            )}
            {showNavigation && mobileLinks.length > 0 && (
              <Button
                type='button'
                variant='ghost'
                size='icon'
                className='size-10 rounded-xl lg:hidden'
                onClick={() => setMobileOpen((prev) => !prev)}
                aria-label={t('Toggle navigation menu')}
                aria-expanded={mobileOpen}
                aria-controls='public-mobile-drawer'
              >
                <div className='relative size-4' aria-hidden='true'>
                  <span
                    className={cn(
                      'absolute inset-x-0 block h-[1.5px] origin-center rounded-full bg-current transition-all duration-300',
                      mobileOpen ? 'top-[7px] rotate-45' : 'top-[3px]'
                    )}
                  />
                  <span
                    className={cn(
                      'absolute inset-x-0 top-[7px] block h-[1.5px] rounded-full bg-current transition-all duration-300',
                      mobileOpen ? 'scale-x-0 opacity-0' : 'opacity-100'
                    )}
                  />
                  <span
                    className={cn(
                      'absolute inset-x-0 block h-[1.5px] origin-center rounded-full bg-current transition-all duration-300',
                      mobileOpen ? 'top-[7px] -rotate-45' : 'top-[11px]'
                    )}
                  />
                </div>
              </Button>
            )}
          </div>
        </nav>
      </header>

      {mobileOpen && (
        <div
          id='public-mobile-drawer'
          role='dialog'
          aria-modal='true'
          aria-label={t('Toggle navigation menu')}
          className='fixed inset-0 z-50 lg:hidden'
        >
          <div
            className='fixed inset-0 bg-black/40 backdrop-blur-xs'
            aria-hidden='true'
            onClick={() => setMobileOpen(false)}
          />
          <div className='bg-background border-border fixed inset-y-0 right-0 z-10 flex w-full max-w-xs flex-col justify-between border-l p-6 shadow-xl'>
            <div className='flex flex-col gap-5'>
              <div className='flex items-center justify-between'>
                <Link
                  to={homeUrl}
                  aria-label={displaySiteName}
                  onClick={() => setMobileOpen(false)}
                  className='shrink-0 rounded-md'
                >
                  <HeaderLogo
                    src={logo}
                    alt={displaySiteName}
                    loading={loading}
                    logoLoaded={logoLoaded}
                    className='h-7 w-auto'
                  />
                </Link>
                <Button
                  type='button'
                  variant='ghost'
                  size='icon'
                  onClick={() => setMobileOpen(false)}
                  aria-label={t('Close menu')}
                >
                  <X className='size-5' aria-hidden='true' />
                </Button>
              </div>

              <nav className='flex flex-col gap-1'>
                {mobileLinks.map((link) => {
                  const target = splitNavHref(link.href)
                  const isActive =
                    pathname === target.to ||
                    (target.to !== '/' && pathname.startsWith(`${target.to}/`))
                  const linkClassName = cn(
                    'flex items-center rounded-lg px-3 py-2.5 text-base font-medium transition-colors',
                    isActive
                      ? 'bg-accent text-foreground'
                      : 'text-muted-foreground hover:bg-accent/50 hover:text-foreground',
                    link.disabled && 'pointer-events-none opacity-50'
                  )
                  if (link.external) {
                    return (
                      <a
                        key={`${link.title}:${link.href}`}
                        href={link.href}
                        target='_blank'
                        rel='noopener noreferrer'
                        aria-disabled={link.disabled}
                        tabIndex={link.disabled ? -1 : undefined}
                        onClick={(event) =>
                          handleNavLinkClick(event, link, true)
                        }
                        className={linkClassName}
                      >
                        {t(link.title)}
                      </a>
                    )
                  }
                  return (
                    <Link
                      key={`${link.title}:${link.href}`}
                      to={target.to}
                      search={target.search}
                      disabled={link.disabled}
                      aria-current={isActive ? 'page' : undefined}
                      onClick={(event) => handleNavLinkClick(event, link, true)}
                      className={linkClassName}
                    >
                      {t(link.title)}
                    </Link>
                  )
                })}
              </nav>
            </div>

            {showAuthButtons && (
              <div className='border-border flex flex-col gap-2.5 border-t pt-4'>
                {isAuthenticated ? (
                  <Button
                    className='h-11 w-full rounded-xl'
                    role='link'
                    render={
                      <Link
                        to='/dashboard/$section'
                        params={{ section: 'overview' }}
                        onClick={() => setMobileOpen(false)}
                      />
                    }
                  >
                    {t('My workspace')}
                  </Button>
                ) : (
                  <>
                    {canRegister && (
                      <Button
                        className='h-11 w-full rounded-xl bg-[#22b8df] font-semibold text-slate-950 hover:bg-[#50bfdc]'
                        role='link'
                        render={
                          <Link
                            to='/sign-up'
                            onClick={() => setMobileOpen(false)}
                          />
                        }
                      >
                        {t('Sign up')}
                      </Button>
                    )}
                    <Button
                      variant='outline'
                      className='h-11 w-full rounded-xl'
                      role='link'
                      render={
                        <Link
                          to='/sign-in'
                          onClick={() => setMobileOpen(false)}
                        />
                      }
                    >
                      {t('Sign in')}
                    </Button>
                  </>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      <Dialog
        open={Boolean(authPromptTarget)}
        onOpenChange={(open) => {
          if (!open) {
            closeAuthPrompt()
          }
        }}
        title={t('Sign in required')}
        description={t('Please sign in to view {{module}}.', {
          module: authPromptTarget?.title || '',
        })}
        contentClassName='sm:max-w-md'
        contentHeight='auto'
        footer={
          <>
            <Button variant='outline' onClick={closeAuthPrompt}>
              {t('Cancel')}
            </Button>
            <Button onClick={navigateToSignIn}>{t('Sign in now')}</Button>
          </>
        }
      >
        <div className='bg-muted/40 text-muted-foreground rounded-lg px-3 py-2 text-sm'>
          {t('Redirecting to sign in in {{seconds}} seconds.', {
            seconds: authPromptSecondsLeft,
          })}
        </div>
      </Dialog>
    </>
  )
}
