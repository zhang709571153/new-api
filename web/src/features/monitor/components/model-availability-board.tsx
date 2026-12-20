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
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { RotateCw, Search, X } from 'lucide-react'
import { useCallback, useId, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ModelBrandIcon } from '@/components/realyu-brand-icons'
import {
  getPerfMetrics,
  getPerfMetricsSummary,
} from '@/features/performance-metrics/api'
import { usePricingData } from '@/features/pricing/hooks/use-pricing-data'
import { toIntlLocale } from '@/i18n/languages'
import { requireServerSuccess } from '@/lib/server-error-message'
import { cn } from '@/lib/utils'

import {
  DEFAULT_MONITOR_WINDOW,
  MONITOR_AUTO_REFRESH_SECONDS,
  MONITOR_BRAND_LABELS,
  MONITOR_BRAND_TAB_ORDER,
  MONITOR_DEFAULT_LAG_MINUTES,
  MONITOR_LEGEND_ITEMS,
  MONITOR_MAX_DETAIL_PREFETCH,
  MONITOR_STATUS_FILTERS,
  MONITOR_STATUS_LABELS,
  MONITOR_WINDOW_BY_KEY,
  MONITOR_WINDOWS,
} from '../constants'
import {
  computeWindowBounds,
  formatBucketTimestamp,
  mergeCatalogAndPerfMetrics,
} from '../lib/model-family'
import type {
  MonitorHealthState,
  MonitorProviderTab,
  MonitorSeriesPoint,
  MonitorStatusFilter,
  MonitorWindowKey,
} from '../types'
import { AvailabilityTickBar } from './availability-tick-bar'
import { ModelAvailabilityDetail } from './model-availability-detail'

export interface ModelAvailabilityBoardProps {
  embedded?: boolean
  className?: string
}

const STATUS_DOT_CLASSES: Record<MonitorHealthState, string> = {
  healthy: 'bg-emerald-500',
  warning: 'bg-amber-400',
  critical: 'bg-rose-500',
  unknown: 'bg-slate-300 dark:bg-slate-600',
}

const STATUS_TEXT_CLASSES: Record<MonitorHealthState, string> = {
  healthy: 'text-slate-700 dark:text-slate-200',
  warning: 'text-amber-700 dark:text-amber-300',
  critical: 'text-rose-600 dark:text-rose-400',
  unknown: 'text-slate-400 dark:text-slate-500',
}

export function ModelAvailabilityBoard({
  embedded = false,
  className,
}: ModelAvailabilityBoardProps) {
  const { t, i18n } = useTranslation()
  const locale = toIntlLocale(i18n.resolvedLanguage || i18n.language)
  const queryClient = useQueryClient()
  const searchInputId = useId()

  const [initialNowSec] = useState(() => Math.floor(Date.now() / 1000))
  const [windowKey, setWindowKey] = useState<MonitorWindowKey>(
    DEFAULT_MONITOR_WINDOW
  )
  const [brand, setBrand] = useState<MonitorProviderTab>('all')
  const [statusFilter, setStatusFilter] =
    useState<MonitorStatusFilter>('all')
  const [search, setSearch] = useState('')
  const [selectedKey, setSelectedKey] = useState<string | null>(null)

  const windowSpec = MONITOR_WINDOW_BY_KEY[windowKey]
  const { models: pricingModels, isLoading: isPricingLoading } =
    usePricingData()

  const refreshMs = (embedded ? 60 : MONITOR_AUTO_REFRESH_SECONDS) * 1000

  const summaryQuery = useQuery({
    queryKey: ['perf-metrics-summary', windowSpec.queryHours],
    queryFn: async () => {
      try {
        return requireServerSuccess(
          await getPerfMetricsSummary(windowSpec.queryHours)
        )
      } catch (err) {
        const status = (
          err as { response?: { status?: number }; status?: number }
        )?.response?.status
        if (status === 401 || status === 403) {
          return {
            success: true,
            data: {
              summary: { success_rate: 0, avg_latency_ms: 0, avg_tps: 0 },
              window_start: 0,
              window_end: 0,
              models: [],
              recent_success_series: {},
            },
          }
        }
        throw err
      }
    },
    staleTime: refreshMs,
    refetchInterval: refreshMs,
    retry: false,
    meta: { errorToast: false },
  })

  const activeModelNames = useMemo(() => {
    const names = (summaryQuery.data?.data?.models ?? [])
      .map((item) => item.model_name)
      .filter((name): name is string => Boolean(name && name !== '__other__'))
    return [...new Set(names)].slice(0, MONITOR_MAX_DETAIL_PREFETCH)
  }, [summaryQuery.data])

  const detailBatchQuery = useQuery({
    queryKey: [
      'monitor-active-series-batch',
      windowSpec.queryHours,
      activeModelNames,
    ],
    enabled: !embedded && activeModelNames.length > 0,
    queryFn: async () => {
      const entries = await Promise.all(
        activeModelNames.map(async (modelName) => {
          try {
            const response = await getPerfMetrics(
              modelName,
              windowSpec.queryHours
            )
            if (
              !response ||
              !response.success ||
              !Array.isArray(response.data?.series) ||
              response.data.series.length === 0
            ) {
              return null
            }
            return [
              modelName,
              response.data.series as MonitorSeriesPoint[],
            ] as const
          } catch {
            return null
          }
        })
      )
      const map: Record<string, MonitorSeriesPoint[]> = {}
      for (const entry of entries) {
        if (entry) {
          map[entry[0]] = entry[1]
        }
      }
      return map
    },
    staleTime: MONITOR_AUTO_REFRESH_SECONDS * 1000,
    refetchInterval: MONITOR_AUTO_REFRESH_SECONDS * 1000,
    retry: false,
    meta: { errorToast: false },
  })

  const referenceEndSec = useMemo(() => {
    const backendEnd = summaryQuery.data?.data?.window_end
    if (typeof backendEnd === 'number' && backendEnd > 0) {
      return backendEnd
    }
    if (summaryQuery.dataUpdatedAt > 0) {
      return Math.floor(summaryQuery.dataUpdatedAt / 1000)
    }
    return initialNowSec
  }, [initialNowSec, summaryQuery.data, summaryQuery.dataUpdatedAt])

  const rows = useMemo(
    () =>
      mergeCatalogAndPerfMetrics({
        catalogModels: pricingModels,
        perfModels: summaryQuery.data?.data?.models ?? [],
        fallbackSeriesMap: summaryQuery.data?.data?.recent_success_series,
        detailSeriesMap: detailBatchQuery.data,
        windowKey,
        referenceEndSec,
      }),
    [
      detailBatchQuery.data,
      pricingModels,
      referenceEndSec,
      summaryQuery.data,
      windowKey,
    ]
  )

  const presentBrands = useMemo(() => {
    const observed = new Set(rows.map((row) => row.brand))
    return MONITOR_BRAND_TAB_ORDER.filter(
      (tab) =>
        tab === 'openai' ||
        tab === 'anthropic' ||
        tab === 'gemini' ||
        observed.has(tab)
    )
  }, [rows])

  const effectiveBrand: MonitorProviderTab =
    brand !== 'all' && !presentBrands.includes(brand) ? 'all' : brand

  const visibleRows = useMemo(() => {
    const keyword = search.trim().toLowerCase()
    return rows.filter((row) => {
      if (effectiveBrand !== 'all' && row.brand !== effectiveBrand) {
        return false
      }
      if (statusFilter === 'attention') {
        if (row.state !== 'warning' && row.state !== 'critical') {
          return false
        }
      } else if (statusFilter === 'unknown') {
        if (row.state !== 'unknown') {
          return false
        }
      }
      if (!keyword) return true
      if (row.modelName.toLowerCase().includes(keyword)) return true
      return row.sourceModels.some((source) =>
        source.toLowerCase().includes(keyword)
      )
    })
  }, [effectiveBrand, rows, search, statusFilter])

  const selectedRow = useMemo(
    () => visibleRows.find((row) => row.key === selectedKey) ?? null,
    [selectedKey, visibleRows]
  )

  const bounds = useMemo(
    () => computeWindowBounds(windowKey, referenceEndSec),
    [referenceEndSec, windowKey]
  )

  const intervalText = useMemo(() => {
    const unitFormat = new Intl.NumberFormat(locale, {
      style: 'unit',
      unit: windowSpec.intervalUnit,
      unitDisplay: 'long',
    })
    return unitFormat.format(windowSpec.intervalCount)
  }, [locale, windowSpec.intervalCount, windowSpec.intervalUnit])

  const handleRefresh = useCallback(() => {
    void summaryQuery.refetch()
    void queryClient.invalidateQueries({
      queryKey: ['monitor-active-series-batch'],
    })
    void queryClient.invalidateQueries({
      queryKey: ['monitor-perf-metrics-detail'],
    })
  }, [queryClient, summaryQuery])

  const handleClearFilters = useCallback(() => {
    setBrand('all')
    setStatusFilter('all')
    setSearch('')
  }, [])

  const HeadingTag = embedded ? 'h2' : 'h1'
  const isInitialLoading =
    summaryQuery.isPending && isPricingLoading && rows.length === 0
  const isRefreshing = summaryQuery.isFetching && !summaryQuery.isPending
  const showFatalError = summaryQuery.isError && rows.length === 0

  const renderBoardBody = () => {
    if (showFatalError) {
      return (
        <div
          role='alert'
          className='mt-4 flex flex-col items-center justify-center gap-3 rounded-2xl border border-amber-200/80 bg-amber-50/70 p-6 text-center dark:border-amber-800/50 dark:bg-amber-950/30'
        >
          <p className='text-sm font-medium text-amber-900 dark:text-amber-200'>
            {t('Failed to load availability metrics')}
          </p>
          <button
            type='button'
            onClick={handleRefresh}
            className='rounded-xl border border-amber-300 bg-white px-4 py-1.5 text-xs font-semibold text-amber-900 hover:bg-amber-50 dark:border-amber-700 dark:bg-slate-900 dark:text-amber-200'
          >
            {t('Retry')}
          </button>
        </div>
      )
    }

    if (isInitialLoading) {
      return (
        <p
          role='status'
          className='py-10 text-center text-sm text-slate-500 dark:text-slate-400'
        >
          {t('Loading model availability metrics...')}
        </p>
      )
    }

    if (rows.length === 0) {
      return (
        <p
          role='status'
          className='py-10 text-center text-sm text-slate-500 dark:text-slate-400'
        >
          {t('No monitoring data yet. Availability remains unverified.')}
        </p>
      )
    }

    return (
      <div className='mt-4 space-y-3' data-testid='availability-board'>
        {!embedded && (
          <div className='flex flex-wrap items-center justify-between gap-2.5'>
            <h2 className='text-sm font-semibold text-slate-900 dark:text-slate-100'>
              {t('Models at a glance')}
            </h2>

            <div className='relative w-full sm:max-w-56'>
              <label htmlFor={searchInputId} className='sr-only'>
                {t('Search models')}
              </label>
              <Search
                aria-hidden='true'
                className='pointer-events-none absolute top-1/2 left-3 size-3.5 -translate-y-1/2 text-slate-400'
              />
              <input
                id={searchInputId}
                type='search'
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={t('Search models')}
                className='h-8 w-full rounded-xl border border-slate-200 bg-white/90 pr-7 pl-8 text-xs text-slate-800 placeholder:text-slate-400 focus:border-sky-400 focus:ring-2 focus:ring-sky-400/25 focus:outline-none dark:border-slate-700 dark:bg-slate-800/80 dark:text-slate-100'
              />
              {search.length > 0 && (
                <button
                  type='button'
                  onClick={() => setSearch('')}
                  aria-label={t('Clear search')}
                  className='absolute top-1/2 right-2 -translate-y-1/2 text-slate-400 hover:text-slate-700 dark:hover:text-slate-200'
                >
                  <X className='size-3.5' />
                </button>
              )}
            </div>
          </div>
        )}

        <div
          role='tablist'
          aria-label={t('Choose a model provider')}
          className='flex flex-wrap items-center gap-2'
        >
          {(['all', ...presentBrands] as const).map((tab) => {
            const active = effectiveBrand === tab
            return (
              <button
                key={tab}
                type='button'
                role='tab'
                aria-selected={active}
                onClick={() => setBrand(tab)}
                className={cn(
                  'inline-flex items-center gap-2 rounded-xl border px-3.5 py-2 text-xs font-medium transition-colors sm:text-sm',
                  active
                    ? 'border-sky-400 bg-sky-50/90 font-semibold text-sky-900 shadow-2xs dark:border-sky-500 dark:bg-sky-950/60 dark:text-sky-100'
                    : 'border-slate-200/90 bg-white/80 text-slate-600 hover:bg-slate-50 hover:text-slate-900 dark:border-slate-700/80 dark:bg-slate-800/60 dark:text-slate-300 dark:hover:bg-slate-800'
                )}
              >
                {tab !== 'all' && tab !== 'other' && (
                  <ModelBrandIcon provider={tab} size={16} />
                )}
                <span>{t(MONITOR_BRAND_LABELS[tab])}</span>
              </button>
            )
          })}
        </div>

        {!embedded && (
          <div className='flex flex-wrap items-center justify-between gap-2 text-xs'>
            <div
              role='group'
              aria-label={t('Filter model status')}
              className='flex flex-wrap items-center gap-1'
            >
              {MONITOR_STATUS_FILTERS.map((item) => {
                const active = statusFilter === item.key
                return (
                  <button
                    key={item.key}
                    type='button'
                    aria-pressed={active}
                    onClick={() => setStatusFilter(item.key)}
                    className={cn(
                      'rounded-lg px-3 py-1.5 transition-colors',
                      active
                        ? 'bg-sky-50 font-semibold text-sky-700 dark:bg-sky-950/70 dark:text-sky-300'
                        : 'bg-slate-50 text-slate-500 hover:bg-slate-100 dark:bg-slate-800/70 dark:text-slate-400 dark:hover:bg-slate-800'
                    )}
                  >
                    {t(item.labelKey)}
                  </button>
                )
              })}
            </div>

            <div className='flex flex-wrap items-center gap-3 text-slate-500 dark:text-slate-400'>
              {MONITOR_LEGEND_ITEMS.map((item) => (
                <span
                  key={item.state}
                  className='inline-flex items-center gap-1.5'
                >
                  <span
                    aria-hidden='true'
                    className={cn(
                      'size-2 rounded-[2px]',
                      STATUS_DOT_CLASSES[item.state]
                    )}
                  />
                  <span>{t(item.labelKey)}</span>
                </span>
              ))}
              <span
                aria-hidden='true'
                className='inline-block size-2 rounded-[2px] bg-slate-200/90 dark:bg-slate-700'
              />
            </div>
          </div>
        )}

        <div className='flex flex-wrap items-center justify-between gap-2 pt-0.5 text-[11px] text-slate-400 tabular-nums dark:text-slate-500'>
          <span>
            {formatBucketTimestamp(bounds.startSec, locale)} –{' '}
            {formatBucketTimestamp(bounds.endSec, locale)}
          </span>
          <span>
            {t('{{interval}} per bar · Oldest to newest', {
              interval: intervalText,
            })}
          </span>
        </div>

        {visibleRows.length === 0 ? (
          <div
            role='status'
            className='flex flex-col items-center justify-center gap-2.5 rounded-2xl border border-slate-200/70 py-8 text-center dark:border-slate-800'
          >
            <p className='text-sm text-slate-500 dark:text-slate-400'>
              {t('No matching models')}
            </p>
            <button
              type='button'
              onClick={handleClearFilters}
              className='rounded-lg border border-slate-200 bg-white px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200'
            >
              {t('Clear filters')}
            </button>
          </div>
        ) : (
          <ul
            data-testid='availability-grid'
            className='grid min-w-0 grid-cols-1 gap-x-6 gap-y-2.5 md:grid-cols-2'
          >
            {visibleRows.map((row) => {
              const isSelected = selectedRow?.key === row.key
              const detailId = `availability-detail-${row.key.replaceAll(/[^a-zA-Z0-9_-]/g, '-')}`
              return (
                <li
                  key={row.key}
                  data-testid='model-status'
                  data-model={row.modelName}
                  data-state={row.state}
                  className='min-w-0'
                >
                  <button
                    type='button'
                    aria-expanded={isSelected}
                    aria-controls={isSelected ? detailId : undefined}
                    onClick={() =>
                      setSelectedKey((prev) =>
                        prev === row.key ? null : row.key
                      )
                    }
                    className={cn(
                      'flex w-full min-w-0 items-center justify-between gap-2 rounded-lg px-1.5 py-1.5 text-left transition-colors',
                      isSelected
                        ? 'bg-sky-50/90 dark:bg-sky-950/40'
                        : 'hover:bg-slate-50 dark:hover:bg-slate-800/50'
                    )}
                  >
                    <span className='flex min-w-0 items-center gap-2'>
                      <ModelBrandIcon model={row.modelName} size={16} />
                      <span className='truncate font-mono text-xs font-medium text-slate-800 dark:text-slate-100'>
                        {row.modelName}
                      </span>
                    </span>

                    <span className='inline-flex shrink-0 items-center gap-1.5 text-xs tabular-nums'>
                      <span
                        aria-hidden='true'
                        className={cn(
                          'size-1.5 rounded-full',
                          STATUS_DOT_CLASSES[row.state]
                        )}
                      />
                      <strong
                        className={cn(
                          'font-medium',
                          STATUS_TEXT_CLASSES[row.state]
                        )}
                      >
                        {row.state === 'unknown'
                          ? '—'
                          : t(MONITOR_STATUS_LABELS[row.state])}
                      </strong>
                    </span>
                  </button>

                  <div className='px-1.5 pb-1'>
                    <AvailabilityTickBar
                      modelName={row.modelName}
                      ticks={row.ticks}
                    />
                  </div>
                </li>
              )
            })}
          </ul>
        )}

        {selectedRow && (
          <ModelAvailabilityDetail
            detailId={`availability-detail-${selectedRow.key.replaceAll(/[^a-zA-Z0-9_-]/g, '-')}`}
            row={selectedRow}
            queryHours={windowSpec.queryHours}
            onClose={() => setSelectedKey(null)}
          />
        )}
      </div>
    )
  }

  return (
    <section
      data-testid='model-availability'
      aria-label={t('Model Availability')}
      aria-busy={isInitialLoading}
      className={cn(
        'min-w-0 rounded-3xl border border-slate-200/80 bg-white/92 p-5 shadow-sm backdrop-blur-md sm:p-7 dark:border-slate-800/90 dark:bg-slate-900/88',
        className
      )}
    >
      <header className='flex flex-wrap items-start justify-between gap-3'>
        <div className='min-w-0'>
          <HeadingTag className='text-lg font-bold tracking-tight text-slate-900 sm:text-xl dark:text-slate-50'>
            {t('Model Availability')}
          </HeadingTag>
          <p className='mt-1 max-w-3xl text-xs leading-relaxed text-slate-500 sm:text-sm dark:text-slate-400'>
            {t('Model connection status based on recent real requests.')}
          </p>
        </div>

        <div className='flex shrink-0 items-center gap-3 text-xs sm:text-sm'>
          {embedded && (
            <Link
              to='/monitor'
              className='font-medium text-sky-600 transition-colors hover:text-sky-700 hover:underline dark:text-sky-400 dark:hover:text-sky-300'
            >
              {t('View full page')}
            </Link>
          )}
          <button
            type='button'
            onClick={handleRefresh}
            disabled={isInitialLoading || isRefreshing}
            className='inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-700 shadow-2xs transition-colors hover:bg-slate-50 disabled:opacity-60 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700/80'
          >
            <RotateCw
              className={cn('size-3.5', isRefreshing && 'animate-spin')}
              aria-hidden='true'
            />
            <span>{t('Refresh')}</span>
          </button>
        </div>
      </header>

      <div className='mt-4 flex flex-wrap items-center justify-between gap-2.5'>
        <div
          role='group'
          aria-label={t('Time window')}
          className='flex flex-wrap items-center gap-1'
        >
          {MONITOR_WINDOWS.map((option) => {
            const active = windowKey === option.key
            return (
              <button
                key={option.key}
                type='button'
                aria-pressed={active}
                onClick={() => setWindowKey(option.key)}
                className={cn(
                  'rounded-lg px-3 py-1.5 text-xs transition-colors',
                  active
                    ? 'bg-sky-50 font-semibold text-sky-700 dark:bg-sky-950/70 dark:text-sky-300'
                    : 'text-slate-500 hover:bg-slate-100 hover:text-slate-800 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-200'
                )}
              >
                {t(option.labelKey)}
              </button>
            )
          })}
        </div>

        <div
          data-testid='monitor-updated'
          className='flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-500 tabular-nums dark:text-slate-400'
        >
          <span>
            {t('Data through {{time}}', {
              time: formatBucketTimestamp(bounds.endSec, locale),
            })}
          </span>
          <span aria-hidden='true'>·</span>
          <span>
            {t('About {{count}} min behind', {
              count: MONITOR_DEFAULT_LAG_MINUTES,
            })}
          </span>
          <span aria-hidden='true'>·</span>
          <span>
            {t('Refreshes every {{seconds}}s', {
              seconds: MONITOR_AUTO_REFRESH_SECONDS,
            })}
          </span>
        </div>
      </div>

      {summaryQuery.isError && rows.length > 0 && (
        <div
          role='alert'
          className='mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-200/80 bg-amber-50/80 px-3.5 py-2 text-xs text-amber-800 dark:border-amber-800/60 dark:bg-amber-950/40 dark:text-amber-200'
        >
          <span>
            {t(
              'Monitoring results could not be loaded. Showing catalog models with unverified status.'
            )}
          </span>
          <button
            type='button'
            onClick={handleRefresh}
            className='font-semibold underline underline-offset-2'
          >
            {t('Retry')}
          </button>
        </div>
      )}

      {renderBoardBody()}

      <p className='mt-4 text-xs leading-relaxed text-slate-400 dark:text-slate-500'>
        {t(
          'The timeline ends at the latest aggregated data. Gray bars have no request data for that interval. Success rates describe the selected period.'
        )}
      </p>
    </section>
  )
}
