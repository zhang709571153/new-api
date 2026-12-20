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
import { RefreshCw } from 'lucide-react'
import { useId, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Card } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import type { QuotaDataItem } from '@/features/dashboard/types'
import { formatRealYuTokens } from '@/features/workspace/realyu-format'
import { useSystemConfig } from '@/hooks/use-system-config'
import { toIntlLocale } from '@/i18n/languages'
import { formatDC9UsageAmount } from '@/lib/currency'
import { formatNumber } from '@/lib/format'
import { cn } from '@/lib/utils'

type TrendMetric = 'spending' | 'requests' | 'tokens'
type TrendChartMode = 'line' | 'bar'

interface DailyBucket {
  dateKey: string
  shortLabel: string
  costUsd: number
  requests: number
  tokens: number
}

function formatLocalDayKey(timestampMs: number): string {
  const d = new Date(timestampMs)
  const year = d.getFullYear()
  const month = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function formatShortMonthDay(dateKey: string): string {
  const parts = dateKey.split('-')
  return `${parts[1]}/${parts[2]}`
}

function buildSmoothAreaPath(
  points: Array<{ x: number; y: number }>,
  baselineY: number
): { linePath: string; areaPath: string } {
  if (points.length === 0) return { linePath: '', areaPath: '' }
  if (points.length === 1) {
    const p = points[0]
    return {
      linePath: `M ${p.x} ${p.y}`,
      areaPath: `M ${p.x} ${baselineY} L ${p.x} ${p.y} L ${p.x} ${baselineY} Z`,
    }
  }
  let line = `M ${points[0].x.toFixed(2)} ${points[0].y.toFixed(2)}`
  for (let i = 0; i < points.length - 1; i++) {
    const p0 = points[i]
    const p1 = points[i + 1]
    const midX = ((p0.x + p1.x) / 2).toFixed(2)
    line += ` C ${midX} ${p0.y.toFixed(2)}, ${midX} ${p1.y.toFixed(2)}, ${p1.x.toFixed(2)} ${p1.y.toFixed(2)}`
  }
  const first = points[0]
  const last = points.at(-1) ?? first
  const area = `${line} L ${last.x.toFixed(2)} ${baselineY.toFixed(2)} L ${first.x.toFixed(2)} ${baselineY.toFixed(2)} Z`
  return { linePath: line, areaPath: area }
}

export interface WorkspaceUsageTrendCardProps {
  items: QuotaDataItem[]
  rangeDays: 7 | 30
  onRangeDaysChange: (days: 7 | 30) => void
  loading?: boolean
  fetching?: boolean
  onRefresh: () => void
  className?: string
}

export function WorkspaceUsageTrendCard({
  items,
  rangeDays,
  onRangeDaysChange,
  loading = false,
  fetching = false,
  onRefresh,
  className,
}: WorkspaceUsageTrendCardProps) {
  const { t, i18n } = useTranslation()
  const locale = toIntlLocale(i18n.resolvedLanguage || i18n.language)
  const { currency } = useSystemConfig()
  const quotaPerUnit = currency?.quotaPerUnit || 500000
  const gradientId = useId().replaceAll(':', '')

  const [metric, setMetric] = useState<TrendMetric>('spending')
  const [chartMode, setChartMode] = useState<TrendChartMode>('line')
  const [hoveredIndex, setHoveredIndex] = useState<number | null>(null)
  const [todayMidnight] = useState(() => {
    const now = new Date()
    return new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  })

  const buckets = useMemo<DailyBucket[]>(() => {
    const map = new Map<string, DailyBucket>()
    const ordered: DailyBucket[] = []
    for (let offset = rangeDays - 1; offset >= 0; offset--) {
      const ts = todayMidnight - offset * 86400_000
      const dateKey = formatLocalDayKey(ts)
      const bucket: DailyBucket = {
        dateKey,
        shortLabel: formatShortMonthDay(dateKey),
        costUsd: 0,
        requests: 0,
        tokens: 0,
      }
      map.set(dateKey, bucket)
      ordered.push(bucket)
    }

    for (const item of items) {
      if (!item || typeof item.created_at !== 'number') continue
      const dateKey = formatLocalDayKey(item.created_at * 1000)
      const bucket = map.get(dateKey)
      if (!bucket) continue
      bucket.costUsd += Math.max(0, Number(item.quota || 0)) / quotaPerUnit
      bucket.requests += Math.max(0, Number(item.count || 0))
      bucket.tokens += Math.max(0, Number(item.token_used || 0))
    }

    return ordered
  }, [items, quotaPerUnit, rangeDays, todayMidnight])

  const totals = useMemo(
    () =>
      buckets.reduce(
        (acc, b) => ({
          costUsd: acc.costUsd + b.costUsd,
          requests: acc.requests + b.requests,
          tokens: acc.tokens + b.tokens,
        }),
        { costUsd: 0, requests: 0, tokens: 0 }
      ),
    [buckets]
  )

  const getMetricValue = (b: {
    costUsd: number
    requests: number
    tokens: number
  }): number => {
    if (metric === 'spending') {
      // DC9 quota history is already the customer's CNY charge after the
      // storage-scale conversion above. Do not apply the site USD exchange
      // rate a second time when drawing the spending chart.
      return b.costUsd
    }
    if (metric === 'requests') return b.requests
    return b.tokens
  }

  const formatMetricText = (b: {
    costUsd: number
    requests: number
    tokens: number
  }): string => {
    if (metric === 'spending') {
      return formatDC9UsageAmount(b.costUsd, { locale, digitsSmall: 4 })
    }
    if (metric === 'requests') {
      return formatNumber(b.requests, locale)
    }
    return formatRealYuTokens(b.tokens, locale)
  }

  const values = buckets.map(getMetricValue)
  const maxVal = Math.max(...values, 0)
  const niceMax = maxVal <= 0 ? 1 : maxVal * 1.15

  const width = 640
  const height = 200
  const padLeft = 48
  const padRight = 16
  const padTop = 16
  const padBottom = 28
  const plotW = width - padLeft - padRight
  const plotH = height - padTop - padBottom
  const baselineY = padTop + plotH

  const chartPoints = buckets.map((b, index) => {
    const x =
      buckets.length <= 1
        ? padLeft + plotW / 2
        : padLeft + (index / (buckets.length - 1)) * plotW
    const val = values[index] ?? 0
    const ratio = niceMax > 0 ? Math.min(1, Math.max(0, val / niceMax)) : 0
    const y = baselineY - ratio * plotH
    return { x, y, bucket: b, value: val }
  })

  const { linePath, areaPath } = buildSmoothAreaPath(chartPoints, baselineY)
  const startDate = buckets[0]?.dateKey ?? ''
  const endDate = buckets.at(-1)?.dateKey ?? ''

  const tickStep = rangeDays > 10 ? Math.ceil(rangeDays / 6) : 1
  const yTicks = [0, 0.5, 1].map((r) => ({
    ratio: r,
    y: baselineY - r * plotH,
    val: maxVal <= 0 ? 0 : niceMax * r,
  }))

  const formatAxisTick = (val: number): string => {
    if (val === 0) return '0'
    if (metric === 'tokens') return formatRealYuTokens(Math.round(val), locale)
    return new Intl.NumberFormat(locale, {
      notation: val >= 10_000 ? 'compact' : 'standard',
      maximumFractionDigits: val < 10 ? 2 : 0,
    }).format(val)
  }

  return (
    <Card
      className={cn('flex min-w-0 flex-col gap-3 p-4 sm:p-5', className)}
      data-testid='usage-analytics'
    >
      {/* Top header */}
      <div className='flex flex-wrap items-center justify-between gap-2'>
        <h2 className='text-base font-semibold'>{t('Usage trend')}</h2>
        <div className='flex flex-wrap items-center gap-2'>
          <div
            role='group'
            aria-label={t('Time range')}
            className='bg-muted/80 inline-flex rounded-full p-0.5 text-xs'
          >
            {([7, 30] as const).map((days) => {
              const active = rangeDays === days
              return (
                <button
                  key={days}
                  type='button'
                  aria-pressed={active}
                  onClick={() => onRangeDaysChange(days)}
                  className={cn(
                    'rounded-full px-3 py-1 font-medium transition-colors',
                    active
                      ? 'bg-background text-foreground shadow-2xs'
                      : 'text-muted-foreground hover:text-foreground'
                  )}
                >
                  {days === 7 ? t('Last 7 days') : t('Last 30 days')}
                </button>
              )
            })}
          </div>
          <button
            type='button'
            onClick={onRefresh}
            disabled={fetching}
            aria-label={t('Refresh')}
            title={t('Refresh')}
            className='border-border bg-background text-muted-foreground hover:bg-accent hover:text-foreground inline-flex size-8 items-center justify-center rounded-full border transition-colors disabled:opacity-50'
          >
            <RefreshCw className={cn('size-3.5', fetching && 'animate-spin')} />
          </button>
        </div>
      </div>

      {/* Controls row: metrics on left, granularity + chart mode on right */}
      <div className='flex flex-wrap items-center justify-between gap-2'>
        <div
          role='group'
          aria-label={t('Metric')}
          className='bg-muted/80 inline-flex rounded-full p-0.5 text-xs'
        >
          {(
            [
              { key: 'spending', label: t('Actual spending') },
              { key: 'requests', label: t('Requests') },
              { key: 'tokens', label: t('Token usage') },
            ] as const
          ).map((item) => {
            const active = metric === item.key
            return (
              <button
                key={item.key}
                type='button'
                aria-pressed={active}
                onClick={() => setMetric(item.key)}
                className={cn(
                  'rounded-full px-3 py-1 font-medium transition-colors',
                  active
                    ? 'bg-background text-foreground shadow-2xs'
                    : 'text-muted-foreground hover:text-foreground'
                )}
              >
                {item.label}
              </button>
            )
          })}
        </div>

        <div className='flex flex-wrap items-center gap-2'>
          <span className='border-border text-muted-foreground inline-flex items-center rounded-full border px-2.5 py-1 text-xs'>
            {t('By day')}
          </span>
          <div
            role='group'
            aria-label={t('Chart mode')}
            className='bg-muted/80 inline-flex rounded-full p-0.5 text-xs'
          >
            {(
              [
                { key: 'line', label: t('Line') },
                { key: 'bar', label: t('Bar') },
              ] as const
            ).map((item) => {
              const active = chartMode === item.key
              return (
                <button
                  key={item.key}
                  type='button'
                  aria-pressed={active}
                  onClick={() => setChartMode(item.key)}
                  className={cn(
                    'rounded-full px-2.5 py-1 font-medium transition-colors',
                    active
                      ? 'bg-background text-foreground shadow-2xs'
                      : 'text-muted-foreground hover:text-foreground'
                  )}
                >
                  {item.label}
                </button>
              )
            })}
          </div>
        </div>
      </div>

      {/* Chart area */}
      <div className='relative min-h-48 flex-1' data-testid='usage-trend-chart'>
        {loading ? (
          <Skeleton className='h-48 w-full rounded-xl' />
        ) : (
          <div className='relative h-full w-full'>
            {hoveredIndex !== null && chartPoints[hoveredIndex] && (
              <div className='bg-popover text-popover-foreground pointer-events-none absolute top-1 right-2 z-10 rounded-lg border px-2.5 py-1 text-xs shadow-sm'>
                <span className='text-muted-foreground mr-1.5'>
                  {chartPoints[hoveredIndex].bucket.dateKey}
                </span>
                <strong className='font-semibold tabular-nums'>
                  {formatMetricText(chartPoints[hoveredIndex].bucket)}
                </strong>
              </div>
            )}
            <svg
              viewBox={`0 0 ${width} ${height}`}
              className='h-52 w-full overflow-visible'
              role='img'
              aria-label={`${t('Usage trend')} ${startDate} — ${endDate}`}
              onMouseLeave={() => setHoveredIndex(null)}
            >
              <defs>
                <linearGradient
                  id={`trend-area-${gradientId}`}
                  x1='0'
                  y1='0'
                  x2='0'
                  y2='1'
                >
                  <stop offset='0%' stopColor='#168ac7' stopOpacity='0.22' />
                  <stop offset='100%' stopColor='#168ac7' stopOpacity='0.02' />
                </linearGradient>
              </defs>

              {yTicks.map((tick) => (
                <g key={`ytick-${tick.ratio}`}>
                  <line
                    x1={padLeft}
                    x2={width - padRight}
                    y1={tick.y}
                    y2={tick.y}
                    stroke='currentColor'
                    className='text-border/70'
                    strokeWidth='1'
                  />
                  <text
                    x={padLeft - 6}
                    y={tick.y + 3.5}
                    textAnchor='end'
                    className='fill-muted-foreground text-[10px] tabular-nums'
                  >
                    {formatAxisTick(tick.val)}
                  </text>
                </g>
              ))}

              {chartMode === 'line' ? (
                <>
                  {areaPath && (
                    <path
                      d={areaPath}
                      fill={`url(#trend-area-${gradientId})`}
                    />
                  )}
                  {linePath && (
                    <path
                      d={linePath}
                      fill='none'
                      stroke='#168ac7'
                      strokeWidth='2.2'
                      strokeLinecap='round'
                    />
                  )}
                  {chartPoints.map((pt, index) => (
                    <g key={pt.bucket.dateKey}>
                      <circle
                        cx={pt.x}
                        cy={pt.y}
                        r={hoveredIndex === index ? 4.5 : 2.8}
                        fill='#168ac7'
                        className='transition-all'
                      />
                      <rect
                        x={pt.x - plotW / Math.max(2, buckets.length * 2)}
                        y={padTop}
                        width={plotW / Math.max(1, buckets.length)}
                        height={plotH}
                        fill='transparent'
                        onMouseEnter={() => setHoveredIndex(index)}
                      />
                    </g>
                  ))}
                </>
              ) : (
                chartPoints.map((pt, index) => {
                  const barSlot = plotW / Math.max(1, buckets.length)
                  const barW = Math.min(22, Math.max(6, barSlot * 0.56))
                  const barH = Math.max(2, baselineY - pt.y)
                  return (
                    <g
                      key={pt.bucket.dateKey}
                      onMouseEnter={() => setHoveredIndex(index)}
                    >
                      <rect
                        x={pt.x - barW / 2}
                        y={baselineY - barH}
                        width={barW}
                        height={barH}
                        rx='3'
                        fill='#168ac7'
                        fillOpacity={hoveredIndex === index ? '1' : '0.82'}
                      />
                    </g>
                  )
                })
              )}

              {chartPoints.map((pt, index) => {
                if (
                  index % tickStep !== 0 &&
                  index !== chartPoints.length - 1
                ) {
                  return null
                }
                return (
                  <text
                    key={`x-${pt.bucket.dateKey}`}
                    x={pt.x}
                    y={height - 6}
                    textAnchor='middle'
                    className='fill-muted-foreground text-[10px] tabular-nums'
                  >
                    {pt.bucket.shortLabel}
                  </text>
                )
              })}
            </svg>
          </div>
        )}
      </div>

      {/* Bottom range total + collapsible data table */}
      <div
        className='text-muted-foreground flex flex-wrap items-center justify-between gap-2 text-xs'
        data-testid='trend-total'
      >
        <span>
          {startDate} — {endDate} · {t('Total')}{' '}
          <strong className='text-foreground font-semibold tabular-nums'>
            {formatMetricText(totals)}
          </strong>
        </span>
      </div>

      <details className='text-xs'>
        <summary className='text-muted-foreground hover:text-foreground cursor-pointer select-none'>
          {t('View data')}
        </summary>
        <div className='mt-2 max-h-48 overflow-auto'>
          <table className='w-full text-left tabular-nums'>
            <thead className='text-muted-foreground'>
              <tr>
                <th className='py-1.5 font-normal'>{t('Date')}</th>
                <th className='py-1.5 text-right font-normal'>
                  {t('Requests')}
                </th>
                <th className='py-1.5 text-right font-normal'>
                  {t('Token usage')}
                </th>
                <th className='py-1.5 text-right font-normal'>
                  {t('Actual spending')}
                </th>
              </tr>
            </thead>
            <tbody>
              {buckets.map((b) => (
                <tr key={b.dateKey} className='border-border/60 border-t'>
                  <td className='py-1.5'>{b.dateKey}</td>
                  <td className='py-1.5 text-right'>
                    {formatNumber(b.requests, locale)}
                  </td>
                  <td className='py-1.5 text-right'>
                    {formatNumber(b.tokens, locale)}
                  </td>
                  <td className='py-1.5 text-right'>
                    {formatDC9UsageAmount(b.costUsd, {
                      locale,
                      digitsSmall: 4,
                    })}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </Card>
  )
}
