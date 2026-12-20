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
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { CopyButton } from '@/components/copy-button'
import {
  hasModelBrandIcon,
  ModelBrandIcon,
} from '@/components/realyu-brand-icons'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { toIntlLocale } from '@/i18n/languages'
import { getCurrencyLabel } from '@/lib/currency'
import { formatNumber } from '@/lib/format'
import { getLobeIcon } from '@/lib/lobe-icon'
import { cn } from '@/lib/utils'
import { useSystemConfigStore } from '@/stores/system-config-store'

import { DEFAULT_PRICING_PAGE_SIZE, DEFAULT_TOKEN_UNIT } from '../constants'
import {
  extractInlineContextPriceTiers,
  formatRealYuModelTitle,
} from '../lib/realyu-pricing-catalog'
import type { PricingModel, TokenUnit } from '../types'
import { CachedPriceCell } from './cached-price-cell'
import { ModelPriceCell } from './model-price-cell'

export interface PricingTableProps {
  models: PricingModel[]
  isLoading?: boolean
  priceRate?: number
  usdExchangeRate?: number
  tokenUnit?: TokenUnit
  showRechargePrice?: boolean
  selectedGroup?: string
  onModelClick?: (modelName: string) => void
}

export function PricingTable(props: PricingTableProps) {
  const { t, i18n } = useTranslation()
  const locale = toIntlLocale(i18n.resolvedLanguage || i18n.language) ?? 'en'
  const isZh = locale.toLowerCase().startsWith('zh')
  const currency = useSystemConfigStore((state) => state.config.currency)
  const currencyCode =
    currency.quotaDisplayType === 'TOKENS' ? 'USD' : getCurrencyLabel()

  const {
    models,
    isLoading = false,
    priceRate = 1,
    usdExchangeRate = 1,
    tokenUnit = DEFAULT_TOKEN_UNIT,
    showRechargePrice = false,
    selectedGroup,
    onModelClick,
  } = props

  const filterKey = `${models.length}:${tokenUnit}:${selectedGroup ?? ''}`
  const [paginationState, setPaginationState] = useState({
    filterKey,
    index: 0,
  })
  const pageIndex =
    paginationState.filterKey === filterKey ? paginationState.index : 0
  const pageSize = DEFAULT_PRICING_PAGE_SIZE
  const pageCount = Math.max(1, Math.ceil(models.length / pageSize))

  const safePageIndex = Math.min(pageIndex, pageCount - 1)
  const pageModels = useMemo(
    () =>
      models.slice(
        safePageIndex * pageSize,
        safePageIndex * pageSize + pageSize
      ),
    [models, safePageIndex, pageSize]
  )

  let unitHeaderNote = `${currencyCode} / ${tokenUnit === 'K' ? '1K' : '1M'} Tokens`
  if (isZh) {
    const currencyText = currencyCode === 'CNY' ? '人民币' : currencyCode
    const unitText = tokenUnit === 'K' ? '千 Token' : '百万 Token'
    unitHeaderNote = `${currencyText} / ${unitText}`
  }

  const cellOptions = useMemo(
    () => ({
      tokenUnit,
      priceRate,
      usdExchangeRate,
      showRechargePrice,
      selectedGroup,
    }),
    [tokenUnit, priceRate, usdExchangeRate, showRechargePrice, selectedGroup]
  )

  if (isLoading) {
    return (
      <div className='bg-card space-y-2 rounded-2xl border p-4'>
        {[1, 2, 3, 4, 5, 6].map((rowNumber) => (
          <Skeleton
            key={`pricing-skeleton-${rowNumber}`}
            className='h-14 w-full rounded-xl'
          />
        ))}
      </div>
    )
  }

  return (
    <div className='space-y-4'>
      <div
        className='bg-card overflow-hidden rounded-2xl border shadow-2xs'
        data-testid='pricing-tiered-table'
      >
        <div className='overflow-x-auto'>
          <table className='w-full min-w-[720px] border-collapse text-left text-sm'>
            <thead>
              <tr className='bg-muted/35 border-border/80 text-muted-foreground border-b text-xs'>
                <th className='w-[34%] px-5 py-3 font-medium'>
                  <div className='flex flex-wrap items-center gap-2'>
                    <span>{t('Model')}</span>
                    <span className='bg-border h-3 w-px' aria-hidden='true' />
                    <span className='text-muted-foreground/80 font-normal'>
                      {unitHeaderNote}
                    </span>
                  </div>
                </th>
                <th className='w-[20%] px-4 py-3 font-medium'>
                  {t('Context Token')}
                </th>
                <th className='w-[15%] px-4 py-3 text-right font-medium'>
                  {t('Input')}
                </th>
                <th className='w-[15%] px-4 py-3 text-right font-medium'>
                  {t('Output')}
                </th>
                <th className='w-[16%] px-5 py-3 text-right font-medium'>
                  {t('Cache Read')}
                </th>
              </tr>
            </thead>
            <tbody className='divide-border/70 divide-y'>
              {pageModels.map((model) => {
                const displayTitle = formatRealYuModelTitle(model.model_name)
                const inlineTiers = extractInlineContextPriceTiers(
                  model,
                  cellOptions,
                  locale
                )
                const modelIconKey =
                  model.icon ||
                  model.vendor_icon ||
                  (!hasModelBrandIcon(model.model_name, model.vendor_name)
                    ? model.billing_plugin_variants?.find(
                        (variant) => variant.icon
                      )?.icon
                    : undefined)
                const modelIcon = modelIconKey
                  ? getLobeIcon(modelIconKey, 22)
                  : null

                return (
                  <tr
                    key={model.model_name}
                    data-testid={`pricing-row-${model.model_name}`}
                    onClick={() => onModelClick?.(model.model_name)}
                    className='hover:bg-muted/30 cursor-pointer transition-colors'
                  >
                    {/* Model Brand Icon + Display Title + Copy + ID */}
                    <td className='px-5 py-3.5 align-middle'>
                      <div className='flex min-w-0 items-center gap-3'>
                        {modelIcon || (
                          <ModelBrandIcon model={model.model_name} size={22} />
                        )}
                        <div className='min-w-0 flex-1'>
                          <div className='flex items-center gap-1.5'>
                            <span className='text-foreground truncate font-semibold'>
                              {displayTitle}
                            </span>
                            <span
                              onClick={(event) => event.stopPropagation()}
                              onKeyDown={(event) => event.stopPropagation()}
                            >
                              <CopyButton
                                value={model.model_name}
                                tooltip={t('Copy model name')}
                                aria-label={`${t('Copy')} ${model.model_name}`}
                                className='text-muted-foreground hover:text-foreground size-6'
                                iconClassName='size-3.5'
                              />
                            </span>
                          </div>
                          <div className='text-muted-foreground truncate font-mono text-xs'>
                            {model.model_name}
                          </div>
                        </div>
                      </div>
                    </td>

                    {inlineTiers ? (
                      <>
                        {/* Context Token Tiers */}
                        <td className='p-0 align-middle'>
                          <div className='divide-border/50 divide-y'>
                            {inlineTiers.map((tier) => (
                              <div
                                key={tier.key}
                                className='text-muted-foreground px-4 py-2.5 text-xs tabular-nums'
                              >
                                {tier.contextLabel}
                              </div>
                            ))}
                          </div>
                        </td>
                        {/* Input */}
                        <td className='p-0 text-right align-middle'>
                          <div className='divide-border/50 divide-y'>
                            {inlineTiers.map((tier) => (
                              <div
                                key={tier.key}
                                className={cn(
                                  'px-4 py-2.5 font-mono text-sm tabular-nums',
                                  tier.isPrimary
                                    ? 'text-foreground font-semibold'
                                    : 'text-muted-foreground'
                                )}
                              >
                                {tier.input}
                              </div>
                            ))}
                          </div>
                        </td>
                        {/* Output */}
                        <td className='p-0 text-right align-middle'>
                          <div className='divide-border/50 divide-y'>
                            {inlineTiers.map((tier) => (
                              <div
                                key={tier.key}
                                className={cn(
                                  'px-4 py-2.5 font-mono text-sm tabular-nums',
                                  tier.isPrimary
                                    ? 'text-foreground font-semibold'
                                    : 'text-muted-foreground'
                                )}
                              >
                                {tier.output}
                              </div>
                            ))}
                          </div>
                        </td>
                        {/* Cache Read */}
                        <td className='p-0 text-right align-middle'>
                          <div className='divide-border/50 divide-y'>
                            {inlineTiers.map((tier) => (
                              <div
                                key={tier.key}
                                className={cn(
                                  'px-5 py-2.5 font-mono text-sm tabular-nums',
                                  tier.isPrimary
                                    ? 'text-foreground font-semibold'
                                    : 'text-muted-foreground'
                                )}
                              >
                                {tier.cacheRead}
                              </div>
                            ))}
                          </div>
                        </td>
                      </>
                    ) : (
                      <>
                        <td className='text-muted-foreground px-4 py-3.5 text-xs'>
                          {t('By usage / call')}
                        </td>
                        <td colSpan={2} className='px-4 py-3.5 text-right'>
                          <div className='inline-block text-right'>
                            <ModelPriceCell
                              model={model}
                              options={cellOptions}
                              showExpression={false}
                            />
                          </div>
                        </td>
                        <td className='px-5 py-3.5 text-right'>
                          <div className='inline-block text-right'>
                            <CachedPriceCell
                              model={model}
                              options={cellOptions}
                            />
                          </div>
                        </td>
                      </>
                    )}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </div>

      {pageCount > 1 && (
        <div className='flex flex-wrap items-center justify-between gap-2 text-xs'>
          <span className='text-muted-foreground'>
            {t('Showing {{count}} models', {
              count: formatNumber(models.length, locale),
            })}
          </span>
          <div className='flex items-center gap-1.5'>
            <Button
              type='button'
              variant='outline'
              size='sm'
              disabled={safePageIndex === 0}
              onClick={() =>
                setPaginationState({
                  filterKey,
                  index: Math.max(0, safePageIndex - 1),
                })
              }
            >
              <ChevronLeft className='size-4' />
              {t('Previous')}
            </Button>
            <span className='px-2 font-medium tabular-nums'>
              {safePageIndex + 1} / {pageCount}
            </span>
            <Button
              type='button'
              variant='outline'
              size='sm'
              disabled={safePageIndex >= pageCount - 1}
              onClick={() =>
                setPaginationState({
                  filterKey,
                  index: Math.min(pageCount - 1, safePageIndex + 1),
                })
              }
            >
              {t('Next')}
              <ChevronRight className='size-4' />
            </Button>
          </div>
        </div>
      )}
    </div>
  )
}
