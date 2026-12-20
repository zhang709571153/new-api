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
import type { TFunction } from 'i18next'

import dayjs from '@/lib/dayjs'
import {
  DEFAULT_CURRENCY_CONFIG,
  type CurrencyConfig,
} from '@/stores/system-config-store'

import type { SubscriptionPlan } from '../types'

export type PlanFundingScope = 'personal' | 'team'
export type PlanCurrency = 'USD' | 'CNY'

export interface PlanValueSummary {
  costLabel: string
  baseLabel: string
  savePercent: number
  ratio: number
}

export function normalizePlanFundingScope(
  scope?: string | null
): PlanFundingScope {
  return scope === 'team' ? 'team' : 'personal'
}

export function normalizePlanCurrency(currency?: string | null): PlanCurrency {
  return currency?.trim().toUpperCase() === 'CNY' ? 'CNY' : 'USD'
}

export function formatPlanPrice(
  priceAmount: number | null | undefined,
  currency?: string | null
): string {
  const symbol = normalizePlanCurrency(currency) === 'CNY' ? '¥' : '$'
  const numeric = Number(priceAmount || 0)
  const safeValue = Number.isFinite(numeric) ? numeric : 0
  return `${symbol}${safeValue.toFixed(2)}`
}

export function calculatePlanBalanceQuota(
  plan: Pick<SubscriptionPlan, 'price_amount' | 'currency'>,
  currencyConfig?: Partial<CurrencyConfig> | null
): number {
  const quotaPerUnit =
    currencyConfig?.quotaPerUnit && currencyConfig.quotaPerUnit > 0
      ? currencyConfig.quotaPerUnit
      : DEFAULT_CURRENCY_CONFIG.quotaPerUnit
  const price = Math.max(0, Number(plan.price_amount || 0))
  if (!Number.isFinite(price) || price <= 0) {
    return 0
  }
  if (normalizePlanCurrency(plan.currency) === 'CNY') {
    const cnyRate =
      currencyConfig?.usdExchangeRate && currencyConfig.usdExchangeRate > 0
        ? currencyConfig.usdExchangeRate
        : 1
    return Math.max(0, Math.ceil((price / cnyRate) * quotaPerUnit))
  }
  return Math.max(0, Math.ceil(price * quotaPerUnit))
}

export function calculatePlanValueSummary(
  plan: Pick<SubscriptionPlan, 'price_amount' | 'currency' | 'total_amount'>,
  currencyConfig?: Partial<CurrencyConfig> | null
): PlanValueSummary | null {
  const totalQuota = Number(plan.total_amount || 0)
  const priceAmount = Number(plan.price_amount || 0)
  if (
    !Number.isFinite(totalQuota) ||
    totalQuota <= 0 ||
    !Number.isFinite(priceAmount) ||
    priceAmount <= 0
  ) {
    return null
  }

  const quotaPerUnit =
    currencyConfig?.quotaPerUnit && currencyConfig.quotaPerUnit > 0
      ? currencyConfig.quotaPerUnit
      : DEFAULT_CURRENCY_CONFIG.quotaPerUnit
  const totalUSD = totalQuota / quotaPerUnit
  const planCurrency = normalizePlanCurrency(plan.currency)
  const displayType = currencyConfig?.quotaDisplayType || 'USD'
  const cnyRate =
    currencyConfig?.usdExchangeRate && currencyConfig.usdExchangeRate > 0
      ? currencyConfig.usdExchangeRate
      : 0

  let paidValue = priceAmount
  let allowanceValue = totalUSD
  let symbol = '$'

  if (planCurrency === 'CNY') {
    let effectiveCnyRate = 0
    if (displayType === 'CNY') {
      effectiveCnyRate = cnyRate
    } else if (cnyRate > 1) {
      effectiveCnyRate = cnyRate
    }
    if (effectiveCnyRate <= 0) {
      return null
    }
    paidValue = priceAmount
    allowanceValue = totalUSD * effectiveCnyRate
    symbol = '¥'
  } else if (displayType === 'CNY' && cnyRate > 0) {
    paidValue = priceAmount * cnyRate
    allowanceValue = totalUSD * cnyRate
    symbol = '¥'
  }

  const ratio = paidValue / allowanceValue
  if (!Number.isFinite(ratio) || ratio <= 0 || ratio >= 0.995) {
    return null
  }

  const rawCostPer100 = ratio * 100
  const costText =
    rawCostPer100 >= 10
      ? rawCostPer100.toFixed(1).replace(/\.0$/, '')
      : rawCostPer100.toFixed(2).replace(/\.?0+$/, '')
  if (!costText || costText === '0') {
    return null
  }

  const savePercent = Math.max(1, Math.min(99, Math.round((1 - ratio) * 100)))
  return {
    costLabel: `${symbol}${costText}`,
    baseLabel: `${symbol}100`,
    savePercent,
    ratio,
  }
}

export function formatDuration(
  plan: Partial<SubscriptionPlan>,
  t: TFunction
): string {
  const unit = plan?.duration_unit || 'month'
  const value = plan?.duration_value || 1
  const unitLabels: Record<string, string> = {
    year: t('years'),
    month: t('months'),
    day: t('days'),
    hour: t('hours'),
    custom: t('Custom (seconds)'),
  }
  if (unit === 'custom') {
    const seconds = plan?.custom_seconds || 0
    if (seconds >= 86400) return `${Math.floor(seconds / 86400)} ${t('days')}`
    if (seconds >= 3600) return `${Math.floor(seconds / 3600)} ${t('hours')}`
    return `${seconds} ${t('seconds')}`
  }
  return `${value} ${unitLabels[unit] || unit}`
}

export function formatResetPeriod(
  plan: Partial<SubscriptionPlan>,
  t: TFunction
): string {
  const period = plan?.quota_reset_period || 'never'
  if (period === 'daily') return t('Daily')
  if (period === 'weekly') return t('Weekly')
  if (period === 'monthly') return t('Monthly')
  if (period === 'custom') {
    const seconds = Number(plan?.quota_reset_custom_seconds || 0)
    if (seconds >= 86400) return `${Math.floor(seconds / 86400)} ${t('days')}`
    if (seconds >= 3600) return `${Math.floor(seconds / 3600)} ${t('hours')}`
    if (seconds >= 60) return `${Math.floor(seconds / 60)} ${t('minutes')}`
    return `${seconds} ${t('seconds')}`
  }
  return t('No Reset')
}

export function formatTimestamp(ts: number): string {
  if (!ts) return '-'
  return dayjs(ts * 1000).format('YYYY-MM-DD HH:mm:ss')
}
