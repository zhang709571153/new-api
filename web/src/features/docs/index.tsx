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
import { useQuery } from '@tanstack/react-query'
import { useLocation, useNavigate, useSearch } from '@tanstack/react-router'
import { Download } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { PublicLayout } from '@/components/layout'
import { OsBrandIcon, SetupClientIcon } from '@/components/realyu-brand-icons'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { getWorkspaceTeam } from '@/features/workspace/api'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth-store'

import { ApiAddresses } from './components/api-addresses'
import { ClientManualConfig } from './components/client-manual-config'
import { ConnectSteps } from './components/connect-steps'
import { DownloadCard } from './components/download-card'
import { Faq } from './components/faq'
import { ManualConnection } from './components/manual-connection'
import { SetupPanel } from './components/setup-panel'
import { StartUsing } from './components/start-using'
import { VideoDocsGuide } from './components/video-docs-guide'
import {
  DOCS_CLIENTS,
  DOCS_GUIDE_MODES,
  DOCS_PLATFORMS,
  defaultDocsPlatform,
  parseDocsClient,
  parseDocsGuideMode,
  parseDocsPlatform,
} from './constants'
import { useSetupCommand } from './hooks/use-setup-command'
import type {
  DocsClient,
  DocsGuideMode,
  DocsPlatform,
  DocsScope,
} from './types'

const NAV_LINK_CLASS =
  'text-muted-foreground hover:bg-accent hover:text-foreground focus-visible:ring-ring inline-flex items-center gap-2 rounded-lg px-3 py-2 text-left text-sm font-medium transition-colors focus-visible:ring-2 focus-visible:outline-none'
const NAV_LINK_ACTIVE_CLASS =
  'bg-sky-50 text-[#0077b6] dark:bg-sky-950/60 dark:text-sky-300'

export function DocsPage() {
  const { t } = useTranslation()
  const search = useSearch({ from: '/docs/' })
  const navigate = useNavigate()
  const location = useLocation()
  const userId = useAuthStore((state) => state.auth.user?.id)
  const authenticated = Boolean(userId)
  const guideMode = parseDocsGuideMode(search.guide)
  const isVideoGuide = guideMode === 'video'
  const client = parseDocsClient(search.client)
  const platform = parseDocsPlatform(search.platform) ?? defaultDocsPlatform()
  const [scope, setScope] = useState<DocsScope>('personal')
  const setupClient = client === 'other' ? 'codex' : client
  const setup = useSetupCommand(platform, setupClient, scope)
  const teamQuery = useQuery({
    queryKey: ['workspace-team', userId],
    queryFn: getWorkspaceTeam,
    enabled: authenticated && scope === 'team',
  })
  const team = teamQuery.data?.team ?? null
  const teamReady = scope === 'personal' || Boolean(team)
  const loginHref = location.href

  const selectClient = (next: DocsClient) => {
    void navigate({
      to: '/docs',
      search: (previous) => ({
        ...previous,
        client: next,
        guide: undefined,
      }),
      replace: true,
    })
  }

  const selectPlatform = (next: DocsPlatform) => {
    void navigate({
      to: '/docs',
      search: (previous) => ({
        ...previous,
        platform: next,
        guide: undefined,
      }),
      replace: true,
    })
  }

  const selectGuideMode = (next: DocsGuideMode) => {
    void navigate({
      to: '/docs',
      search: (previous) => ({
        ...previous,
        guide: next === 'video' ? 'video' : undefined,
      }),
      replace: true,
    })
  }

  return (
    <PublicLayout showMainContainer={false}>
      <div className='mx-auto grid w-full max-w-7xl min-w-0 gap-7 px-4 pt-24 pb-10 sm:px-6 lg:grid-cols-[200px_minmax(0,1fr)]'>
        <aside
          className='min-w-0 lg:sticky lg:top-24 lg:self-start'
          data-testid='docs-navigation'
        >
          <p className='text-muted-foreground mb-2.5 text-xs font-semibold tracking-widest uppercase'>
            {t('Getting started')}
          </p>
          <nav
            className='flex flex-wrap gap-1 lg:flex-col'
            aria-label={t('Agent documentation')}
          >
            {DOCS_CLIENTS.slice(0, 3).map((item) => (
              <button
                key={item.value}
                type='button'
                className={cn(
                  NAV_LINK_CLASS,
                  !isVideoGuide &&
                    client === item.value &&
                    NAV_LINK_ACTIVE_CLASS
                )}
                aria-current={
                  !isVideoGuide && client === item.value ? 'page' : undefined
                }
                onClick={() => selectClient(item.value)}
              >
                <SetupClientIcon client={item.value} size={16} />
                <span className='truncate'>{t(item.labelKey)}</span>
              </button>
            ))}

            <a
              href='#downloads'
              onClick={() => {
                if (isVideoGuide || client === 'other') {
                  selectClient('codex')
                }
              }}
              className={NAV_LINK_CLASS}
            >
              <Download className='size-4 shrink-0' />
              <span className='truncate'>{t('RealYu Installer')}</span>
            </a>

            {DOCS_CLIENTS.slice(3).map((item) => (
              <button
                key={item.value}
                type='button'
                className={cn(
                  NAV_LINK_CLASS,
                  !isVideoGuide &&
                    client === item.value &&
                    NAV_LINK_ACTIVE_CLASS
                )}
                aria-current={
                  !isVideoGuide && client === item.value ? 'page' : undefined
                }
                onClick={() => selectClient(item.value)}
              >
                {item.value !== 'other' && (
                  <SetupClientIcon client={item.value} size={16} />
                )}
                <span className='truncate'>{t(item.labelKey)}</span>
              </button>
            ))}
          </nav>

          <p className='text-muted-foreground border-border mt-4 mb-2 border-t pt-4 text-xs font-semibold tracking-widest uppercase'>
            {t('Use API')}
          </p>
          <nav
            className='flex flex-wrap gap-1 lg:flex-col'
            aria-label={t('Model APIs')}
          >
            <a
              href='#api-addresses'
              onClick={() => {
                if (isVideoGuide) selectGuideMode('agent')
              }}
              className={NAV_LINK_CLASS}
            >
              {t('API Docs Hub')}
            </a>
            <a
              href='#api-addresses'
              onClick={() => {
                if (isVideoGuide) selectGuideMode('agent')
              }}
              className={NAV_LINK_CLASS}
            >
              {t('Audio & Speech')}
            </a>
            <button
              type='button'
              className={cn(
                NAV_LINK_CLASS,
                isVideoGuide && NAV_LINK_ACTIVE_CLASS
              )}
              aria-current={isVideoGuide ? 'page' : undefined}
              onClick={() => selectGuideMode('video')}
            >
              {t('Video & Task API')}
            </button>
          </nav>

          <nav
            className='border-border mt-4 flex flex-wrap gap-1 border-t pt-4 lg:flex-col'
            aria-label={t('On this page')}
          >
            {isVideoGuide ? (
              <>
                <a href='#video-models' className={NAV_LINK_CLASS}>
                  {t('Supported video models')}
                </a>
                <a href='#video-quickstart' className={NAV_LINK_CLASS}>
                  {t('Quickstart & async workflow')}
                </a>
                <a href='#video-parameters' className={NAV_LINK_CLASS}>
                  {t('Request parameters')}
                </a>
                <a href='#video-endpoints' className={NAV_LINK_CLASS}>
                  {t('Video & async task endpoints')}
                </a>
              </>
            ) : (
              <>
                <a href='#api-addresses' className={NAV_LINK_CLASS}>
                  {t('API addresses')}
                </a>
                {client !== 'other' && (
                  <a href='#first-conversation' className={NAV_LINK_CLASS}>
                    {t('How to write your first message?')}
                  </a>
                )}
                {client !== 'other' && (
                  <a href='#common-questions' className={NAV_LINK_CLASS}>
                    {t('Need help?')}
                  </a>
                )}
              </>
            )}
          </nav>
        </aside>

        <article className='min-w-0 space-y-6'>
          <header className='flex flex-wrap items-center justify-between gap-3'>
            <h1 className='text-3xl font-semibold tracking-tight'>
              {isVideoGuide
                ? t('Video & Multimodal Async Task API')
                : t('Download and connect')}
            </h1>
            <Tabs
              value={guideMode}
              onValueChange={(value) =>
                selectGuideMode(parseDocsGuideMode(value))
              }
            >
              <TabsList aria-label={t('Documentation mode')}>
                {DOCS_GUIDE_MODES.map((item) => (
                  <TabsTrigger key={item.value} value={item.value}>
                    {t(item.labelKey)}
                  </TabsTrigger>
                ))}
              </TabsList>
            </Tabs>
          </header>

          {isVideoGuide ? (
            <VideoDocsGuide />
          ) : (
            <>
              <div className='flex flex-wrap items-center gap-3'>
                <Tabs
                  value={client}
                  onValueChange={(value) =>
                    selectClient(parseDocsClient(value))
                  }
                >
                  <TabsList
                    className='h-auto flex-wrap'
                    aria-label={t('Application')}
                  >
                    {DOCS_CLIENTS.map((item) => (
                      <TabsTrigger
                        key={item.value}
                        value={item.value}
                        className='gap-1.5'
                      >
                        {item.value !== 'other' && (
                          <SetupClientIcon client={item.value} size={15} />
                        )}
                        <span>{t(item.labelKey)}</span>
                      </TabsTrigger>
                    ))}
                  </TabsList>
                </Tabs>
                {client !== 'other' && (
                  <Tabs
                    value={platform}
                    onValueChange={(value) =>
                      selectPlatform(parseDocsPlatform(value) ?? 'windows')
                    }
                  >
                    <TabsList aria-label={t('Operating system')}>
                      {DOCS_PLATFORMS.map((item) => (
                        <TabsTrigger
                          key={item.value}
                          value={item.value}
                          className='gap-1.5'
                        >
                          <OsBrandIcon
                            os={item.value === 'windows' ? 'windows' : 'macos'}
                            size={14}
                          />
                          <span>{t(item.labelKey)}</span>
                        </TabsTrigger>
                      ))}
                    </TabsList>
                  </Tabs>
                )}
              </div>

              {client === 'other' ? (
                <ManualConnection />
              ) : (
                <>
                  <div className='grid min-w-0 gap-5 lg:grid-cols-[minmax(0,0.82fr)_minmax(0,1.18fr)]'>
                    <div className='min-w-0'>
                      <DownloadCard client={client} platform={platform}>
                        <SetupPanel
                          client={client}
                          platform={platform}
                          authenticated={authenticated}
                          loginHref={loginHref}
                          scope={scope}
                          onScopeChange={setScope}
                          team={team}
                          teamLoading={teamQuery.isPending}
                          teamFailed={teamQuery.isError}
                          onRetryTeam={() => void teamQuery.refetch()}
                          setup={setup}
                        />
                      </DownloadCard>
                    </div>
                    <ConnectSteps
                      client={client}
                      platform={platform}
                      authenticated={authenticated}
                      scope={scope}
                      teamReady={teamReady}
                      loginHref={loginHref}
                      setup={setup}
                    />
                  </div>
                  <StartUsing client={client} />
                  <ClientManualConfig client={client} platform={platform} />
                  <ApiAddresses />
                  <Faq />
                </>
              )}
            </>
          )}
        </article>
      </div>
    </PublicLayout>
  )
}
