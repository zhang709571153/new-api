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
  AudioLines,
  Check,
  Image as ImageIcon,
  LayoutGrid,
  MessageSquareText,
  Search,
  Sparkles,
  Video,
  X,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { DataTableViewModeToggle } from '@/components/data-table'
import { ModelBrandIcon } from '@/components/realyu-brand-icons'
import { ToggleGroup, ToggleGroupItem } from '@/components/ui/toggle-group'
import { getSiteBrand } from '@/lib/site-brand'
import { cn } from '@/lib/utils'

import type { ViewMode } from '../constants'
import type {
  PricingBrandTab,
  PricingModalityTab,
} from '../lib/realyu-pricing-catalog'
import type { TokenUnit } from '../types'

interface BrandCardSpec {
  key: Exclude<PricingBrandTab, 'all'>
  title: string
  translateTitle?: boolean
  zhDiscount?: string
  enDiscount?: string
  multiplier?: string
  activeBorder: string
  activeBg: string
  badgeBg: string
  discountColor: string
}

const BRAND_CARDS: BrandCardSpec[] = [
  {
    key: 'openai',
    title: 'ChatGPT',
    zhDiscount: '1.25 折',
    enDiscount: '87.5% off',
    multiplier: '0.125x',
    activeBorder: 'border-emerald-500/80 ring-1 ring-emerald-500/25',
    activeBg:
      'bg-gradient-to-r from-emerald-50/70 via-white to-emerald-50/80 dark:from-emerald-950/35 dark:via-card dark:to-emerald-950/40',
    badgeBg: 'bg-emerald-500 text-white',
    discountColor: 'text-emerald-700 dark:text-emerald-400',
  },
  {
    key: 'anthropic',
    title: 'Claude',
    zhDiscount: '2.4 折',
    enDiscount: '76% off',
    multiplier: '0.24x',
    activeBorder: 'border-orange-500/80 ring-1 ring-orange-500/25',
    activeBg:
      'bg-gradient-to-r from-orange-50/70 via-white to-orange-50/80 dark:from-orange-950/35 dark:via-card dark:to-orange-950/40',
    badgeBg: 'bg-orange-500 text-white',
    discountColor: 'text-orange-600 dark:text-orange-400',
  },
  {
    key: 'gemini',
    title: 'Gemini',
    zhDiscount: '1.6 折',
    enDiscount: '84% off',
    multiplier: '0.16x',
    activeBorder: 'border-indigo-500/80 ring-1 ring-indigo-500/25',
    activeBg:
      'bg-gradient-to-r from-indigo-50/70 via-white to-sky-50/80 dark:from-indigo-950/35 dark:via-card dark:to-sky-950/40',
    badgeBg: 'bg-indigo-600 text-white',
    discountColor: 'text-indigo-600 dark:text-indigo-400',
  },
  {
    key: 'deepseek',
    title: 'DeepSeek',
    zhDiscount: '8 折',
    enDiscount: '20% off',
    multiplier: '0.8x',
    activeBorder: 'border-blue-500/80 ring-1 ring-blue-500/25',
    activeBg:
      'bg-gradient-to-r from-blue-50/70 via-white to-blue-50/80 dark:from-blue-950/35 dark:via-card dark:to-blue-950/40',
    badgeBg: 'bg-blue-600 text-white',
    discountColor: 'text-blue-600 dark:text-blue-400',
  },
  {
    key: 'other',
    title: 'Other models',
    translateTitle: true,
    activeBorder: 'border-sky-500/80 ring-1 ring-sky-500/25',
    activeBg:
      'bg-gradient-to-r from-sky-50/70 via-white to-sky-50/80 dark:from-sky-950/35 dark:via-card dark:to-sky-950/40',
    badgeBg: 'bg-sky-600 text-white',
    discountColor: 'text-sky-600 dark:text-sky-400',
  },
]

export interface PricingBrandHeaderProps {
  modality: PricingModalityTab
  onModalityChange: (modality: PricingModalityTab) => void
  brand: PricingBrandTab
  onBrandChange: (brand: PricingBrandTab) => void
  hasOtherBrandModels: boolean
  searchValue: string
  onSearchChange: (value: string) => void
  onClearSearch: () => void
  tokenUnit: TokenUnit
  onTokenUnitChange: (unit: TokenUnit) => void
  viewMode: ViewMode
  onViewModeChange: (mode: ViewMode) => void
}

export function PricingBrandHeader({
  modality,
  onModalityChange,
  brand,
  onBrandChange,
  hasOtherBrandModels,
  searchValue,
  onSearchChange,
  onClearSearch,
  tokenUnit,
  onTokenUnitChange,
  viewMode,
  onViewModeChange,
}: PricingBrandHeaderProps) {
  const { t, i18n } = useTranslation()
  const isZh = (i18n.resolvedLanguage || i18n.language || '')
    .toLowerCase()
    .startsWith('zh')
  const isIplkHighPriceSite =
    getSiteBrand().host === 'iplk-api.realyu.fun'

  const brandCards = isIplkHighPriceSite
    ? BRAND_CARDS.map((card) => {
        if (card.key === 'openai') {
          return { ...card, zhDiscount: '2 折', enDiscount: '80% off', multiplier: '0.2x' }
        }
        if (card.key === 'anthropic') {
          return { ...card, zhDiscount: '3.5 折', enDiscount: '65% off', multiplier: '0.35x' }
        }
        if (card.key === 'gemini') {
          return { ...card, zhDiscount: '2.4 折', enDiscount: '76% off', multiplier: '0.24x' }
        }
        return card
      })
    : BRAND_CARDS

  const modalities: Array<{
    key: PricingModalityTab
    label: string
    icon: React.ComponentType<{ className?: string }>
  }> = [
    { key: 'all', label: t('All'), icon: LayoutGrid },
    { key: 'text', label: t('Text'), icon: MessageSquareText },
    { key: 'image', label: t('Image'), icon: ImageIcon },
    { key: 'video', label: t('Video'), icon: Video },
    { key: 'audio', label: t('Audio & Music'), icon: AudioLines },
  ]

  const visibleBrandCards = hasOtherBrandModels
    ? brandCards
    : brandCards.filter((c) => c.key !== 'other')

  return (
    <div className='space-y-4'>
      {/* Top Row: Modality Tabs on Left + Search & Unit/View on Right */}
      <div className='flex flex-wrap items-center justify-between gap-3'>
        <div
          role='tablist'
          aria-label={t('Model modality')}
          data-testid='pricing-modality-tabs'
          className='flex flex-wrap items-center gap-1'
        >
          {modalities.map((item) => {
            const Icon = item.icon
            const active = modality === item.key
            return (
              <button
                key={item.key}
                type='button'
                role='tab'
                aria-selected={active}
                data-testid={`pricing-modality-${item.key}`}
                onClick={() => onModalityChange(item.key)}
                className={cn(
                  'inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition-colors',
                  active
                    ? 'bg-sky-50 text-[#0077b6] dark:bg-sky-950/60 dark:text-sky-300'
                    : 'text-muted-foreground hover:bg-muted/60 hover:text-foreground'
                )}
              >
                <Icon className='size-4 shrink-0' />
                <span>{item.label}</span>
              </button>
            )
          })}
        </div>

        <div className='flex flex-wrap items-center gap-2'>
          <div className='relative w-full sm:w-64'>
            <Search className='text-muted-foreground pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2' />
            <input
              type='search'
              value={searchValue}
              onChange={(e) => onSearchChange(e.target.value)}
              placeholder={t('Search model name or ID')}
              aria-label={t('Search model name or ID')}
              data-testid='pricing-search-input'
              className='border-border bg-background placeholder:text-muted-foreground h-9 w-full rounded-full border pr-8 pl-9 text-sm transition-colors focus-visible:border-sky-500 focus-visible:ring-2 focus-visible:ring-sky-500/20 focus-visible:outline-none'
            />
            {searchValue && (
              <button
                type='button'
                onClick={onClearSearch}
                aria-label={t('Clear search')}
                className='text-muted-foreground hover:text-foreground absolute top-1/2 right-2.5 -translate-y-1/2'
              >
                <X className='size-3.5' />
              </button>
            )}
          </div>

          <ToggleGroup
            value={[tokenUnit]}
            onValueChange={(values) => {
              if (values[0] === 'M' || values[0] === 'K') {
                onTokenUnitChange(values[0])
              }
            }}
            variant='outline'
            size='sm'
            aria-label={t('Token unit')}
          >
            <ToggleGroupItem value='M'>/1M</ToggleGroupItem>
            <ToggleGroupItem value='K'>/1K</ToggleGroupItem>
          </ToggleGroup>

          <DataTableViewModeToggle
            value={viewMode}
            onChange={onViewModeChange}
          />
        </div>
      </div>

      {/* Brand Discount Cards Row matching Screenshot 8 */}
      <div
        role='group'
        aria-label={t('Filter by model brand')}
        data-testid='pricing-brand-cards'
        className={cn(
          'grid grid-cols-2 gap-3',
          visibleBrandCards.length >= 5
            ? 'sm:grid-cols-3 lg:grid-cols-5'
            : 'sm:grid-cols-4'
        )}
      >
        {visibleBrandCards.map((card) => {
          const active = brand === card.key
          const discountLabel = isZh ? card.zhDiscount : card.enDiscount
          return (
            <button
              key={card.key}
              type='button'
              aria-pressed={active}
              data-testid={`pricing-brand-${card.key}`}
              onClick={() => onBrandChange(active ? 'all' : card.key)}
              className={cn(
                'group bg-card relative flex min-h-[74px] min-w-0 items-center justify-between gap-3 overflow-hidden rounded-2xl border px-4 py-3.5 text-left transition-all',
                active
                  ? cn(card.activeBorder, card.activeBg, 'shadow-xs')
                  : 'border-border/80 hover:border-sky-300 dark:hover:border-sky-800'
              )}
            >
              {/* Subtle right watermark brand icon */}
              {card.key !== 'other' && (
                <span
                  aria-hidden='true'
                  className='pointer-events-none absolute -right-3 -bottom-3 opacity-[0.07] transition-opacity group-hover:opacity-[0.12]'
                >
                  <ModelBrandIcon provider={card.key} size={72} />
                </span>
              )}

              <div className='relative z-10 flex min-w-0 items-center gap-3'>
                {card.key === 'other' ? (
                  <span className='flex size-7 shrink-0 items-center justify-center rounded-lg bg-sky-500/10 text-sky-600 dark:text-sky-400'>
                    <Sparkles className='size-4' />
                  </span>
                ) : (
                  <ModelBrandIcon provider={card.key} size={28} />
                )}
                <div className='min-w-0'>
                  <div className='truncate text-base font-bold tracking-tight'>
                    {card.translateTitle ? t(card.title) : card.title}
                  </div>
                  {(discountLabel || card.multiplier) && (
                    <div className='mt-0.5 flex flex-wrap items-baseline gap-1.5 text-xs'>
                      {discountLabel && (
                        <span
                          className={cn(
                            'font-semibold tabular-nums',
                            card.discountColor
                          )}
                        >
                          {discountLabel}
                        </span>
                      )}
                      {card.multiplier && (
                        <span className='text-muted-foreground tabular-nums'>
                          {card.multiplier}
                        </span>
                      )}
                    </div>
                  )}
                </div>
              </div>

              {active && (
                <span
                  aria-hidden='true'
                  className={cn(
                    'relative z-10 flex size-5 shrink-0 items-center justify-center rounded-full shadow-2xs',
                    card.badgeBg
                  )}
                >
                  <Check className='size-3 stroke-[3]' />
                </span>
              )}
            </button>
          )
        })}
      </div>
    </div>
  )
}
