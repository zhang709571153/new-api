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
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { Check, Copy, Download, Eye, EyeOff, Users } from 'lucide-react'
import { useId, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { CopyButton } from '@/components/copy-button'
import { OsBrandIcon, SetupClientIcon } from '@/components/realyu-brand-icons'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  buildSetupCommand,
  getSetupCommandPreview,
  type SetupClient,
  type SetupClientTab,
  type SetupPlatform,
  type SetupScope,
} from '@/features/dashboard/components/overview/setup-command'
import { getServerErrorMessage } from '@/lib/server-error-message'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth-store'

import {
  isTeamSeatsFullError,
  joinWorkspaceTeam,
  revealPersonalKey,
  type PersonalKey,
  type TeamInfo,
} from './api'
import { PersonalKeyCard } from './personal-key'
import {
  REALYU_PRIMARY_PILL_CLASS,
  REALYU_SECONDARY_PILL_CLASS,
} from './realyu-format'

const SETUP_CLIENTS: Array<{
  value: SetupClientTab
  label: string
  translate?: boolean
}> = [
  { value: 'codex', label: 'ChatGPT' },
  { value: 'claude', label: 'Claude' },
  { value: 'antigravity', label: 'Gemini' },
  { value: 'workbuddy', label: 'WorkBuddy' },
  { value: 'other', label: 'Other', translate: true },
]

function detectDefaultPlatform(): SetupPlatform {
  if (
    typeof navigator !== 'undefined' &&
    /Macintosh|Mac OS X/.test(navigator.userAgent)
  ) {
    return 'unix'
  }
  return 'windows'
}

export interface WorkspaceQuickSetupCardProps {
  userId: number
  apiKey?: PersonalKey | null
  hasKey: boolean
  team?: TeamInfo | null
  fixedScope?: SetupScope
  title?: string
  showMyTeamLink?: boolean
  defaultPlatform?: SetupPlatform
  className?: string
  onTeamJoined?: () => void
}

export function WorkspaceQuickSetupCard({
  userId,
  apiKey = null,
  hasKey,
  team = null,
  fixedScope,
  title,
  showMyTeamLink = true,
  defaultPlatform,
  className,
  onTeamJoined,
}: WorkspaceQuickSetupCardProps) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const controlId = useId()

  const [scope, setScope] = useState<SetupScope>(fixedScope ?? 'personal')
  const activeScope = fixedScope ?? scope
  const [clientTab, setClientTab] = useState<SetupClientTab>('codex')
  const [platform, setPlatform] = useState<SetupPlatform>(
    () => defaultPlatform ?? detectDefaultPlatform()
  )
  const [revealedState, setRevealedState] = useState<{
    contextKey: string
    key: string
  } | null>(null)
  const [copiedSignature, setCopiedSignature] = useState<string | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const [joinCode, setJoinCode] = useState('')
  const [joinValidationError, setJoinValidationError] = useState('')

  const contextKey = `${userId}:${activeScope}:${apiKey?.id ?? 0}`
  const revealedKey =
    revealedState?.contextKey === contextKey ? revealedState.key : ''
  const currentSignature = `${contextKey}:${clientTab}:${platform}`

  const revealMutation = useMutation({
    gcTime: 0,
    mutationFn: async (mode: 'copy' | 'toggle-reveal') => {
      setActionError(null)
      if (mode === 'toggle-reveal' && revealedKey) {
        setRevealedState(null)
        return null
      }
      if (
        !hasKey ||
        !userId ||
        useAuthStore.getState().auth.user?.id !== userId
      ) {
        throw new Error(t('Unable to copy setup command. Please try again.'))
      }
      const key = await revealPersonalKey()
      if (useAuthStore.getState().auth.user?.id !== userId) {
        return null
      }
      const activeClient: SetupClient =
        clientTab === 'other' ? 'codex' : clientTab
      const cmd = buildSetupCommand(platform, key, activeClient, activeScope)

      if (mode === 'copy') {
        await navigator.clipboard.writeText(cmd)
        return { mode, signature: currentSignature }
      }
      return { mode, key, targetContextKey: contextKey }
    },
    onSuccess: (result) => {
      if (!result) return
      if (result.mode === 'copy' && result.signature) {
        setCopiedSignature(result.signature)
      } else if (
        result.mode === 'toggle-reveal' &&
        result.key &&
        result.targetContextKey
      ) {
        setRevealedState({
          contextKey: result.targetContextKey,
          key: result.key,
        })
      }
    },
    onError: () => {
      setCopiedSignature(null)
      setActionError(t('Unable to copy setup command. Please try again.'))
    },
  })

  const joinMutation = useMutation({
    gcTime: 0,
    mutationFn: (code: string) => joinWorkspaceTeam(code),
    onSuccess: async () => {
      setJoinCode('')
      setJoinValidationError('')
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['workspace'] }),
        queryClient.invalidateQueries({ queryKey: ['workspace-team'] }),
      ])
      onTeamJoined?.()
    },
  })

  const handleJoinSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const trimmed = joinCode.trim()
    if (trimmed.length < 32 || trimmed.length > 128) {
      setJoinValidationError(t('Enter a valid invite code'))
      return
    }
    setJoinValidationError('')
    joinMutation.mutate(trimmed)
  }

  const origin =
    typeof window !== 'undefined' && window.location.origin
      ? window.location.origin
      : 'https://api.realyu.fun'

  const activeClient: SetupClient = clientTab === 'other' ? 'codex' : clientTab
  let displayedCommand = getSetupCommandPreview(
    platform,
    activeClient,
    activeScope
  )
  if (revealedKey) {
    try {
      displayedCommand = buildSetupCommand(
        platform,
        revealedKey,
        activeClient,
        activeScope
      )
    } catch {
      displayedCommand = getSetupCommandPreview(
        platform,
        activeClient,
        activeScope
      )
    }
  }

  const isCopied = copiedSignature === currentSignature
  const copyButtonText =
    platform === 'windows'
      ? t('Copy PowerShell command')
      : t('Copy Terminal command')

  let reopenHint = t('Reopen ChatGPT after configuration completes.')
  if (clientTab === 'claude') {
    reopenHint = t('Reopen Claude App or run claude in terminal after setup.')
  } else if (clientTab === 'antigravity') {
    reopenHint = t('Reopen Antigravity after configuration completes.')
  } else if (clientTab === 'workbuddy') {
    reopenHint = t('Reopen WorkBuddy after configuration completes.')
  }

  let joinServerError = ''
  if (joinMutation.error) {
    if (isTeamSeatsFullError(joinMutation.error)) {
      joinServerError = t(
        'This team has reached its seat limit. Ask the team owner to free a seat or upgrade the team plan.'
      )
    } else {
      joinServerError = getServerErrorMessage(
        joinMutation.error,
        t('Unable to join the team. Check the invite code and try again.')
      )
    }
  }

  const cardHeading =
    title ??
    (fixedScope === 'team' ? t('Team one-click setup') : t('One-click setup'))

  const showCommandPanel = activeScope === 'personal' || Boolean(team)

  return (
    <Card
      className={cn('flex min-w-0 flex-col gap-3.5 p-4 sm:p-5', className)}
      data-testid={
        fixedScope === 'team' ? 'team-quick-setup' : 'dashboard-setup'
      }
    >
      {/* Header */}
      <div className='flex flex-wrap items-center justify-between gap-2'>
        <h2 className='text-base font-semibold'>{cardHeading}</h2>
        <div className='flex flex-wrap items-center gap-2'>
          {showMyTeamLink && !fixedScope && team && (
            <Link
              to='/team'
              className={REALYU_SECONDARY_PILL_CLASS}
              data-testid='dashboard-my-team'
            >
              <Users className='size-3.5' />
              {t('My team')}
            </Link>
          )}
          <Link
            to='/docs'
            className={
              fixedScope === 'team'
                ? REALYU_SECONDARY_PILL_CLASS
                : REALYU_PRIMARY_PILL_CLASS
            }
            data-testid='setup-download-software'
          >
            <Download className='size-3.5' />
            {t('Download software')}
          </Link>
        </div>
      </div>

      {/* Scope segmented toggle (Personal | Team) */}
      {!fixedScope && (
        <div className='flex flex-wrap items-center gap-2'>
          <div
            role='group'
            aria-label={t('Usage scope')}
            className='bg-muted inline-flex rounded-lg p-1 text-xs'
          >
            {(['personal', 'team'] as const).map((itemScope) => {
              const active = activeScope === itemScope
              return (
                <button
                  key={itemScope}
                  type='button'
                  aria-pressed={active}
                  data-testid={`dashboard-scope-${itemScope}`}
                  onClick={() => {
                    setScope(itemScope)
                    setCopiedSignature(null)
                    setActionError(null)
                  }}
                  className={cn(
                    'rounded-md px-3 py-1.5 font-medium whitespace-nowrap transition-colors',
                    active
                      ? 'bg-background text-foreground shadow-xs'
                      : 'text-muted-foreground hover:text-foreground'
                  )}
                >
                  {itemScope === 'personal'
                    ? t('Personal use')
                    : t('Team use')}
                </button>
              )
            })}
          </div>
        </div>
      )}

      {/* Team join form when Team scope is selected and user is not in a team */}
      {activeScope === 'team' && !team && (
        <form
          onSubmit={handleJoinSubmit}
          className='space-y-3'
          data-testid='dashboard-join-team'
        >
          <p className='text-muted-foreground text-xs leading-relaxed'>
            {t('Join or create a team before copying its setup command.')}
          </p>
          <div className='space-y-1.5'>
            <Label htmlFor={`${controlId}-invite`} className='text-xs'>
              {t('Invite code')}
            </Label>
            <Input
              id={`${controlId}-invite`}
              type='password'
              autoComplete='off'
              value={joinCode}
              disabled={joinMutation.isPending}
              onChange={(event) => {
                setJoinCode(event.target.value)
                if (joinValidationError) setJoinValidationError('')
              }}
              placeholder={t('Paste team invitation code')}
              data-testid='dashboard-invite-code'
            />
          </div>
          {(joinValidationError || joinServerError) && (
            <p role='alert' className='text-destructive text-xs'>
              {joinValidationError || joinServerError}
            </p>
          )}
          <div className='grid grid-cols-2 gap-2'>
            <Button
              type='submit'
              size='sm'
              disabled={joinMutation.isPending}
              data-testid='dashboard-join-submit'
            >
              {joinMutation.isPending ? t('Joining team...') : t('Join team')}
            </Button>
            <Button
              variant='outline'
              size='sm'
              role='link'
              nativeButton={false}
              render={
                <Link
                  to='/wallet'
                  search={{ tab: 'subscription', scope: 'team' }}
                />
              }
              data-testid='dashboard-create-team'
            >
              {t('Create team')}
            </Button>
          </div>
        </form>
      )}

      {showCommandPanel && (
        <>
          {/* Client segmented tabs with Brand Icons */}
          <div className='grid min-w-0 grid-cols-1 gap-2'>
            <div
              role='tablist'
              aria-label={t('Application')}
              data-testid='setup-client-tabs'
              className='bg-muted/80 flex w-full min-w-0 flex-wrap items-center gap-0.5 rounded-full p-1'
            >
              {SETUP_CLIENTS.map((item) => {
                const selected = clientTab === item.value
                return (
                  <button
                    key={item.value}
                    type='button'
                    role='tab'
                    aria-selected={selected}
                    data-testid={`setup-client-${item.value}`}
                    onClick={() => {
                      setClientTab(item.value)
                      setCopiedSignature(null)
                      setActionError(null)
                    }}
                    className={cn(
                      'inline-flex min-h-8 flex-1 items-center justify-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-medium whitespace-nowrap transition-colors',
                      selected
                        ? 'bg-background text-foreground shadow-xs'
                        : 'text-muted-foreground hover:text-foreground'
                    )}
                  >
                    {item.value !== 'other' && (
                      <SetupClientIcon client={item.value} size={15} />
                    )}
                    <span>
                      {item.translate ? t(item.label) : item.label}
                    </span>
                  </button>
                )
              })}
            </div>

            {/* OS segmented tabs with Brand Icons */}
            {clientTab !== 'other' && (
              <div
                role='tablist'
                aria-label={t('Operating system')}
                data-testid='setup-platform-tabs'
                className='bg-muted/80 flex w-full min-w-0 items-center gap-0.5 rounded-full p-1'
              >
                {(
                  [
                    { value: 'windows', label: 'Windows', os: 'windows' },
                    { value: 'unix', label: 'macOS', os: 'macos' },
                  ] as const
                ).map((item) => {
                  const selected = platform === item.value
                  return (
                    <button
                      key={item.value}
                      type='button'
                      role='tab'
                      aria-selected={selected}
                      data-testid={`setup-platform-${item.value}`}
                      onClick={() => {
                        setPlatform(item.value)
                        setCopiedSignature(null)
                        setActionError(null)
                      }}
                      className={cn(
                        'inline-flex min-h-8 flex-1 items-center justify-center gap-1.5 rounded-full px-3 py-1 text-xs font-medium whitespace-nowrap transition-colors',
                        selected
                          ? 'bg-background text-foreground shadow-xs'
                          : 'text-muted-foreground hover:text-foreground'
                      )}
                    >
                      <OsBrandIcon os={item.os} size={14} />
                      <span>{item.label}</span>
                    </button>
                  )
                })}
              </div>
            )}
          </div>

          {activeScope === 'team' && team && (
            <p
              className='text-muted-foreground text-xs font-medium'
              data-testid='setup-team-name'
            >
              {t('Team')} · {team.name}
            </p>
          )}

          {clientTab === 'other' ? (
            <div className='space-y-3' data-testid='setup-other-panel'>
              <div className='bg-muted/50 divide-border divide-y rounded-xl border px-3 text-xs'>
                {[
                  { label: 'OpenAI / Codex', url: `${origin}/v1` },
                  { label: 'Claude / Anthropic', url: origin },
                  { label: 'Gemini / Antigravity', url: `${origin}/v1beta` },
                ].map((row) => (
                  <div
                    key={row.label}
                    className='flex items-center justify-between gap-2 py-2'
                  >
                    <span className='text-muted-foreground font-medium'>
                      {row.label}
                    </span>
                    <div className='flex min-w-0 items-center gap-1.5'>
                      <code className='truncate font-mono'>{row.url}</code>
                      <CopyButton
                        value={row.url}
                        size='sm'
                        variant='ghost'
                        aria-label={`${t('Copy')} ${row.label}`}
                      />
                    </div>
                  </div>
                ))}
              </div>
              {!fixedScope && (
                <PersonalKeyCard apiKey={apiKey} userId={userId} />
              )}
            </div>
          ) : (
            <div className='flex min-w-0 flex-col gap-3'>
              {/* Step shortcut hint */}
              <p className='text-muted-foreground text-xs leading-relaxed'>
                {platform === 'windows' && (
                  <OsBrandIcon
                    os='windows'
                    size={13}
                    className='mr-1 inline-block align-text-bottom'
                  />
                )}
                {platform === 'windows'
                  ? t(
                      'Press the Windows key, search PowerShell, select Windows PowerShell and press Enter, then paste the setup command and press Enter.'
                    )
                  : t(
                      'Press Command + Space, search Terminal, open it, paste the setup command and press Enter.'
                    )}
              </p>

              {/* Monospace command box */}
              <div
                role='group'
                aria-label={t('Setup command')}
                className='bg-muted/50 flex min-w-0 flex-col overflow-hidden rounded-xl border'
              >
                <pre className='max-w-full overflow-x-auto p-3.5 font-mono text-xs leading-relaxed break-all whitespace-pre-wrap'>
                  <code data-testid='setup-command'>{displayedCommand}</code>
                </pre>
              </div>

              {/* Bottom row: reopen hint + sky-blue copy pill + eye reveal */}
              <div className='flex flex-wrap items-center justify-between gap-x-3 gap-y-2'>
                <p className='text-muted-foreground min-w-36 flex-1 text-xs leading-relaxed'>
                  {reopenHint}
                </p>
                <div className='ml-auto flex shrink-0 items-center gap-2'>
                  <button
                    type='button'
                    disabled={!hasKey || revealMutation.isPending}
                    aria-label={isCopied ? t('Copied') : copyButtonText}
                    data-testid='setup-copy'
                    onClick={() => revealMutation.mutate('copy')}
                    className={REALYU_PRIMARY_PILL_CLASS}
                  >
                    {isCopied ? (
                      <Check className='size-3.5' />
                    ) : (
                      <Copy className='size-3.5' />
                    )}
                    <span>{isCopied ? t('Copied') : copyButtonText}</span>
                  </button>
                  <button
                    type='button'
                    disabled={!hasKey || revealMutation.isPending}
                    aria-label={
                      revealedKey
                        ? t('Hide key in command')
                        : t('Show key in command')
                    }
                    title={
                      revealedKey
                        ? t('Hide key in command')
                        : t('Show key in command')
                    }
                    data-testid='setup-reveal'
                    onClick={() => revealMutation.mutate('toggle-reveal')}
                    className='border-border bg-background text-muted-foreground hover:bg-accent hover:text-foreground inline-flex size-8 items-center justify-center rounded-full border transition-colors disabled:pointer-events-none disabled:opacity-50'
                  >
                    {revealedKey ? (
                      <EyeOff className='size-3.5' />
                    ) : (
                      <Eye className='size-3.5' />
                    )}
                  </button>
                </div>
              </div>

              {!hasKey && !fixedScope && (
                <div className='flex flex-wrap items-center justify-between gap-2 rounded-lg border border-dashed px-3 py-2 text-xs'>
                  <span className='text-muted-foreground'>
                    {t('Create your API key first.')}
                  </span>
                  <button
                    type='button'
                    onClick={() => setClientTab('other')}
                    className='text-sky-700 underline underline-offset-4 dark:text-sky-400'
                  >
                    {t('Create my API key')}
                  </button>
                </div>
              )}

              {actionError && (
                <p role='alert' className='text-destructive text-xs'>
                  {actionError}
                </p>
              )}
            </div>
          )}
        </>
      )}
    </Card>
  )
}
