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
  useCallback,
  useEffect,
  useId,
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent,
  type MouseEvent,
  type FocusEvent,
} from 'react'
import { createPortal } from 'react-dom'
import { useTranslation } from 'react-i18next'

import { toIntlLocale } from '@/i18n/languages'
import { formatNumber } from '@/lib/format'
import { cn } from '@/lib/utils'

import { formatBucketTimestamp } from '../lib/model-family'
import type { MonitorHealthState, MonitorTickPoint } from '../types'

interface AvailabilityTickBarProps {
  modelName: string
  ticks: readonly MonitorTickPoint[]
}

const TICK_BAR_COLOR_CLASSES: Record<MonitorHealthState, string> = {
  healthy: 'bg-emerald-500',
  warning: 'bg-amber-400',
  critical: 'bg-rose-500',
  unknown: 'bg-slate-200/90 dark:bg-slate-800',
}

const TOOLTIP_STATUS_TEXT_CLASSES: Record<MonitorHealthState, string> = {
  healthy: 'text-emerald-600 dark:text-emerald-400',
  warning: 'text-amber-600 dark:text-amber-400',
  critical: 'text-rose-600 dark:text-rose-400',
  unknown: 'text-slate-500 dark:text-slate-400',
}

const TOOLTIP_SYMBOLS: Record<MonitorHealthState, string> = {
  healthy: '✓',
  warning: '!',
  critical: '×',
  unknown: '—',
}

export function AvailabilityTickBar({
  modelName,
  ticks,
}: AvailabilityTickBarProps) {
  const { t, i18n } = useTranslation()
  const locale = toIntlLocale(i18n.resolvedLanguage || i18n.language)
  const rawId = useId().replaceAll(':', '')
  const tooltipId = `availability-tooltip-${rawId}`

  const containerRef = useRef<HTMLDivElement>(null)
  const tooltipRef = useRef<HTMLDivElement>(null)
  const anchorRectRef = useRef<DOMRect | null>(null)

  const [activeIndex, setActiveIndex] = useState<number | null>(null)
  const [focusIndex, setFocusIndex] = useState(0)
  const [position, setPosition] = useState({ top: 0, left: 0 })

  const activeTick =
    activeIndex != null && activeIndex >= 0 && activeIndex < ticks.length
      ? ticks[activeIndex]
      : undefined

  const hide = useCallback(() => {
    setActiveIndex(null)
    anchorRectRef.current = null
  }, [])

  const showAt = useCallback((index: number, target: HTMLElement) => {
    anchorRectRef.current = target.getBoundingClientRect()
    setActiveIndex(index)
    setFocusIndex(index)
  }, [])

  useLayoutEffect(() => {
    if (
      activeIndex == null ||
      !anchorRectRef.current ||
      !tooltipRef.current ||
      typeof window === 'undefined'
    ) {
      return
    }
    const rect = anchorRectRef.current
    const box = tooltipRef.current.getBoundingClientRect()
    const width = box.width || 240
    const height = box.height || 110
    const left = Math.max(
      8,
      Math.min(
        rect.left + rect.width / 2 - width / 2,
        window.innerWidth - width - 8
      )
    )
    const top = Math.max(
      8,
      rect.top >= height + 12
        ? rect.top - height - 8
        : Math.min(rect.bottom + 8, window.innerHeight - height - 8)
    )
    setPosition({ top, left })
  }, [activeIndex, ticks])

  useEffect(() => {
    if (activeIndex == null || typeof window === 'undefined') return
    const handleScrollOrResize = () => hide()
    window.addEventListener('scroll', handleScrollOrResize, {
      capture: true,
      passive: true,
    })
    window.addEventListener('resize', handleScrollOrResize)
    return () => {
      window.removeEventListener('scroll', handleScrollOrResize, true)
      window.removeEventListener('resize', handleScrollOrResize)
    }
  }, [activeIndex, hide])

  const statusText = (tick: MonitorTickPoint): string => {
    if (!tick.hasObservedTraffic || tick.state === 'unknown') {
      return t('No request data')
    }
    if (tick.state === 'healthy') return t('Normal')
    if (tick.state === 'warning') return t('Some failures')
    return t('Failing')
  }

  const handleKeyDown = (
    event: KeyboardEvent<HTMLButtonElement>,
    index: number
  ) => {
    if (event.key === 'Escape') {
      hide()
      event.preventDefault()
      return
    }
    let next: number | null = null
    if (event.key === 'ArrowRight') {
      next = Math.min(index + 1, ticks.length - 1)
    } else if (event.key === 'ArrowLeft') {
      next = Math.max(index - 1, 0)
    } else if (event.key === 'Home') {
      next = 0
    } else if (event.key === 'End') {
      next = ticks.length - 1
    }
    if (next == null) return
    event.preventDefault()
    const buttons =
      containerRef.current?.querySelectorAll<HTMLButtonElement>('button')
    buttons?.[next]?.focus()
  }

  const handleBlurGroup = (event: FocusEvent<HTMLDivElement>) => {
    if (
      !(event.relatedTarget instanceof Node) ||
      !event.currentTarget.contains(event.relatedTarget)
    ) {
      hide()
    }
  }

  const formatRate = (rate: number | null): string => {
    if (rate == null || !Number.isFinite(rate)) return '—'
    return `${rate.toFixed(1)}%`
  }

  const formatCallCount = (tick: MonitorTickPoint): string => {
    if (!tick.hasObservedTraffic) return '0'
    if (tick.requestCount != null) {
      return formatNumber(tick.requestCount, locale)
    }
    return t('Recorded')
  }

  return (
    <div
      ref={containerRef}
      role='group'
      aria-label={t('Historical availability timeline for {{model}}', {
        model: modelName,
      })}
      data-testid='model-history'
      onMouseLeave={hide}
      onBlur={handleBlurGroup}
      className='flex h-5 gap-[2px]'
    >
      {ticks.map((tick, index) => (
        <button
          key={tick.startSec}
          type='button'
          data-health={tick.state}
          tabIndex={index === focusIndex ? 0 : -1}
          aria-label={`${formatBucketTimestamp(tick.startSec, locale)} · ${statusText(tick)}`}
          aria-describedby={activeIndex === index ? tooltipId : undefined}
          onMouseEnter={(e: MouseEvent<HTMLButtonElement>) =>
            showAt(index, e.currentTarget)
          }
          onFocus={(e: FocusEvent<HTMLButtonElement>) =>
            showAt(index, e.currentTarget)
          }
          onClick={(e: MouseEvent<HTMLButtonElement>) => {
            e.stopPropagation()
            showAt(index, e.currentTarget)
          }}
          onKeyDown={(e) => handleKeyDown(e, index)}
          className={cn(
            'h-full min-w-0 flex-1 rounded-[2px] transition-[filter] hover:brightness-110 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500',
            TICK_BAR_COLOR_CLASSES[tick.state]
          )}
        />
      ))}

      {activeTick &&
        typeof document !== 'undefined' &&
        createPortal(
          <div
            id={tooltipId}
            ref={tooltipRef}
            role='tooltip'
            data-testid='availability-tooltip'
            style={{ top: `${position.top}px`, left: `${position.left}px` }}
            className='pointer-events-none fixed z-[99999] w-64 max-w-[calc(100vw-16px)] rounded-xl border border-slate-200/90 bg-white px-3.5 py-3 text-xs shadow-lg dark:border-slate-700 dark:bg-slate-900'
          >
            <p className='text-slate-500 tabular-nums dark:text-slate-400'>
              {formatBucketTimestamp(activeTick.startSec, locale)} –{' '}
              {formatBucketTimestamp(activeTick.endSec, locale)}
            </p>
            <p
              className={cn(
                'mt-1.5 flex items-center gap-1.5 text-sm font-semibold',
                TOOLTIP_STATUS_TEXT_CLASSES[activeTick.state]
              )}
            >
              <span aria-hidden='true'>
                {TOOLTIP_SYMBOLS[activeTick.state]}
              </span>
              <span>{statusText(activeTick)}</span>
            </p>
            <div className='mt-2 space-y-1 text-slate-500 dark:text-slate-400'>
              <p className='flex justify-between gap-3'>
                <span>{t('Call count')}</span>
                <span className='font-mono font-medium text-slate-700 tabular-nums dark:text-slate-200'>
                  {formatCallCount(activeTick)}
                </span>
              </p>
              <p className='flex justify-between gap-3'>
                <span>{t('Request success rate')}</span>
                <span className='font-mono font-medium text-slate-700 tabular-nums dark:text-slate-200'>
                  {activeTick.hasObservedTraffic
                    ? formatRate(activeTick.successRate)
                    : '—'}
                </span>
              </p>
              {activeTick.hasObservedTraffic &&
                (activeTick.avgTtftMs != null ||
                  activeTick.avgLatencyMs != null) && (
                  <p className='flex justify-between gap-3'>
                    <span>
                      {activeTick.avgTtftMs != null
                        ? t('Average first reply')
                        : t('Response time')}
                    </span>
                    <span className='font-mono font-medium text-slate-700 tabular-nums dark:text-slate-200'>
                      {`${formatNumber(
                        activeTick.avgTtftMs ?? activeTick.avgLatencyMs ?? 0,
                        locale
                      )} ms`}
                    </span>
                  </p>
                )}
            </div>
          </div>,
          document.body
        )}
    </div>
  )
}
