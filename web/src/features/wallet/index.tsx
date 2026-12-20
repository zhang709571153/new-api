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
  CheckCircle2,
  Clock,
  RefreshCw,
  Receipt,
  X,
  XCircle,
} from 'lucide-react'
import { useState, useEffect, useCallback, useMemo, useRef } from 'react'
import { useTranslation } from 'react-i18next'

import { SectionPageLayout } from '@/components/layout'
import { Alert, AlertDescription, AlertTitle } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { AffiliateLedgerDialog } from '@/features/affiliate'
import type { PlanFundingScope } from '@/features/subscriptions/lib'
import { useStatus } from '@/hooks/use-status'
import { useSystemConfig } from '@/hooks/use-system-config'
import { getSelf } from '@/lib/api'

import { AffiliateRewardsCard } from './components/affiliate-rewards-card'
import {
  BillingHistoryDialog,
  type BillingOrderTab,
} from './components/dialogs/billing-history-dialog'
import { CreemConfirmDialog } from './components/dialogs/creem-confirm-dialog'
import { PaymentConfirmDialog } from './components/dialogs/payment-confirm-dialog'
import { TransferDialog } from './components/dialogs/transfer-dialog'
import { RechargeFormCard } from './components/recharge-form-card'
import { SubscriptionPlansCard } from './components/subscription-plans-card'
import { DEFAULT_DISCOUNT_RATE, PAYMENT_TYPES } from './constants'
import {
  useTopupInfo,
  usePayment,
  useAffiliate,
  useRedemption,
  useCreemPayment,
  useWaffoPayment,
  useWaffoPancakePayment,
} from './hooks'
import {
  getDefaultPaymentType,
  getMinTopupAmount,
  dispatchSelectedPayment,
} from './lib'
import type {
  UserWalletData,
  PaymentMethod,
  PresetAmount,
  CreemProduct,
  WaffoPayMethod,
} from './types'

export type WalletTabParam = 'recharge' | 'subscription' | 'orders'
export type WalletPayStatusParam = 'success' | 'fail' | 'pending'

interface WalletProps {
  initialShowHistory?: boolean
  initialTab?: WalletTabParam
  initialScope?: PlanFundingScope
  payStatus?: WalletPayStatusParam
  onClearPayStatus?: () => void
  onNavigateToTeam?: () => void
}

export function Wallet(props: WalletProps) {
  const { t } = useTranslation()
  const [user, setUser] = useState<UserWalletData | null>(null)
  const [userLoading, setUserLoading] = useState(true)
  const [topupAmount, setTopupAmount] = useState(0)
  const [selectedPreset, setSelectedPreset] = useState<number | null>(null)
  const [selectedPaymentMethod, setSelectedPaymentMethod] =
    useState<PaymentMethod>()
  const [selectedWaffoMethodIndex, setSelectedWaffoMethodIndex] = useState<
    number | null
  >(null)
  const [paymentLoading, setPaymentLoading] = useState<string | null>(null)
  const [confirmDialogOpen, setConfirmDialogOpen] = useState(false)
  const [transferDialogOpen, setTransferDialogOpen] = useState(false)
  const [affiliateLedgerOpen, setAffiliateLedgerOpen] = useState(false)
  const [billingDialogOpen, setBillingDialogOpen] = useState(() =>
    Boolean(props.initialShowHistory || props.initialTab === 'orders')
  )
  const [billingOrderTab, setBillingOrderTab] =
    useState<BillingOrderTab>('topup')
  const [redemptionCode, setRedemptionCode] = useState('')
  const [creemDialogOpen, setCreemDialogOpen] = useState(false)
  const [selectedCreemProduct, setSelectedCreemProduct] =
    useState<CreemProduct | null>(null)
  const [showSubscriptionPanel, setShowSubscriptionPanel] = useState(true)
  const [subscriptionRefreshTrigger, setSubscriptionRefreshTrigger] =
    useState(0)
  const [refreshingStatus, setRefreshingStatus] = useState(false)
  const [dismissedPayStatus, setDismissedPayStatus] =
    useState<WalletPayStatusParam | null>(null)

  const { status } = useStatus()
  const { currency } = useSystemConfig()
  const { topupInfo, presetAmounts, loading: topupLoading } = useTopupInfo()

  // Calculate effective exchange rate - when display type is USD, use rate of 1
  const effectiveUsdExchangeRate = useMemo(() => {
    return currency?.quotaDisplayType === 'USD'
      ? 1
      : currency?.usdExchangeRate || 1
  }, [currency?.quotaDisplayType, currency?.usdExchangeRate])
  // The wallet checkout amount is already a CNY face value on RealYu. Keep
  // the exchange rate used by balance/pricing displays, while preventing a
  // second 1-to-7 multiplication in the recharge form and confirmation dialog.
  const topupDisplayExchangeRate = topupInfo?.currency_baseline
    ? 1
    : effectiveUsdExchangeRate
  const {
    amount: paymentAmount,
    calculating,
    processing,
    calculatePaymentAmount,
    processPayment,
  } = usePayment()
  const {
    affiliateLink,
    loading: affiliateLoading,
    transferQuota,
    transferring,
  } = useAffiliate()
  const { redeeming, redeemCode } = useRedemption()
  const { processing: creemProcessing, processCreemPayment } = useCreemPayment()
  const { processing: waffoProcessing, processWaffoPayment } = useWaffoPayment()
  const { processing: pancakeProcessing, processWaffoPancakePayment } =
    useWaffoPancakePayment()

  // Fetch and refresh user data
  const fetchUser = useCallback(async () => {
    try {
      setUserLoading(true)
      const response = await getSelf()
      if (response.success && response.data) {
        setUser(response.data as UserWalletData)
      }
    } catch (error) {
      // eslint-disable-next-line no-console
      console.error('Failed to fetch user data:', error)
    } finally {
      setUserLoading(false)
    }
  }, [])

  useEffect(() => {
    const initUser = async () => {
      await fetchUser()
    }
    void initUser()
  }, [fetchUser])

  useEffect(() => {
    if (props.initialShowHistory && !props.initialTab) {
      window.history.replaceState({}, '', window.location.pathname)
    }
  }, [props.initialShowHistory, props.initialTab])

  useEffect(() => {
    let targetId = ''
    if (props.initialTab === 'subscription' || props.initialScope === 'team') {
      targetId = 'wallet-subscription-plans'
    } else if (props.initialTab === 'recharge') {
      targetId = 'wallet-add-funds'
    }
    if (!targetId) return
    const target = document.querySelector<HTMLElement>(`#${targetId}`)
    if (target && typeof target.scrollIntoView === 'function') {
      target.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }, [props.initialTab, props.initialScope])

  const handleRefreshPaymentStatus = useCallback(async () => {
    setRefreshingStatus(true)
    try {
      setSubscriptionRefreshTrigger((prev) => prev + 1)
      await fetchUser()
    } finally {
      setRefreshingStatus(false)
    }
  }, [fetchUser])

  const handleDismissPayBanner = useCallback(() => {
    setDismissedPayStatus(props.payStatus ?? null)
    if (props.onClearPayStatus) {
      props.onClearPayStatus()
    }
  }, [props])

  // Initialize topup amount when topup info is loaded
  const topupAmountInitializedRef = useRef(false)
  useEffect(() => {
    if (topupInfo && !topupAmountInitializedRef.current) {
      topupAmountInitializedRef.current = true
      const minTopup = getMinTopupAmount(topupInfo)
      const initialAmount = Math.max(50, minTopup)
      setTopupAmount(initialAmount)
      setSelectedPreset(initialAmount === 50 ? 50 : null)

      // Calculate initial payment amount with default payment type
      const defaultPaymentType = getDefaultPaymentType(topupInfo)
      void calculatePaymentAmount(initialAmount, defaultPaymentType)
    }
  }, [topupInfo, calculatePaymentAmount])

  // Get current payment type (selected or default)
  const getCurrentPaymentType = useCallback(() => {
    return selectedPaymentMethod?.type || getDefaultPaymentType(topupInfo)
  }, [selectedPaymentMethod, topupInfo])

  // Handle preset selection
  const handleSelectPreset = (preset: PresetAmount) => {
    setTopupAmount(preset.value)
    setSelectedPreset(preset.value)
    void calculatePaymentAmount(preset.value, getCurrentPaymentType())
  }

  // Handle topup amount change
  const handleTopupAmountChange = (amount: number) => {
    setTopupAmount(amount)
    setSelectedPreset(null)
    void calculatePaymentAmount(amount, getCurrentPaymentType())
  }

  // Handle payment method selection
  const handlePaymentMethodSelect = async (method: PaymentMethod) => {
    setSelectedPaymentMethod(method)
    setSelectedWaffoMethodIndex(null)
    setPaymentLoading(method.type)

    try {
      // Validate minimum topup
      const minTopup = getMinTopupAmount(topupInfo)
      if (topupAmount < minTopup) {
        return
      }

      // Calculate payment amount and show confirmation dialog
      await calculatePaymentAmount(topupAmount, method.type)
      setConfirmDialogOpen(true)
    } finally {
      setPaymentLoading(null)
    }
  }

  // Handle payment confirmation
  const handlePaymentConfirm = async () => {
    if (!selectedPaymentMethod) return

    const success = await dispatchSelectedPayment(
      selectedPaymentMethod,
      topupAmount,
      selectedWaffoMethodIndex,
      {
        regular: processPayment,
        waffo: processWaffoPayment,
        waffoPancake: processWaffoPancakePayment,
      }
    )

    if (success) {
      setConfirmDialogOpen(false)
      await fetchUser()
    }
  }

  // Handle redemption
  const handleRedeem = async () => {
    if (!redemptionCode) return

    const success = await redeemCode(redemptionCode)
    if (success) {
      setRedemptionCode('')
      await fetchUser()
    }
  }

  // Handle transfer
  const handleTransfer = async (amount: number) => {
    const success = await transferQuota(amount)
    if (success) {
      await fetchUser()
    }
    return success
  }

  // Handle Creem product selection
  const handleCreemProductSelect = (product: CreemProduct) => {
    setSelectedCreemProduct(product)
    setCreemDialogOpen(true)
  }

  // Handle Creem payment confirmation
  const handleCreemConfirm = async () => {
    if (!selectedCreemProduct) return

    const success = await processCreemPayment(selectedCreemProduct.productId)
    if (success) {
      setCreemDialogOpen(false)
      setSelectedCreemProduct(null)
      await fetchUser()
    }
  }

  const handleWaffoMethodSelect = async (
    method: WaffoPayMethod,
    index: number
  ) => {
    const loadingKey = `waffo-${index}`
    setSelectedPaymentMethod({
      name: method.name,
      type: PAYMENT_TYPES.WAFFO,
      icon: method.icon,
    })
    setSelectedWaffoMethodIndex(index)
    setPaymentLoading(loadingKey)

    try {
      await calculatePaymentAmount(topupAmount, PAYMENT_TYPES.WAFFO)
      setConfirmDialogOpen(true)
    } finally {
      setPaymentLoading(null)
    }
  }

  // Get discount rate for current topup amount
  const getDiscountRate = useCallback(() => {
    return topupInfo?.discount?.[topupAmount] || DEFAULT_DISCOUNT_RATE
  }, [topupInfo, topupAmount])

  const handleSubscriptionAvailabilityChange = useCallback(
    (available: boolean) => {
      setShowSubscriptionPanel(available)
    },
    []
  )

  const activePayStatus =
    props.payStatus && dismissedPayStatus !== props.payStatus
      ? props.payStatus
      : undefined
  let payBannerTitle = ''
  let payBannerDescription = ''
  let payBannerIcon = <Clock className='h-4 w-4' />
  if (activePayStatus === 'success') {
    payBannerTitle = t('Payment completed')
    payBannerDescription = t(
      'Your payment return was received. Refresh below if your balance or subscription has not updated yet.'
    )
    payBannerIcon = (
      <CheckCircle2 className='h-4 w-4 text-emerald-600 dark:text-emerald-400' />
    )
  } else if (activePayStatus === 'fail') {
    payBannerTitle = t('Payment was not completed')
    payBannerDescription = t(
      'The payment did not complete or verification failed. You can check Order History or try again.'
    )
    payBannerIcon = <XCircle className='h-4 w-4' />
  } else if (activePayStatus === 'pending') {
    payBannerTitle = t('Payment is awaiting confirmation')
    payBannerDescription = t(
      'Your payment is being confirmed by the gateway. Refresh shortly to check your balance or subscription.'
    )
    payBannerIcon = <Clock className='h-4 w-4' />
  }

  return (
    <>
      <SectionPageLayout>
        <SectionPageLayout.Title>{t('Wallet')}</SectionPageLayout.Title>
        <SectionPageLayout.Content>
          <div className='flex w-full max-w-5xl flex-col gap-7'>
            {activePayStatus && (
              <Alert
                variant={activePayStatus === 'fail' ? 'destructive' : 'default'}
                data-testid='wallet-pay-banner'
              >
                {payBannerIcon}
                <AlertTitle className='flex items-center justify-between gap-2'>
                  <span>{payBannerTitle}</span>
                  <Button
                    type='button'
                    variant='ghost'
                    size='icon'
                    className='h-6 w-6'
                    aria-label={t('Dismiss')}
                    onClick={handleDismissPayBanner}
                  >
                    <X className='h-3.5 w-3.5' />
                  </Button>
                </AlertTitle>
                <AlertDescription className='mt-1 flex flex-wrap items-center justify-between gap-3'>
                  <span>{payBannerDescription}</span>
                  <div className='flex flex-wrap items-center gap-2'>
                    <Button
                      type='button'
                      variant='outline'
                      size='sm'
                      onClick={() => void handleRefreshPaymentStatus()}
                      disabled={refreshingStatus}
                      className='gap-1.5'
                    >
                      <RefreshCw
                        className={`h-3.5 w-3.5 ${refreshingStatus ? 'animate-spin' : ''}`}
                      />
                      {t('Refresh status')}
                    </Button>
                    <Button
                      type='button'
                      variant='outline'
                      size='sm'
                      onClick={() => {
                        setBillingOrderTab('subscription')
                        setBillingDialogOpen(true)
                      }}
                      className='gap-1.5'
                    >
                      <Receipt className='h-3.5 w-3.5' />
                      {t('Order History')}
                    </Button>
                  </div>
                </AlertDescription>
              </Alert>
            )}

            <div id='wallet-add-funds' className='scroll-mt-4'>
              <RechargeFormCard
                userQuota={user?.quota ?? 0}
                userLoading={userLoading}
                topupInfo={topupInfo}
                presetAmounts={presetAmounts}
                selectedPreset={selectedPreset}
                onSelectPreset={handleSelectPreset}
                topupAmount={topupAmount}
                onTopupAmountChange={handleTopupAmountChange}
                paymentAmount={paymentAmount}
                calculating={calculating}
                onPaymentMethodSelect={handlePaymentMethodSelect}
                paymentLoading={paymentLoading}
                redemptionCode={redemptionCode}
                onRedemptionCodeChange={setRedemptionCode}
                onRedeem={handleRedeem}
                redeeming={redeeming}
                topupLink={topupInfo?.topup_link}
                loading={topupLoading}
                priceRatio={currency?.quotaDisplayType === 'CNY'
                  ? 1
                  : (status?.price as number) || 1}
                usdExchangeRate={topupDisplayExchangeRate}
                onOpenBilling={(tab = 'topup') => {
                  setBillingOrderTab(tab)
                  setBillingDialogOpen(true)
                }}
                creemProducts={topupInfo?.creem_products}
                enableCreemTopup={topupInfo?.enable_creem_topup}
                onCreemProductSelect={handleCreemProductSelect}
                enableWaffoTopup={topupInfo?.enable_waffo_topup}
                waffoPayMethods={topupInfo?.waffo_pay_methods}
                waffoMinTopup={topupInfo?.waffo_min_topup}
                onWaffoMethodSelect={handleWaffoMethodSelect}
                enableWaffoPancakeTopup={
                  topupInfo?.enable_waffo_pancake_topup
                }
              />
            </div>

            {showSubscriptionPanel && (
              <div id='wallet-subscription-plans' className='scroll-mt-4'>
                <SubscriptionPlansCard
                  topupInfo={topupInfo}
                  onAvailabilityChange={handleSubscriptionAvailabilityChange}
                  userQuota={user?.quota}
                  initialScope={props.initialScope}
                  forceVisible={
                    props.initialTab === 'subscription' ||
                    Boolean(props.initialScope)
                  }
                  refreshTrigger={subscriptionRefreshTrigger}
                  onNavigateToTeam={props.onNavigateToTeam}
                  onPurchaseSuccess={fetchUser}
                />
              </div>
            )}

            {(user?.aff_quota ?? 0) > 0 ||
              (user?.aff_frozen_quota ?? 0) > 0 ||
              (user?.aff_history_quota ?? 0) > 0 ||
              (user?.aff_count ?? 0) > 0 ? (
              <AffiliateRewardsCard
                user={user}
                affiliateLink={affiliateLink}
                onTransfer={() => setTransferDialogOpen(true)}
                onViewLedger={() => setAffiliateLedgerOpen(true)}
                loading={affiliateLoading}
              />
            ) : null}
          </div>
        </SectionPageLayout.Content>
      </SectionPageLayout>

      <PaymentConfirmDialog
        open={confirmDialogOpen}
        onOpenChange={setConfirmDialogOpen}
        onConfirm={handlePaymentConfirm}
        topupAmount={topupAmount}
        paymentAmount={paymentAmount}
        paymentMethod={selectedPaymentMethod}
        calculating={calculating}
        processing={processing || waffoProcessing || pancakeProcessing}
        discountRate={getDiscountRate()}
        usdExchangeRate={topupDisplayExchangeRate}
        currencyBaseline={topupInfo?.currency_baseline === true}
      />

      <TransferDialog
        open={transferDialogOpen}
        onOpenChange={setTransferDialogOpen}
        onConfirm={handleTransfer}
        availableQuota={user?.aff_quota ?? 0}
        transferring={transferring}
      />

      <AffiliateLedgerDialog
        open={affiliateLedgerOpen}
        onOpenChange={(open) => {
          setAffiliateLedgerOpen(open)
          if (!open) void fetchUser()
        }}
      />

      <BillingHistoryDialog
        open={billingDialogOpen}
        onOpenChange={setBillingDialogOpen}
        initialOrderTab={billingOrderTab}
      />

      <CreemConfirmDialog
        open={creemDialogOpen}
        onOpenChange={setCreemDialogOpen}
        onConfirm={handleCreemConfirm}
        product={selectedCreemProduct}
        processing={creemProcessing}
      />
    </>
  )
}
