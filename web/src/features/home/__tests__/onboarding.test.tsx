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

import {
  getPerfMetrics,
  getPerfMetricsSummary,
} from '@/features/performance-metrics/api'
import type { PricingModel } from '@/features/pricing/types'
import en from '@/i18n/locales/en.json'
import zh from '@/i18n/locales/zh.json'
import {
  DEFAULT_CURRENCY_CONFIG,
  useSystemConfigStore,
} from '@/stores/system-config-store'

import {
  collapseAndSortHomeModels,
  standardTokenRates,
} from '../components/home-model-rates'
import { SimpleHome } from '../components/simple-home'

vi.mock('@/features/performance-metrics/api', () => ({
  getPerfMetricsSummary: vi.fn(),
  getPerfMetrics: vi.fn(),
  getDashboardPerfMetricsSummary: vi.fn(),
}))

const SAMPLE_END_TS = 1_766_044_200

const catalogModels: PricingModel[] = [
  {
    id: 1,
    model_name: 'gpt-6.3-astra',
    quota_type: 0,
    model_ratio: 0.5, // $1.00 input (0.125x of $8.00 official)
    completion_ratio: 5, // $5.00 output (0.125x of $40.00 official)
    cache_ratio: 0.05, // $0.05 cache read (0.125x of $0.40 official)
    enable_groups: ['default'],
  },
  {
    id: 2,
    model_name: 'gpt-6.2-astra',
    quota_type: 0,
    model_ratio: 0.5,
    completion_ratio: 5,
    cache_ratio: 0.05,
    enable_groups: ['default'],
  },
  {
    id: 3,
    model_name: 'gpt-6.2-sol',
    quota_type: 0,
    model_ratio: 0.125, // $0.25 input (0.125x of $2.00 official)
    completion_ratio: 5, // $1.25 output
    cache_ratio: 0.05, // $0.0125 cache read
    enable_groups: ['default'],
  },
  {
    id: 4,
    model_name: 'claude-opus-5-5',
    quota_type: 0,
    model_ratio: 0.48, // $0.96 input (0.24x of $4.00 official)
    completion_ratio: 5, // $4.80 output
    cache_ratio: 0.05,
    enable_groups: ['default'],
  },
  {
    id: 5,
    model_name: 'gemini-4-carbon-high',
    quota_type: 0,
    model_ratio: 0.32, // $0.64 input (0.16x of $4.00 official)
    completion_ratio: 5, // $3.20 output
    cache_ratio: 0.05,
    enable_groups: ['default'],
  },
  {
    id: 6,
    model_name: 'gemini-4-carbon-low',
    quota_type: 0,
    model_ratio: 0.32,
    completion_ratio: 5,
    cache_ratio: 0.05,
    enable_groups: ['default'],
  },
  {
    id: 7,
    model_name: 'seedance-2.5',
    quota_type: 0,
    model_ratio: 1,
    completion_ratio: 1,
    enable_groups: ['default'],
    billing_mode: 'tiered_expr',
    billing_expr: 'tier("720p", u("seconds") * 0.15)',
    billing_usage_schema: {
      seconds: { type: 'number', unit: 'second' },
    },
  },
]

const expressionModel: PricingModel = {
  id: 20,
  model_name: 'gpt-6-sol',
  model_ratio: 3,
  completion_ratio: 1,
  quota_type: 0,
  enable_groups: ['default'],
  billing_mode: 'tiered_expr',
  billing_expr:
    '(len > 272000 ? tier("long", p * 4 + c * 15 + cr * 0.4 + cc * 5) : tier("standard", p * 2 + c * 10 + cr * 0.2 + cc * 2.5)) * (param("service_tier") == "priority" || param("service_tier") == "fast" ? 2 : 1)',
}

let client: QueryClient

beforeEach(async () => {
  i18next.addResourceBundle('en', 'translation', en.translation, true, true)
  i18next.addResourceBundle('zhCN', 'translation', zh.translation, true, true)
  i18next.addResourceBundle('zh', 'translation', zh.translation, true, true)
  await act(() => i18next.changeLanguage('en'))

  useSystemConfigStore.getState().setConfig({
    currency: {
      ...DEFAULT_CURRENCY_CONFIG,
      quotaDisplayType: 'USD',
      usdExchangeRate: 7,
    },
  })

  vi.mocked(getPerfMetricsSummary).mockResolvedValue({
    success: true,
    data: {
      summary: {
        success_rate: 99.5,
        avg_latency_ms: 480,
        avg_tps: 62.4,
      },
      window_start: SAMPLE_END_TS - 3600,
      window_end: SAMPLE_END_TS,
      models: [
        {
          model_name: 'gpt-6.3-astra',
          success_rate: 98.5,
          avg_latency_ms: 510,
          avg_tps: 64.2,
          recent_success_series: [
            { ts: SAMPLE_END_TS - 600, success_rate: 100 },
            { ts: SAMPLE_END_TS - 120, success_rate: 82 },
          ],
        },
      ],
    },
  })
  vi.mocked(getPerfMetrics).mockResolvedValue({
    success: true,
    data: {
      model_name: 'gpt-6.3-astra',
      summary: null,
      series: [],
      groups: [],
    },
  })

  client = new QueryClient({
    defaultOptions: { queries: { retry: false, staleTime: Infinity } },
  })
  client.setQueryData(['pricing'], {
    success: true,
    data: catalogModels,
    vendors: [],
    group_ratio: { default: 1 },
  })
})

afterEach(async () => {
  client.clear()
  vi.clearAllMocks()
  useSystemConfigStore.setState(useSystemConfigStore.getInitialState(), true)
  await act(() => i18next.changeLanguage('en'))
})

async function renderHome(authenticated = false) {
  const router = createRouter({
    routeTree: createRootRoute({
      component: () => <SimpleHome isAuthenticated={authenticated} />,
    }),
    history: createMemoryHistory({ initialEntries: ['/'] }),
  })
  await router.load()
  return render(
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  )
}

describe('RealYu Homepage visual, animation, discount card & availability parity', () => {
  it('suppresses models unavailable on the public DC9 homepage while retaining supported models', () => {
    const names = [
      'gpt-5.6-sol',
      'gpt-6-luna',
      'seedance-2.0',
      'gpt-image-2',
      'whisper-1',
      'deepseek-v3.2',
      'gpt-6.3-astra',
      'seedance-2.5',
    ]
    const visible = collapseAndSortHomeModels(
      names.map((model_name, id) => ({
        id,
        model_name,
        quota_type: 0,
        model_ratio: 1,
        completion_ratio: 1,
        enable_groups: ['default'],
      })) as PricingModel[]
    )

    expect(visible.map((model) => model.model_name)).toEqual([
      'gpt-6.3-astra',
      'seedance-2.5',
    ])
  })

  it('renders top vendor logos, hero title & CTAs, marquee ticker, 3 value cards, and embedded availability board', async () => {
    await act(() => i18next.changeLanguage('zhCN'))
    useSystemConfigStore.getState().setConfig({
      currency: {
        ...DEFAULT_CURRENCY_CONFIG,
        quotaDisplayType: 'CNY',
        usdExchangeRate: 7,
      },
    })

    await renderHome(false)

    // Top vendor brand row: OpenAI, Anthropic, Gemini
    const vendorRow = screen.getByTestId('hero-vendor-brands')
    expect(within(vendorRow).getByText('OpenAI')).toBeVisible()
    expect(within(vendorRow).getByText('Anthropic')).toBeVisible()
    expect(within(vendorRow).getByText('Gemini')).toBeVisible()
    expect(vendorRow.querySelectorAll('svg').length).toBeGreaterThanOrEqual(2)
    expect(
      vendorRow.querySelector('img[src="/brand/gemini-color.png"]')
    ).not.toBeNull()

    // Hero title, subtitle, and signed-out CTAs
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent(
      '企业级 AI 网关'
    )
    expect(screen.getByText('让 AI 触手可及')).toBeVisible()

    const workspaceLink = screen.getByRole('link', { name: '我的工作台' })
    expect(workspaceLink).toHaveAttribute('href', '/sign-in')
    const plansLink = screen.getByRole('link', { name: '购买套餐' })
    expect(plansLink).toHaveAttribute('href', '/wallet?tab=subscription')

    // Animated scrolling marquee ticker with primary + aria-hidden clone
    const marquee = screen.getByTestId('hero-model-marquee')
    const primaryList = within(marquee).getByTestId('hero-marquee-primary')
    const cloneList = within(marquee).getByTestId('hero-marquee-clone')
    expect(cloneList).toHaveAttribute('aria-hidden', 'true')
    expect(within(primaryList).getByText('Seedance 2.5')).toBeVisible()
    expect(within(primaryList).getByText('Seedance 2.5 Flash')).toBeVisible()
    expect(within(primaryList).getByText('GPT-6.3 Astra')).toBeVisible()
    expect(within(primaryList).getByText('Claude Opus 5.5')).toBeVisible()
    expect(within(primaryList).getByText('Gemini 4 Carbon')).toBeVisible()
    expect(
      within(primaryList).queryByText('DeepSeek V3.2')
    ).not.toBeInTheDocument()

    // 3 horizontal value cards
    expect(screen.getByText('轻松接入')).toBeVisible()
    expect(screen.getByText('用量清晰')).toBeVisible()
    expect(screen.getByText('协作有序')).toBeVisible()

    // Embedded ModelAvailabilityBoard at bottom of homepage
    const embeddedSection = screen.getByTestId('home-model-availability')
    expect(
      within(embeddedSection).getByRole('heading', {
        level: 2,
        name: '模型可用性',
      })
    ).toBeVisible()
    expect(
      within(embeddedSection).getByRole('link', { name: '查看完整页面' })
    ).toHaveAttribute('href', '/monitor')
    expect(
      await within(embeddedSection).findByText('gpt-6.3-astra')
    ).toBeVisible()
  })

  it('routes My workspace CTA to /dashboard/overview when visitor is signed in', async () => {
    await act(() => i18next.changeLanguage('zhCN'))
    await renderHome(true)

    const workspaceLink = screen.getByRole('link', { name: '我的工作台' })
    expect(workspaceLink).toHaveAttribute('href', '/dashboard/overview')
    expect(screen.getByRole('link', { name: '购买套餐' })).toHaveAttribute(
      'href',
      '/wallet?tab=subscription'
    )
  })

  it('renders dynamic brand discount selector pills, CNY discounted model cards, category tabs, and marquee jump', async () => {
    const user = userEvent.setup()
    await act(() => i18next.changeLanguage('zhCN'))
    useSystemConfigStore.getState().setConfig({
      currency: {
        ...DEFAULT_CURRENCY_CONFIG,
        quotaDisplayType: 'CNY',
        usdExchangeRate: 7,
      },
    })

    await renderHome(false)

    // Category tabs: 通用 | 视频 | 其他
    const categorySwitch = screen.getByTestId('model-category-switch')
    expect(
      within(categorySwitch).getByRole('button', { name: '通用' })
    ).toHaveAttribute('aria-pressed', 'true')
    expect(
      within(categorySwitch).getByRole('button', { name: '视频' })
    ).toHaveAttribute('aria-pressed', 'false')
    expect(
      within(categorySwitch).getByRole('button', { name: '其他' })
    ).toHaveAttribute('aria-pressed', 'false')

    // Brand discount selector pills: ChatGPT 1.25 折 0.125x | Claude 2.4 折 0.24x | Gemini 1.6 折 0.16x
    const discountPills = screen.getByTestId('brand-discount-pills')
    expect(discountPills).toHaveTextContent('ChatGPT')
    expect(discountPills).toHaveTextContent('1.25 折')
    expect(discountPills).toHaveTextContent('0.125x')
    expect(discountPills).toHaveTextContent('Claude')
    expect(discountPills).toHaveTextContent('2.4 折')
    expect(discountPills).toHaveTextContent('0.24x')
    expect(discountPills).toHaveTextContent('Gemini')
    expect(discountPills).toHaveTextContent('1.6 折')
    expect(discountPills).toHaveTextContent('0.16x')

    // GPT-6.3 Astra & GPT-6.2 Sol cards with CNY prices
    const catalog = screen.getByRole('group', { name: '选择模型' })
    const astra63 = within(catalog).getByRole('button', {
      name: /GPT-6\.3 Astra/,
    })
    expect(astra63).toHaveTextContent('1.25 折 · 0.125x')
    expect(astra63).toHaveTextContent('¥7.00')
    expect(astra63).toHaveTextContent('¥35.00')
    expect(astra63).toHaveTextContent('¥0.35')
    expect(astra63).toHaveTextContent('缓存读取')
    expect(astra63).toHaveTextContent('人民币 / 百万 Token · 起价')

    const sol62 = within(catalog).getByRole('button', {
      name: /GPT-6\.2 Sol/,
    })
    expect(sol62).toHaveTextContent('¥1.75')
    expect(sol62).toHaveTextContent('¥8.75')
    expect(sol62).toHaveTextContent('¥0.0875')

    // Switch brand pill to Gemini -> collapsed flat Gemini 4 Carbon card
    await user.click(within(discountPills).getByRole('tab', { name: /Gemini/ }))
    expect(
      within(catalog).getByRole('button', { name: /Gemini 4 Carbon/ })
    ).toBeVisible()

    // Clicking Seedance 2.5 in the hero marquee jumps to Video category
    const primaryMarquee = screen.getByTestId('hero-marquee-primary')
    await user.click(
      within(primaryMarquee).getByRole('button', { name: 'Seedance 2.5' })
    )
    await waitFor(() =>
      expect(
        within(categorySwitch).getByRole('button', { name: '视频' })
      ).toHaveAttribute('aria-pressed', 'true')
    )
    expect(
      within(catalog).getByRole('button', { name: /Seedance 2\.5/ })
    ).toHaveTextContent('0.8x')
  })

  it('does not invent rates when the public catalog is empty', async () => {
    client.setQueryData(['pricing'], {
      success: true,
      data: [],
      vendors: [],
      group_ratio: {},
    })
    await renderHome(false)
    expect(
      screen.getAllByText('Rates are currently unavailable.').length
    ).toBeGreaterThanOrEqual(6)
    expect(
      screen.getByRole('status', { name: 'Estimated cost' })
    ).toHaveTextContent('—')
  })

  it('keeps expression card rates at short context and adjusts the estimate as the input slider enters long context', async () => {
    const user = userEvent.setup()
    client.setQueryData(['pricing'], {
      success: true,
      data: [expressionModel],
      vendors: [],
      group_ratio: { default: 0.5 },
    })
    await renderHome(false)
    const sol = screen.getByRole('button', { name: /GPT-6 Sol/ })
    await user.click(sol)
    const estimate = screen.getByRole('status', { name: 'Estimated cost' })
    expect(estimate).toHaveTextContent('$0.20')
    fireEvent.change(screen.getByRole('slider', { name: 'Input tokens' }), {
      target: { value: '280000' },
    })
    expect(estimate).toHaveTextContent('$0.71')
    fireEvent.change(screen.getByRole('slider', { name: 'Input tokens' }), {
      target: { value: '1000000' },
    })
    expect(estimate).toHaveTextContent('$2.15')
  })

  it.each([
    'max(p * 2, 100)',
    'tier("custom", p * p + c * 10)',
    'param("unknown") == "special" ? tier("special", p * 4 + c * 10) : tier("base", p * 2 + c * 5)',
    'tier("cache only", cr * 0.2)',
    'tier("fixed", fixed(0.01))',
    'unsupported(p)',
  ])('does not extract a misleading unit rate from %s', (billing_expr) => {
    expect(
      standardTokenRates(
        { ...expressionModel, billing_expr },
        0.5,
        100000,
        20000
      )
    ).toBeNull()
  })
})
