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
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import {
  BarChart3,
  Calendar,
  Check,
  ChevronDown,
  Clock,
  Copy,
  CreditCard,
  Crown,
  Download,
  MoreHorizontal,
  RefreshCw,
  Settings,
  Users,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ConfirmDialog } from '@/components/confirm-dialog'
import { StaticDataTable } from '@/components/data-table'
import { EmptyState } from '@/components/empty-state'
import { ErrorState } from '@/components/error-state'
import { SectionPageLayout } from '@/components/layout'
import { ModelBrandIcon } from '@/components/realyu-brand-icons'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from '@/components/ui/dropdown-menu'
import { Skeleton } from '@/components/ui/skeleton'
import {
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { useCopyToClipboard } from '@/hooks/use-copy-to-clipboard'
import { useSystemConfig } from '@/hooks/use-system-config'
import { toIntlLocale } from '@/i18n/languages'
import { formatCurrencyFromUSD, getCurrencyLabel } from '@/lib/currency'
import { formatNumber } from '@/lib/format'
import { getServerErrorMessage } from '@/lib/server-error-message'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth-store'

import {
  getWorkspaceTeam,
  getWorkspaceTeamInvite,
  getWorkspaceUsageLogs,
  inviteWorkspaceMember,
  leaveWorkspaceTeam,
  removeWorkspaceMember,
  updateWorkspaceMember,
  type WorkspaceInviteInfo,
  type WorkspaceMember,
} from './api'
import { MemberKey } from './member-key'
import { MemberSettings } from './member-settings'
import { WorkspaceQuickSetupCard } from './quick-setup-card'
import {
  formatRealYuTokens,
  REALYU_PRIMARY_PILL_CLASS,
  REALYU_SECONDARY_PILL_CLASS,
} from './realyu-format'
import { SubscriptionBalance } from './subscription-balance'
import { TeamSetup } from './team-setup'

type TeamSubTab = 'members' | 'usage' | 'requests'
type MemberSortField =
  | 'user_id'
  | 'name'
  | 'weekly_limit'
  | 'weekly_used'
  | 'balance_usd'
  | 'used_usd'
  | 'tokens'

export function MyTeam() {
  const { t, i18n } = useTranslation()
  const locale = toIntlLocale(i18n.resolvedLanguage || i18n.language)
  const userId = useAuthStore((state) => state.auth.user?.id)
  const client = useQueryClient()
  const { currency } = useSystemConfig()
  const quotaPerUnit = currency?.quotaPerUnit || 500000
  const currencyCode =
    currency?.quotaDisplayType === 'TOKENS' ? 'USD' : getCurrencyLabel()
  const { copyToClipboard } = useCopyToClipboard()

  const team = useQuery({
    queryKey: ['workspace-team', userId],
    queryFn: getWorkspaceTeam,
    enabled: Boolean(userId),
    refetchInterval: 30000,
  })

  const [activeTab, setActiveTab] = useState<TeamSubTab>('members')
  const [setup, setSetup] = useState<'create' | 'join' | null>(null)
  const [editing, setEditing] = useState<WorkspaceMember | null>(null)
  const [keyMember, setKeyMember] = useState<WorkspaceMember | null>(null)
  const [removingMember, setRemovingMember] = useState<WorkspaceMember | null>(
    null
  )
  const [confirmRotateInvite, setConfirmRotateInvite] = useState(false)
  const [confirmLeave, setConfirmLeave] = useState(false)
  const [inviteCopied, setInviteCopied] = useState(false)
  const [sortField, setSortField] = useState<MemberSortField>('user_id')
  const [sortDesc, setSortDesc] = useState(false)
  const [nowSeconds] = useState(() => Math.floor(Date.now() / 1000))

  const data = team.data
  const teamId = data?.team?.id
  const owner = Boolean(data?.team && data.team.owner_user_id === userId)

  const inviteQuery = useQuery({
    queryKey: ['workspace-team-invite', teamId, userId],
    queryFn: getWorkspaceTeamInvite,
    enabled: Boolean(owner && teamId),
    staleTime: 60000,
  })

  const requestsQuery = useQuery({
    queryKey: ['workspace-team-usage-logs', teamId, userId],
    queryFn: getWorkspaceUsageLogs,
    enabled: Boolean(teamId && activeTab === 'requests'),
    staleTime: 15000,
  })

  const rotateInvite = useMutation({
    gcTime: 0,
    mutationFn: inviteWorkspaceMember,
    onSuccess: (next) => {
      client.setQueryData<WorkspaceInviteInfo>(
        ['workspace-team-invite', teamId, userId],
        {
          code: next.code,
          expires_at: next.expires_at,
          has_legacy_hash: false,
        }
      )
      setConfirmRotateInvite(false)
    },
  })

  const status = useMutation({
    mutationFn: (member: WorkspaceMember) =>
      updateWorkspaceMember(member.user_id, {
        status: member.status === 1 ? 2 : 1,
      }),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ['workspace-team'] })
    },
  })

  const removeMutation = useMutation({
    mutationFn: (member: WorkspaceMember) =>
      removeWorkspaceMember(member.user_id),
    onSuccess: () => {
      setRemovingMember(null)
      void client.invalidateQueries({ queryKey: ['workspace-team'] })
      void client.invalidateQueries({ queryKey: ['workspace'] })
    },
  })

  const leaveMutation = useMutation({
    mutationFn: leaveWorkspaceTeam,
    onSuccess: () => {
      setConfirmLeave(false)
      void client.invalidateQueries({ queryKey: ['workspace-team'] })
      void client.invalidateQueries({ queryKey: ['workspace'] })
    },
  })

  const money = (value: number) =>
    formatCurrencyFromUSD(value, { locale, digitsSmall: 4 })

  const seatLimit = Number(data?.team?.seat_limit || 0)
  const seatUsed = Number(data?.team?.seat_used ?? data?.members.length ?? 0)
  const hasTeamSubscription = Boolean(
    data?.subscriptions && data.subscriptions.length > 0
  )
  const hasWeeklyLimitInfo =
    hasTeamSubscription ||
    Boolean(data?.members.some((m) => m.weekly_limit_usd !== undefined))

  const activeTeamSub = useMemo(() => {
    const subs = data?.subscriptions ?? []
    for (const record of subs) {
      const sub = record?.subscription
      if (
        sub &&
        sub.status === 'active' &&
        sub.end_time > nowSeconds &&
        (sub.start_time ?? 0) <= nowSeconds
      ) {
        return sub
      }
    }
    return subs[0]?.subscription ?? null
  }, [data?.subscriptions, nowSeconds])

  const teamWeeklyAvailableUsd = useMemo(() => {
    if (activeTeamSub && activeTeamSub.end_time > nowSeconds) {
      const totalRem = Math.max(
        0,
        (activeTeamSub.amount_total || 0) - (activeTeamSub.amount_used || 0)
      )
      const weeklyRem = activeTeamSub.weekly_amount
        ? Math.max(
            0,
            activeTeamSub.weekly_amount - (activeTeamSub.weekly_used || 0)
          )
        : totalRem
      return Math.min(totalRem, weeklyRem) / quotaPerUnit
    }
    return data?.pool_balance_usd ?? 0
  }, [activeTeamSub, data?.pool_balance_usd, nowSeconds, quotaPerUnit])

  const weeklyResetAt =
    activeTeamSub?.weekly_reset_at || activeTeamSub?.next_reset_time || 0
  const subscriptionExpiresAt = activeTeamSub?.end_time || 0

  const toggleSort = (field: MemberSortField) => {
    if (sortField === field) {
      setSortDesc((prev) => !prev)
    } else {
      setSortField(field)
      setSortDesc(field !== 'user_id' && field !== 'name')
    }
  }

  const sortArrow = (field: MemberSortField) => {
    if (sortField !== field) return ''
    return sortDesc ? '↓' : '↑'
  }

  const sortedMembers = [...(data?.members ?? [])].sort((a, b) => {
    let diff = 0
    if (sortField === 'user_id') {
      diff = a.user_id - b.user_id
    } else if (sortField === 'name') {
      diff = (a.display_name || a.username).localeCompare(
        b.display_name || b.username,
        locale
      )
    } else if (sortField === 'weekly_limit') {
      const av = hasWeeklyLimitInfo
        ? (a.weekly_limit_usd ?? (a.is_owner ? Number.MAX_SAFE_INTEGER : 0))
        : a.allowance_usd
      const bv = hasWeeklyLimitInfo
        ? (b.weekly_limit_usd ?? (b.is_owner ? Number.MAX_SAFE_INTEGER : 0))
        : b.allowance_usd
      diff =
        (av < 0 ? Number.MAX_SAFE_INTEGER : av) -
        (bv < 0 ? Number.MAX_SAFE_INTEGER : bv)
    } else if (sortField === 'weekly_used') {
      diff = (a.weekly_used_usd ?? 0) - (b.weekly_used_usd ?? 0)
    } else if (sortField === 'balance_usd') {
      diff = a.balance_usd - b.balance_usd
    } else if (sortField === 'used_usd') {
      diff = a.used_usd - b.used_usd
    } else if (sortField === 'tokens') {
      diff =
        a.prompt_tokens +
        a.completion_tokens -
        (b.prompt_tokens + b.completion_tokens)
    }
    return (sortDesc ? -diff : diff) || a.user_id - b.user_id
  })

  const renderMemberWeeklyLimit = (member: WorkspaceMember) => {
    if (!hasWeeklyLimitInfo) {
      return <span>{money(member.allowance_usd)}</span>
    }
    const limit = member.weekly_limit_usd
    if (limit === -1 || (limit == null && member.is_owner)) {
      return (
        <span className='text-foreground text-xs font-medium'>
          {t('Follows team quota')}
        </span>
      )
    }
    if (limit === 0 || limit == null) {
      return (
        <span className='text-muted-foreground text-xs'>
          {money(0)} · {t('Paused')}
        </span>
      )
    }
    return <span>{money(limit)}</span>
  }

  const handleExportCsv = () => {
    if (!data?.team) return
    const header = [
      'ID',
      'Member',
      'Role',
      `WeeklyLimit(${currencyCode})`,
      `WeeklyUsed(${currencyCode})`,
      `Available(${currencyCode})`,
      `TotalSpent(${currencyCode})`,
      'TotalTokens',
    ]
    const rows = data.members.map((m) => {
      let roleCsv = 'paused'
      if (m.is_owner) roleCsv = 'owner'
      else if (m.status === 1) roleCsv = 'active'
      return [
        `#${m.user_id}`,
        `"${(m.display_name || m.username).replaceAll('"', '""')}"`,
        roleCsv,
        m.weekly_limit_usd ?? m.allowance_usd,
        m.weekly_used_usd ?? 0,
        m.balance_usd,
        m.used_usd,
        m.prompt_tokens + m.completion_tokens,
      ]
    })
    const csv = [header.join(','), ...rows.map((r) => r.join(','))].join('\n')
    const blob = new Blob([`\uFEFF${csv}`], {
      type: 'text/csv;charset=utf-8;',
    })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `team-${data.team.id}-members.csv`
    anchor.click()
    URL.revokeObjectURL(url)
  }

  const handleCopyInvite = async (code: string) => {
    await copyToClipboard(code)
    setInviteCopied(true)
    setTimeout(() => setInviteCopied(false), 1800)
  }

  const inviteData = inviteQuery.data
  const currentInviteCode = inviteData?.code ?? ''
  const hasExistingInvite = Boolean(
    currentInviteCode || inviteData?.has_legacy_hash
  )

  let legacyInviteNotice = t(
    'No active invitation code yet. Generate one to invite team members.'
  )
  if (inviteData?.has_legacy_hash) {
    legacyInviteNotice = t(
      'An active legacy invitation exists, but its code cannot be displayed. Regenerate the invitation code once to enable persistent display.'
    )
  }

  let requestsContent: React.ReactNode = null
  if (requestsQuery.isPending) {
    requestsContent = (
      <div className='p-4'>
        <Skeleton className='h-32 w-full' />
      </div>
    )
  } else if (requestsQuery.isError) {
    requestsContent = (
      <div className='p-4'>
        <ErrorState onRetry={() => void requestsQuery.refetch()} />
      </div>
    )
  } else if (!requestsQuery.data?.items.length) {
    requestsContent = (
      <p className='text-muted-foreground p-6 text-center text-sm'>
        {t('No recent requests')}
      </p>
    )
  } else {
    requestsContent = (
      <StaticDataTable>
        <TableHeader>
          <TableRow>
            <TableHead>{t('Time')}</TableHead>
            <TableHead>{t('Model')}</TableHead>
            <TableHead className='text-right'>{t('Input')}</TableHead>
            <TableHead className='text-right'>{t('Output')}</TableHead>
            <TableHead className='text-right'>{t('Cost')}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {requestsQuery.data.items.map((item) => (
            <TableRow key={item.id}>
              <TableCell className='text-muted-foreground text-xs tabular-nums'>
                {new Date(item.created_at * 1000).toLocaleString(locale)}
              </TableCell>
              <TableCell>
                <div className='flex items-center gap-2'>
                  <ModelBrandIcon model={item.model_name} size={16} />
                  <span className='font-mono text-xs font-medium'>
                    {item.model_name}
                  </span>
                </div>
              </TableCell>
              <TableCell className='text-right text-xs tabular-nums'>
                {formatNumber(item.prompt_tokens, locale)}
              </TableCell>
              <TableCell className='text-right text-xs tabular-nums'>
                {formatNumber(item.completion_tokens, locale)}
              </TableCell>
              <TableCell className='text-right text-xs font-medium tabular-nums'>
                {money(item.cost_usd)}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </StaticDataTable>
    )
  }

  const actionError =
    status.error ||
    rotateInvite.error ||
    removeMutation.error ||
    leaveMutation.error

  return (
    <SectionPageLayout>
      <SectionPageLayout.Title>{t('My team')}</SectionPageLayout.Title>
      <SectionPageLayout.Content>
        <div className='mx-auto max-w-6xl min-w-0 space-y-4'>
          {team.isPending && <Skeleton className='h-48 w-full' />}
          {team.isError && <ErrorState onRetry={() => void team.refetch()} />}
          {!team.isPending && !team.isError && !data?.team && (
            <Card>
              <CardContent className='py-10'>
                <EmptyState
                  icon={Users}
                  title={t('Bring your team together')}
                  description={t(
                    'Purchase a shared team subscription or join an existing team with an invitation code.'
                  )}
                  action={
                    <div className='flex flex-wrap justify-center gap-2'>
                      <Button
                        role='link'
                        nativeButton={false}
                        render={
                          <Link
                            to='/wallet'
                            search={{ tab: 'subscription', scope: 'team' }}
                          />
                        }
                      >
                        <Crown className='h-4 w-4' />
                        {t('Buy team plan')}
                      </Button>
                      <Button
                        type='button'
                        variant='outline'
                        onClick={() => setSetup('join')}
                      >
                        {t('Join team')}
                      </Button>
                      <Button
                        type='button'
                        variant='outline'
                        onClick={() => setSetup('create')}
                      >
                        {t('Create team')}
                      </Button>
                    </div>
                  }
                />
              </CardContent>
            </Card>
          )}

          {!team.isPending && !team.isError && data?.team && (
            <>
              {/* Top Team Switcher Header matching Screenshot 9 */}
              <div className='flex flex-wrap items-center justify-between gap-3'>
                <div className='flex min-w-0 items-center gap-3'>
                  <div className='flex size-11 shrink-0 items-center justify-center rounded-2xl bg-[#0077b6] text-white shadow-xs dark:bg-sky-600'>
                    <Users className='size-5' />
                  </div>
                  <div className='min-w-0'>
                    <div className='flex flex-wrap items-center gap-2'>
                      <h2 className='truncate text-2xl font-bold tracking-tight'>
                        {data.team.name}
                      </h2>
                      <span
                        aria-hidden='true'
                        className='inline-flex size-6 items-center justify-center rounded-full bg-sky-50 text-sky-700 dark:bg-sky-950 dark:text-sky-300'
                      >
                        <ChevronDown className='size-3.5' />
                      </span>
                      <span className='rounded-full bg-sky-50 px-2.5 py-0.5 text-xs font-medium text-sky-700 dark:bg-sky-950 dark:text-sky-300'>
                        {seatLimit > 0
                          ? t('{{used}} / {{limit}} seats used', {
                              used: seatUsed,
                              limit: seatLimit,
                            })
                          : t('Unlimited seats')}
                      </span>
                    </div>
                    <p className='text-muted-foreground text-xs'>
                      {t('Team subscription')}
                    </p>
                  </div>
                </div>

                <div className='flex flex-wrap items-center gap-2'>
                  <button
                    type='button'
                    disabled={team.isFetching}
                    aria-label={t('Refresh')}
                    onClick={() => void team.refetch()}
                    className={REALYU_SECONDARY_PILL_CLASS}
                  >
                    <RefreshCw
                      className={cn(
                        'size-3.5',
                        team.isFetching && 'animate-spin'
                      )}
                    />
                    <span>{t('Refresh')}</span>
                  </button>
                  <button
                    type='button'
                    onClick={handleExportCsv}
                    className={REALYU_PRIMARY_PILL_CLASS}
                  >
                    <Download className='size-3.5' />
                    <span>{t('Export details')}</span>
                  </button>
                </div>
              </div>

              {/* Sub-tabs: 成员 <count> | 团队用量 | 请求明细 */}
              <div
                role='tablist'
                aria-label={t('Team sections')}
                className='border-border flex flex-wrap items-center gap-1 border-b'
              >
                <button
                  type='button'
                  role='tab'
                  aria-selected={activeTab === 'members'}
                  onClick={() => setActiveTab('members')}
                  className={cn(
                    'inline-flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-sm font-medium transition-colors',
                    activeTab === 'members'
                      ? 'border-[#0077b6] text-[#0077b6] dark:border-sky-400 dark:text-sky-400'
                      : 'text-muted-foreground hover:text-foreground border-transparent'
                  )}
                >
                  <Users className='size-4' />
                  <span>{t('Members')}</span>
                  <span className='rounded-full bg-sky-100 px-1.5 py-0.5 text-[11px] font-semibold text-sky-700 dark:bg-sky-950 dark:text-sky-300'>
                    {data.members.length}
                  </span>
                </button>
                <button
                  type='button'
                  role='tab'
                  aria-selected={activeTab === 'usage'}
                  onClick={() => setActiveTab('usage')}
                  className={cn(
                    'inline-flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-sm font-medium transition-colors',
                    activeTab === 'usage'
                      ? 'border-[#0077b6] text-[#0077b6] dark:border-sky-400 dark:text-sky-400'
                      : 'text-muted-foreground hover:text-foreground border-transparent'
                  )}
                >
                  <BarChart3 className='size-4' />
                  <span>{t('Team usage')}</span>
                </button>
                <button
                  type='button'
                  role='tab'
                  aria-selected={activeTab === 'requests'}
                  onClick={() => setActiveTab('requests')}
                  className={cn(
                    'inline-flex items-center gap-1.5 border-b-2 px-3 py-2.5 text-sm font-medium transition-colors',
                    activeTab === 'requests'
                      ? 'border-[#0077b6] text-[#0077b6] dark:border-sky-400 dark:text-sky-400'
                      : 'text-muted-foreground hover:text-foreground border-transparent'
                  )}
                >
                  <Clock className='size-4' />
                  <span>{t('Request details')}</span>
                </button>
              </div>

              {activeTab === 'members' && (
                <>
                  {/* 2-column main panel: Left 团队额度 + Right 团队一键配置 */}
                  <div className='grid min-w-0 grid-cols-1 gap-4 lg:grid-cols-2'>
                    {/* Left Card: 团队额度 */}
                    <Card
                      className='flex min-w-0 flex-col justify-between gap-4 p-4 sm:p-5'
                      data-testid='team-quota-card'
                    >
                      <div className='space-y-4'>
                        <div className='flex items-center justify-between gap-2'>
                          <h3 className='flex items-center gap-2 text-base font-semibold'>
                            <CreditCard className='size-4 text-sky-700 dark:text-sky-400' />
                            <span>{t('Team quota')}</span>
                          </h3>
                        </div>

                        {/* Soft sky-blue gradient banner box */}
                        <div className='relative overflow-hidden rounded-2xl border border-sky-200/70 bg-gradient-to-br from-sky-50/90 via-sky-50/45 to-sky-100/35 p-4 sm:p-5 dark:border-sky-900/50 dark:from-sky-950/50 dark:via-sky-950/25 dark:to-background'>
                          <div>
                            <p className='text-muted-foreground text-xs'>
                              {t('Team weekly available ({{currency}})', {
                                currency: currencyCode,
                              })}
                            </p>
                            <p
                              className='mt-1.5 text-3xl font-bold tracking-tight text-[#002855] tabular-nums dark:text-sky-100'
                              data-testid='team-weekly-available'
                            >
                              {money(teamWeeklyAvailableUsd)}
                            </p>
                          </div>

                          <div className='mt-4 grid grid-cols-1 gap-3 border-t border-sky-200/60 pt-3.5 text-xs sm:grid-cols-2 dark:border-sky-900/50'>
                            <div className='space-y-1'>
                              <p className='text-muted-foreground flex items-center gap-1'>
                                <Clock className='size-3.5' />
                                <span>{t('Next weekly reset')}</span>
                              </p>
                              <p className='font-medium tabular-nums'>
                                {weeklyResetAt > 0
                                  ? new Date(
                                      weeklyResetAt * 1000
                                    ).toLocaleString(locale)
                                  : '—'}
                              </p>
                            </div>
                            <div className='space-y-1'>
                              <p className='text-muted-foreground flex items-center gap-1'>
                                <Calendar className='size-3.5' />
                                <span>{t('Subscription expires')}</span>
                              </p>
                              <p className='font-medium tabular-nums'>
                                {subscriptionExpiresAt > 0
                                  ? new Date(
                                      subscriptionExpiresAt * 1000
                                    ).toLocaleString(locale)
                                  : t('Shared balance')}
                              </p>
                            </div>
                          </div>
                        </div>

                        {!owner && (
                          <div>
                            <button
                              type='button'
                              disabled={leaveMutation.isPending}
                              onClick={() => setConfirmLeave(true)}
                              className='text-muted-foreground hover:text-destructive text-xs font-medium transition-colors'
                            >
                              {t('Leave team')}
                            </button>
                          </div>
                        )}

                        {/* Persistent Invite Code section for owner */}
                        {owner && (
                          <div
                            className='border-border space-y-2.5 border-t pt-3.5'
                            data-testid='team-invite-card'
                          >
                            <div className='flex flex-wrap items-center justify-between gap-2'>
                              <span className='text-sm font-semibold'>
                                {t('Invite code')}
                              </span>
                              <div className='flex flex-wrap items-center gap-2'>
                                {currentInviteCode && (
                                  <button
                                    type='button'
                                    onClick={() =>
                                      void handleCopyInvite(currentInviteCode)
                                    }
                                    aria-label={t('Copy invitation code')}
                                    className='inline-flex items-center gap-1.5 rounded-full border border-sky-200 bg-sky-50 px-3 py-1 text-xs font-medium text-sky-700 transition-colors hover:bg-sky-100 dark:border-sky-800 dark:bg-sky-950/60 dark:text-sky-300'
                                  >
                                    {inviteCopied ? (
                                      <Check className='size-3.5' />
                                    ) : (
                                      <Copy className='size-3.5' />
                                    )}
                                    <span>
                                      {inviteCopied
                                        ? t('Copied')
                                        : t('Copy invite code')}
                                    </span>
                                  </button>
                                )}
                                <button
                                  type='button'
                                  disabled={rotateInvite.isPending}
                                  onClick={() => {
                                    if (hasExistingInvite) {
                                      setConfirmRotateInvite(true)
                                    } else {
                                      rotateInvite.mutate()
                                    }
                                  }}
                                  className={REALYU_SECONDARY_PILL_CLASS}
                                >
                                  {hasExistingInvite
                                    ? t('Regenerate invitation code')
                                    : t('Generate invitation code')}
                                </button>
                              </div>
                            </div>

                            {inviteQuery.isPending && (
                              <Skeleton className='h-11 w-full rounded-xl' />
                            )}
                            {inviteQuery.isError && (
                              <div
                                role='alert'
                                className='flex flex-wrap items-center justify-between gap-2 text-xs'
                              >
                                <span className='text-destructive'>
                                  {t('Failed to load invitation code.')}
                                </span>
                                <Button
                                  type='button'
                                  variant='outline'
                                  size='sm'
                                  onClick={() => void inviteQuery.refetch()}
                                >
                                  {t('Retry')}
                                </Button>
                              </div>
                            )}
                            {!inviteQuery.isPending &&
                              !inviteQuery.isError &&
                              (currentInviteCode ? (
                                <div className='bg-muted/50 rounded-xl border px-3.5 py-2.5'>
                                  <code
                                    data-testid='persistent-invite-code'
                                    className='block font-mono text-xs break-all select-all'
                                  >
                                    {currentInviteCode}
                                  </code>
                                </div>
                              ) : (
                                <p className='text-muted-foreground text-xs leading-relaxed'>
                                  {legacyInviteNotice}
                                </p>
                              ))}
                          </div>
                        )}
                      </div>

                      {/* Collapsible 团队设置 */}
                      <details className='border-border border-t pt-3 text-xs'>
                        <summary className='text-muted-foreground hover:text-foreground inline-flex cursor-pointer items-center gap-1.5 font-medium select-none'>
                          <Settings className='size-3.5' />
                          <span>{t('Team settings')}</span>
                          <ChevronDown className='size-3.5' />
                        </summary>
                        <div className='mt-3 space-y-2.5'>
                          <p className='text-foreground font-medium'>
                            {t(
                              'Automatic billing order: Team Plan → Personal Plan → Personal Wallet'
                            )}
                          </p>
                          <p className='text-muted-foreground leading-relaxed'>
                            {t(
                              'When team quota is exhausted or your weekly team limit is set to 0, requests automatically fall back to your personal subscription and personal wallet without interruption.'
                            )}
                          </p>
                          {owner && (
                            <div className='pt-1'>
                              <Link
                                to='/wallet'
                                search={{ tab: 'subscription', scope: 'team' }}
                                className={REALYU_SECONDARY_PILL_CLASS}
                              >
                                {t('Renew or upgrade team plan')}
                              </Link>
                            </div>
                          )}
                        </div>
                      </details>
                    </Card>

                    {/* Right Card: 团队一键配置 */}
                    <WorkspaceQuickSetupCard
                      key={`${data.team.id}-${userId ?? 0}`}
                      userId={userId ?? 0}
                      hasKey
                      team={data.team}
                      fixedScope='team'
                      className='h-full'
                    />
                  </div>

                  {/* Bottom Full-width Member Table matching Screenshot 9 */}
                  <Card
                    className='min-w-0 overflow-hidden'
                    data-testid='team-overview-members'
                  >
                    <CardContent className='min-w-0 p-0'>
                      <StaticDataTable>
                        <TableHeader className='bg-muted/40'>
                          <TableRow>
                            <TableHead className='w-16'>
                              <button
                                type='button'
                                onClick={() => toggleSort('user_id')}
                                className='inline-flex items-center gap-1 font-medium'
                              >
                                ID {sortArrow('user_id')}
                              </button>
                            </TableHead>
                            <TableHead>
                              <button
                                type='button'
                                onClick={() => toggleSort('name')}
                                className='inline-flex items-center gap-1 font-medium'
                              >
                                {t('Member')} {sortArrow('name')}
                              </button>
                            </TableHead>
                            <TableHead className='text-right'>
                              <button
                                type='button'
                                onClick={() => toggleSort('weekly_limit')}
                                className='ml-auto inline-flex items-center gap-1 font-medium'
                              >
                                {hasWeeklyLimitInfo
                                  ? t('Weekly limit ({{currency}})', {
                                      currency: currencyCode,
                                    })
                                  : t('Allowance ({{currency}})', {
                                      currency: currencyCode,
                                    })}
                              </button>
                            </TableHead>
                            <TableHead className='text-right'>
                              <button
                                type='button'
                                onClick={() => toggleSort('weekly_used')}
                                className='ml-auto inline-flex items-center gap-1 font-medium'
                              >
                                {t('Weekly used ({{currency}})', {
                                  currency: currencyCode,
                                })}
                              </button>
                            </TableHead>
                            <TableHead className='text-right'>
                              <button
                                type='button'
                                onClick={() => toggleSort('balance_usd')}
                                className='ml-auto inline-flex items-center gap-1 font-medium'
                              >
                                {t('Current available ({{currency}})', {
                                  currency: currencyCode,
                                })}
                              </button>
                            </TableHead>
                            <TableHead className='text-right'>
                              <button
                                type='button'
                                onClick={() => toggleSort('used_usd')}
                                className='ml-auto inline-flex items-center gap-1 font-medium'
                              >
                                {t('Team cumulative cost ({{currency}})', {
                                  currency: currencyCode,
                                })}
                              </button>
                            </TableHead>
                            <TableHead className='text-right'>
                              <button
                                type='button'
                                onClick={() => toggleSort('tokens')}
                                className='ml-auto inline-flex items-center gap-1 font-medium'
                              >
                                {t('Team cumulative tokens')}
                              </button>
                            </TableHead>
                            {owner && (
                              <TableHead className='w-14 text-right'>
                                <span className='sr-only'>{t('Actions')}</span>
                              </TableHead>
                            )}
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {sortedMembers.map((member) => {
                            const displayName =
                              member.display_name || member.username
                            const avatarChar = displayName
                              .trim()
                              .charAt(0)
                              .toUpperCase()
                            let memberRoleLabel = t('Paused')
                            let dotColor = 'bg-gray-400'
                            let badgeTextColor = 'text-muted-foreground'
                            if (member.is_owner) {
                              memberRoleLabel = t('Owner')
                              dotColor = 'bg-sky-600'
                              badgeTextColor =
                                'text-sky-700 dark:text-sky-300'
                            } else if (member.status === 1) {
                              memberRoleLabel = t('Active')
                              dotColor = 'bg-emerald-500'
                              badgeTextColor =
                                'text-emerald-700 dark:text-emerald-400'
                            }
                            const totalMemberTokens =
                              member.prompt_tokens + member.completion_tokens

                            return (
                              <TableRow
                                key={member.user_id}
                                data-testid={`member-row-${member.user_id}`}
                              >
                                <TableCell className='text-muted-foreground font-mono text-xs'>
                                  #{member.user_id}
                                </TableCell>
                                <TableCell>
                                  <div className='flex min-w-0 items-center gap-2'>
                                    <span
                                      aria-hidden='true'
                                      className='inline-flex size-6 shrink-0 items-center justify-center rounded-full bg-sky-600/15 text-[11px] font-semibold text-sky-700 dark:bg-sky-400/15 dark:text-sky-300'
                                    >
                                      {avatarChar || '#'}
                                    </span>
                                    <span className='max-w-44 truncate font-medium text-sky-800 dark:text-sky-200'>
                                      {displayName}
                                    </span>
                                    <span
                                      className={cn(
                                        'inline-flex shrink-0 items-center gap-1 text-xs font-medium',
                                        badgeTextColor
                                      )}
                                    >
                                      <span
                                        className={cn(
                                          'size-1.5 rounded-full',
                                          dotColor
                                        )}
                                      />
                                      {memberRoleLabel}
                                    </span>
                                  </div>
                                </TableCell>
                                <TableCell className='text-right tabular-nums'>
                                  {renderMemberWeeklyLimit(member)}
                                </TableCell>
                                <TableCell className='text-right tabular-nums'>
                                  {money(member.weekly_used_usd ?? 0)}
                                </TableCell>
                                <TableCell className='text-right font-semibold tabular-nums'>
                                  {money(member.balance_usd)}
                                </TableCell>
                                <TableCell className='text-right tabular-nums'>
                                  {money(member.used_usd)}
                                </TableCell>
                                <TableCell
                                  className='text-right tabular-nums'
                                  title={formatNumber(
                                    totalMemberTokens,
                                    locale
                                  )}
                                >
                                  {formatRealYuTokens(
                                    totalMemberTokens,
                                    locale
                                  )}
                                </TableCell>
                                {owner && (
                                  <TableCell className='text-right'>
                                    <DropdownMenu modal={false}>
                                      <DropdownMenuTrigger
                                        render={
                                          <Button
                                            type='button'
                                            variant='ghost'
                                            size='icon'
                                            className='size-8'
                                            aria-label={t(
                                              'Actions for {{name}}',
                                              { name: displayName }
                                            )}
                                            data-testid={`member-actions-${member.user_id}`}
                                          />
                                        }
                                      >
                                        <MoreHorizontal className='size-4' />
                                      </DropdownMenuTrigger>
                                      <DropdownMenuContent align='end'>
                                        {!member.is_owner && (
                                          <DropdownMenuItem
                                            onClick={() => setEditing(member)}
                                          >
                                            {hasWeeklyLimitInfo
                                              ? t('Set weekly limit')
                                              : t('Set allowance')}
                                          </DropdownMenuItem>
                                        )}
                                        <DropdownMenuItem
                                          onClick={() => setKeyMember(member)}
                                        >
                                          {t('API key')}
                                        </DropdownMenuItem>
                                        {!member.is_owner && (
                                          <>
                                            <DropdownMenuItem
                                              disabled={status.isPending}
                                              onClick={() =>
                                                status.mutate(member)
                                              }
                                            >
                                              {member.status === 1
                                                ? t('Pause')
                                                : t('Resume')}
                                            </DropdownMenuItem>
                                            <DropdownMenuSeparator />
                                            <DropdownMenuItem
                                              className='text-destructive focus:text-destructive'
                                              disabled={
                                                removeMutation.isPending
                                              }
                                              onClick={() =>
                                                setRemovingMember(member)
                                              }
                                            >
                                              {t('Remove')}
                                            </DropdownMenuItem>
                                          </>
                                        )}
                                      </DropdownMenuContent>
                                    </DropdownMenu>
                                  </TableCell>
                                )}
                              </TableRow>
                            )
                          })}
                        </TableBody>
                      </StaticDataTable>
                    </CardContent>
                  </Card>
                </>
              )}

              {activeTab === 'usage' && (
                <div className='space-y-4'>
                  <div className='grid gap-3 sm:grid-cols-3'>
                    {[
                      {
                        title: t('Shared balance'),
                        value: money(teamWeeklyAvailableUsd),
                      },
                      {
                        title: t('Team spending'),
                        value: money(
                          data.members.reduce(
                            (sum, member) => sum + member.used_usd,
                            0
                          )
                        ),
                      },
                      {
                        title:
                          seatLimit > 0 ? t('Team seats') : t('Team members'),
                        value:
                          seatLimit > 0
                            ? `${formatNumber(seatUsed, locale)} / ${formatNumber(seatLimit, locale)}`
                            : formatNumber(data.members.length, locale),
                      },
                    ].map((item) => (
                      <Card key={item.title}>
                        <CardHeader>
                          <CardTitle className='text-muted-foreground text-sm font-normal'>
                            {item.title}
                          </CardTitle>
                        </CardHeader>
                        <CardContent className='text-2xl font-semibold tabular-nums'>
                          {item.value}
                        </CardContent>
                      </Card>
                    ))}
                  </div>

                  <SubscriptionBalance
                    title={t('Team subscription')}
                    subscriptions={data.subscriptions}
                  />

                  <Card className='min-w-0 overflow-hidden'>
                    <CardHeader>
                      <CardTitle>{t('Usage by member')}</CardTitle>
                    </CardHeader>
                    <CardContent className='min-w-0 p-0'>
                      <StaticDataTable>
                        <TableHeader>
                          <TableRow>
                            <TableHead>ID</TableHead>
                            <TableHead>{t('Member')}</TableHead>
                            <TableHead className='text-right'>
                              {t('Requests')}
                            </TableHead>
                            <TableHead className='text-right'>
                              {t('Tokens used')}
                            </TableHead>
                            <TableHead className='text-right'>
                              {t('Total spent')}
                            </TableHead>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {sortedMembers.map((m) => (
                            <TableRow key={m.user_id}>
                              <TableCell className='text-muted-foreground font-mono text-xs'>
                                #{m.user_id}
                              </TableCell>
                              <TableCell className='font-medium'>
                                {m.display_name || m.username}
                              </TableCell>
                              <TableCell className='text-right tabular-nums'>
                                {formatNumber(m.requests, locale)}
                              </TableCell>
                              <TableCell className='text-right tabular-nums'>
                                {formatRealYuTokens(
                                  m.prompt_tokens + m.completion_tokens,
                                  locale
                                )}
                              </TableCell>
                              <TableCell className='text-right font-medium tabular-nums'>
                                {money(m.used_usd)}
                              </TableCell>
                            </TableRow>
                          ))}
                        </TableBody>
                      </StaticDataTable>
                    </CardContent>
                  </Card>
                </div>
              )}

              {activeTab === 'requests' && (
                <Card className='min-w-0 overflow-hidden'>
                  <CardHeader>
                    <CardTitle>{t('Request details')}</CardTitle>
                  </CardHeader>
                  <CardContent className='min-w-0 p-0'>
                    {requestsContent}
                  </CardContent>
                </Card>
              )}

              <p className='text-muted-foreground text-xs'>
                {t(
                  'Members share this balance. Their limits do not reserve funds.'
                )}
              </p>
            </>
          )}

          {actionError && (
            <p role='alert' className='text-destructive text-sm'>
              {getServerErrorMessage(actionError)}
            </p>
          )}
        </div>

        {setup && <TeamSetup mode={setup} onClose={() => setSetup(null)} />}
        {owner && editing && (
          <MemberSettings
            member={editing}
            useWeeklyLimit={hasWeeklyLimitInfo}
            onClose={() => setEditing(null)}
          />
        )}
        {owner && keyMember && (
          <MemberKey member={keyMember} onClose={() => setKeyMember(null)} />
        )}

        <ConfirmDialog
          open={confirmRotateInvite}
          onOpenChange={(open) => {
            if (!rotateInvite.isPending) setConfirmRotateInvite(open)
          }}
          title={t('Regenerate invitation code?')}
          desc={t(
            'Generating a new invitation code will invalidate the current code immediately. Existing team members are not affected.'
          )}
          destructive
          confirmText={t('Regenerate invitation code')}
          isLoading={rotateInvite.isPending}
          handleConfirm={() => rotateInvite.mutate()}
        />

        <ConfirmDialog
          open={Boolean(removingMember)}
          onOpenChange={(open) => {
            if (!open && !removeMutation.isPending) setRemovingMember(null)
          }}
          title={t('Remove team member?')}
          desc={t(
            'Remove {{name}} from the team and free their seat? Their personal balance, personal subscriptions, and personal API keys are unaffected.',
            {
              name:
                removingMember?.display_name || removingMember?.username || '',
            }
          )}
          destructive
          confirmText={t('Remove member')}
          isLoading={removeMutation.isPending}
          handleConfirm={() => {
            if (removingMember) removeMutation.mutate(removingMember)
          }}
        />

        <ConfirmDialog
          open={confirmLeave}
          onOpenChange={(open) => {
            if (!leaveMutation.isPending) setConfirmLeave(open)
          }}
          title={t('Leave team?')}
          desc={t(
            'You will stop using team quota immediately and free your seat. Your personal balance, personal subscriptions, and personal API keys remain unaffected.'
          )}
          destructive
          confirmText={t('Leave team')}
          isLoading={leaveMutation.isPending}
          handleConfirm={() => leaveMutation.mutate()}
        />
      </SectionPageLayout.Content>
    </SectionPageLayout>
  )
}
