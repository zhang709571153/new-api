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
import { Crown, CalendarClock, Package, Users } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { Dialog } from '@/components/dialog'
import { GroupBadge } from '@/components/group-badge'
import { StatusBadge } from '@/components/status-badge'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Combobox } from '@/components/ui/combobox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Separator } from '@/components/ui/separator'
import { useSystemConfig } from '@/hooks/use-system-config'
import { formatQuota } from '@/lib/format'
import { handleServerError } from '@/lib/handle-server-error'

import {
  paySubscriptionStripe,
  paySubscriptionCreem,
  paySubscriptionEpay,
  paySubscriptionWaffoPancake,
  paySubscriptionBalance,
} from '../../api'
import {
  calculatePlanBalanceQuota,
  calculatePlanValueSummary,
  formatDuration,
  formatPlanPrice,
  formatResetPeriod,
  normalizePlanFundingScope,
} from '../../lib'
import type { PlanRecord } from '../../types'

interface PaymentMethod {
  type: string
  name?: string
}

interface Props {
  open: boolean
  onOpenChange: (open: boolean) => void
  plan: PlanRecord | null
  enableStripe?: boolean
  enableCreem?: boolean
  enableWaffoPancake?: boolean
  enableOnlineTopUp?: boolean
  epayMethods?: PaymentMethod[]
  purchaseLimit?: number
  purchaseCount?: number
  userQuota?: number
  alreadyOwnsTeam?: boolean
  ownedTeamName?: string
  onNavigateToTeam?: () => void
  onPurchaseSuccess?: () => void | Promise<void>
}

export function SubscriptionPurchaseDialog(props: Props) {
  const { t } = useTranslation()
  const { currency } = useSystemConfig()
  const [paying, setPaying] = useState(false)
  const [selectedEpayMethod, setSelectedEpayMethod] = useState('')
  const [teamNameDraft, setTeamNameDraft] = useState<{
    planId: number
    value: string
  }>({ planId: 0, value: '' })

  const plan = props.plan?.plan
  if (!plan) return null

  const defaultEpayMethod = props.epayMethods?.[0]?.type || ''
  const effectiveEpayMethod =
    selectedEpayMethod &&
    (props.epayMethods || []).some((m) => m.type === selectedEpayMethod)
      ? selectedEpayMethod
      : defaultEpayMethod
  const teamName = teamNameDraft.planId === plan.id ? teamNameDraft.value : ''

  const closeDialog = (nextOpen: boolean) => {
    if (!nextOpen) {
      setSelectedEpayMethod('')
      setTeamNameDraft({ planId: 0, value: '' })
    }
    props.onOpenChange(nextOpen)
  }

  const fundingScope = normalizePlanFundingScope(plan.funding_scope)
  const isTeamPlan = fundingScope === 'team'
  const seatLimit = Number(plan.seat_limit || 0)
  const weeklyAmount = Number(plan.weekly_amount || 0)
  const totalAmount = Number(plan.total_amount || 0)
  const priceText = formatPlanPrice(plan.price_amount, plan.currency)
  const valueSummary = calculatePlanValueSummary(plan, currency)

  const hasStripe = props.enableStripe && !!plan.stripe_price_id
  const hasCreem = props.enableCreem && !!plan.creem_product_id
  const hasWaffoPancake =
    props.enableWaffoPancake && !!plan.waffo_pancake_product_id
  const hasEpay =
    props.enableOnlineTopUp && (props.epayMethods || []).length > 0
  const hasAnyPayment = hasStripe || hasCreem || hasWaffoPancake || hasEpay

  const balanceCost = calculatePlanBalanceQuota(plan, currency)
  const userQuota = Math.max(0, Number(props.userQuota || 0))
  const allowBalancePay = plan.allow_balance_pay !== false
  const insufficientBalance = userQuota < balanceCost
  const limitReached =
    (props.purchaseLimit || 0) > 0 &&
    (props.purchaseCount || 0) >= (props.purchaseLimit || 0)
  const teamOwnedBlocked = isTeamPlan && Boolean(props.alreadyOwnsTeam)
  const purchaseBlocked = limitReached || teamOwnedBlocked
  const trimmedTeamName = isTeamPlan ? teamName.trim() : ''

  const buildPayPayload = () => {
    if (trimmedTeamName) {
      return { plan_id: plan.id, team_name: trimmedTeamName }
    }
    return { plan_id: plan.id }
  }

  const handlePayStripe = async () => {
    if (purchaseBlocked) return
    setPaying(true)
    try {
      const res = await paySubscriptionStripe(buildPayPayload())
      if ((res.success || res.message === 'success') && res.data?.pay_link) {
        window.open(res.data.pay_link, '_blank')
        toast.success(t('Payment page opened'))
        closeDialog(false)
      } else {
        handleServerError(res, t('Payment request failed'))
      }
    } catch (error) {
      handleServerError(error, t('Payment request failed'))
    } finally {
      setPaying(false)
    }
  }

  const handlePayCreem = async () => {
    if (purchaseBlocked) return
    setPaying(true)
    try {
      const res = await paySubscriptionCreem(buildPayPayload())
      if (
        (res.success || res.message === 'success') &&
        res.data?.checkout_url
      ) {
        window.open(res.data.checkout_url, '_blank')
        toast.success(t('Payment page opened'))
        closeDialog(false)
      } else {
        handleServerError(res, t('Payment request failed'))
      }
    } catch (error) {
      handleServerError(error, t('Payment request failed'))
    } finally {
      setPaying(false)
    }
  }

  // In-tab redirect (not window.open) — user-gesture context is lost
  // across the await, so a popup would be blocked. Same as the wallet hook.
  const handlePayWaffoPancake = async () => {
    if (purchaseBlocked) return
    setPaying(true)
    try {
      const res = await paySubscriptionWaffoPancake(buildPayPayload())
      if (
        (res.success || res.message === 'success') &&
        res.data?.checkout_url
      ) {
        toast.success(t('Redirecting to payment page...'))
        window.location.href = res.data.checkout_url
      } else {
        handleServerError(res, t('Payment request failed'))
      }
    } catch (error) {
      handleServerError(error, t('Payment request failed'))
    } finally {
      setPaying(false)
    }
  }

  const isSafari =
    typeof navigator !== 'undefined' &&
    /^((?!chrome|android).)*safari/i.test(navigator.userAgent)

  const handlePayEpay = async () => {
    if (purchaseBlocked) return
    if (!effectiveEpayMethod) {
      toast.error(t('Please select a payment method'))
      return
    }
    setPaying(true)
    try {
      const res = await paySubscriptionEpay({
        ...buildPayPayload(),
        payment_method: effectiveEpayMethod,
      })
      if ((res.success || res.message === 'success') && res.url) {
        const form = document.createElement('form')
        form.action = res.url
        form.method = 'POST'
        if (!isSafari) {
          form.target = '_blank'
        }
        Object.entries(res.data || {}).forEach(([key, value]) => {
          const input = document.createElement('input')
          input.type = 'hidden'
          input.name = key
          input.value = String(value)
          form.appendChild(input)
        })
        document.body.appendChild(form)
        form.submit()
        form.remove()
        toast.success(t('Payment initiated'))
        closeDialog(false)
      } else {
        handleServerError(res, t('Payment request failed'))
      }
    } catch (error) {
      handleServerError(error, t('Payment request failed'))
    } finally {
      setPaying(false)
    }
  }

  const handlePayBalance = async () => {
    if (purchaseBlocked) return
    if (!allowBalancePay) {
      toast.error(t('This plan does not allow balance redemption'))
      return
    }
    setPaying(true)
    try {
      const res = await paySubscriptionBalance(buildPayPayload())
      if (res.success) {
        toast.success(t('Subscription purchased successfully'))
        void props.onPurchaseSuccess?.()
        closeDialog(false)
      } else {
        handleServerError(res, t('Payment request failed'))
      }
    } catch (error) {
      handleServerError(error, t('Payment request failed'))
    } finally {
      setPaying(false)
    }
  }

  const handleGoToTeam = () => {
    closeDialog(false)
    if (props.onNavigateToTeam) {
      props.onNavigateToTeam()
      return
    }
    window.location.assign('/team')
  }

  return (
    <Dialog
      open={props.open}
      onOpenChange={closeDialog}
      title={
        <>
          <Crown className='h-5 w-5' />
          {isTeamPlan ? t('Purchase Team Plan') : t('Purchase Subscription')}
        </>
      }
      contentClassName='max-sm:w-[calc(100vw-1.5rem)] sm:max-w-md'
      titleClassName='flex items-center gap-2'
      contentHeight='auto'
      bodyClassName='space-y-4'
    >
      <div className='space-y-3 sm:space-y-4'>
        <div className='bg-muted/50 space-y-2.5 rounded-lg border p-3 sm:space-y-3 sm:p-4'>
          <div className='flex items-center justify-between gap-2'>
            <span className='text-muted-foreground text-sm'>
              {t('Plan Name')}
            </span>
            <div className='flex min-w-0 items-center gap-1.5'>
              <span className='max-w-[180px] truncate text-sm font-medium'>
                {plan.title}
              </span>
              <StatusBadge
                label={isTeamPlan ? t('Team') : t('Personal')}
                variant={isTeamPlan ? 'info' : 'neutral'}
                copyable={false}
              />
            </div>
          </div>
          <div className='flex items-center justify-between'>
            <span className='text-muted-foreground text-sm'>
              {t('Validity Period')}
            </span>
            <span className='flex items-center gap-1 text-sm'>
              <CalendarClock className='h-3.5 w-3.5' />
              {formatDuration(plan, t)}
            </span>
          </div>
          {isTeamPlan && seatLimit > 0 && (
            <div className='flex items-center justify-between'>
              <span className='text-muted-foreground text-sm'>
                {t('Team Seats')}
              </span>
              <span className='flex items-center gap-1 text-sm font-medium'>
                <Users className='h-3.5 w-3.5' />
                {t('{{count}} seats (incl. owner)', { count: seatLimit })}
              </span>
            </div>
          )}
          {weeklyAmount > 0 && (
            <div className='flex items-center justify-between'>
              <span className='text-muted-foreground text-sm'>
                {t('Weekly Quota')}
              </span>
              <span className='text-sm font-medium'>
                {formatQuota(weeklyAmount)}
              </span>
            </div>
          )}
          {formatResetPeriod(plan, t) !== t('No Reset') && (
            <div className='flex justify-between'>
              <span className='text-muted-foreground text-sm'>
                {t('Reset Period')}
              </span>
              <span className='text-sm'>{formatResetPeriod(plan, t)}</span>
            </div>
          )}
          <div className='flex items-center justify-between'>
            <span className='text-muted-foreground text-sm'>
              {t('Plan Quota')}
            </span>
            <span className='flex items-center gap-1 text-sm'>
              <Package className='h-3.5 w-3.5' />
              {totalAmount > 0 ? formatQuota(totalAmount) : t('Unlimited')}
            </span>
          </div>
          {valueSummary && (
            <div className='flex items-center justify-between'>
              <span className='text-muted-foreground text-sm'>
                {t('Quota Value')}
              </span>
              <span className='text-xs font-semibold text-emerald-600 dark:text-emerald-400'>
                {t('Equivalent to {{cost}} per {{base}} quota', {
                  cost: valueSummary.costLabel,
                  base: valueSummary.baseLabel,
                })}
              </span>
            </div>
          )}
          {plan.upgrade_group && (
            <div className='flex items-center justify-between'>
              <span className='text-muted-foreground text-sm'>
                {t('Upgrade Group')}
              </span>
              <GroupBadge group={plan.upgrade_group} />
            </div>
          )}
          <Separator />
          <div className='flex items-center justify-between'>
            <span className='text-sm font-medium'>{t('Amount Due')}</span>
            <span className='text-primary text-lg font-bold'>{priceText}</span>
          </div>
        </div>

        {teamOwnedBlocked && (
          <Alert variant='destructive'>
            <AlertDescription className='space-y-2'>
              <p>
                {props.ownedTeamName
                  ? t(
                      'You already own team "{{name}}". Each account can own one active team at a time.',
                      { name: props.ownedTeamName }
                    )
                  : t(
                      'You already own a team. Each account can own one active team at a time.'
                    )}
              </p>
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

        {isTeamPlan && !teamOwnedBlocked && (
          <div className='space-y-2 rounded-md border p-3'>
            <Label htmlFor='team-purchase-name' className='text-xs font-medium'>
              {t('Team Name (optional)')}
            </Label>
            <Input
              id='team-purchase-name'
              value={teamName}
              onChange={(e) =>
                setTeamNameDraft({ planId: plan.id, value: e.target.value })
              }
              maxLength={40}
              disabled={paying}
              placeholder={t('Leave blank to use default team name')}
              className='h-9'
            />
            <p className='text-muted-foreground text-xs'>
              {t(
                'Your team and shared subscription are created automatically after payment succeeds.'
              )}
            </p>
          </div>
        )}

        {limitReached && (
          <Alert variant='destructive'>
            <AlertDescription>
              {t('Purchase limit reached')} ({props.purchaseCount}/
              {props.purchaseLimit})
            </AlertDescription>
          </Alert>
        )}

        <div className='flex flex-col gap-2 rounded-md border p-3'>
          <div className='flex items-center justify-between gap-2 text-xs'>
            <span className='text-muted-foreground'>{t('Required')}</span>
            <span>{formatQuota(balanceCost)}</span>
          </div>
          <div className='flex items-center justify-between gap-2 text-xs'>
            <span className='text-muted-foreground'>{t('Available')}</span>
            <span>{formatQuota(userQuota)}</span>
          </div>
          {!allowBalancePay ? (
            <Alert variant='destructive'>
              <AlertDescription>
                {t('This plan does not allow balance redemption')}
              </AlertDescription>
            </Alert>
          ) : (
            insufficientBalance && (
              <Alert variant='destructive'>
                <AlertDescription>{t('Insufficient balance')}</AlertDescription>
              </Alert>
            )
          )}
          <Button
            type='button'
            variant='outline'
            onClick={handlePayBalance}
            disabled={
              paying ||
              purchaseBlocked ||
              !allowBalancePay ||
              insufficientBalance
            }
          >
            {t('Pay with Balance')}
          </Button>
        </div>

        {hasAnyPayment && (
          <div className='space-y-3'>
            <p className='text-muted-foreground text-xs'>
              {t('Select payment method')}
            </p>
            {(hasStripe || hasCreem || hasWaffoPancake) && (
              <div className='grid grid-cols-2 gap-2 sm:flex'>
                {hasStripe && (
                  <Button
                    type='button'
                    variant='outline'
                    className='flex-1'
                    onClick={handlePayStripe}
                    disabled={paying || purchaseBlocked}
                  >
                    Stripe
                  </Button>
                )}
                {hasCreem && (
                  <Button
                    type='button'
                    variant='outline'
                    className='flex-1'
                    onClick={handlePayCreem}
                    disabled={paying || purchaseBlocked}
                  >
                    Creem
                  </Button>
                )}
                {hasWaffoPancake && (
                  <Button
                    type='button'
                    variant='outline'
                    className='flex-1'
                    onClick={handlePayWaffoPancake}
                    disabled={paying || purchaseBlocked}
                  >
                    Waffo Pancake
                  </Button>
                )}
              </div>
            )}
            {hasEpay && (
              <div className='grid grid-cols-[minmax(0,1fr)_auto] gap-2'>
                <Combobox
                  options={(props.epayMethods || []).map((m) => ({
                    value: m.type,
                    label: m.name || m.type,
                  }))}
                  value={effectiveEpayMethod}
                  onValueChange={(v) => v !== null && setSelectedEpayMethod(v)}
                  disabled={purchaseBlocked}
                  className='flex-1'
                />
                <Button
                  type='button'
                  onClick={handlePayEpay}
                  disabled={paying || !effectiveEpayMethod || purchaseBlocked}
                >
                  {t('Pay')}
                </Button>
              </div>
            )}
          </div>
        )}
      </div>
    </Dialog>
  )
}
