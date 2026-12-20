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
import { act, cleanup, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import i18next from 'i18next'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { HomeModels } from '@/features/home/components/home-models'
import en from '@/i18n/locales/en.json'
import zh from '@/i18n/locales/zh.json'
import { api } from '@/lib/api'
import {
  DEFAULT_CURRENCY_CONFIG,
  useSystemConfigStore,
} from '@/stores/system-config-store'

import realyuPricingSnapshot from '../../../../../lab/realyu-pricing-20260924.json'
import { CachedPriceCell } from '../components/cached-price-cell'
import { DynamicPricingBreakdown } from '../components/dynamic-pricing-breakdown'
import { ModelCard } from '../components/model-card'
import { ModelDetailsContent } from '../components/model-details'
import { ModelDetailsApi } from '../components/model-details-api'
import { ModelPriceCell } from '../components/model-price-cell'
import { PricingBrandHeader } from '../components/pricing-brand-header'
import { PricingTable } from '../components/pricing-table'
import { getDynamicPricingSummary } from '../lib/dynamic-price'
import {
  buildAppRankings,
  buildGroupPerformance,
  buildLatencyTimeSeries,
  buildRateLimits,
  buildUptimeSeries,
} from '../lib/mock-stats'
import type { PricingModel } from '../types'

vi.mock('@visactor/react-vchart', () => ({ VChart: () => null }))

type SnapshotModelSpec = {
  input: number
  cached_input: number
  cache_write?: number | null
  output: number
  fast_multiplier: number
  billing_expr: string
}

const SNAPSHOT_ENTRIES = Object.entries(
  realyuPricingSnapshot.models as Record<string, SnapshotModelSpec>
)

const REALYU_MODELS: PricingModel[] = SNAPSHOT_ENTRIES.map(
  ([modelName, spec], idx) => ({
    id: idx + 1,
    model_name: modelName,
    quota_type: 0,
    model_ratio: spec.input / 2,
    completion_ratio: spec.output / spec.input,
    cache_ratio: spec.cached_input / spec.input,
    ...(spec.cache_write != null
      ? { create_cache_ratio: spec.cache_write / spec.input }
      : {}),
    enable_groups: ['default'],
    supported_endpoint_types: ['openai'],
    billing_mode: 'tiered_expr',
    billing_expr: spec.billing_expr,
    group_ratio: { default: realyuPricingSnapshot.discount },
  })
)

const EXPECTED_SHORT_CNY_RATES: Record<
  string,
  { input: number; output: number; cacheRead: number; cacheWrite?: number }
> = Object.fromEntries(
  SNAPSHOT_ENTRIES.map(([modelName, spec]) => {
    const factor = realyuPricingSnapshot.discount * 7
    return [
      modelName,
      {
        input: spec.input * factor,
        output: spec.output * factor,
        cacheRead: spec.cached_input * factor,
        ...(spec.cache_write != null
          ? { cacheWrite: spec.cache_write * factor }
          : {}),
      },
    ]
  })
)

describe('RealYu /pricing and HomeModels CNY 0.1x alignment', () => {
  const clients: QueryClient[] = []

  beforeEach(() => {
    i18next.addResourceBundle('en', 'translation', en.translation, true, true)
    i18next.addResourceBundle('zh', 'translation', zh.translation, true, true)
    useSystemConfigStore.getState().setConfig({
      currency: {
        ...DEFAULT_CURRENCY_CONFIG,
        quotaDisplayType: 'CNY',
        usdExchangeRate: 7,
      },
    })
  })

  afterEach(async () => {
    cleanup()
    for (const client of clients) {
      client.clear()
    }
    clients.length = 0
    vi.restoreAllMocks()
    useSystemConfigStore.setState(useSystemConfigStore.getInitialState(), true)
    await i18next.changeLanguage('en')
  })

  it.each(REALYU_MODELS)(
    'selects standard short-context tier and exact CNY 0.1x rates for $model_name',
    (model) => {
      const expected = EXPECTED_SHORT_CNY_RATES[model.model_name]
      const summary = getDynamicPricingSummary(model, {
        tokenUnit: 'M',
        groupRatioMultiplier: 0.1,
        priceRate: 7,
        usdExchangeRate: 7,
      })
      expect(summary).not.toBeNull()
      expect(summary?.tier?.label).toBe('standard')
      expect(summary?.hasRequestRules).toBe(true)

      const inputEntry = summary?.entries.find((e) => e.field === 'inputPrice')
      const outputEntry = summary?.entries.find(
        (e) => e.field === 'outputPrice'
      )
      const cacheReadEntry = summary?.entries.find(
        (e) => e.field === 'cacheReadPrice'
      )
      const cacheWriteEntry = summary?.entries.find(
        (e) => e.field === 'cacheCreatePrice'
      )

      expect((inputEntry?.value ?? 0) * 0.1 * 7).toBeCloseTo(expected.input, 6)
      expect((outputEntry?.value ?? 0) * 0.1 * 7).toBeCloseTo(
        expected.output,
        6
      )
      expect((cacheReadEntry?.value ?? 0) * 0.1 * 7).toBeCloseTo(
        expected.cacheRead,
        6
      )
      if (expected.cacheWrite !== undefined) {
        expect((cacheWriteEntry?.value ?? 0) * 0.1 * 7).toBeCloseTo(
          expected.cacheWrite,
          6
        )
      }
    }
  )

  it('renders discounted CNY card, table, long-context tiers, and human-readable service_tier multipliers', async () => {
    await act(() => i18next.changeLanguage('zh'))
    const astra = REALYU_MODELS[0]
    vi.spyOn(api, 'get').mockResolvedValue({
      data: {
        success: true,
        data: { summary: null, groups: [], series: [] },
      },
    })
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    clients.push(client)

    render(
      <QueryClientProvider client={client}>
        <div data-testid='astra-card'>
          <ModelCard
            model={astra}
            selectedGroup='default'
            priceRate={7}
            usdExchangeRate={7}
            onClick={vi.fn()}
          />
        </div>
        <div data-testid='astra-price-cell'>
          <ModelPriceCell
            model={astra}
            options={{
              selectedGroup: 'default',
              priceRate: 7,
              usdExchangeRate: 7,
            }}
          />
        </div>
        <div data-testid='astra-cache-cell'>
          <CachedPriceCell
            model={astra}
            options={{
              selectedGroup: 'default',
              priceRate: 7,
              usdExchangeRate: 7,
            }}
          />
        </div>
        <DynamicPricingBreakdown
          modelName={astra.model_name}
          billingExpr={astra.billing_expr}
        />
        <ModelDetailsContent
          model={astra}
          groupRatio={{ default: 0.1 }}
          usableGroup={{ default: { desc: '默认分组', ratio: 0.1 } }}
          endpointMap={{}}
          autoGroups={[]}
          priceRate={7}
          usdExchangeRate={7}
          tokenUnit='M'
        />
      </QueryClientProvider>
    )

    const card = screen.getByTestId('astra-card')
    expect(card).toHaveTextContent('¥7')
    expect(card).toHaveTextContent('¥35')
    expect(card).toHaveTextContent('¥0.7')

    const cacheCell = screen.getByTestId('astra-cache-cell')
    expect(cacheCell).toHaveTextContent('¥0.7')

    // ModelDetailsContent GroupPricingSection shows Cache Write (30m) discounted CNY rates (¥8.75 short, ¥17.5 long)
    expect(screen.getAllByText('¥8.75').length).toBeGreaterThan(0)
    expect(screen.getAllByText('¥17.5').length).toBeGreaterThan(0)

    // Service tier condition is localized instead of dumping raw expression syntax
    expect(
      screen.getAllByText('请求体参数 service_tier = fast / priority').length
    ).toBeGreaterThan(0)
    expect(
      screen.queryByText(/param\("service_tier"\)/)
    ).not.toBeInTheDocument()
    expect(screen.getAllByText('2x').length).toBeGreaterThan(0)

    // Group pricing table shows both short (¥7 / ¥35) and long >272K (¥14 / ¥52.5) discounted CNY prices
    expect(screen.getAllByText('¥14').length).toBeGreaterThan(0)
    expect(screen.getAllByText('¥52.5').length).toBeGreaterThan(0)
  })

  it('never fabricates fake performance metrics, app rankings, or rate-limit tables when backend metrics are empty', () => {
    const astra = REALYU_MODELS[0]
    expect(buildGroupPerformance(astra)).toEqual([])
    expect(buildLatencyTimeSeries(astra)).toEqual([])
    expect(buildUptimeSeries(astra)).toEqual([])
    expect(buildAppRankings(astra)).toEqual([])
    expect(buildRateLimits(astra)).toEqual([])

    vi.spyOn(api, 'get').mockResolvedValue({
      data: {
        success: true,
        data: { summary: null, groups: [], series: [] },
      },
    })
    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    clients.push(client)

    render(
      <QueryClientProvider client={client}>
        <ModelDetailsContent
          model={astra}
          groupRatio={{ default: 0.1 }}
          usableGroup={{ default: { desc: '', ratio: 0.1 } }}
          endpointMap={{ openai: { path: '/v1/chat/completions' } }}
          autoGroups={[]}
          priceRate={7}
          usdExchangeRate={7}
          tokenUnit='M'
        />
        <ModelDetailsApi
          model={astra}
          endpointMap={{ openai: { path: '/v1/chat/completions' } }}
        />
      </QueryClientProvider>
    )

    expect(screen.queryByText('Rate limits')).not.toBeInTheDocument()
    expect(screen.queryByText('RPM')).not.toBeInTheDocument()
    expect(screen.queryByText('TPM')).not.toBeInTheDocument()
    expect(screen.queryByText('RPD')).not.toBeInTheDocument()
  })

  it('displays CNY discounted rates, cached input, family tabs, and /pricing link in HomeModels', async () => {
    const user = userEvent.setup()
    await act(() => i18next.changeLanguage('zh'))
    const catalogWithFamilies: PricingModel[] = [
      ...REALYU_MODELS,
      {
        id: 101,
        model_name: 'claude-sonnet-4-6',
        quota_type: 0,
        model_ratio: 1.5,
        completion_ratio: 5,
        cache_ratio: 0.1,
        enable_groups: ['default'],
      },
      {
        id: 102,
        model_name: 'gemini-2.5-pro',
        quota_type: 0,
        model_ratio: 0.625,
        completion_ratio: 8,
        cache_ratio: 0.25,
        enable_groups: ['default'],
      },
      {
        id: 103,
        model_name: 'kling-v2-video',
        quota_type: 0,
        model_ratio: 1,
        completion_ratio: 1,
        enable_groups: ['default'],
        billing_mode: 'tiered_expr',
        billing_expr:
          'u("mode") == "pro" ? tier("pro", u("seconds") * 0.8) : tier("std", u("seconds") * 0.4)',
        billing_usage_schema: {
          seconds: { type: 'number', unit: 'second' },
          mode: { enum: ['std', 'pro'] },
        },
      },
    ]

    const client = new QueryClient({
      defaultOptions: { queries: { retry: false, staleTime: Infinity } },
    })
    clients.push(client)
    client.setQueryData(['pricing'], {
      success: true,
      data: catalogWithFamilies,
      vendors: [],
      group_ratio: { default: 0.1 },
    })

    const router = createRouter({
      routeTree: createRootRoute({
        component: () => <HomeModels />,
      }),
      history: createMemoryHistory({ initialEntries: ['/'] }),
    })
    await router.load()

    render(
      <QueryClientProvider client={client}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    )

    // GPT Astra card shows ¥7.00 input, ¥0.70 cached input, ¥35.00 output
    const astraCard = screen.getByRole('button', { name: /GPT-6 Astra/ })
    expect(within(astraCard).getByText('¥7.00')).toBeVisible()
    expect(within(astraCard).getByText('¥0.70')).toBeVisible()
    expect(within(astraCard).getByText('¥35.00')).toBeVisible()
    expect(within(astraCard).getByText('缓存读取')).toBeVisible()
    expect(
      within(astraCard).getByText('人民币 / 百万 Token · 起价')
    ).toBeVisible()

    // Pricing directory guidance link
    const pricingLink = screen.getByRole('link', { name: '查看全部模型价卡' })
    expect(pricingLink).toHaveAttribute('href', '/pricing')

    // Switch to Claude tab -> $3 * 0.1 * 7 = ¥2.10 input, ¥0.21 cached, ¥10.50 output
    await user.click(screen.getByRole('tab', { name: /Claude/ }))
    expect(screen.getByRole('button', { name: /Claude Sonnet/i })).toBeVisible()
    expect(screen.getByText('¥2.10')).toBeVisible()
    expect(screen.getByText('¥0.21')).toBeVisible()
    expect(screen.getByText('¥10.50')).toBeVisible()

    // Switch to Video category -> $0.4 * 0.1 * 7 = ¥0.28 to $0.8 * 0.1 * 7 = ¥0.56
    await user.click(screen.getByRole('button', { name: '视频' }))
    expect(screen.getByRole('button', { name: /Kling/i })).toBeVisible()
    expect(screen.getByText('¥0.28 – ¥0.56')).toBeVisible()
  })

  it('renders PricingBrandHeader modality tabs, brand discount cards with logos, and PricingTable inline context tiers', async () => {
    const user = userEvent.setup()
    await act(() => i18next.changeLanguage('zh'))
    const onModalityChange = vi.fn()
    const onBrandChange = vi.fn()
    const onModelClick = vi.fn()
    const astra = REALYU_MODELS[0]

    render(
      <div>
        <PricingBrandHeader
          modality='text'
          onModalityChange={onModalityChange}
          brand='openai'
          onBrandChange={onBrandChange}
          hasOtherBrandModels
          searchValue=''
          onSearchChange={vi.fn()}
          onClearSearch={vi.fn()}
          tokenUnit='M'
          onTokenUnitChange={vi.fn()}
          viewMode='table'
          onViewModeChange={vi.fn()}
        />
        <PricingTable
          models={[astra]}
          selectedGroup='default'
          priceRate={7}
          usdExchangeRate={7}
          tokenUnit='M'
          onModelClick={onModelClick}
        />
      </div>
    )

    // Modality tabs & search box
    const modalityTabs = screen.getByTestId('pricing-modality-tabs')
    expect(
      within(modalityTabs).getByRole('tab', { name: '文本' })
    ).toHaveAttribute('aria-selected', 'true')
    expect(
      within(modalityTabs).getByRole('tab', { name: '图片' })
    ).toBeVisible()
    expect(
      within(modalityTabs).getByRole('tab', { name: '视频' })
    ).toBeVisible()
    expect(
      within(modalityTabs).getByRole('tab', { name: '语音与音乐' })
    ).toBeVisible()
    expect(screen.getByTestId('pricing-search-input')).toHaveAttribute(
      'placeholder',
      '搜索模型名称或 ID'
    )

    // Brand discount cards with SVGs
    const openaiCard = screen.getByTestId('pricing-brand-openai')
    expect(openaiCard).toHaveAttribute('aria-pressed', 'true')
    expect(openaiCard).toHaveTextContent('ChatGPT')
    expect(openaiCard).toHaveTextContent('1.25 折')
    expect(openaiCard).toHaveTextContent('0.125x')
    expect(openaiCard.querySelector('svg')).not.toBeNull()

    const claudeCard = screen.getByTestId('pricing-brand-anthropic')
    expect(claudeCard).toHaveTextContent('Claude')
    expect(claudeCard).toHaveTextContent('2.4 折')
    expect(claudeCard).toHaveTextContent('0.24x')
    expect(claudeCard.querySelector('svg')).not.toBeNull()

    const geminiCard = screen.getByTestId('pricing-brand-gemini')
    expect(geminiCard).toHaveTextContent('Gemini')
    expect(geminiCard).toHaveTextContent('1.6 折')
    expect(geminiCard).toHaveTextContent('0.16x')

    const deepseekCard = screen.getByTestId('pricing-brand-deepseek')
    expect(deepseekCard).toHaveTextContent('DeepSeek')
    expect(deepseekCard).toHaveTextContent('8 折')
    expect(deepseekCard).toHaveTextContent('0.8x')
    expect(deepseekCard.querySelector('svg')).not.toBeNull()

    await user.click(claudeCard)
    expect(onBrandChange).toHaveBeenCalledWith('anthropic')

    // Inline tiered PricingTable
    const table = screen.getByTestId('pricing-tiered-table')
    expect(within(table).getByText('GPT-6 Astra')).toBeVisible()
    expect(within(table).getByText(astra.model_name)).toBeVisible()
    expect(within(table).getByText('1 – 272,000')).toBeVisible()
    expect(within(table).getByText('> 272,000')).toBeVisible()
    expect(within(table).getByText('¥7')).toBeVisible()
    expect(within(table).getByText('¥14')).toBeVisible()
    expect(within(table).getByText('¥35')).toBeVisible()
    expect(within(table).getByText('¥52.5')).toBeVisible()
    expect(within(table).getByText('¥0.7')).toBeVisible()
    expect(within(table).getByText('¥1.4')).toBeVisible()

    await user.click(within(table).getByText('GPT-6 Astra'))
    expect(onModelClick).toHaveBeenCalledWith(astra.model_name)
  })
})
