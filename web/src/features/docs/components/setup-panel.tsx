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
import { Link } from '@tanstack/react-router'
import { Check, Copy, Eye, EyeOff } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import type { TeamInfo } from '@/features/workspace/api'

import { DOCS_LINKS } from '../constants'
import type { SetupCommandState } from '../hooks/use-setup-command'
import { getDocsSetupCommandPreview } from '../lib/setup-command'
import type { DocsClient, DocsPlatform, DocsScope } from '../types'
import { TeamScope } from './team-scope'

export function SetupPanel(props: {
  client: DocsClient
  platform: DocsPlatform
  authenticated: boolean
  loginHref: string
  scope: DocsScope
  onScopeChange: (scope: DocsScope) => void
  team: TeamInfo | null
  teamLoading: boolean
  teamFailed: boolean
  onRetryTeam: () => void
  setup: SetupCommandState
}) {
  const { t } = useTranslation()
  const teamReady = props.scope === 'personal' || Boolean(props.team)
  let heading = t('Copy your setup command')
  if (props.client === 'other') {
    heading = t('Advanced configuration')
  } else if (props.scope === 'team' && !props.team) {
    heading = t('Team setup')
  }
  const copyLabel =
    props.platform === 'windows'
      ? t('Copy PowerShell command')
      : t('Copy macOS / Linux command')

  const commandPreview =
    props.client === 'other'
      ? ''
      : (props.setup.revealedCommand ??
        getDocsSetupCommandPreview({
          client: props.client,
          platform: props.platform,
          scope: props.scope,
        }))

  return (
    <section className='min-w-0 space-y-3' data-testid='docs-setup-panel'>
      <h3 className='text-sm font-semibold'>{heading}</h3>
      {props.authenticated ? (
        <>
          <Tabs
            value={props.scope}
            onValueChange={(value) => props.onScopeChange(value as DocsScope)}
          >
            <TabsList aria-label={t('Usage scope')}>
              <TabsTrigger value='personal'>{t('Personal use')}</TabsTrigger>
              <TabsTrigger value='team'>{t('Team use')}</TabsTrigger>
            </TabsList>
          </Tabs>
          {props.scope === 'team' && (
            <TeamScope
              team={props.team}
              loading={props.teamLoading}
              failed={props.teamFailed}
              onRetry={props.onRetryTeam}
              createTeamHref={DOCS_LINKS.team}
            />
          )}
          {teamReady ? (
            <div className='space-y-2.5'>
              <div
                role='group'
                aria-label={t('Setup command')}
                className='bg-muted/60 flex min-w-0 flex-col overflow-hidden rounded-xl border'
              >
                <pre className='max-w-full overflow-x-auto p-3.5 text-xs leading-relaxed'>
                  <code>{commandPreview}</code>
                </pre>
              </div>
              <div className='flex items-center gap-2'>
                <button
                  type='button'
                  disabled={props.setup.pending}
                  aria-label={props.setup.copied ? t('Copied') : copyLabel}
                  onClick={props.setup.copy}
                  className='inline-flex min-h-10 flex-1 items-center justify-center gap-2 rounded-full bg-[#0077b6] px-4 py-2 text-xs font-semibold text-white shadow-xs transition-colors hover:bg-[#00649a] disabled:pointer-events-none disabled:opacity-50 dark:bg-sky-600 dark:hover:bg-sky-500'
                >
                  {props.setup.copied ? (
                    <Check className='size-3.5' />
                  ) : (
                    <Copy className='size-3.5' />
                  )}
                  <span>{props.setup.copied ? t('Copied') : copyLabel}</span>
                </button>
                {typeof props.setup.toggleReveal === 'function' && (
                  <button
                    type='button'
                    disabled={props.setup.pending}
                    aria-label={
                      props.setup.isRevealed
                        ? t('Hide key in command')
                        : t('Show key in command')
                    }
                    title={
                      props.setup.isRevealed
                        ? t('Hide key in command')
                        : t('Show key in command')
                    }
                    onClick={props.setup.toggleReveal}
                    className='border-border bg-background text-muted-foreground hover:bg-accent hover:text-foreground inline-flex size-10 shrink-0 items-center justify-center rounded-full border transition-colors disabled:opacity-50'
                  >
                    {props.setup.isRevealed ? (
                      <EyeOff className='size-4' />
                    ) : (
                      <Eye className='size-4' />
                    )}
                  </button>
                )}
              </div>
              {props.setup.error && (
                <p role='alert' className='text-destructive text-sm'>
                  {props.setup.error}
                </p>
              )}
            </div>
          ) : (
            <p className='text-muted-foreground text-sm'>
              {t('Join or create a team before copying its setup command.')}
            </p>
          )}
        </>
      ) : (
        <>
          <p className='text-muted-foreground text-sm leading-6'>
            {props.client === 'other'
              ? t('Sign in to configure a client with your API key.')
              : t(
                  'Sign in to copy your personal or team setup command here.'
                )}
          </p>
          <Button
            className='w-full rounded-full bg-[#0077b6] text-white hover:bg-[#00649a]'
            role='link'
            render={
              <Link to='/sign-in' search={{ redirect: props.loginHref }} />
            }
          >
            {t('Sign in to copy')}
          </Button>
        </>
      )}
    </section>
  )
}
