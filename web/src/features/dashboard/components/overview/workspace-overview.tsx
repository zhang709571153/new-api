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
import { Link } from '@tanstack/react-router'
import { Check, Copy, Link2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ErrorState } from '@/components/error-state'
import { Card } from '@/components/ui/card'
import { Progress } from '@/components/ui/progress'
import { Skeleton } from '@/components/ui/skeleton'
import { getUserQuotaDates } from '@/features/dashboard/api'
import { ModelAvailabilityBoard } from '@/features/monitor'
import { getSelfSubscriptionFull } from '@/features/subscriptions/api'
import { normalizePlanFundingScope } from '@/features/subscriptions/lib'
import type { UserSubscriptionRecord } from '@/features/subscriptions/types'
import { getAffiliateCode } from '@/features/wallet/api'
import { getWorkspace } from '@/features/workspace/api'
import { WorkspaceQuickSetupCard } from '@/features/workspace/quick-setup-card'
import {
  formatRealYuTokens,
  REALYU_PRIMARY_PILL_CLASS,
  REALYU_SECONDARY_PILL_CLASS,
} from '@/features/workspace/realyu-format'
import { useCopyToClipboard } from '@/hooks/use-copy-to-clipboard'
import { useSystemConfig } from '@/hooks/use-system-config'
import { toIntlLocale } from '@/i18n/languages'
import { formatCurrencyFromUSD, formatDC9UsageAmount } from '@/lib/currency'
import { formatNumber } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth-store'

import { WorkspaceUsageTrendCard } from './workspace-usage-trend-card'

function isPersonalSubscription(record: UserSubscriptionRecord): boolean {
  const sub = record?.subscription
  if (!sub) return false
  const rawRecord = record as unknown as {
    plan?: { funding_scope?: string }
  }
  if (
    rawRecord.plan?.funding_scope &&
    normalizePlanFundingScope(rawRecord.plan.funding_scope) === 'team'
  ) {
    return false
  }
  const subTeamId = (sub as unknown as { team_id?: number }).team_id
  if (typeof subTeamId === 'number' && subTeamId > 0) {
    return false
  }
  return true
}

export function WorkspaceOverview() {
  const { t, i18n } = useTranslation()
  const locale = toIntlLocale(i18n.resolvedLanguage || i18n.language)
  const authUser = useAuthStore((state) => state.auth.user)
  const userId = authUser?.id ?? 0
  const { currency } = useSystemConfig()
  const quotaPerUnit = currency?.quotaPerUnit || 500000
  const { copyToClipboard } = useCopyToClipboard()

  const [overviewPeriod, setOverviewPeriod] = useState<'today' | 'all_time'>(
    'all_time'
  )
  const [trendRangeDays, setTrendRangeDays] = useState<7 | 30>(7)
  const [copiedInviteKind, setCopiedInviteKind] = useState<
    'code' | 'link' | null
  >(null)
  const [nowSeconds] = useState(() => Math.floor(Date.now() / 1000))
  const [todayStartSec] = useState(() => {
    const now = new Date()
    return Math.floor(
      new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime() /
        1000
    )
  })

  const workspace = useQuery({
    queryKey: ['workspace', userId],
    queryFn: getWorkspace,
    enabled: Boolean(userId),
    refetchInterval: 30000,
  })

  // Fetch personal subscriptions (falls back gracefully to workspace.data.subscriptions)
  const selfSubscriptionsQuery = useQuery({
    queryKey: ['workspace-self-subscriptions', userId],
    queryFn: async () => {
      try {
        const res = await getSelfSubscriptionFull()
        return res.success && res.data ? res.data.subscriptions || [] : null
      } catch {
        return null
      }
    },
    enabled: Boolean(userId),
    retry: false,
    staleTime: 30000,
  })

  // Fetch personal affiliate code (`GET /api/user/aff`, graceful fallback)
  const affiliateQuery = useQuery({
    queryKey: ['workspace-affiliate-code', userId],
    queryFn: async () => {
      try {
        const res = await getAffiliateCode()
        return res.success && typeof res.data === 'string'
          ? res.data.trim()
          : ''
      } catch {
        return ''
      }
    },
    enabled: Boolean(userId),
    retry: false,
    staleTime: 60000,
  })

  // Fetch daily usage trend data (`GET /api/data/self`, graceful fallback)
  const trendQuery = useQuery({
    queryKey: ['workspace-quota-dates', userId, trendRangeDays],
    queryFn: async () => {
      try {
        const nowSec = Math.floor(Date.now() / 1000)
        const nowDate = new Date()
        const startMidnightSec = Math.floor(
          new Date(
            nowDate.getFullYear(),
            nowDate.getMonth(),
            nowDate.getDate() - (trendRangeDays - 1)
          ).getTime() / 1000
        )
        const res = await getUserQuotaDates(
          {
            start_timestamp: startMidnightSec,
            end_timestamp: nowSec + 60,
            default_time: 'day',
          },
          false
        )
        return res.success && Array.isArray(res.data) ? res.data : []
      } catch {
        return []
      }
    },
    enabled: Boolean(userId),
    retry: false,
    staleTime: 30000,
  })

  const data = workspace.data

  const activePersonalSubscriptions = useMemo(() => {
    const source =
      selfSubscriptionsQuery.data ??
      (!data?.team ? data?.subscriptions : undefined) ??
      []
    return source.filter((record) => {
      const sub = record?.subscription
      if (!sub || !isPersonalSubscription(record)) return false
      return (
        sub.status === 'active' &&
        sub.end_time > nowSeconds &&
        (sub.start_time ?? 0) <= nowSeconds
      )
    })
  }, [selfSubscriptionsQuery.data, data?.subscriptions, data?.team, nowSeconds])

  const weeklyPersonalAvailableUsd = useMemo(() => {
    let sumQuota = 0
    for (const { subscription: sub } of activePersonalSubscriptions) {
      const totalRem = Math.max(
        0,
        (sub.amount_total || 0) - (sub.amount_used || 0)
      )
      const weeklyRem = sub.weekly_amount
        ? Math.max(0, sub.weekly_amount - (sub.weekly_used ?? 0))
        : totalRem
      sumQuota += Math.min(totalRem, weeklyRem)
    }
    return sumQuota / quotaPerUnit
  }, [activePersonalSubscriptions, quotaPerUnit])

  const paygoBalanceUsd = useMemo(() => {
    if (typeof data?.paygo_balance_usd === 'number') {
      return data.paygo_balance_usd
    }
    if (typeof data?.personal_balance_usd === 'number') {
      return data.personal_balance_usd
    }
    return data?.mode === 'personal' ? (data?.balance_usd ?? 0) : 0
  }, [data])

  const todayTotals = useMemo(() => {
    const items = trendQuery.data ?? []
    let costCny = 0
    let requests = 0
    let tokens = 0
    for (const item of items) {
      if (!item || item.created_at < todayStartSec) continue
      // DC9's imported usage ledger is already customer-facing CNY. The
      // quota column only carries the storage scale, so do not apply the
      // configured USD→CNY exchange rate to it a second time.
      costCny += Math.max(0, Number(item.quota || 0)) / quotaPerUnit
      requests += Math.max(0, Number(item.count || 0))
      tokens += Math.max(0, Number(item.token_used || 0))
    }
    return { costCny, requests, tokens }
  }, [trendQuery.data, quotaPerUnit, todayStartSec])

  if (workspace.isError) {
    return (
      <ErrorState
        title={t('Unable to load usage. Please refresh and try again.')}
        onRetry={() => void workspace.refetch()}
      />
    )
  }

  const cumulativeTokens =
    (data?.prompt_tokens ?? 0) + (data?.completion_tokens ?? 0)
  const displayedSpentCny =
    overviewPeriod === 'today' ? todayTotals.costCny : (data?.used_usd ?? 0)
  const displayedRequests =
    overviewPeriod === 'today' ? todayTotals.requests : (data?.requests ?? 0)
  const displayedTokens =
    overviewPeriod === 'today' ? todayTotals.tokens : cumulativeTokens

  const affCode =
    affiliateQuery.data ||
    ((authUser as unknown as { aff_code?: string })?.aff_code ?? '')

  const handleCopyInviteCode = async () => {
    if (!affCode) return
    await copyToClipboard(affCode)
    setCopiedInviteKind('code')
    setTimeout(() => setCopiedInviteKind(null), 1800)
  }

  const handleCopyInviteLink = async () => {
    if (!affCode) return
    const origin =
      typeof window !== 'undefined' && window.location.origin
        ? window.location.origin
        : 'https://api.realyu.fun'
    const link = `${origin}/register?aff=${encodeURIComponent(affCode)}`
    await copyToClipboard(link)
    setCopiedInviteKind('link')
    setTimeout(() => setCopiedInviteKind(null), 1800)
  }

  return (
    <div className='w-full min-w-0 space-y-4'>
      {/* Row 1: 使用概览 header + 今日 | 累计 toggle + 4 equal summary cards */}
      <section className='space-y-2.5' aria-label={t('Usage overview')}>
        <div className='flex flex-wrap items-center justify-between gap-2'>
          <h2 className='text-base font-semibold'>{t('Usage overview')}</h2>
          <div
            role='group'
            aria-label={t('Usage overview period')}
            className='bg-muted/80 inline-flex rounded-full p-0.5 text-xs'
          >
            {(
              [
                { key: 'today', label: t('Today') },
                { key: 'all_time', label: t('Cumulative') },
              ] as const
            ).map((item) => {
              const active = overviewPeriod === item.key
              return (
                <button
                  key={item.key}
                  type='button'
                  aria-pressed={active}
                  onClick={() => setOverviewPeriod(item.key)}
                  className={cn(
                    'rounded-full px-3 py-1 font-medium transition-colors',
                    active
                      ? 'bg-background text-foreground shadow-2xs'
                      : 'text-muted-foreground hover:text-foreground'
                  )}
                >
                  {item.label}
                </button>
              )
            })}
          </div>
        </div>

        <div className='grid min-w-0 grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-4'>
          {/* Card 1: 个人额度 */}
          <Card
            className='flex min-w-0 flex-col justify-between px-4 py-3.5'
            data-testid='workbench-personal-quota-card'
          >
            <div className='text-muted-foreground text-xs'>
              {t('Personal quota')}
            </div>
            {workspace.isPending ? (
              <div className='mt-2 space-y-2'>
                <Skeleton className='h-6 w-24' />
                <Skeleton className='h-6 w-32' />
              </div>
            ) : (
              <dl className='mt-1.5 space-y-1.5 text-xs'>
                <div className='flex flex-wrap items-baseline justify-between gap-2'>
                  <dt className='text-muted-foreground'>
                    {t('Weekly plan available')}
                  </dt>
                  <dd
                    className='text-xl font-semibold tabular-nums'
                    data-testid='workbench-weekly-available'
                  >
                    {formatCurrencyFromUSD(weeklyPersonalAvailableUsd, {
                      locale,
                    })}
                  </dd>
                </div>
                <div className='flex flex-wrap items-center justify-between gap-2'>
                  <dt className='text-muted-foreground'>
                    {t('Pay-as-you-go balance')}
                  </dt>
                  <dd className='flex items-center gap-2'>
                    <span
                      className='text-xl font-semibold tabular-nums'
                      data-testid='workbench-paygo-balance'
                    >
                      {formatCurrencyFromUSD(paygoBalanceUsd, { locale })}
                    </span>
                    <Link to='/wallet' className={REALYU_PRIMARY_PILL_CLASS}>
                      {t('Top up')}
                    </Link>
                  </dd>
                </div>
              </dl>
            )}
          </Card>

          {/* Card 2: 实际消费 */}
          <Card className='flex min-w-0 flex-col justify-between px-4 py-3.5'>
            <div className='text-muted-foreground text-xs'>
              {t('Actual spending')}
            </div>
            {workspace.isPending ? (
              <Skeleton className='mt-2 h-7 w-28' />
            ) : (
              <p
                className='mt-2 text-2xl font-semibold tabular-nums'
                data-testid='workbench-actual-spending'
              >
                {overviewPeriod === 'today'
                  ? formatDC9UsageAmount(displayedSpentCny, {
                      locale,
                      digitsSmall: 4,
                    })
                  : formatCurrencyFromUSD(displayedSpentCny, {
                      locale,
                      digitsSmall: 4,
                    })}
              </p>
            )}
          </Card>

          {/* Card 3: 调用次数 */}
          <Card className='flex min-w-0 flex-col justify-between px-4 py-3.5'>
            <div className='text-muted-foreground text-xs'>{t('Requests')}</div>
            {workspace.isPending ? (
              <Skeleton className='mt-2 h-7 w-20' />
            ) : (
              <p
                className='mt-2 text-2xl font-semibold tabular-nums'
                data-testid='workbench-requests'
              >
                {formatNumber(displayedRequests, locale)}
              </p>
            )}
          </Card>

          {/* Card 4: Token 用量 */}
          <Card className='flex min-w-0 flex-col justify-between px-4 py-3.5'>
            <div className='text-muted-foreground text-xs'>
              {t('Token usage')}
            </div>
            {workspace.isPending ? (
              <Skeleton className='mt-2 h-7 w-24' />
            ) : (
              <p
                className='mt-2 text-2xl font-semibold tabular-nums'
                title={formatNumber(displayedTokens, locale)}
                data-testid='workbench-tokens'
              >
                {formatRealYuTokens(displayedTokens, locale)}
              </p>
            )}
          </Card>
        </div>
      </section>

      {/* Row 2: 2-column grid (个人套餐 | 个人邀请码) */}
      <div className='grid min-w-0 grid-cols-1 gap-4 lg:grid-cols-2'>
        {/* Left: 个人套餐 */}
        <Card
          className='flex min-w-0 flex-col justify-between gap-3 p-4 sm:p-5'
          data-testid='personal-entitlements'
        >
          <div className='flex flex-wrap items-center justify-between gap-2'>
            <h2 className='text-sm font-semibold'>{t('Personal plan')}</h2>
            <Link
              to='/wallet'
              search={{ tab: 'subscription' }}
              className={REALYU_PRIMARY_PILL_CLASS}
            >
              {t('Subscribe plan')}
            </Link>
          </div>

          {activePersonalSubscriptions.length === 0 ? (
            <div className='flex flex-1 flex-col justify-between gap-4 pt-1'>
              <p
                className='text-muted-foreground text-sm'
                data-testid='entitlements-empty'
              >
                {t('No active subscription')}
              </p>
              <p className='text-muted-foreground text-right text-xs'>
                {t('Balance can be used directly for subscriptions')}
              </p>
            </div>
          ) : (
            <div className='divide-border divide-y'>
              {activePersonalSubscriptions.map((record) => {
                const sub = record.subscription
                const rawPlan = (
                  record as unknown as { plan?: { title?: string } }
                ).plan
                const total = Math.max(0, Number(sub.amount_total || 0))
                const used = Math.max(0, Number(sub.amount_used || 0))
                const totalRem = Math.max(0, total - used)
                const weeklyTotal = Math.max(0, Number(sub.weekly_amount || 0))
                const weeklyUsed = Math.max(0, Number(sub.weekly_used || 0))
                const weeklyRem =
                  weeklyTotal > 0
                    ? Math.max(0, weeklyTotal - weeklyUsed)
                    : totalRem
                const resetAt = sub.weekly_reset_at || sub.next_reset_time || 0

                return (
                  <article
                    key={sub.id}
                    className='space-y-3 py-2 first:pt-0 last:pb-0'
                  >
                    <div className='flex flex-wrap items-center justify-between gap-2'>
                      <h3 className='text-sm font-medium'>
                        {rawPlan?.title || `${t('Personal plan')} #${sub.id}`}
                      </h3>
                      <span className='rounded-full bg-emerald-500/10 px-2 py-0.5 text-xs font-medium text-emerald-600 dark:text-emerald-400'>
                        {t('Active')}
                      </span>
                    </div>

                    {weeklyTotal > 0 && (
                      <div className='space-y-1 text-xs'>
                        <div className='flex justify-between'>
                          <span className='text-muted-foreground'>
                            {t('Weekly remaining')}
                          </span>
                          <span className='font-semibold tabular-nums'>
                            {formatCurrencyFromUSD(weeklyRem / quotaPerUnit, {
                              locale,
                            })}{' '}
                            /{' '}
                            {formatCurrencyFromUSD(weeklyTotal / quotaPerUnit, {
                              locale,
                            })}
                          </span>
                        </div>
                        <Progress
                          value={Math.min(
                            100,
                            (weeklyUsed / Math.max(1, weeklyTotal)) * 100
                          )}
                          className='h-1.5'
                        />
                      </div>
                    )}

                    {total > 0 && (
                      <div className='space-y-1 text-xs'>
                        <div className='flex justify-between'>
                          <span className='text-muted-foreground'>
                            {t('Total remaining')}
                          </span>
                          <span className='font-semibold tabular-nums'>
                            {formatCurrencyFromUSD(totalRem / quotaPerUnit, {
                              locale,
                            })}{' '}
                            /{' '}
                            {formatCurrencyFromUSD(total / quotaPerUnit, {
                              locale,
                            })}
                          </span>
                        </div>
                        <Progress
                          value={Math.min(
                            100,
                            (used / Math.max(1, total)) * 100
                          )}
                          className='h-1.5'
                        />
                      </div>
                    )}

                    <div className='text-muted-foreground flex flex-wrap justify-between gap-2 text-xs'>
                      {resetAt > 0 && resetAt < sub.end_time && (
                        <span>
                          {t('Next weekly reset')}:{' '}
                          {new Date(resetAt * 1000).toLocaleString(locale)}
                        </span>
                      )}
                      <span>
                        {t('Subscription expires')}:{' '}
                        {new Date(sub.end_time * 1000).toLocaleString(locale)}
                      </span>
                    </div>
                  </article>
                )
              })}
            </div>
          )}
        </Card>

        {/* Right: 个人邀请码 */}
        <Card
          className='flex min-w-0 flex-col justify-between gap-3 p-4 sm:p-5'
          data-testid='personal-invitation'
        >
          <div className='flex flex-wrap items-center justify-between gap-2'>
            <h2 className='text-sm font-semibold'>
              {t('Personal invitation code')}
            </h2>
            <Link
              to='/affiliate'
              className='text-xs font-medium text-sky-700 hover:underline dark:text-sky-400'
            >
              {t('View records')}
            </Link>
          </div>

          <div className='bg-muted/60 border-border flex flex-wrap items-center justify-between gap-3 rounded-xl border px-3.5 py-3'>
            <code
              className='min-w-0 flex-1 font-mono text-lg font-semibold tracking-wide break-all'
              data-testid='personal-invite-code'
            >
              {affCode || '—'}
            </code>
            <button
              type='button'
              disabled={!affCode}
              onClick={() => void handleCopyInviteCode()}
              className={REALYU_SECONDARY_PILL_CLASS}
            >
              {copiedInviteKind === 'code' ? (
                <Check className='size-3.5' />
              ) : (
                <Copy className='size-3.5' />
              )}
              <span>
                {copiedInviteKind === 'code'
                  ? t('Copied')
                  : t('Copy invite code')}
              </span>
            </button>
          </div>

          <div className='flex flex-wrap items-center justify-between gap-3 pt-0.5'>
            <button
              type='button'
              disabled={!affCode}
              onClick={() => void handleCopyInviteLink()}
              className={REALYU_PRIMARY_PILL_CLASS}
            >
              {copiedInviteKind === 'link' ? (
                <Check className='size-3.5' />
              ) : (
                <Link2 className='size-3.5' />
              )}
              <span>
                {copiedInviteKind === 'link'
                  ? t('Copied')
                  : t('Copy invite link')}
              </span>
            </button>
            <p className='text-muted-foreground ml-auto text-right text-xs leading-relaxed'>
              {t(
                'Friends who register with your invite code earn referral rewards.'
              )}
            </p>
          </div>
        </Card>
      </div>

      {/* Row 3: 12-column grid (5 cols 一键配置 | 7 cols 用量趋势) */}
      <div className='grid min-w-0 grid-cols-1 gap-4 lg:grid-cols-12'>
        <div className='min-w-0 lg:col-span-5'>
          <WorkspaceQuickSetupCard
            key={userId}
            userId={userId}
            apiKey={data?.api_key ?? null}
            hasKey={Boolean(data?.api_key?.id)}
            team={data?.team ?? null}
            className='h-full'
          />
        </div>
        <div className='min-w-0 lg:col-span-7'>
          <WorkspaceUsageTrendCard
            items={trendQuery.data ?? []}
            rangeDays={trendRangeDays}
            onRangeDaysChange={setTrendRangeDays}
            loading={trendQuery.isPending}
            fetching={trendQuery.isFetching}
            onRefresh={() => void trendQuery.refetch()}
            className='h-full'
          />
        </div>
      </div>

      {/* Row 4: 模型可用性 embedded board */}
      {Boolean(userId) && (
        <div data-testid='workspace-availability-section' className='min-w-0'>
          <ModelAvailabilityBoard embedded />
        </div>
      )}
    </div>
  )
}
