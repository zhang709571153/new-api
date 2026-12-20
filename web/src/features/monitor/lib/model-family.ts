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
import type { PerfModelSummary } from '@/features/performance-metrics/types'
import type { PricingModel } from '@/features/pricing/types'
import { isVideoModelName, resolveModelVendor } from '@/lib/realyu-brand'

import { MONITOR_WINDOW_BY_KEY } from '../constants'
import type {
  MonitorBoardRow,
  MonitorConcreteBrand,
  MonitorHealthState,
  MonitorSeriesPoint,
  MonitorTickPoint,
  MonitorWindowKey,
} from '../types'

export const GEMINI_CORE_FAMILIES = [
  'gemini-4-carbon',
  'gemini-4-neon',
  'gemini-4-hydrogen',
] as const

const GEMINI_EFFORT_SUFFIXES = new Set([
  'low',
  'medium',
  'high',
  'max',
  'xhigh',
  'minimal',
])

const MODEL_PRESENTATION_ORDER = [
  'gpt-6.3-astra',
  'gpt-6.3-sol',
  'gpt-6.2-astra',
  'gpt-6.2-sol',
  'gpt-6-astra',
  'gpt-6.1-sol',
  'gpt-6.1-terra',
  'gpt-6-luna',
  'gpt-6-sol',
  'gpt-5.6-sol',
  'gpt-5.6-terra',
  'gpt-5.6-luna',
  'gpt-image-2.6-sunburst',
  'gpt-image-2.6-flare',
  'gpt-image-2.5-sunburst',
  'gpt-image-2.5-flare',
  'gpt-image-2',
  'gpt-image-1.5',
] as const

const CLAUDE_FAMILY_ORDER = ['fable', 'opus', 'sonnet', 'haiku'] as const

const GEMINI_MODEL_ORDER = [
  'gemini-4-carbon',
  'gemini-4-neon',
  'gemini-4-hydrogen',
  'gemini-nano-banana-3',
  'gemini-3-pro-image',
  'gemini-3.1-flash-image',
  'gemini-nano-banana-2.1',
] as const

const VIDEO_MODEL_ORDER = [
  'seedance-2.5-flash',
  'seedance-2.5',
  'seedance-2.0',
  'seedance-2.0-fast',
  'seedance-2.0-mini',
  'seedream-5.5',
  'happywan',
  'happywan-prime',
  'wan3.0-video',
  'wan3.0-video-prime',
  'minimax-h3',
  'kling-v4.0',
  'pixverse-v7',
  'midjourney-v9',
  'suno',
  'grok-imagine-video-1.5',
  'magi-2',
] as const

const HIDDEN_AVAILABILITY_MODEL_PATTERN =
  /^(?:yue2(?:-|$)|tele(?:-|$)|whisper(?:-|$)|gpt-5\.6-sol(?:-|$)|claude-(?:haiku-4-5(?:-20251001)?|fable-5-1)(?:-|$)|(?:gemini-)?nano-banana-2\.1(?:-|$))/i

function normalizeModelSegment(modelName: string): string {
  return modelName.trim().toLowerCase().split('/').at(-1) ?? ''
}

export function isRetiredCatalogModel(modelName: string): boolean {
  return /^(?:openai\/)?gpt[-_]5\.5(?:$|[-_])/.test(
    modelName.trim().toLowerCase()
  )
}

export function isHiddenFromAvailability(modelName: string): boolean {
  return HIDDEN_AVAILABILITY_MODEL_PATTERN.test(
    normalizeModelSegment(modelName)
  )
}

export function geminiCoreFamily(modelName: string): string | undefined {
  const normalized = normalizeModelSegment(modelName)
  for (const family of GEMINI_CORE_FAMILIES) {
    if (normalized === family) {
      return family
    }
    const prefix = `${family}-`
    if (normalized.startsWith(prefix)) {
      const suffix = normalized.slice(prefix.length)
      if (GEMINI_EFFORT_SUFFIXES.has(suffix)) {
        return family
      }
    }
  }
  return undefined
}

export function classifyMonitorBrand(
  modelName: string,
  explicitProvider?: string
): MonitorConcreteBrand {
  const normalized = normalizeModelSegment(modelName)
  if (!normalized) return 'other'
  if (geminiCoreFamily(normalized)) return 'gemini'
  if (isVideoModelName(normalized)) return 'video'
  const vendor = resolveModelVendor(normalized, explicitProvider)
  if (vendor === 'openai') return 'openai'
  if (vendor === 'anthropic') return 'anthropic'
  if (vendor === 'gemini') return 'gemini'
  if (vendor === 'deepseek') return 'deepseek'
  return 'other'
}

function modelSortRank(modelName: string): number {
  const normalized = normalizeModelSegment(modelName)
  const exactIndex = MODEL_PRESENTATION_ORDER.indexOf(
    normalized as (typeof MODEL_PRESENTATION_ORDER)[number]
  )
  if (exactIndex !== -1) return exactIndex

  const [brand, ...parts] = normalized.split('-')
  const claudeBase = MODEL_PRESENTATION_ORDER.length
  if (brand === 'claude') {
    const familyIdx = CLAUDE_FAMILY_ORDER.findIndex((family) =>
      parts.includes(family)
    )
    if (familyIdx !== -1) return claudeBase + familyIdx
    return claudeBase + CLAUDE_FAMILY_ORDER.length
  }

  const geminiBase = claudeBase + CLAUDE_FAMILY_ORDER.length + 1
  const geminiIdx = GEMINI_MODEL_ORDER.indexOf(
    normalized as (typeof GEMINI_MODEL_ORDER)[number]
  )
  if (geminiIdx !== -1) return geminiBase + geminiIdx
  if (normalized.startsWith('gemini-') || normalized.startsWith('imagen-')) {
    return geminiBase + GEMINI_MODEL_ORDER.length
  }

  const deepseekBase = geminiBase + GEMINI_MODEL_ORDER.length + 1
  if (normalized.startsWith('deepseek')) {
    return deepseekBase
  }

  const videoBase = deepseekBase + 1
  const videoIdx = VIDEO_MODEL_ORDER.indexOf(
    normalized as (typeof VIDEO_MODEL_ORDER)[number]
  )
  if (videoIdx !== -1) return videoBase + videoIdx
  if (isVideoModelName(normalized)) {
    return videoBase + VIDEO_MODEL_ORDER.length
  }

  if (resolveModelVendor(normalized) === 'openai') {
    return claudeBase - 0.5
  }

  return videoBase + VIDEO_MODEL_ORDER.length + 1
}

export function compareMonitorModelNames(left: string, right: string): number {
  return (
    modelSortRank(left) - modelSortRank(right) ||
    left.localeCompare(right, undefined, { numeric: true })
  )
}

export function healthStateFromSuccessRate(
  rate: number | null | undefined
): MonitorHealthState {
  if (rate == null || !Number.isFinite(rate)) return 'unknown'
  if (rate >= 95) return 'healthy'
  if (rate >= 60) return 'warning'
  return 'critical'
}

type WeightedBucketAccumulator = {
  explicitRequests: number
  explicitFailures: number
  hasExplicitCounts: boolean
  weightedSuccessSum: number
  weightSum: number
  ttftWeightedSum: number
  ttftWeight: number
  latencyWeightedSum: number
  latencyWeight: number
  tpsWeightedSum: number
  tpsWeight: number
}

function createEmptyAccumulator(): WeightedBucketAccumulator {
  return {
    explicitRequests: 0,
    explicitFailures: 0,
    hasExplicitCounts: false,
    weightedSuccessSum: 0,
    weightSum: 0,
    ttftWeightedSum: 0,
    ttftWeight: 0,
    latencyWeightedSum: 0,
    latencyWeight: 0,
    tpsWeightedSum: 0,
    tpsWeight: 0,
  }
}

function resolvePointCounts(point: {
  success_rate: number
  request_count?: number
  success_count?: number
  failure_count?: number
}): { requests: number | null; failures: number | null; weight: number } {
  const rate = Math.min(100, Math.max(0, point.success_rate))
  if (
    typeof point.request_count === 'number' &&
    Number.isFinite(point.request_count) &&
    point.request_count > 0
  ) {
    const req = Math.round(point.request_count)
    let fail: number
    if (
      typeof point.failure_count === 'number' &&
      Number.isFinite(point.failure_count) &&
      point.failure_count >= 0
    ) {
      fail = Math.min(req, Math.round(point.failure_count))
    } else if (
      typeof point.success_count === 'number' &&
      Number.isFinite(point.success_count) &&
      point.success_count >= 0
    ) {
      fail = Math.max(0, req - Math.min(req, Math.round(point.success_count)))
    } else {
      const ok = Math.round((req * rate) / 100)
      fail = Math.max(0, req - ok)
    }
    return { requests: req, failures: fail, weight: req }
  }
  return { requests: null, failures: null, weight: 1 }
}

function accumulatePoint(
  acc: WeightedBucketAccumulator,
  point: MonitorSeriesPoint
) {
  if (!Number.isFinite(point.success_rate)) return
  const clampedRate = Math.min(100, Math.max(0, point.success_rate))
  const { requests, failures, weight } = resolvePointCounts(point)
  if (requests != null && failures != null) {
    acc.hasExplicitCounts = true
    acc.explicitRequests += requests
    acc.explicitFailures += failures
    acc.weightedSuccessSum += ((requests - failures) / requests) * 100 * requests
    acc.weightSum += requests
  } else {
    acc.weightedSuccessSum += clampedRate * weight
    acc.weightSum += weight
  }

  if (
    typeof point.avg_ttft_ms === 'number' &&
    Number.isFinite(point.avg_ttft_ms) &&
    point.avg_ttft_ms > 0
  ) {
    acc.ttftWeightedSum += point.avg_ttft_ms * weight
    acc.ttftWeight += weight
  }
  if (
    typeof point.avg_latency_ms === 'number' &&
    Number.isFinite(point.avg_latency_ms) &&
    point.avg_latency_ms > 0
  ) {
    acc.latencyWeightedSum += point.avg_latency_ms * weight
    acc.latencyWeight += weight
  }
  if (
    typeof point.avg_tps === 'number' &&
    Number.isFinite(point.avg_tps) &&
    point.avg_tps > 0
  ) {
    acc.tpsWeightedSum += point.avg_tps * weight
    acc.tpsWeight += weight
  }
}

function finalizeAccumulator(acc: WeightedBucketAccumulator): {
  successRate: number | null
  requestCount: number | null
  failureCount: number | null
  avgTtftMs: number | null
  avgLatencyMs: number | null
  avgTps: number | null
} {
  if (acc.weightSum <= 0) {
    return {
      successRate: null,
      requestCount: 0,
      failureCount: 0,
      avgTtftMs: null,
      avgLatencyMs: null,
      avgTps: null,
    }
  }
  const rawRate =
    acc.hasExplicitCounts && acc.explicitRequests > 0
      ? ((acc.explicitRequests - acc.explicitFailures) / acc.explicitRequests) *
        100
      : acc.weightedSuccessSum / acc.weightSum
  const successRate = Math.round(rawRate * 100) / 100

  return {
    successRate,
    requestCount: acc.hasExplicitCounts ? acc.explicitRequests : null,
    failureCount: acc.hasExplicitCounts ? acc.explicitFailures : null,
    avgTtftMs:
      acc.ttftWeight > 0
        ? Math.round(acc.ttftWeightedSum / acc.ttftWeight)
        : null,
    avgLatencyMs:
      acc.latencyWeight > 0
        ? Math.round(acc.latencyWeightedSum / acc.latencyWeight)
        : null,
    avgTps:
      acc.tpsWeight > 0
        ? Math.round((acc.tpsWeightedSum / acc.tpsWeight) * 100) / 100
        : null,
  }
}

export function mergePerformanceSeries(
  seriesList: readonly (readonly MonitorSeriesPoint[])[]
): MonitorSeriesPoint[] {
  const nonEmpty = seriesList.filter((series) => series.length > 0)
  if (nonEmpty.length === 0) return []

  const byTs = new Map<number, WeightedBucketAccumulator>()
  for (const series of nonEmpty) {
    for (const point of series) {
      if (
        !Number.isFinite(point.ts) ||
        point.ts <= 0 ||
        !Number.isFinite(point.success_rate)
      ) {
        continue
      }
      let acc = byTs.get(point.ts)
      if (!acc) {
        acc = createEmptyAccumulator()
        byTs.set(point.ts, acc)
      }
      accumulatePoint(acc, point)
    }
  }

  return [...byTs.entries()]
    .sort((left, right) => left[0] - right[0])
    .flatMap(([ts, acc]) => {
      const fin = finalizeAccumulator(acc)
      if (fin.successRate == null) return []
      return [
        {
          ts,
          success_rate: fin.successRate,
          ...(fin.avgTtftMs != null ? { avg_ttft_ms: fin.avgTtftMs } : {}),
          ...(fin.avgLatencyMs != null
            ? { avg_latency_ms: fin.avgLatencyMs }
            : {}),
          ...(fin.avgTps != null ? { avg_tps: fin.avgTps } : {}),
          ...(fin.requestCount != null
            ? { request_count: fin.requestCount }
            : {}),
          ...(fin.failureCount != null
            ? { failure_count: fin.failureCount }
            : {}),
        },
      ]
    })
}

export function computeWindowBounds(
  windowKey: MonitorWindowKey,
  referenceEndSec: number
): { startSec: number; endSec: number; barCount: number; barSeconds: number } {
  const spec = MONITOR_WINDOW_BY_KEY[windowKey]
  const safeEnd =
    Number.isFinite(referenceEndSec) && referenceEndSec > 0
      ? Math.floor(referenceEndSec)
      : Math.floor(Date.now() / 1000)
  const alignedEnd = Math.ceil(safeEnd / spec.barSeconds) * spec.barSeconds
  const startSec = alignedEnd - spec.barCount * spec.barSeconds
  return {
    startSec,
    endSec: safeEnd,
    barCount: spec.barCount,
    barSeconds: spec.barSeconds,
  }
}

export function buildTimelineTicks(
  series: readonly MonitorSeriesPoint[],
  windowKey: MonitorWindowKey,
  referenceEndSec: number
): MonitorTickPoint[] {
  const { startSec, endSec, barCount, barSeconds } = computeWindowBounds(
    windowKey,
    referenceEndSec
  )
  const accumulators = Array.from({ length: barCount }, () =>
    createEmptyAccumulator()
  )

  for (const point of series) {
    if (
      !Number.isFinite(point.ts) ||
      point.ts < startSec ||
      point.ts > endSec ||
      !Number.isFinite(point.success_rate)
    ) {
      continue
    }
    const rawIdx = Math.floor((point.ts - startSec) / barSeconds)
    const idx = Math.min(barCount - 1, Math.max(0, rawIdx))
    const acc = accumulators[idx]
    if (acc) {
      accumulatePoint(acc, point)
    }
  }

  return accumulators.map((acc, index) => {
    const bucketStart = startSec + index * barSeconds
    const bucketEnd = Math.min(endSec, bucketStart + barSeconds)
    const hasObservedTraffic = acc.weightSum > 0
    if (!hasObservedTraffic) {
      return {
        index,
        startSec: bucketStart,
        endSec: Math.max(bucketStart + 1, bucketEnd),
        state: 'unknown',
        successRate: null,
        requestCount: 0,
        failureCount: 0,
        hasObservedTraffic: false,
        avgTtftMs: null,
        avgLatencyMs: null,
        avgTps: null,
      }
    }
    const fin = finalizeAccumulator(acc)
    return {
      index,
      startSec: bucketStart,
      endSec: Math.max(bucketStart + 1, bucketEnd),
      state: healthStateFromSuccessRate(fin.successRate),
      successRate: fin.successRate,
      requestCount: fin.requestCount,
      failureCount: fin.failureCount,
      hasObservedTraffic: true,
      avgTtftMs: fin.avgTtftMs,
      avgLatencyMs: fin.avgLatencyMs,
      avgTps: fin.avgTps,
    }
  })
}

export interface MergeMonitorCatalogOptions {
  catalogModels?: readonly (PricingModel | string)[]
  perfModels?: readonly (PerfModelSummary & {
    failure_count?: number
    success_count?: number
  })[]
  fallbackSeriesMap?: Record<string, readonly MonitorSeriesPoint[]>
  detailSeriesMap?: Record<string, readonly MonitorSeriesPoint[]>
  windowKey?: MonitorWindowKey
  referenceEndSec?: number
}

export function mergeCatalogAndPerfMetrics(
  options: MergeMonitorCatalogOptions
): MonitorBoardRow[] {
  const windowKey = options.windowKey ?? '90m'
  const referenceEndSec =
    options.referenceEndSec && options.referenceEndSec > 0
      ? options.referenceEndSec
      : Math.floor(Date.now() / 1000)

  type EntryGroup = {
    key: string
    displayName: string
    explicitProvider?: string
    sourceSet: Set<string>
    perfItems: Array<
      PerfModelSummary & { failure_count?: number; success_count?: number }
    >
    seriesList: MonitorSeriesPoint[][]
  }

  const groups = new Map<string, EntryGroup>()

  const ensureGroup = (rawModelName: string, explicitProvider?: string) => {
    const trimmed = rawModelName.trim()
    if (!trimmed || trimmed === '__other__') return null
    const geminiFamily = geminiCoreFamily(trimmed)
    const displayName = geminiFamily ?? trimmed
    const key = geminiFamily ? `gemini:${geminiFamily}` : trimmed.toLowerCase()
    let group = groups.get(key)
    if (!group) {
      group = {
        key,
        displayName,
        explicitProvider,
        sourceSet: new Set<string>(),
        perfItems: [],
        seriesList: [],
      }
      groups.set(key, group)
    } else if (!group.explicitProvider && explicitProvider) {
      group.explicitProvider = explicitProvider
    }
    group.sourceSet.add(trimmed)
    return group
  }

  let sawAnyGeminiInCatalog = false
  for (const raw of options.catalogModels ?? []) {
    const modelName = typeof raw === 'string' ? raw : raw.model_name
    const vendorName = typeof raw === 'string' ? undefined : raw.vendor_name
    if (
      !modelName ||
      isRetiredCatalogModel(modelName) ||
      isHiddenFromAvailability(modelName)
    ) {
      continue
    }
    if (classifyMonitorBrand(modelName, vendorName) === 'gemini') {
      sawAnyGeminiInCatalog = true
    }
    ensureGroup(modelName, vendorName)
  }

  // Ensure all 3 flat Gemini 4 families are represented when Gemini is part of the catalog
  if (sawAnyGeminiInCatalog) {
    for (const coreFamily of GEMINI_CORE_FAMILIES) {
      ensureGroup(coreFamily, 'gemini')
    }
  }

  for (const perf of options.perfModels ?? []) {
    if (
      !perf.model_name ||
      perf.model_name === '__other__' ||
      isHiddenFromAvailability(perf.model_name)
    ) {
      continue
    }
    const group = ensureGroup(perf.model_name)
    if (!group) continue
    group.perfItems.push(perf)
  }

  // Attach best available time-series per source model (prefer fine-grained detailSeriesMap over summary recent_success_series)
  const perfByModel = new Map(
    (options.perfModels ?? []).map((item) => [item.model_name, item])
  )
  for (const group of groups.values()) {
    for (const sourceModel of group.sourceSet) {
      const detailSeries = options.detailSeriesMap?.[sourceModel]
      const perfSummarySeries = perfByModel.get(
        sourceModel
      )?.recent_success_series
      const fallbackSeries = options.fallbackSeriesMap?.[sourceModel]
      let chosen: readonly MonitorSeriesPoint[] = []
      if (detailSeries && detailSeries.length > 0) {
        chosen = detailSeries
      } else if (perfSummarySeries && perfSummarySeries.length > 0) {
        chosen = perfSummarySeries
      } else if (fallbackSeries && fallbackSeries.length > 0) {
        chosen = fallbackSeries
      }
      if (chosen.length > 0) {
        group.seriesList.push([...chosen])
      }
    }
  }

  const rows: MonitorBoardRow[] = []

  for (const group of groups.values()) {
    const mergedSeries = mergePerformanceSeries(group.seriesList)
    const ticks = buildTimelineTicks(mergedSeries, windowKey, referenceEndSec)

    const summaryAcc = createEmptyAccumulator()
    for (const perf of group.perfItems) {
      accumulatePoint(summaryAcc, {
        ts: referenceEndSec,
        success_rate: perf.success_rate,
        avg_latency_ms: perf.avg_latency_ms,
        avg_tps: perf.avg_tps,
        request_count: perf.request_count,
        success_count: perf.success_count,
        failure_count: perf.failure_count,
      })
    }

    let successRate: number | null = null
    let requestCount: number | null = 0
    let avgLatencyMs: number | null = null
    let avgTps: number | null = null

    if (summaryAcc.weightSum > 0) {
      const fin = finalizeAccumulator(summaryAcc)
      successRate = fin.successRate
      requestCount = fin.requestCount
      avgLatencyMs = fin.avgLatencyMs
      avgTps = fin.avgTps
    } else {
      // Check if detail/fallback series had in-window observed ticks
      const observedTicks = ticks.filter((tick) => tick.hasObservedTraffic)
      if (observedTicks.length > 0) {
        const tickAcc = createEmptyAccumulator()
        for (const tick of observedTicks) {
          if (tick.successRate == null) continue
          accumulatePoint(tickAcc, {
            ts: tick.startSec,
            success_rate: tick.successRate,
            avg_ttft_ms: tick.avgTtftMs ?? undefined,
            avg_latency_ms: tick.avgLatencyMs ?? undefined,
            avg_tps: tick.avgTps ?? undefined,
            request_count: tick.requestCount ?? undefined,
            failure_count: tick.failureCount ?? undefined,
          })
        }
        const fin = finalizeAccumulator(tickAcc)
        successRate = fin.successRate
        requestCount = fin.requestCount
        avgLatencyMs = fin.avgLatencyMs
        avgTps = fin.avgTps
      }
    }

    const state = healthStateFromSuccessRate(successRate)

    rows.push({
      key: group.key,
      modelName: group.displayName,
      sourceModels: [...group.sourceSet],
      brand: classifyMonitorBrand(group.displayName, group.explicitProvider),
      state,
      successRate,
      requestCount,
      avgLatencyMs,
      avgTps,
      ticks,
      series: mergedSeries,
    })
  }

  return rows.sort((left, right) =>
    compareMonitorModelNames(left.modelName, right.modelName)
  )
}

export function formatBucketTimestamp(
  tsSeconds: number,
  intlLocale?: string
): string {
  if (!Number.isFinite(tsSeconds) || tsSeconds <= 0) return '—'
  return new Intl.DateTimeFormat(intlLocale, {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  }).format(new Date(tsSeconds * 1000))
}
