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
import { Check, Crown, RefreshCw, Users } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { EmptyState } from '@/components/empty-state'
import { StatusBadge } from '@/components/status-badge'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Progress } from '@/components/ui/progress'
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from '@/components/ui/tooltip'
import {
  getPublicPlans,
  getSelfSubscriptionFull,
  updateBillingPreference,
} from '@/features/subscriptions/api'
import { SubscriptionPurchaseDialog } from '@/features/subscriptions/components/dialogs/subscription-purchase-dialog'
import {
  calculatePlanValueSummary,
  formatDuration,
  normalizePlanCurrency,
  normalizePlanFundingScope,
  type PlanFundingScope,
} from '@/features/subscriptions/lib'
import type {
  PlanRecord,
  UserSubscriptionRecord,
} from '@/features/subscriptions/types'
import { getWorkspaceTeam, type TeamInfo } from '@/features/workspace/api'
import { useSystemConfig } from '@/hooks/use-system-config'
import { toIntlLocale } from '@/i18n/languages'
import { formatQuota } from '@/lib/format'
import { handleServerError } from '@/lib/handle-server-error'
import { requireServerSuccess } from '@/lib/server-error-message'
import { cn } from '@/lib/utils'
import { useAuthStore } from '@/stores/auth-store'

import type { PaymentMethod, TopupInfo } from '../types'

interface SubscriptionPlansCardProps {
  topupInfo: TopupInfo | null
  onAvailabilityChange?: (available: boolean) => void
  userQuota?: number
  initialScope?: PlanFundingScope
  forceVisible?: boolean
  refreshTrigger?: number
  onNavigateToTeam?: () => void
  onPurchaseSuccess?: () => void | Promise<void>
}

function getEpayMethods(payMethods: PaymentMethod[] = []): PaymentMethod[] {
  return payMethods.filter(
    (m) => m?.type && m.type !== 'stripe' && m.type !== 'creem'
  )
}

function getBillingPreferenceLabel(
  preference: string,
  t: (key: string) => string
): string {
  switch (preference) {
    case 'subscription_first':
      return t('Subscription First')
    case 'wallet_first':
      return t('Wallet First')
    case 'subscription_only':
      return t('Subscription Only')
    case 'wallet_only':
      return t('Wallet Only')
    default:
      return preference
  }
}

export function SubscriptionPlansCard(props: SubscriptionPlansCardProps) {
  const { t, i18n } = useTranslation()
  const locale = toIntlLocale(i18n.resolvedLanguage || i18n.language) ?? 'en'
  const isZh = locale.toLowerCase().startsWith('zh')
  const { currency } = useSystemConfig()
  const currentUserId = useAuthStore((state) => state.auth.user?.id)
  const currentUserGroup = useAuthStore((state) => state.auth.user?.group)

  const [plans, setPlans] = useState<PlanRecord[]>([])
  const [activeSubscriptions, setActiveSubscriptions] = useState<
    UserSubscriptionRecord[]
  >([])
  const [allSubscriptions, setAllSubscriptions] = useState<
    UserSubscriptionRecord[]
  >([])
  const [billingPreference, setBillingPreference] =
    useState('subscription_first')
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [manualScope, setManualScope] = useState<{
    forInitial: PlanFundingScope | undefined
    scope: PlanFundingScope
  } | null>(null)
  const [ownedTeam, setOwnedTeam] = useState<TeamInfo | null>(null)
  const [nowSeconds, setNowSeconds] = useState(() => Date.now() / 1000)

  const [purchaseOpen, setPurchaseOpen] = useState(false)
  const [selectedPlan, setSelectedPlan] = useState<PlanRecord | null>(null)

  const enableStripe = !!props.topupInfo?.enable_stripe_topup
  const enableCreem = !!props.topupInfo?.enable_creem_topup
  const enableWaffoPancake = !!props.topupInfo?.enable_waffo_pancake_topup
  const enableOnlineTopUp = !!props.topupInfo?.enable_online_topup
  const epayMethods = useMemo(
    () => getEpayMethods(props.topupInfo?.pay_methods),
    [props.topupInfo?.pay_methods]
  )

  useEffect(() => {
    const timer = setInterval(() => setNowSeconds(Date.now() / 1000), 30000)
    return () => clearInterval(timer)
  }, [])

  const fetchPlans = useCallback(async () => {
    try {
      const res = requireServerSuccess(await getPublicPlans())
      if (res.success) {
        setPlans(res.data || [])
      }
    } catch (error) {
      handleServerError(error)
      setPlans([])
    }
  }, [])

  const fetchSelfSubscription = useCallback(async () => {
    try {
      const res = requireServerSuccess(await getSelfSubscriptionFull())
      if (res.success && res.data) {
        setBillingPreference(
          res.data.billing_preference || 'subscription_first'
        )
        setActiveSubscriptions(res.data.subscriptions || [])
        setAllSubscriptions(res.data.all_subscriptions || [])
      }
    } catch (error) {
      handleServerError(error)
    }
  }, [])

  const fetchOwnedTeam = useCallback(async () => {
    if (!currentUserId) {
      setOwnedTeam(null)
      return
    }
    try {
      const teamData = await getWorkspaceTeam()
      if (teamData?.team && teamData.team.owner_user_id === currentUserId) {
        setOwnedTeam(teamData.team)
      } else {
        setOwnedTeam(null)
      }
    } catch {
      // Best-effort check so plan display continues even if workspace API is unavailable.
    }
  }, [currentUserId])

  useEffect(() => {
    const init = async () => {
      setLoading(true)
      await Promise.all([
        fetchPlans(),
        fetchSelfSubscription(),
        fetchOwnedTeam(),
      ])
      setLoading(false)
    }
    void init()
  }, [fetchPlans, fetchSelfSubscription, fetchOwnedTeam])

  useEffect(() => {
    if (!props.refreshTrigger || props.refreshTrigger <= 0) return
    const syncRefresh = async () => {
      await Promise.all([fetchSelfSubscription(), fetchOwnedTeam()])
    }
    void syncRefresh()
  }, [props.refreshTrigger, fetchSelfSubscription, fetchOwnedTeam])

  const isIplkSiteOrUser = useMemo(() => {
    const grp = (currentUserGroup || '').trim().toLowerCase()
    if (grp === 'iplk' || grp.startsWith('iplk_')) return true
    if (
      typeof window !== 'undefined' &&
      window.location.hostname.toLowerCase().includes('iplk')
    ) {
      return true
    }
    return false
  }, [currentUserGroup])

  const filterAndSortScopePlans = useCallback(
    (scope: PlanFundingScope) => {
      const scoped = plans.filter(
        (p) =>
          p?.plan && normalizePlanFundingScope(p.plan.funding_scope) === scope
      )
      const siteMatched = scoped.filter((p) => {
        const title = (p.plan.title || '').trim()
        const isIplkPlan = /^IPLK\b/i.test(title)
        return isIplkSiteOrUser ? isIplkPlan : !isIplkPlan
      })
      const effective = siteMatched.length > 0 ? siteMatched : scoped
      return [...effective].sort((a, b) => {
        const priceDiff =
          Number(a.plan.price_amount || 0) - Number(b.plan.price_amount || 0)
        if (priceDiff !== 0) return priceDiff
        const seatDiff =
          Number(a.plan.seat_limit || 0) - Number(b.plan.seat_limit || 0)
        if (seatDiff !== 0) return seatDiff
        return Number(a.plan.id || 0) - Number(b.plan.id || 0)
      })
    },
    [isIplkSiteOrUser, plans]
  )

  const personalPlans = useMemo(
    () => filterAndSortScopePlans('personal'),
    [filterAndSortScopePlans]
  )

  const teamPlans = useMemo(
    () => filterAndSortScopePlans('team'),
    [filterAndSortScopePlans]
  )

  let selectedScope: PlanFundingScope = 'personal'
  if (manualScope && manualScope.forInitial === props.initialScope) {
    selectedScope = manualScope.scope
  } else if (
    props.initialScope === 'personal' ||
    props.initialScope === 'team'
  ) {
    selectedScope = props.initialScope
  } else if (!loading && personalPlans.length === 0 && teamPlans.length > 0) {
    selectedScope = 'team'
  }

  const filteredPlans = selectedScope === 'team' ? teamPlans : personalPlans

  const handleRefresh = async () => {
    setRefreshing(true)
    try {
      await Promise.all([
        fetchPlans(),
        fetchSelfSubscription(),
        fetchOwnedTeam(),
      ])
    } finally {
      setRefreshing(false)
    }
  }

  const handlePreferenceChange = async (pref: string) => {
    const previous = billingPreference
    setBillingPreference(pref)
    try {
      const res = await updateBillingPreference(pref)
      if (res.success) {
        toast.success(t('Updated successfully'))
        const normalized = res.data?.billing_preference || pref
        setBillingPreference(normalized)
      } else {
        handleServerError(res, t('Update failed'))
        setBillingPreference(previous)
      }
    } catch (error) {
      handleServerError(error, t('Request failed'))
      setBillingPreference(previous)
    }
  }

  const hasActive = activeSubscriptions.length > 0
  const hasAny = allSubscriptions.length > 0
  const isAvailable =
    loading ||
    plans.length > 0 ||
    hasAny ||
    Boolean(props.forceVisible) ||
    Boolean(props.initialScope)

  const planPurchaseCountMap = useMemo(() => {
    const map = new Map<number, number>()
    for (const sub of allSubscriptions) {
      const planId = sub.subscription?.plan_id
      const source = sub.subscription?.source
      if (!planId) continue
      if (source && source !== 'purchase') continue
      map.set(planId, (map.get(planId) || 0) + 1)
    }
    return map
  }, [allSubscriptions])

  const planTitleMap = useMemo(() => {
    const map = new Map<number, string>()
    for (const p of plans) {
      if (p?.plan?.id && p.plan.title) {
        map.set(p.plan.id, p.plan.title)
      }
    }
    return map
  }, [plans])

  const getRemainingDays = (sub: UserSubscriptionRecord) => {
    const endTime = sub.subscription?.end_time || 0
    if (!endTime) return 0
    const diff = endTime - nowSeconds
    return Math.max(0, Math.ceil(diff / 86400))
  }

  const getUsagePercent = (sub: UserSubscriptionRecord) => {
    const total = sub.subscription?.amount_total || 0
    const used = sub.subscription?.amount_used || 0
    if (total <= 0) return 0
    return Math.min(100, Math.round((used / total) * 100))
  }

  const { onAvailabilityChange } = props
  useEffect(() => {
    onAvailabilityChange?.(isAvailable)
  }, [isAvailable, onAvailabilityChange])

  if (!isAvailable) {
    return null
  }

  const handleGoToTeam = () => {
    if (props.onNavigateToTeam) {
      props.onNavigateToTeam()
      return
    }
    window.location.assign('/team')
  }

  if (loading) {
    return (
      <section className='space-y-4'>
        <div className='flex items-center justify-between'>
          <Skeleton className='h-7 w-32' />
          <Skeleton className='h-9 w-44 rounded-xl' />
        </div>
        <div className='grid grid-cols-1 gap-4 md:grid-cols-3'>
          {[1, 2, 3].map((idx) => (
            <Skeleton key={idx} className='h-72 rounded-2xl' />
          ))}
        </div>
      </section>
    )
  }

  return (
    <>
      <section className='space-y-4' data-testid='wallet-subscriptions-section'>
        {/* Header row matching Screenshot 7: 订阅套餐 on left + 个人专享 | 团队专享 on right */}
        <div className='flex flex-wrap items-center justify-between gap-3'>
          <h2 className='text-xl font-bold tracking-tight'>
            {t('Subscription Plans')}
          </h2>

          <Tabs
            value={selectedScope}
            onValueChange={(value) => {
              setManualScope({
                forInitial: props.initialScope,
                scope: value === 'team' ? 'team' : 'personal',
              })
            }}
          >
            <TabsList className='rounded-xl p-1'>
              <TabsTrigger value='personal' className='rounded-lg px-3.5'>
                {t('Personal Plans')}
              </TabsTrigger>
              <TabsTrigger value='team' className='rounded-lg px-3.5'>
                {t('Team Plans')}
              </TabsTrigger>
            </TabsList>
          </Tabs>
        </div>

        {selectedScope === 'team' && ownedTeam && (
          <Alert>
            <AlertDescription className='flex flex-wrap items-center justify-between gap-2 text-xs'>
              <span>
                {t(
                  'You already own team "{{name}}". Manage members and invitations on the team page.',
                  { name: ownedTeam.name }
                )}
              </span>
              <Button
                type='button'
                variant='outline'
                size='sm'
                onClick={handleGoToTeam}
              >
                {t('Go to My Team')}
              </Button>
            </AlertDescription>
          </Alert>
        )}

        {/* 3-column Plan Cards Grid matching Screenshot 7 */}
        {filteredPlans.length > 0 ? (
          <div className='grid grid-cols-1 gap-4 md:grid-cols-3'>
            {filteredPlans.map((p, index) => {
              const plan = p?.plan
              if (!plan) return null
              const totalAmount = Number(plan.total_amount || 0)
              const weeklyAmount = Number(plan.weekly_amount || 0)
              const seatLimit = Number(plan.seat_limit || 0)
              const isTeamPlan =
                normalizePlanFundingScope(plan.funding_scope) === 'team'
              const planCurrencySymbol =
                normalizePlanCurrency(plan.currency) === 'CNY' ? '¥' : '$'
              const displayPriceNumber = Number(plan.price_amount || 0).toFixed(
                2
              )
              const valueSummary = calculatePlanValueSummary(plan, currency)

              const trimmedTitle = (plan.title || '').trim()
              const isRecommended =
                trimmedTitle === '标准' ||
                /standard|pro/i.test(trimmedTitle) ||
                (filteredPlans.length >= 3 && index === 1)

              const limit = Number(plan.max_purchase_per_user || 0)
              const count = planPurchaseCountMap.get(plan.id) || 0
              const reached = limit > 0 && count >= limit

              let discountBadgeText = ''
              if (valueSummary) {
                if (isZh) {
                  const fold = (valueSummary.ratio * 10).toFixed(1)
                  discountBadgeText = t('Approx. {{fold}} fold at full usage', {
                    fold,
                  })
                } else {
                  discountBadgeText = t(
                    'Equivalent to {{cost}} per {{base}} quota',
                    {
                      cost: valueSummary.costLabel,
                      base: valueSummary.baseLabel,
                    }
                  )
                }
              }

              return (
                <Card
                  key={plan.id}
                  data-card-hover='false'
                  className={cn(
                    'group relative flex min-w-0 flex-col overflow-hidden rounded-2xl border p-0 transition-colors',
                    isRecommended
                      ? 'border-sky-400 ring-1 ring-sky-200 dark:border-sky-500 dark:ring-sky-900'
                      : 'border-border hover:border-sky-300 dark:hover:border-sky-800'
                  )}
                >
                  {/* Top sky-blue accent bar matching Screenshot 7 */}
                  <div className='h-1 w-full bg-gradient-to-r from-sky-400 to-[#0077b6]' />

                  <CardContent className='flex flex-1 flex-col p-5'>
                    {/* Title + Recommended pill */}
                    <div className='mb-3 space-y-2.5'>
                      <div className='flex min-w-0 items-start justify-between gap-2'>
                        <div className='min-w-0'>
                          <h3 className='truncate text-lg font-bold tracking-tight'>
                            {plan.title || t('Subscription Plans')}
                          </h3>
                          {isTeamPlan && seatLimit > 0 && (
                            <p className='text-muted-foreground mt-0.5 text-xs'>
                              {t('{{count}} seats (incl. owner)', {
                                count: seatLimit,
                              })}
                            </p>
                          )}
                          {!isTeamPlan && plan.subtitle && (
                            <p className='text-muted-foreground mt-0.5 truncate text-xs'>
                              {plan.subtitle}
                            </p>
                          )}
                        </div>

                        {isRecommended && (
                          <span className='inline-flex shrink-0 items-center rounded-full bg-[#0077b6] px-3 py-1 text-xs font-bold text-white shadow-2xs dark:bg-sky-600'>
                            {t('Recommended')}
                          </span>
                        )}
                      </div>

                      {/* Price */}
                      <div className='flex flex-wrap items-baseline gap-1'>
                        <span className='text-muted-foreground text-base font-medium'>
                          {planCurrencySymbol}
                        </span>
                        <span className='text-foreground text-3xl font-bold tracking-tight tabular-nums'>
                          {displayPriceNumber}
                        </span>
                        <span className='text-muted-foreground text-xs'>
                          / {formatDuration(plan, t)}
                        </span>
                      </div>

                      {/* Green discount badge (`满额约 8.8 折` / `Equivalent to ...`) */}
                      {discountBadgeText && (
                        <div>
                          <span className='inline-flex rounded-full bg-emerald-50 px-2.5 py-0.5 text-xs font-semibold text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300'>
                            {discountBadgeText}
                          </span>
                        </div>
                      )}
                    </div>

                    {/* Soft grey quota summary box (`周额度` & `总额度`) matching Screenshot 7 */}
                    <div className='bg-muted/60 mb-4 space-y-2 rounded-xl px-3.5 py-3 text-xs'>
                      {weeklyAmount > 0 && (
                        <div className='flex items-baseline justify-between gap-2'>
                          <span className='text-muted-foreground'>
                            {t('Weekly Quota')}
                          </span>
                          <span className='text-foreground font-semibold tabular-nums'>
                            {formatQuota(weeklyAmount)}
                          </span>
                        </div>
                      )}
                      <div className='flex items-baseline justify-between gap-2'>
                        <span className='text-muted-foreground'>
                          {t('Total Quota')}
                        </span>
                        <span className='text-foreground font-semibold tabular-nums'>
                          {totalAmount > 0
                            ? formatQuota(totalAmount)
                            : t('Unlimited')}
                        </span>
                      </div>
                      {isTeamPlan && seatLimit > 0 && (
                        <div className='flex items-baseline justify-between gap-2'>
                          <span className='text-muted-foreground'>
                            {t('Team Seats')}
                          </span>
                          <span className='text-foreground font-semibold tabular-nums'>
                            {t('{{count}} seats (incl. owner)', {
                              count: seatLimit,
                            })}
                          </span>
                        </div>
                      )}
                    </div>

                    {/* Overflow rule checkmark note */}
                    <p className='text-muted-foreground mb-4 flex items-start gap-1.5 text-xs leading-relaxed'>
                      <Check className='mt-0.5 size-3.5 shrink-0 text-[#0077b6] dark:text-sky-400' />
                      <span>
                        {plan.allow_wallet_overflow !== false
                          ? t(
                              'Uses plan quota first, then automatically falls back to account balance.'
                            )
                          : t(
                              'Uses plan quota only; stops when plan quota is exhausted.'
                            )}
                      </span>
                    </p>

                    <div className='flex-1' />

                    {/* Full-width Sky-Blue Subscribe Button */}
                    {reached ? (
                      <Tooltip>
                        <TooltipTrigger render={<div />}>
                          <button
                            type='button'
                            disabled
                            className='bg-muted text-muted-foreground w-full cursor-not-allowed rounded-xl py-2.5 text-sm font-semibold'
                          >
                            {t('Limit Reached')}
                          </button>
                        </TooltipTrigger>
                        <TooltipContent>
                          {t('Purchase limit reached')} ({count}/{limit})
                        </TooltipContent>
                      </Tooltip>
                    ) : (
                      <button
                        type='button'
                        onClick={() => {
                          setSelectedPlan(p)
                          setPurchaseOpen(true)
                        }}
                        className={cn(
                          'w-full rounded-xl bg-[#2a9fd6] text-white transition-colors hover:bg-[#0077b6] focus-visible:ring-2 focus-visible:ring-sky-500 focus-visible:outline-none dark:bg-sky-600 dark:hover:bg-sky-500',
                          isRecommended
                            ? 'py-3 text-sm font-bold shadow-sm'
                            : 'py-2.5 text-sm font-semibold'
                        )}
                      >
                        {isTeamPlan ? t('Buy Team Plan') : t('Subscribe Now')}
                      </button>
                    )}
                  </CardContent>
                </Card>
              )
            })}
          </div>
        ) : (
          <EmptyState
            bordered
            className='min-h-44 py-6'
            icon={selectedScope === 'team' ? Users : Crown}
            title={
              selectedScope === 'team'
                ? t('No team plans available')
                : t('No personal plans available')
            }
            description={
              selectedScope === 'team'
                ? t('Team subscription plans will appear here once published.')
                : t(
                    'Personal subscription plans will appear here once published.'
                  )
            }
          />
        )}

        {/* Active / Past Subscriptions & Billing Preference (shown cleanly below plan cards when present) */}
        {hasAny && (
          <Card className='rounded-2xl p-4'>
            <div className='mb-3 flex flex-wrap items-center justify-between gap-2'>
              <span className='text-sm font-semibold'>
                {t('My Subscriptions')}
              </span>
              <div className='flex items-center gap-2'>
                <Select
                  value={billingPreference}
                  onValueChange={(value) => {
                    if (value) void handlePreferenceChange(value)
                  }}
                  disabled={!hasActive}
                >
                  <SelectTrigger size='sm' className='w-40 text-xs'>
                    <SelectValue>
                      {getBillingPreferenceLabel(billingPreference, t)}
                    </SelectValue>
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      <SelectItem value='subscription_first'>
                        {t('Subscription First')}
                      </SelectItem>
                      <SelectItem value='wallet_first'>
                        {t('Wallet First')}
                      </SelectItem>
                      <SelectItem value='subscription_only'>
                        {t('Subscription Only')}
                      </SelectItem>
                      <SelectItem value='wallet_only'>
                        {t('Wallet Only')}
                      </SelectItem>
                    </SelectGroup>
                  </SelectContent>
                </Select>
                <Button
                  type='button'
                  variant='ghost'
                  size='icon'
                  className='size-8'
                  aria-label={t('Refresh')}
                  onClick={() => void handleRefresh()}
                  disabled={refreshing}
                >
                  <RefreshCw
                    className={cn('size-3.5', refreshing && 'animate-spin')}
                  />
                </Button>
              </div>
            </div>

            <div className='max-h-60 space-y-2.5 overflow-y-auto pr-1'>
              {allSubscriptions.map((sub) => {
                const subscription = sub.subscription
                const totalAmount = Number(subscription?.amount_total || 0)
                const usedAmount = Number(subscription?.amount_used || 0)
                const weeklyTotal = Number(subscription?.weekly_amount || 0)
                const weeklyUsed = Number(subscription?.weekly_used || 0)
                const remainAmount =
                  totalAmount > 0 ? Math.max(0, totalAmount - usedAmount) : 0
                const planTitle = planTitleMap.get(subscription?.plan_id) || ''
                const remainDays = getRemainingDays(sub)
                const usagePercent = getUsagePercent(sub)
                const isExpired = (subscription?.end_time || 0) < nowSeconds
                const isCancelled = subscription?.status === 'cancelled'
                const isActive =
                  subscription?.status === 'active' && !isExpired
                const nextResetTime =
                  subscription?.weekly_reset_at ||
                  subscription?.next_reset_time ||
                  0

                let statusLabel = t('Expired')
                if (isActive) statusLabel = t('Active')
                else if (isCancelled) statusLabel = t('Cancelled')

                return (
                  <div
                    key={subscription?.id}
                    className='bg-muted/30 rounded-xl border p-3 text-xs'
                  >
                    <div className='flex flex-wrap items-center justify-between gap-2'>
                      <div className='flex items-center gap-2'>
                        <span className='font-medium'>
                          {planTitle
                            ? `${planTitle} · #${subscription?.id}`
                            : `${t('Subscription')} #${subscription?.id}`}
                        </span>
                        <StatusBadge
                          label={statusLabel}
                          variant={isActive ? 'success' : 'neutral'}
                          copyable={false}
                        />
                      </div>
                      {isActive && (
                        <span className='text-muted-foreground'>
                          {t('{{count}} days remaining', { count: remainDays })}
                        </span>
                      )}
                    </div>
                    <div className='text-muted-foreground mt-1.5 flex flex-wrap gap-x-4 gap-y-1'>
                      {weeklyTotal > 0 && (
                        <span>
                          {t('Weekly Quota')}:{' '}
                          {formatQuota(Math.max(0, weeklyTotal - weeklyUsed))} /{' '}
                          {formatQuota(weeklyTotal)}
                        </span>
                      )}
                      {totalAmount > 0 && (
                        <span>
                          {t('Total Quota')}: {formatQuota(remainAmount)} /{' '}
                          {formatQuota(totalAmount)}
                        </span>
                      )}
                      {isActive && nextResetTime > 0 && (
                        <span>
                          {t('Next reset')}:{' '}
                          {new Date(nextResetTime * 1000).toLocaleString(
                            locale
                          )}
                        </span>
                      )}
                      <span>
                        {t('Expires')}:{' '}
                        {new Date(
                          (subscription?.end_time || 0) * 1000
                        ).toLocaleString(locale)}
                      </span>
                    </div>
                    {totalAmount > 0 && isActive && (
                      <Progress value={usagePercent} className='mt-2 h-1.5' />
                    )}
                  </div>
                )
              })}
            </div>
          </Card>
        )}
      </section>

      <SubscriptionPurchaseDialog
        open={purchaseOpen}
        onOpenChange={(open) => {
          setPurchaseOpen(open)
          if (!open) {
            void Promise.all([fetchSelfSubscription(), fetchOwnedTeam()])
          }
        }}
        plan={selectedPlan}
        enableStripe={enableStripe}
        enableCreem={enableCreem}
        enableWaffoPancake={enableWaffoPancake}
        enableOnlineTopUp={enableOnlineTopUp}
        epayMethods={epayMethods}
        userQuota={props.userQuota}
        alreadyOwnsTeam={Boolean(ownedTeam)}
        ownedTeamName={ownedTeam?.name}
        onNavigateToTeam={props.onNavigateToTeam}
        onPurchaseSuccess={async () => {
          await Promise.all([
            fetchSelfSubscription(),
            fetchOwnedTeam(),
            Promise.resolve(props.onPurchaseSuccess?.()),
          ])
        }}
        purchaseLimit={
          selectedPlan?.plan?.max_purchase_per_user
            ? Number(selectedPlan.plan.max_purchase_per_user)
            : undefined
        }
        purchaseCount={
          selectedPlan?.plan?.id
            ? planPurchaseCountMap.get(selectedPlan.plan.id)
            : undefined
        }
      />
    </>
  )
}
