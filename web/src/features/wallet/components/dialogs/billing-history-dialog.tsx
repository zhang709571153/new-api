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
import {
  Search,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  Receipt,
  Users,
} from 'lucide-react'
import { useState, useEffect, useCallback, useMemo } from 'react'
import { useTranslation } from 'react-i18next'

import { ConfirmDialog } from '@/components/confirm-dialog'
import { CopyButton } from '@/components/copy-button'
import { Dialog } from '@/components/dialog'
import { EmptyState } from '@/components/empty-state'
import { ErrorState } from '@/components/error-state'
import { StatusBadge } from '@/components/status-badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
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
  getAdminSubscriptionOrders,
  getSelfSubscriptionOrders,
} from '@/features/subscriptions/api'
import {
  formatPlanPrice,
  normalizePlanFundingScope,
} from '@/features/subscriptions/lib'
import type { SubscriptionSelfOrder } from '@/features/subscriptions/types'
import { formatCurrencyFromUSD, formatLocalCurrencyAmount } from '@/lib/currency'
import { formatQuota } from '@/lib/format'
import { getServerErrorMessage } from '@/lib/server-error-message'

import { useBillingHistory } from '../../hooks/use-billing-history'
import {
  getStatusConfig,
  getPaymentMethodName,
  formatTimestamp,
} from '../../lib/billing'

export type BillingOrderTab = 'topup' | 'subscription'

interface BillingHistoryDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  initialOrderTab?: BillingOrderTab
}

export function BillingHistoryDialog(props: BillingHistoryDialogProps) {
  const { t } = useTranslation()
  const {
    records,
    total,
    page,
    pageSize,
    keyword,
    loading,
    completing,
    isAdmin,
    handlePageChange,
    handlePageSizeChange,
    handleSearch,
    handleCompleteOrder,
  } = useBillingHistory()

  const [userOrderTab, setUserOrderTab] = useState<BillingOrderTab | null>(null)
  const orderTab: BillingOrderTab =
    userOrderTab ?? props.initialOrderTab ?? 'topup'
  const [confirmTradeNo, setConfirmTradeNo] = useState<string | null>(null)
  const [subOrders, setSubOrders] = useState<SubscriptionSelfOrder[]>([])
  const [subLoading, setSubLoading] = useState(false)
  const [subError, setSubError] = useState<string | null>(null)
  const [subKeyword, setSubKeyword] = useState('')

  const loadSubscriptionOrders = useCallback(async () => {
    setSubLoading(true)
    setSubError(null)
    try {
      const orders = isAdmin
        ? await getAdminSubscriptionOrders()
        : await getSelfSubscriptionOrders()
      setSubOrders(orders)
    } catch (error) {
      setSubError(getServerErrorMessage(error, t('Failed to load orders')))
      setSubOrders([])
    } finally {
      setSubLoading(false)
    }
  }, [isAdmin, t])

  useEffect(() => {
    if (!props.open || orderTab !== 'subscription') return
    let active = true
    const run = async () => {
      setSubLoading(true)
      setSubError(null)
      try {
        const orders = isAdmin
          ? await getAdminSubscriptionOrders()
          : await getSelfSubscriptionOrders()
        if (active) {
          setSubOrders(orders)
        }
      } catch (error) {
        if (active) {
          setSubError(getServerErrorMessage(error, t('Failed to load orders')))
          setSubOrders([])
        }
      } finally {
        if (active) {
          setSubLoading(false)
        }
      }
    }
    void run()
    return () => {
      active = false
    }
  }, [isAdmin, props.open, orderTab, t])

  const handleDialogOpenChange = (nextOpen: boolean) => {
    if (!nextOpen) {
      setUserOrderTab(null)
    }
    props.onOpenChange(nextOpen)
  }

  const filteredSubOrders = useMemo(() => {
    const q = subKeyword.trim().toLowerCase()
    if (!q) return subOrders
    return subOrders.filter((order) =>
      `${order.trade_no || ''} ${order.plan_title || ''} ${order.team_name || ''}`
        .toLowerCase()
        .includes(q)
    )
  }, [subOrders, subKeyword])

  const totalPages = Math.ceil(total / pageSize)

  const handleConfirmComplete = async () => {
    if (confirmTradeNo) {
      const success = await handleCompleteOrder(confirmTradeNo)
      if (success) {
        setConfirmTradeNo(null)
      }
    }
  }

  return (
    <>
      <Dialog
        open={props.open}
        onOpenChange={handleDialogOpenChange}
        title={t('Billing History')}
        description={t(
          'View your topup transaction records and payment history'
        )}
        contentClassName='flex max-h-(--dialog-available-height) flex-col max-sm:w-screen max-sm:max-w-none max-sm:rounded-none max-sm:p-4 sm:max-w-4xl'
        contentHeight='auto'
        bodyClassName='space-y-3'
      >
        <div className='min-h-0 space-y-3'>
          <div className='flex flex-wrap items-center justify-between gap-2'>
            <Tabs
              value={orderTab}
              onValueChange={(value) =>
                setUserOrderTab(
                  value === 'subscription' ? 'subscription' : 'topup'
                )
              }
            >
              <TabsList>
                <TabsTrigger value='topup'>{t('Recharge Orders')}</TabsTrigger>
                <TabsTrigger value='subscription'>
                  {t('Subscription Orders')}
                </TabsTrigger>
              </TabsList>
            </Tabs>

            {orderTab === 'subscription' && (
              <Button
                type='button'
                variant='outline'
                size='sm'
                onClick={() => void loadSubscriptionOrders()}
                disabled={subLoading}
                className='gap-1.5'
              >
                <RefreshCw
                  className={`h-3.5 w-3.5 ${subLoading ? 'animate-spin' : ''}`}
                />
                {t('Refresh')}
              </Button>
            )}
          </div>

          {orderTab === 'topup' ? (
            <>
              {/* Search and Filter Bar */}
              <div className='flex items-center gap-2'>
                <div className='relative flex-1'>
                  <Search className='text-muted-foreground absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2' />
                  <Input
                    placeholder={t('Search by order number...')}
                    value={keyword}
                    onChange={(e) => handleSearch(e.target.value)}
                    className='h-9 pl-10'
                  />
                </div>
                <Select
                  items={[
                    { value: '10', label: t('10 / page') },
                    { value: '20', label: t('20 / page') },
                    { value: '50', label: t('50 / page') },
                    { value: '100', label: t('100 / page') },
                  ]}
                  value={pageSize.toString()}
                  onValueChange={(value) =>
                    value !== null &&
                    handlePageSizeChange(Number.parseInt(value, 10))
                  }
                >
                  <SelectTrigger className='h-9 w-[92px] sm:w-32'>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent alignItemWithTrigger={false}>
                    <SelectGroup>
                      <SelectItem value='10'>{t('10 / page')}</SelectItem>
                      <SelectItem value='20'>{t('20 / page')}</SelectItem>
                      <SelectItem value='50'>{t('50 / page')}</SelectItem>
                      <SelectItem value='100'>{t('100 / page')}</SelectItem>
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </div>

              {/* Records List */}
              <div className='max-h-[min(54vh,520px)] overflow-y-auto pr-1'>
                {loading && (
                  <div className='space-y-3'>
                    {['first', 'second', 'third', 'fourth', 'fifth'].map(
                      (placeholder) => (
                        <div
                          key={placeholder}
                          className='rounded-lg border p-3 sm:p-4'
                        >
                          <div className='flex items-start justify-between'>
                            <div className='flex-1 space-y-2'>
                              <Skeleton className='h-4 w-48' />
                              <Skeleton className='h-3 w-32' />
                            </div>
                            <Skeleton className='h-5 w-16' />
                          </div>
                          <div className='mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-4'>
                            <Skeleton className='h-3 w-full' />
                            <Skeleton className='h-3 w-full' />
                            <Skeleton className='h-3 w-full' />
                          </div>
                        </div>
                      )
                    )}
                  </div>
                )}
                {!loading && records.length === 0 && (
                  <EmptyState
                    icon={Receipt}
                    className='min-h-40 py-10'
                    title={t('No billing records found')}
                    description={
                      keyword
                        ? t('Try adjusting your search')
                        : t('Your transaction history will appear here')
                    }
                  />
                )}
                {!loading && records.length > 0 && (
                  <div className='space-y-3'>
                    {records.map((record) => {
                      const statusConfig = getStatusConfig(record.status)
                      return (
                        <div
                          key={record.id}
                          className='rounded-lg border p-3 sm:p-4'
                        >
                          {/* Header Row */}
                          <div className='flex items-start justify-between gap-2'>
                            <div className='min-w-0 flex-1 space-y-1'>
                              <div className='flex min-w-0 items-center gap-2'>
                                <code className='text-foreground truncate font-mono text-sm'>
                                  {record.trade_no}
                                </code>
                                <CopyButton
                                  value={record.trade_no}
                                  className='h-5 w-5 p-0'
                                  iconClassName='h-3 w-3'
                                  aria-label={t('Copy order number')}
                                />
                                {isAdmin && record.user_id != null && (
                                  <StatusBadge
                                    label={`${t('User ID')}: ${record.user_id}`}
                                    variant='neutral'
                                    size='sm'
                                    copyText={String(record.user_id)}
                                  />
                                )}
                              </div>
                              <div className='text-muted-foreground text-xs'>
                                {formatTimestamp(record.create_time)}
                              </div>
                            </div>
                            <StatusBadge
                              label={t(statusConfig.label)}
                              variant={statusConfig.variant}
                              showDot
                              copyable={false}
                            />
                          </div>

                          {/* Details Grid */}
                          <div className='mt-3 grid grid-cols-2 gap-3 sm:mt-4 sm:grid-cols-3 sm:gap-4'>
                            <div className='space-y-1'>
                              <Label className='text-muted-foreground text-xs'>
                                {t('Payment Method')}
                              </Label>
                              <div className='text-sm font-medium'>
                                {getPaymentMethodName(record.payment_method, t)}
                              </div>
                            </div>
                            <div className='space-y-1'>
                              <Label className='text-muted-foreground text-xs'>
                                {t('Amount')}
                              </Label>
                              <div className='text-sm font-semibold'>
                                {record.currency?.toUpperCase() === 'CNY'
                                  ? formatLocalCurrencyAmount(record.amount, {
                                      digitsLarge: 2,
                                      digitsSmall: 2,
                                      abbreviate: false,
                                    })
                                  : formatCurrencyFromUSD(record.amount, {
                                      digitsLarge: 2,
                                      digitsSmall: 2,
                                      abbreviate: false,
                                    })}
                              </div>
                            </div>
                            <div className='space-y-1'>
                              <Label className='text-muted-foreground text-xs'>
                                {t('Payment')}
                              </Label>
                              <div className='text-sm font-semibold text-red-600'>
                                {formatLocalCurrencyAmount(record.money, {
                                  digitsLarge: 2,
                                  digitsSmall: 2,
                                  abbreviate: false,
                                })}
                              </div>
                            </div>
                          </div>

                          {/* Admin Actions */}
                          {isAdmin && record.status === 'pending' && (
                            <div className='mt-4 flex justify-end'>
                              <Button
                                type='button'
                                size='sm'
                                variant='outline'
                                onClick={() =>
                                  setConfirmTradeNo(record.trade_no)
                                }
                                disabled={completing}
                              >
                                {t('Complete Order')}
                              </Button>
                            </div>
                          )}
                        </div>
                      )
                    })}
                  </div>
                )}
              </div>

              {/* Pagination */}
              {!loading && records.length > 0 && (
                <div className='flex flex-col items-center gap-3 border-t pt-4 sm:flex-row sm:items-center sm:justify-between'>
                  <div className='text-muted-foreground text-xs sm:text-sm'>
                    {t('Showing')} {(page - 1) * pageSize + 1}-
                    {Math.min(page * pageSize, total)} {t('of')} {total}
                  </div>
                  <div className='flex items-center gap-2'>
                    <Button
                      type='button'
                      variant='outline'
                      size='sm'
                      onClick={() => handlePageChange(page - 1)}
                      disabled={page <= 1}
                      className='h-8 w-8 p-0'
                    >
                      <ChevronLeft className='h-4 w-4' />
                    </Button>
                    <div className='text-muted-foreground flex items-center gap-1 text-sm'>
                      <span className='font-medium'>{page}</span>
                      <span>/</span>
                      <span>{totalPages}</span>
                    </div>
                    <Button
                      type='button'
                      variant='outline'
                      size='sm'
                      onClick={() => handlePageChange(page + 1)}
                      disabled={page >= totalPages}
                      className='h-8 w-8 p-0'
                    >
                      <ChevronRight className='h-4 w-4' />
                    </Button>
                  </div>
                </div>
              )}
            </>
          ) : (
            <>
              <div className='relative'>
                <Search className='text-muted-foreground absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2' />
                <Input
                  placeholder={t('Search by order number or plan...')}
                  value={subKeyword}
                  onChange={(e) => setSubKeyword(e.target.value)}
                  className='h-9 pl-10'
                />
              </div>

              <div className='max-h-[min(54vh,520px)] overflow-y-auto pr-1'>
                {subLoading && (
                  <div className='space-y-3'>
                    {['first', 'second', 'third'].map((placeholder) => (
                      <div
                        key={placeholder}
                        className='rounded-lg border p-3 sm:p-4'
                      >
                        <Skeleton className='h-4 w-48' />
                        <Skeleton className='mt-2 h-3 w-32' />
                        <div className='mt-3 grid grid-cols-3 gap-3'>
                          <Skeleton className='h-3 w-full' />
                          <Skeleton className='h-3 w-full' />
                          <Skeleton className='h-3 w-full' />
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                {!subLoading && subError && (
                  <ErrorState
                    className='min-h-40 py-8'
                    description={subError}
                    onRetry={() => void loadSubscriptionOrders()}
                  />
                )}

                {!subLoading && !subError && filteredSubOrders.length === 0 && (
                  <EmptyState
                    icon={Receipt}
                    className='min-h-40 py-10'
                    title={t('No subscription orders found')}
                    description={
                      subKeyword.trim()
                        ? t('Try adjusting your search')
                        : t(
                            'Your subscription purchase records will appear here'
                          )
                    }
                  />
                )}

                {!subLoading && !subError && filteredSubOrders.length > 0 && (
                  <div className='space-y-3'>
                    {filteredSubOrders.map((order) => {
                      const statusConfig = getStatusConfig(order.status)
                      const scope = normalizePlanFundingScope(
                        order.funding_scope
                      )
                      const isTeam = scope === 'team'
                      const seats = Number(order.seat_limit || 0)
                      const weeklyQuota = Number(order.weekly_amount || 0)
                      const paymentKey =
                        order.payment_method || order.payment_provider || '-'
                      let scopeLabel = t('Personal')
                      if (isTeam) {
                        scopeLabel =
                          seats > 0
                            ? `${t('Team')} · ${t('{{count}} seats', { count: seats })}`
                            : t('Team')
                      }

                      return (
                        <div
                          key={order.id}
                          className='rounded-lg border p-3 sm:p-4'
                        >
                          <div className='flex items-start justify-between gap-2'>
                            <div className='min-w-0 flex-1 space-y-1'>
                              <div className='flex min-w-0 flex-wrap items-center gap-2'>
                                <code className='text-foreground truncate font-mono text-sm'>
                                  {order.trade_no}
                                </code>
                                <CopyButton
                                  value={order.trade_no}
                                  className='h-5 w-5 p-0'
                                  iconClassName='h-3 w-3'
                                  aria-label={t('Copy order number')}
                                />
                                <StatusBadge
                                  variant={isTeam ? 'info' : 'neutral'}
                                  size='sm'
                                  copyable={false}
                                >
                                  {isTeam && <Users className='h-3 w-3' />}
                                  {scopeLabel}
                                </StatusBadge>
                              </div>
                              <div className='text-muted-foreground text-xs'>
                                {formatTimestamp(order.create_time)}
                                {order.complete_time > 0
                                  ? ` · ${t('Completed')}: ${formatTimestamp(order.complete_time)}`
                                  : ''}
                              </div>
                            </div>
                            <StatusBadge
                              label={t(statusConfig.label)}
                              variant={statusConfig.variant}
                              showDot
                              copyable={false}
                            />
                          </div>

                          <div className='mt-3 grid grid-cols-2 gap-3 sm:mt-4 sm:grid-cols-3 sm:gap-4'>
                            <div className='space-y-1'>
                              <Label className='text-muted-foreground text-xs'>
                                {t('Plan')}
                              </Label>
                              <div className='text-sm font-medium'>
                                {order.plan_title ||
                                  `${t('Plan')} #${order.plan_id}`}
                              </div>
                              {order.team_name && (
                                <div className='text-muted-foreground text-xs'>
                                  {t('Team')}: {order.team_name}
                                </div>
                              )}
                              {weeklyQuota > 0 && (
                                <div className='text-muted-foreground text-xs'>
                                  {t('Weekly Quota')}:{' '}
                                  {formatQuota(weeklyQuota)}
                                </div>
                              )}
                            </div>
                            <div className='space-y-1'>
                              <Label className='text-muted-foreground text-xs'>
                                {t('Payment Method')}
                              </Label>
                              <div className='text-sm font-medium'>
                                {getPaymentMethodName(paymentKey, t)}
                              </div>
                            </div>
                            <div className='space-y-1'>
                              <Label className='text-muted-foreground text-xs'>
                                {t('Payment')}
                              </Label>
                              <div className='text-sm font-semibold text-red-600'>
                                {formatPlanPrice(order.money, order.currency)}
                              </div>
                            </div>
                          </div>
                        </div>
                      )
                    })}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      </Dialog>

      <ConfirmDialog
        open={!!confirmTradeNo}
        onOpenChange={(open) => {
          if (!open && !completing) setConfirmTradeNo(null)
        }}
        title={t('Complete Order')}
        desc={t(
          'Are you sure you want to manually complete this order? The user will be credited with the corresponding quota.'
        )}
        confirmText={completing ? t('Processing...') : t('Confirm')}
        isLoading={completing}
        handleConfirm={() => void handleConfirmComplete()}
      />
    </>
  )
}
