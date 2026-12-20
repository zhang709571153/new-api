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
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  createMemoryHistory,
  createRootRoute,
  createRoute,
  createRouter,
  RouterProvider,
} from '@tanstack/react-router'
import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import i18next from 'i18next'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { getUptimeStatus } from '@/features/dashboard/api'
import {
  getPerfMetrics,
  getPerfMetricsSummary,
} from '@/features/performance-metrics/api'
import type {
  PerformanceMetricsData,
  PerfSummaryAllData,
} from '@/features/performance-metrics/types'
import type { PricingModel } from '@/features/pricing/types'
import en from '@/i18n/locales/en.json'
import zh from '@/i18n/locales/zh.json'
import { STATUS_QUERY_KEY } from '@/lib/status-query'

import {
  classifyMonitorBrand,
  mergeCatalogAndPerfMetrics,
  ModelAvailabilityBoard,
  ModelAvailabilityPage,
} from '../index'

vi.mock('@/features/performance-metrics/api', () => ({
  getPerfMetricsSummary: vi.fn(),
  getPerfMetrics: vi.fn(),
  getDashboardPerfMetricsSummary: vi.fn(),
}))

vi.mock('@/features/dashboard/api', () => ({
  getUptimeStatus: vi.fn(),
}))

const WINDOW_END_TS = 1_766_044_200 // aligned to 60s

const PRICING_CATALOG: PricingModel[] = [
  {
    id: 1,
    model_name: 'gpt-6.3-astra',
    quota_type: 0,
    model_ratio: 0.5,
    completion_ratio: 5,
    enable_groups: ['default'],
  },
  {
    id: 2,
    model_name: 'gpt-6.2-astra',
    quota_type: 0,
    model_ratio: 0.5,
    completion_ratio: 5,
    enable_groups: ['default'],
  },
  {
    id: 3,
    model_name: 'claude-opus-5-5',
    quota_type: 0,
    model_ratio: 0.48,
    completion_ratio: 5,
    enable_groups: ['default'],
  },
  {
    id: 4,
    model_name: 'gemini-4-carbon-low',
    quota_type: 0,
    model_ratio: 0.32,
    completion_ratio: 5,
    enable_groups: ['default'],
  },
  {
    id: 5,
    model_name: 'gemini-4-carbon-high',
    quota_type: 0,
    model_ratio: 0.32,
    completion_ratio: 5,
    enable_groups: ['default'],
  },
  {
    id: 6,
    model_name: 'deepseek-v3.2',
    quota_type: 0,
    model_ratio: 0.14,
    completion_ratio: 2,
    enable_groups: ['default'],
  },
  {
    id: 7,
    model_name: 'seedance-2.5',
    quota_type: 0,
    model_ratio: 1,
    completion_ratio: 1,
    enable_groups: ['default'],
  },
]

function createTrafficSummaryFixture(): PerfSummaryAllData {
  return {
    success: true,
    data: {
      summary: {
        success_rate: 94.2,
        avg_latency_ms: 610,
        avg_tps: 58.1,
      },
      window_start: WINDOW_END_TS - 3600,
      window_end: WINDOW_END_TS,
      models: [
        {
          model_name: 'gpt-6.3-astra',
          success_rate: 88.0,
          avg_latency_ms: 520,
          avg_tps: 68.5,
          recent_success_series: [
            { ts: WINDOW_END_TS - 1200, success_rate: 98.5 }, // healthy (>= 95%)
            { ts: WINDOW_END_TS - 600, success_rate: 75.0 }, // warning (60%-95%)
            { ts: WINDOW_END_TS - 120, success_rate: 40.0 }, // critical (< 60%)
          ],
        },
        {
          model_name: 'claude-opus-5-5',
          success_rate: 99.6,
          avg_latency_ms: 780,
          avg_tps: 44.0,
          recent_success_series: [
            { ts: WINDOW_END_TS - 180, success_rate: 99.6 },
          ],
        },
        {
          model_name: 'gemini-4-carbon-high',
          success_rate: 100,
          avg_latency_ms: 600,
          avg_tps: 72,
          request_count: 10,
        },
        {
          model_name: 'gemini-4-carbon-low',
          success_rate: 50,
          avg_latency_ms: 400,
          avg_tps: 88,
          request_count: 10,
        },
      ],
    },
  }
}

let queryClient: QueryClient
let originalGetAnimations: PropertyDescriptor | undefined
let originalScrollTo: typeof window.scrollTo

beforeEach(async () => {
  originalGetAnimations = Object.getOwnPropertyDescriptor(
    Element.prototype,
    'getAnimations'
  )
  originalScrollTo = window.scrollTo
  if (typeof Element.prototype.getAnimations !== 'function') {
    Object.defineProperty(Element.prototype, 'getAnimations', {
      configurable: true,
      writable: true,
      value: () => [],
    })
  }
  window.scrollTo = vi.fn()

  i18next.addResourceBundle('en', 'translation', en.translation, true, true)
  i18next.addResourceBundle('zhCN', 'translation', zh.translation, true, true)
  i18next.addResourceBundle('zh', 'translation', zh.translation, true, true)
  await act(() => i18next.changeLanguage('en'))

  window.localStorage.clear()
  queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })
  queryClient.setQueryData(STATUS_QUERY_KEY, {
    system_name: 'RealYu',
    uptime_kuma_enabled: true,
    announcements_enabled: false,
  })
  queryClient.setQueryData(['notice'], {
    success: true,
    data: '',
  })
  queryClient.setQueryData(['pricing'], {
    success: true,
    data: PRICING_CATALOG,
    vendors: [],
    group_ratio: { default: 1 },
  })
  vi.mocked(getUptimeStatus).mockResolvedValue({
    success: true,
    data: [],
  })
  vi.mocked(getPerfMetrics).mockResolvedValue({
    success: true,
    data: {
      model_name: '',
      summary: null,
      series: [],
      groups: [],
    },
  })
})

afterEach(async () => {
  queryClient.clear()
  vi.clearAllMocks()
  await act(() => i18next.changeLanguage('en'))
  if (originalGetAnimations) {
    Object.defineProperty(
      Element.prototype,
      'getAnimations',
      originalGetAnimations
    )
  } else {
    Reflect.deleteProperty(Element.prototype, 'getAnimations')
  }
  window.scrollTo = originalScrollTo
})

async function renderMonitorRoute(embedded = false) {
  const rootRoute = createRootRoute()
  const indexRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: '/',
    component: () => <ModelAvailabilityBoard embedded />,
  })
  const monitorRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: '/monitor',
    component: ModelAvailabilityPage,
  })
  const signInRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: '/sign-in',
    component: () => null,
  })
  const signUpRoute = createRoute({
    getParentRoute: () => rootRoute,
    path: '/sign-up',
    component: () => null,
  })

  const router = createRouter({
    routeTree: rootRoute.addChildren([
      indexRoute,
      monitorRoute,
      signInRoute,
      signUpRoute,
    ]),
    history: createMemoryHistory({
      initialEntries: [embedded ? '/' : '/monitor'],
    }),
  })
  await router.load()

  return render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  )
}

describe('mergeCatalogAndPerfMetrics & Gemini flat bucket aggregation', () => {
  it('classifies OpenAI, Claude, Gemini, DeepSeek, and Video brands accurately', () => {
    expect(classifyMonitorBrand('gpt-6.3-astra')).toBe('openai')
    expect(classifyMonitorBrand('gpt-image-2.6-sunburst')).toBe('openai')
    expect(classifyMonitorBrand('claude-opus-5-5')).toBe('anthropic')
    expect(classifyMonitorBrand('gemini-4-carbon-max')).toBe('gemini')
    expect(classifyMonitorBrand('gemini-nano-banana-3')).toBe('gemini')
    expect(classifyMonitorBrand('deepseek-v3.2')).toBe('deepseek')
    expect(classifyMonitorBrand('seedance-2.5')).toBe('video')
    expect(classifyMonitorBrand('seedream-5.5')).toBe('video')
    expect(classifyMonitorBrand('happywan-prime')).toBe('video')
    expect(classifyMonitorBrand('kling-v4.0')).toBe('video')
  })

  it('hides retired utility and duplicate catalog models while keeping the requested video families', () => {
    const rows = mergeCatalogAndPerfMetrics({
      catalogModels: [
        'yue2',
        'yue2-cover',
        'tele-speech-asr',
        'whisper-1',
        'gpt-5.6-sol',
        'claude-haiku-4-5-20251001',
        'claude-fable-5-1',
        'gemini-nano-banana-2.1',
        'seedance-2.5-flash',
        'seedance-2.5',
        'seedream-5.5',
        'happywan',
        'happywan-prime',
        'wan3.0-video',
        'pixverse-v7',
        'midjourney-v9',
        'suno',
      ],
      perfModels: [],
      windowKey: '90m',
      referenceEndSec: WINDOW_END_TS,
    })

    const names = rows.map((row) => row.modelName)
    expect(names).not.toEqual(
      expect.arrayContaining([
        'yue2',
        'yue2-cover',
        'tele-speech-asr',
        'whisper-1',
        'gpt-5.6-sol',
        'claude-haiku-4-5-20251001',
        'claude-fable-5-1',
        'gemini-nano-banana-2.1',
      ])
    )
    expect(names).toEqual(
      expect.arrayContaining([
        'seedance-2.5-flash',
        'seedance-2.5',
        'seedream-5.5',
        'happywan',
        'happywan-prime',
        'wan3.0-video',
        'pixverse-v7',
        'midjourney-v9',
        'suno',
      ])
    )
    expect(names.indexOf('seedance-2.5-flash')).toBeLessThan(
      names.indexOf('seedream-5.5')
    )
    expect(names.indexOf('happywan')).toBeLessThan(
      names.indexOf('wan3.0-video')
    )
  })

  it('merges full /api/pricing catalog with grey tick bars even when /api/perf-metrics has 0 traffic', () => {
    const rows = mergeCatalogAndPerfMetrics({
      catalogModels: PRICING_CATALOG,
      perfModels: [],
      windowKey: '90m',
      referenceEndSec: WINDOW_END_TS,
    })

    // gemini-4-carbon-low & gemini-4-carbon-high collapse into gemini-4-carbon, plus neon & hydrogen ensured
    const names = rows.map((r) => r.modelName)
    expect(names).toContain('gpt-6.3-astra')
    expect(names).toContain('gpt-6.2-astra')
    expect(names).toContain('claude-opus-5-5')
    expect(names).toContain('gemini-4-carbon')
    expect(names).toContain('gemini-4-neon')
    expect(names).toContain('gemini-4-hydrogen')
    expect(names).toContain('deepseek-v3.2')
    expect(names).toContain('seedance-2.5')
    expect(names).not.toContain('gemini-4-carbon-low')
    expect(names).not.toContain('gemini-4-carbon-high')

    for (const row of rows) {
      expect(row.state).toBe('unknown')
      expect(row.ticks).toHaveLength(90)
      expect(row.ticks.every((t) => t.state === 'unknown')).toBe(true)
    }
  })

  it('sums requests and failures per bucket across Gemini thinking variants (low/medium/high/max)', () => {
    const bucketTs = WINDOW_END_TS - 180
    const rows = mergeCatalogAndPerfMetrics({
      catalogModels: [
        'gemini-4-carbon-low',
        'gemini-4-carbon-medium',
        'gemini-4-carbon-high',
        'gemini-4-carbon-max',
      ],
      perfModels: [],
      detailSeriesMap: {
        'gemini-4-carbon-low': [
          { ts: bucketTs, success_rate: 100, request_count: 15, failure_count: 0 },
        ],
        'gemini-4-carbon-max': [
          { ts: bucketTs, success_rate: 0, request_count: 5, failure_count: 5 },
        ],
      },
      windowKey: '90m',
      referenceEndSec: WINDOW_END_TS,
    })

    const carbon = rows.find((r) => r.modelName === 'gemini-4-carbon')
    expect(carbon).toBeDefined()
    // 15 ok + 5 failed = 20 requests, 5 failures => 75% => warning
    expect(carbon?.requestCount).toBe(20)
    expect(carbon?.successRate).toBe(75)
    expect(carbon?.state).toBe('warning')

    const activeTick = carbon?.ticks.find((t) => t.hasObservedTraffic)
    expect(activeTick).toBeDefined()
    expect(activeTick?.requestCount).toBe(20)
    expect(activeTick?.failureCount).toBe(5)
    expect(activeTick?.successRate).toBe(75)
    expect(activeTick?.state).toBe('warning')
  })
})

describe('ModelAvailabilityPage & ModelAvailabilityBoard UI', () => {
  it('never shows an empty state when /api/pricing has models and 0 traffic was recorded', async () => {
    await act(() => i18next.changeLanguage('zhCN'))
    vi.mocked(getPerfMetricsSummary).mockResolvedValue({
      success: true,
      data: {
        summary: null,
        models: [],
      },
    })

    await renderMonitorRoute(false)

    const grid = await screen.findByTestId('availability-grid')
    expect(within(grid).getByText('gpt-6.3-astra')).toBeVisible()
    expect(within(grid).getByText('claude-opus-5-5')).toBeVisible()
    expect(within(grid).getByText('gemini-4-carbon')).toBeVisible()
    expect(within(grid).getByText('seedance-2.5')).toBeVisible()

    const astraItem = grid.querySelector('[data-model="gpt-6.3-astra"]')
    expect(astraItem).toHaveAttribute('data-state', 'unknown')
    const greyBars = astraItem?.querySelectorAll('button[data-health="unknown"]')
    expect(greyBars?.length).toBe(90)
  })

  it('renders green, amber, red, and grey tick bars with tooltip details, brand tabs, status filters, and window switches', async () => {
    const user = userEvent.setup()
    await act(() => i18next.changeLanguage('zhCN'))
    vi.mocked(getPerfMetricsSummary).mockResolvedValue(
      createTrafficSummaryFixture()
    )

    await renderMonitorRoute(false)

    const grid = await screen.findByTestId('availability-grid')
    const astraItem = grid.querySelector(
      '[data-model="gpt-6.3-astra"]'
    ) as HTMLElement
    expect(astraItem).not.toBeNull()
    expect(astraItem).toHaveAttribute('data-state', 'warning')
    expect(within(astraItem).getByText('部分异常')).toBeVisible()

    // Check green, amber, red, and grey bars inside gpt-6.3-astra timeline
    expect(
      astraItem.querySelectorAll('button[data-health="healthy"]').length
    ).toBe(1)
    expect(
      astraItem.querySelectorAll('button[data-health="warning"]').length
    ).toBe(1)
    expect(
      astraItem.querySelectorAll('button[data-health="critical"]').length
    ).toBe(1)
    expect(
      astraItem.querySelectorAll('button[data-health="unknown"]').length
    ).toBe(87)

    // Hover over healthy bar to verify tooltip shows time range, call count, and success rate
    const healthyBar = astraItem.querySelector(
      'button[data-health="healthy"]'
    ) as HTMLButtonElement
    fireEvent.mouseEnter(healthyBar)
    const tooltip = await screen.findByTestId('availability-tooltip')
    expect(tooltip).toHaveTextContent('98.5%')
    expect(tooltip).toHaveTextContent('调用次数')
    expect(tooltip).toHaveTextContent('正常')

    // Filter by brand tabs: Gemini & 视频
    const brandTabs = screen.getByRole('tablist', { name: '选择模型品牌' })
    await user.click(within(brandTabs).getByRole('tab', { name: 'Gemini' }))
    expect(screen.getByText('gemini-4-carbon')).toBeVisible()
    expect(screen.queryByText('gpt-6.3-astra')).not.toBeInTheDocument()

    await user.click(within(brandTabs).getByRole('tab', { name: '视频' }))
    expect(screen.getByText('seedance-2.5')).toBeVisible()
    expect(screen.queryByText('gemini-4-carbon')).not.toBeInTheDocument()

    await user.click(within(brandTabs).getByRole('tab', { name: '全部品牌' }))

    // Switch time windows: 近 24 小时 (hours=24) & 近 7 天 (hours=168)
    const windowGroup = screen.getByRole('group', { name: '时间窗口' })
    await user.click(
      within(windowGroup).getByRole('button', { name: '近 24 小时' })
    )
    await waitFor(() =>
      expect(getPerfMetricsSummary).toHaveBeenCalledWith(24)
    )

    await user.click(
      within(windowGroup).getByRole('button', { name: '近 7 天' })
    )
    await waitFor(() =>
      expect(getPerfMetricsSummary).toHaveBeenCalledWith(168)
    )
  })

  it('expands a model row to show bucket details without exposing upstream channel or group names', async () => {
    const user = userEvent.setup()
    vi.mocked(getPerfMetricsSummary).mockResolvedValue(
      createTrafficSummaryFixture()
    )

    const detailPayload: PerformanceMetricsData = {
      success: true,
      data: {
        model_name: 'claude-opus-5-5',
        summary: {
          success_rate: 99.6,
          avg_latency_ms: 780,
          avg_tps: 44.0,
        },
        series: [
          {
            ts: WINDOW_END_TS - 180,
            success_rate: 99.6,
            avg_ttft_ms: 310,
            avg_latency_ms: 750,
            avg_tps: 44.0,
          },
        ],
        groups: [
          {
            group: 'confidential-upstream-supplier-channel-99',
            avg_ttft_ms: 310,
            avg_latency_ms: 780,
            success_rate: 99.6,
            avg_tps: 44.0,
            series: [],
          },
        ],
      },
    }
    vi.mocked(getPerfMetrics).mockResolvedValue(detailPayload)

    await renderMonitorRoute(false)
    const claudeBtn = await screen.findByRole('button', {
      name: /claude-opus-5-5/i,
    })
    await user.click(claudeBtn)

    const detail = await screen.findByTestId('availability-detail')
    expect(within(detail).getByText('310ms')).toBeVisible()
    expect(within(detail).getByText('750ms')).toBeVisible()
    expect(within(detail).getByText('780ms')).toBeVisible()
    expect(
      screen.queryByText(/confidential-upstream-supplier-channel-99/i)
    ).not.toBeInTheDocument()
  })

  it('renders embedded ModelAvailabilityBoard with View full page link to /monitor', async () => {
    vi.mocked(getPerfMetricsSummary).mockResolvedValue(
      createTrafficSummaryFixture()
    )
    await renderMonitorRoute(true)

    expect(
      await screen.findByRole('heading', { level: 2, name: 'Model Availability' })
    ).toBeVisible()
    expect(
      screen.getByRole('link', { name: 'View full page' })
    ).toHaveAttribute('href', '/monitor')
  })
})
