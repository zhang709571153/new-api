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
import { Link } from '@tanstack/react-router'
import {
  ArrowRight,
  ChartNoAxesColumn,
  Coins,
  ExternalLink,
  Users,
} from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ModelBrandIcon } from '@/components/realyu-brand-icons'
import { usePricingData } from '@/features/pricing/hooks/use-pricing-data'
import type { PricingModel } from '@/features/pricing/types'
import { toIntlLocale } from '@/i18n/languages'
import { cn } from '@/lib/utils'
import { useSystemConfigStore } from '@/stores/system-config-store'

import {
  cardTokenDisplayRates,
  classifyHomeBrand,
  classifyHomeCategory,
  collapseAndSortHomeModels,
  computeModelDiscountRatio,
  formatDiscountLabel,
  formatModelDisplayTitle,
  HOME_BRAND_META,
  HOME_GENERAL_BRAND_ORDER,
  HOME_MEDIA_BRAND_ORDER,
  getHomePublicDiscountRatios,
  resolveModelDescriptionKey,
  standardTokenRates,
  taskModelRateSummary,
  type HomeBrandKey,
  type HomeCategoryKey,
  type HomeTaskRateSummary,
} from './home-model-rates'

const FALLBACK_GENERAL_MODELS = [
  'gpt-6.3-astra',
  'gpt-6.2-astra',
  'gpt-6.2-sol',
  'gpt-6-astra',
  'gpt-6-sol',
  'gpt-6-luna',
] as const

type HomeModelCardView = {
  id: string
  title: string
  descriptionKey: string
  category: HomeCategoryKey
  brand: HomeBrandKey
  iconProvider?: string
  discountRatio?: number
  isTask: boolean
  tokenRates: {
    input: number
    output: number
    cacheRead: number | null
  } | null
  taskRates: HomeTaskRateSummary | null
  sourceModel?: PricingModel
}

type BrandPillItem = {
  key: HomeBrandKey | 'all'
  labelKey: string
  iconModel?: string
  iconProvider?: string
  discountRatio?: number
}

const CATEGORY_TABS: readonly { key: HomeCategoryKey; labelKey: string }[] = [
  { key: 'general', labelKey: 'General models' },
  { key: 'media', labelKey: 'Video' },
  { key: 'other', labelKey: 'Other' },
] as const

function resolveTaskUnitCaption(
  taskRates: HomeTaskRateSummary | null,
  currencyLabel: string,
  language: string,
  t: (key: string) => string
): string {
  if (!taskRates) return `${currencyLabel} / ${t('unit')}`
  if (taskRates.unitLabel) {
    if (typeof taskRates.unitLabel === 'string') {
      return `${currencyLabel} / ${taskRates.unitLabel}`
    }
    const normalized = language.toLowerCase()
    let localized = taskRates.unitLabel.en
    if (normalized.startsWith('zh-tw') || normalized === 'zhtw') {
      localized =
        taskRates.unitLabel['zh-TW'] ??
        taskRates.unitLabel.zh ??
        taskRates.unitLabel.en
    } else if (normalized.startsWith('zh')) {
      localized = taskRates.unitLabel.zh ?? taskRates.unitLabel.en
    }
    if (localized) return `${currencyLabel} / ${localized}`
  }
  if (taskRates.unitKey === 'per second') {
    return `${currencyLabel} / ${t('sec')}`
  }
  if (taskRates.unitKey === 'per image') {
    return `${currencyLabel} / ${t('image')}`
  }
  if (taskRates.unitKey === 'per request') {
    return `${currencyLabel} / ${t('request')}`
  }
  return `${currencyLabel} · ${t(taskRates.unitKey)}`
}

export function HomeModels() {
  const { t, i18n } = useTranslation()
  const { models, groupRatio, isLoading, error } = usePricingData()
  const currencyConfig = useSystemConfigStore((s) => s.config.currency)

  const [activeCategory, setActiveCategory] =
    useState<HomeCategoryKey>('general')
  const [activeBrand, setActiveBrand] = useState<HomeBrandKey | 'all'>('openai')
  const [selectedId, setSelectedId] = useState<string>('gpt-6-luna')
  const [input, setInput] = useState(100_000)
  const [output, setOutput] = useState(20_000)

  const resolvedLanguage = i18n.resolvedLanguage || i18n.language || 'en'
  const locale = toIntlLocale(resolvedLanguage)
  const isChinese = resolvedLanguage.toLowerCase().startsWith('zh')
  const isCny = currencyConfig.quotaDisplayType === 'CNY'
  const currencyCode = isCny ? 'CNY' : 'USD'
  const exchangeRate = isCny ? currencyConfig.usdExchangeRate || 7 : 1
  const usdToCnyRate = currencyConfig.usdExchangeRate || 7
  const defaultRatio = groupRatio.default
  const publicDiscountRatios = useMemo(() => getHomePublicDiscountRatios(), [])

  const money = (value: number) =>
    new Intl.NumberFormat(locale, {
      style: 'currency',
      currency: currencyCode,
      minimumFractionDigits: 2,
      maximumFractionDigits: 4,
    }).format(value * exchangeRate)

  const count = (value: number) => new Intl.NumberFormat(locale).format(value)

  const normalizedModels = useMemo(() => {
    const publicModels = models.some((m) => m.enable_groups.includes('default'))
      ? models.filter((m) => m.enable_groups.includes('default'))
      : models
    return collapseAndSortHomeModels(publicModels)
  }, [models])

  const allCards = useMemo<HomeModelCardView[]>(() => {
    if (error || normalizedModels.length === 0) {
      return FALLBACK_GENERAL_MODELS.map((id) => ({
        id,
        title: formatModelDisplayTitle(id),
        descriptionKey: resolveModelDescriptionKey(
          { model_name: id },
          'general'
        ),
        category: 'general',
        brand: 'openai',
        iconProvider: 'openai',
        isTask: false,
        tokenRates: null,
        taskRates: null,
      }))
    }

    return normalizedModels.map((model) => {
      const category = classifyHomeCategory(model)
      const brand = classifyHomeBrand(
        model.model_name,
        category,
        model.vendor_name
      )
      const tokenRates = cardTokenDisplayRates(model, defaultRatio)
      const taskRates = tokenRates
        ? null
        : taskModelRateSummary(model, defaultRatio)
      const isTask = Boolean(taskRates && !tokenRates)
      const computedDiscountRatio = computeModelDiscountRatio(
        model,
        defaultRatio,
        usdToCnyRate
      )
      const discountRatio =
        publicDiscountRatios[brand] ?? computedDiscountRatio

      return {
        id: model.model_name,
        title: formatModelDisplayTitle(model.model_name),
        descriptionKey: resolveModelDescriptionKey(model, category),
        category,
        brand,
        iconProvider: HOME_BRAND_META[brand]?.iconProvider,
        discountRatio,
        isTask,
        tokenRates,
        taskRates,
        sourceModel: model,
      }
    })
  }, [defaultRatio, error, normalizedModels, publicDiscountRatios, usdToCnyRate])

  // Listen to hero marquee pill clicks so clicking any model jumps directly to it
  useEffect(() => {
    const handleSelectModel = (event: Event) => {
      const targetId = (event as CustomEvent<{ id?: string }>).detail?.id
      if (!targetId) return
      const normalizedTarget = targetId.trim().toLowerCase()
      const matched = allCards.find(
        (card) => card.id.toLowerCase() === normalizedTarget
      )
      if (matched) {
        setActiveCategory(matched.category)
        setActiveBrand(matched.brand)
        setSelectedId(matched.id)
        return
      }
      // If clicked a video model not yet in catalog, switch to Video
      if (
        /seedance|kling|minimax|hailuo|wan\d|grok-imagine-video|magi|veo|sora/i.test(
          normalizedTarget
        )
      ) {
        setActiveCategory('media')
        setActiveBrand('all')
      }
    }
    window.addEventListener('realyu:select-home-model', handleSelectModel)
    return () => {
      window.removeEventListener('realyu:select-home-model', handleSelectModel)
    }
  }, [allCards])

  const categoryCards = useMemo(
    () => allCards.filter((card) => card.category === activeCategory),
    [activeCategory, allCards]
  )

  const brandPills = useMemo<BrandPillItem[]>(() => {
    if (
      activeCategory === 'general' &&
      (error || normalizedModels.length === 0)
    ) {
      return (['openai', 'anthropic', 'gemini'] as const).map((key) => ({
        key,
        labelKey: HOME_BRAND_META[key].labelKey,
        iconProvider: HOME_BRAND_META[key].iconProvider,
      }))
    }

    const order =
      activeCategory === 'media'
        ? HOME_MEDIA_BRAND_ORDER
        : HOME_GENERAL_BRAND_ORDER

    const presentKeys = order.filter((brandKey) =>
      categoryCards.some((card) => card.brand === brandKey)
    )

    const items: BrandPillItem[] = presentKeys.map((brandKey) => {
      const meta = HOME_BRAND_META[brandKey]
      const ratios = categoryCards
        .filter((card) => card.brand === brandKey)
        .map((card) => card.discountRatio)
        .filter((r): r is number => typeof r === 'number' && r > 0 && r < 1)
        .sort((a, b) => a - b)

      return {
        key: brandKey,
        labelKey: meta.labelKey,
        iconModel: meta.iconModel,
        iconProvider: meta.iconProvider,
        discountRatio: ratios[0],
      }
    })

    if (activeCategory !== 'general' && items.length > 1) {
      return [{ key: 'all', labelKey: 'All brands' }, ...items]
    }
    return items
  }, [activeCategory, categoryCards, error, normalizedModels.length])

  const resolvedBrand: HomeBrandKey | 'all' = useMemo(() => {
    if (brandPills.some((pill) => pill.key === activeBrand)) {
      return activeBrand
    }
    return brandPills[0]?.key ?? 'all'
  }, [activeBrand, brandPills])

  const visibleCards = useMemo(() => {
    if (resolvedBrand === 'all') return categoryCards
    return categoryCards.filter((card) => card.brand === resolvedBrand)
  }, [categoryCards, resolvedBrand])

  const estimableCards = useMemo(
    () => allCards.filter((card) => !card.isTask),
    [allCards]
  )

  const selectedEstimatorCard =
    estimableCards.find((card) => card.id === selectedId) ??
    visibleCards.find((card) => !card.isTask) ??
    estimableCards[0]

  const estimateRates =
    error || !selectedEstimatorCard?.sourceModel
      ? null
      : standardTokenRates(
          selectedEstimatorCard.sourceModel,
          defaultRatio,
          input,
          output
        )

  const unavailableText = isLoading
    ? t('Loading...')
    : t('Rates are currently unavailable.')

  const currencyCaptionLabel = isCny ? t('RMB') : 'USD'
  const tokenUnitCaption = isCny
    ? t('CNY / 1M tokens · Starting rates')
    : t('USD / 1M tokens · Starting rates')
  const spendingFeatureText = isCny
    ? t('Track spending in yuan')
    : t('Track spending in dollars')

  return (
    <section
      id='models'
      data-testid='public-models'
      aria-labelledby='home-models-title'
      className='realyu-model-section relative mx-auto max-w-6xl scroll-mt-28 px-6 pb-20 sm:px-8'
    >
      <div className='mb-8'>
        <div className='mb-4 flex justify-center sm:mb-0 sm:justify-end'>
          <div
            role='group'
            aria-label={t('Switch model category')}
            data-testid='model-category-switch'
            className='inline-flex items-center gap-1 rounded-2xl border border-[var(--home-line)] bg-white/85 p-1 text-xs shadow-xs backdrop-blur sm:text-sm dark:bg-slate-900/80'
          >
            {CATEGORY_TABS.map((tab) => {
              const isSelected = activeCategory === tab.key
              return (
                <button
                  key={tab.key}
                  type='button'
                  aria-pressed={isSelected}
                  onClick={() => {
                    setActiveCategory(tab.key)
                    setActiveBrand(tab.key === 'general' ? 'openai' : 'all')
                  }}
                  className={cn(
                    'rounded-xl px-3.5 py-1.5 font-medium transition-colors focus-visible:ring-2 focus-visible:ring-sky-400 focus-visible:outline-none',
                    isSelected
                      ? 'bg-[#0c6f9c] font-semibold text-white shadow-xs dark:bg-sky-600'
                      : 'text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white'
                  )}
                >
                  {t(tab.labelKey)}
                </button>
              )
            })}
          </div>
        </div>

        <div className='text-center'>
          <span className='realyu-section-kicker'>{t('AI models')}</span>
          <h2
            id='home-models-title'
            className='mt-3 text-3xl font-bold tracking-tight sm:text-4xl'
          >
            {t('The right model for your next idea.')}
          </h2>
          <p className='realyu-home-muted mt-3 text-sm sm:text-base'>
            {t(
              'Browse models by provider and compare capabilities and prices.'
            )}
          </p>
        </div>

        {brandPills.length > 0 && (
          <div
            role='tablist'
            aria-label={t('Choose a model provider')}
            data-testid='brand-discount-pills'
            className='mt-7 flex flex-wrap items-center justify-center gap-3'
          >
            {brandPills.map((pill) => {
              const isSelected = resolvedBrand === pill.key
              return (
                <button
                  key={pill.key}
                  type='button'
                  role='tab'
                  aria-selected={isSelected}
                  data-brand={pill.key}
                  onClick={() => setActiveBrand(pill.key)}
                  className='realyu-discount-pill inline-flex items-center gap-2.5 rounded-2xl px-4 py-2.5 text-sm sm:px-5 sm:py-3'
                >
                  {pill.key !== 'all' && pill.key !== 'other' && (
                    <ModelBrandIcon
                      model={pill.iconModel}
                      provider={pill.iconProvider}
                      size={22}
                    />
                  )}
                  <span className='font-medium'>{t(pill.labelKey)}</span>
                  {pill.discountRatio !== undefined && (
                    <>
                      <strong className='text-base font-bold tabular-nums sm:text-lg'>
                        {formatDiscountLabel(pill.discountRatio, isChinese)}
                      </strong>
                      <span className='realyu-home-muted text-xs tabular-nums'>
                        {pill.discountRatio}x
                      </span>
                    </>
                  )}
                </button>
              )
            })}
          </div>
        )}
      </div>

      {visibleCards.length === 0 ? (
        <p
          role='status'
          data-testid='category-models-empty'
          className='realyu-home-muted rounded-3xl border border-[var(--home-line)] bg-[var(--home-card)] p-10 text-center text-sm'
        >
          {t('Models and prices for this category are not available yet.')}
        </p>
      ) : (
        <div
          role='group'
          aria-label={t('Choose a model')}
          className='grid grid-cols-1 gap-5 sm:grid-cols-2 xl:grid-cols-3'
        >
          {visibleCards.map((card) => (
            <button
              key={card.id}
              type='button'
              data-model-id={card.id}
              aria-pressed={!card.isTask && selectedId === card.id}
              onClick={() => {
                if (!card.isTask) {
                  setSelectedId(card.id)
                }
              }}
              className='realyu-model-card group relative flex h-full min-w-0 flex-col justify-between rounded-3xl p-6 text-left font-normal text-inherit outline-none focus-visible:ring-2 focus-visible:ring-sky-400'
            >
              <div>
                <div className='flex items-center justify-between'>
                  <ModelBrandIcon
                    model={card.id}
                    provider={card.iconProvider}
                    size={26}
                  />
                  <ExternalLink
                    className='size-4 opacity-40 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5'
                    aria-hidden='true'
                  />
                </div>

                {card.discountRatio !== undefined && (
                  <span
                    data-testid='model-discount'
                    className='mt-4 inline-flex items-center rounded-full bg-sky-500/12 px-3 py-1 text-xs font-semibold text-sky-700 dark:bg-sky-400/15 dark:text-sky-300'
                  >
                    {formatDiscountLabel(card.discountRatio, isChinese)} ·{' '}
                    {card.discountRatio}x
                  </span>
                )}

                <h3 className='mt-4 text-xl font-bold tracking-tight break-words sm:text-2xl'>
                  {card.title}
                </h3>

                <p className='realyu-home-muted mt-2.5 line-clamp-2 min-h-10 text-sm leading-relaxed'>
                  {t(card.descriptionKey)}
                </p>
              </div>

              <div className='realyu-model-rates mt-5 border-t pt-4 text-sm'>
                {card.isTask ? (
                  <>
                    {card.taskRates ? (
                      <div className='space-y-2'>
                        <div className='flex justify-between gap-2'>
                          <span className='realyu-home-muted'>
                            {t('Unit price')}
                          </span>
                          <strong className='font-mono font-semibold tabular-nums'>
                            {card.taskRates.min === card.taskRates.max
                              ? money(card.taskRates.min)
                              : `${money(card.taskRates.min)} – ${money(card.taskRates.max)}`}
                          </strong>
                        </div>
                      </div>
                    ) : (
                      <p className='realyu-home-muted min-h-10'>
                        {unavailableText}
                      </p>
                    )}
                    <p className='realyu-home-muted mt-2.5 text-xs'>
                      {resolveTaskUnitCaption(
                        card.taskRates,
                        currencyCaptionLabel,
                        resolvedLanguage,
                        t
                      )}
                    </p>
                  </>
                ) : (
                  <>
                    {card.tokenRates ? (
                      <div className='space-y-2'>
                        <div className='flex justify-between gap-2'>
                          <span className='realyu-home-muted'>
                            {t('Input')}
                          </span>
                          <strong className='font-mono font-semibold tabular-nums'>
                            {money(card.tokenRates.input)}
                          </strong>
                        </div>
                        <div className='flex justify-between gap-2'>
                          <span className='realyu-home-muted'>
                            {t('Output')}
                          </span>
                          <strong className='font-mono font-semibold tabular-nums'>
                            {money(card.tokenRates.output)}
                          </strong>
                        </div>
                        {card.tokenRates.cacheRead !== null && (
                          <div className='flex justify-between gap-2'>
                            <span className='realyu-home-muted'>
                              {t('Cache read')}
                            </span>
                            <strong className='font-mono font-semibold tabular-nums'>
                              {money(card.tokenRates.cacheRead)}
                            </strong>
                          </div>
                        )}
                      </div>
                    ) : (
                      <p className='realyu-home-muted min-h-10'>
                        {unavailableText}
                      </p>
                    )}
                    <p className='realyu-home-muted mt-2.5 text-xs'>
                      {tokenUnitCaption}
                    </p>
                  </>
                )}
              </div>
            </button>
          ))}
        </div>
      )}

      <div className='realyu-home-muted mt-5 space-y-1 text-center text-xs leading-relaxed'>
        <p>
          {t(
            'Standard-mode rates for short contexts, including group pricing.'
          )}
        </p>
        <p>
          {t(
            'Text estimates exclude image and tool charges. Cached input and priority modes use separate rates.'
          )}
        </p>
      </div>

      <div className='mt-5 flex justify-center'>
        <Link
          to='/pricing'
          className='realyu-home-secondary inline-flex h-10 items-center gap-1.5 rounded-full border border-[var(--home-line)] bg-[var(--home-card)] px-5 text-sm font-medium transition-colors'
        >
          <span>{t('View all model pricing')}</span>
          <ArrowRight className='size-4' aria-hidden='true' />
        </Link>
      </div>

      {selectedEstimatorCard && (
        <div className='realyu-estimator mt-12 grid overflow-hidden rounded-3xl lg:grid-cols-[1.15fr_1fr]'>
          <div className='p-7 sm:p-9'>
            <div className='flex items-center gap-3'>
              <ChartNoAxesColumn
                className='realyu-model-symbol size-6'
                aria-hidden='true'
              />
              <span className='realyu-section-kicker'>
                {t('Usage, made clear.')}
              </span>
            </div>
            <h2 className='mt-5 text-2xl font-semibold sm:text-3xl'>
              {t('See how usage becomes cost.')}
            </h2>
            <p className='realyu-home-muted mt-3 text-sm leading-relaxed'>
              {t(
                'Adjust the tokens to estimate your cost. No request is sent.'
              )}
            </p>
            <p className='realyu-home-muted mt-2 text-xs leading-relaxed'>
              {t(
                'The estimate uses uncached input and adjusts for long contexts.'
              )}
            </p>
            <div className='mt-8 space-y-7'>
              {[
                {
                  label: t('Input tokens'),
                  value: input,
                  change: setInput,
                  id: 'estimate-input',
                },
                {
                  label: t('Output tokens'),
                  value: output,
                  change: setOutput,
                  id: 'estimate-output',
                },
              ].map((slider) => (
                <div key={slider.id}>
                  <label
                    htmlFor={slider.id}
                    className='mb-3 flex items-center justify-between gap-2 text-sm'
                  >
                    <span>{slider.label}</span>
                    <span className='font-mono tabular-nums'>
                      {count(slider.value)}
                    </span>
                  </label>
                  <input
                    id={slider.id}
                    type='range'
                    aria-label={slider.label}
                    min={0}
                    max={1_000_000}
                    step={10_000}
                    value={slider.value}
                    onChange={(event) =>
                      slider.change(Number(event.target.value))
                    }
                    className='realyu-token-range w-full cursor-pointer accent-sky-500'
                  />
                </div>
              ))}
            </div>
          </div>

          <div className='realyu-estimate-result flex flex-col justify-between gap-8 p-7 sm:p-9'>
            <div>
              <p className='realyu-home-muted text-sm'>
                {t('Estimated cost')} · {selectedEstimatorCard.title}
              </p>
              <output
                className='mt-4 block font-mono text-5xl font-semibold tracking-tight tabular-nums sm:text-6xl'
                aria-label={t('Estimated cost')}
                aria-live='polite'
              >
                {estimateRates
                  ? money(
                      (input * estimateRates.input +
                        output * estimateRates.output) /
                        1_000_000
                    )
                  : '—'}
              </output>
              <p className='realyu-home-muted mt-3 text-sm'>
                {count(input + output)} {t('tokens')}
              </p>
              <div
                className='realyu-token-meter mt-6 flex h-2 overflow-hidden rounded-full'
                aria-hidden='true'
              >
                <span style={{ width: `${input / 20_000}%` }} />
                <span style={{ width: `${output / 20_000}%` }} />
              </div>
            </div>
            <div className='grid gap-3 text-sm'>
              {[
                { icon: Coins, text: spendingFeatureText },
                {
                  icon: ChartNoAxesColumn,
                  text: t('Understand usage by model'),
                },
                { icon: Users, text: t('Trace usage to each member') },
              ].map((item) => (
                <div key={item.text} className='flex items-center gap-3'>
                  <item.icon
                    className='realyu-model-symbol size-4'
                    aria-hidden='true'
                  />
                  <span>{item.text}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
