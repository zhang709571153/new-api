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
import { X } from 'lucide-react'
import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'

import { ModelBrandIcon } from '@/components/realyu-brand-icons'
import { Button } from '@/components/ui/button'
import { getPerfMetrics } from '@/features/performance-metrics/api'
import {
  formatLatency,
  formatThroughput,
  formatUptimePct,
} from '@/features/performance-metrics/lib/format'
import { toIntlLocale } from '@/i18n/languages'
import { cn } from '@/lib/utils'

import { MONITOR_STATUS_LABELS } from '../constants'
import {
  formatBucketTimestamp,
  healthStateFromSuccessRate,
  mergePerformanceSeries,
} from '../lib/model-family'
import type {
  MonitorBoardRow,
  MonitorHealthState,
  MonitorSeriesPoint,
} from '../types'

interface ModelAvailabilityDetailProps {
  detailId: string
  row: MonitorBoardRow
  queryHours: number
  onClose: () => void
}

const BADGE_CLASSES: Record<MonitorHealthState, string> = {
  healthy:
    'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/50 dark:text-emerald-300',
  warning:
    'bg-amber-50 text-amber-700 dark:bg-amber-950/50 dark:text-amber-300',
  critical: 'bg-rose-50 text-rose-700 dark:bg-rose-950/50 dark:text-rose-300',
  unknown:
    'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400',
}

const DOT_CLASSES: Record<MonitorHealthState, string> = {
  healthy: 'bg-emerald-500',
  warning: 'bg-amber-400',
  critical: 'bg-rose-500',
  unknown: 'bg-slate-300 dark:bg-slate-600',
}

export function ModelAvailabilityDetail({
  detailId,
  row,
  queryHours,
  onClose,
}: ModelAvailabilityDetailProps) {
  const { t, i18n } = useTranslation()
  const locale = toIntlLocale(i18n.resolvedLanguage || i18n.language)

  const detailQuery = useQuery({
    queryKey: [
      'monitor-perf-metrics-detail',
      row.key,
      row.sourceModels,
      queryHours,
    ],
    queryFn: async () => {
      const results = await Promise.all(
        row.sourceModels.map(async (modelName) => {
          try {
            const response = await getPerfMetrics(modelName, queryHours)
            if (!response || !response.success || !response.data) return null
            // Privacy invariant: strictly read model-level summary and series only; never access response.data.groups
            return {
              summary: response.data.summary ?? null,
              series: (response.data.series ?? []) as MonitorSeriesPoint[],
            }
          } catch {
            return null
          }
        })
      )
      return results.filter(
        (
          item
        ): item is {
          summary: {
            avg_latency_ms: number
            success_rate: number
            avg_tps: number
          } | null
          series: MonitorSeriesPoint[]
        } => item !== null
      )
    },
    staleTime: 30 * 1000,
    retry: false,
    meta: { errorToast: false },
  })

  const mergedSeries = useMemo(() => {
    const fetched = mergePerformanceSeries(
      (detailQuery.data ?? []).map((item) => item.series)
    )
    return fetched.length > 0 ? fetched : row.series
  }, [detailQuery.data, row.series])

  const singleSummary =
    detailQuery.data?.length === 1 ? detailQuery.data[0]?.summary : null
  const displaySuccessRate = singleSummary?.success_rate ?? row.successRate
  const displayLatencyMs = singleSummary?.avg_latency_ms ?? row.avgLatencyMs
  const displayTps = singleSummary?.avg_tps ?? row.avgTps
  const displayState = healthStateFromSuccessRate(displaySuccessRate)

  const renderTimelineTable = () => {
    if (detailQuery.isPending && mergedSeries.length === 0) {
      return (
        <p className='py-6 text-center text-xs text-slate-500 dark:text-slate-400'>
          {t('Loading model timeline...')}
        </p>
      )
    }
    if (mergedSeries.length === 0) {
      return (
        <p className='mt-3 text-xs text-slate-500 dark:text-slate-400'>
          {t(
            'No completed requests were sampled for this model in the selected window.'
          )}
        </p>
      )
    }
    return (
      <div className='mt-3 max-h-56 overflow-auto rounded-xl border border-slate-200/80 bg-white dark:border-slate-800 dark:bg-slate-950/60'>
        <table className='w-full text-left text-xs tabular-nums'>
          <thead className='border-b border-slate-100 bg-slate-50/80 text-slate-500 dark:border-slate-800 dark:bg-slate-900/60 dark:text-slate-400'>
            <tr>
              <th scope='col' className='px-3 py-2 font-medium'>
                {t('Period')}
              </th>
              <th scope='col' className='px-3 py-2 text-right font-medium'>
                {t('Request success rate')}
              </th>
              <th scope='col' className='px-3 py-2 text-right font-medium'>
                {t('Average TTFT')}
              </th>
              <th scope='col' className='px-3 py-2 text-right font-medium'>
                {t('Average latency')}
              </th>
              <th
                scope='col'
                className='hidden px-3 py-2 text-right font-medium sm:table-cell'
              >
                {t('Throughput')}
              </th>
            </tr>
          </thead>
          <tbody>
            {mergedSeries.map((point) => {
              const pointState = healthStateFromSuccessRate(point.success_rate)
              return (
                <tr
                  key={point.ts}
                  className='border-t border-slate-100 first:border-t-0 dark:border-slate-800/80'
                >
                  <td className='px-3 py-2 font-mono whitespace-nowrap text-slate-600 dark:text-slate-300'>
                    {formatBucketTimestamp(point.ts, locale)}
                  </td>
                  <td className='px-3 py-2 text-right font-mono font-semibold'>
                    <span className='inline-flex items-center justify-end gap-1.5'>
                      <span
                        aria-hidden='true'
                        className={cn(
                          'size-1.5 rounded-full',
                          DOT_CLASSES[pointState]
                        )}
                      />
                      <span>{formatUptimePct(point.success_rate)}</span>
                    </span>
                  </td>
                  <td className='px-3 py-2 text-right font-mono text-slate-600 dark:text-slate-300'>
                    {formatLatency(point.avg_ttft_ms ?? 0)}
                  </td>
                  <td className='px-3 py-2 text-right font-mono text-slate-600 dark:text-slate-300'>
                    {formatLatency(point.avg_latency_ms ?? 0)}
                  </td>
                  <td className='hidden px-3 py-2 text-right font-mono text-slate-600 sm:table-cell dark:text-slate-300'>
                    {formatThroughput(point.avg_tps ?? 0)}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    )
  }

  return (
    <section
      id={detailId}
      aria-label={t('{{model}} timeline details', { model: row.modelName })}
      data-testid='availability-detail'
      className='mt-3 min-w-0 rounded-2xl border border-slate-200/90 bg-slate-50/70 p-4 dark:border-slate-800 dark:bg-slate-900/70'
    >
      <div className='flex flex-wrap items-center justify-between gap-3'>
        <div className='flex min-w-0 flex-wrap items-center gap-2.5'>
          <ModelBrandIcon model={row.modelName} size={20} />
          <h3 className='font-mono text-sm font-semibold break-all text-slate-900 dark:text-slate-100'>
            {row.modelName}
          </h3>
          <span
            className={cn(
              'inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium',
              BADGE_CLASSES[displayState]
            )}
          >
            {displayState === 'unknown'
              ? t('No status')
              : t(MONITOR_STATUS_LABELS[displayState])}
          </span>
          <dl className='flex flex-wrap items-center gap-x-4 gap-y-1 pl-1 text-xs'>
            <div className='flex items-baseline gap-1.5'>
              <dt className='text-slate-500 dark:text-slate-400'>
                {t('Request success rate')}
              </dt>
              <dd className='font-mono font-semibold text-slate-800 tabular-nums dark:text-slate-100'>
                {displaySuccessRate != null
                  ? formatUptimePct(displaySuccessRate)
                  : '—'}
              </dd>
            </div>
            {displayLatencyMs != null && displayLatencyMs > 0 && (
              <div className='flex items-baseline gap-1.5'>
                <dt className='text-slate-500 dark:text-slate-400'>
                  {t('Average latency')}
                </dt>
                <dd className='font-mono font-semibold text-slate-800 tabular-nums dark:text-slate-100'>
                  {formatLatency(displayLatencyMs)}
                </dd>
              </div>
            )}
            {displayTps != null && displayTps > 0 && (
              <div className='flex items-baseline gap-1.5'>
                <dt className='text-slate-500 dark:text-slate-400'>
                  {t('Throughput')}
                </dt>
                <dd className='font-mono font-semibold text-slate-800 tabular-nums dark:text-slate-100'>
                  {formatThroughput(displayTps)}
                </dd>
              </div>
            )}
          </dl>
        </div>

        <Button
          variant='ghost'
          size='sm'
          onClick={onClose}
          className='h-7 gap-1 px-2.5 text-xs text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
        >
          <X className='size-3.5' aria-hidden='true' />
          <span>{t('Close details')}</span>
        </Button>
      </div>

      {renderTimelineTable()}
    </section>
  )
}
