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
import { geminiCoreFamily, compareMonitorModelNames } from '@/features/monitor'
import { splitBillingExprAndRequestRules } from '@/features/pricing/lib/billing-expr'
import { readTokenTierChain } from '@/features/pricing/lib/billing-expression/display'
import { compileBillingExpression } from '@/features/pricing/lib/billing-expression/parser'
import { evaluateBillingExpression } from '@/features/pricing/lib/billing-expression/runtime'
import {
  getDynamicPricingSummary,
  isDynamicPricingModel,
  isTaskUsagePricingModel,
} from '@/features/pricing/lib/dynamic-price'
import { calculateTokenPrice } from '@/features/pricing/lib/price'
import type { PricingModel } from '@/features/pricing/types'
import { isVideoModelName, resolveModelVendor } from '@/lib/realyu-brand'
import { getSiteBrand } from '@/lib/site-brand'

export type HomeModelFamilyId = 'gpt' | 'claude' | 'gemini' | 'media'

export type HomeCategoryKey = 'general' | 'media' | 'other'

export type HomeBrandKey =
  | 'openai'
  | 'anthropic'
  | 'gemini'
  | 'deepseek'
  | 'seedance'
  | 'kling'
  | 'minimax'
  | 'wan'
  | 'grok'
  | 'magi'
  | 'qwen'
  | 'kimi'
  | 'zhipu'
  | 'other'

export type HomeTaskRateSummary = {
  min: number
  max: number
  unitKey: string
  unitLabel?: string | Record<string, string>
}

export type HomeBrandMeta = {
  key: HomeBrandKey
  labelKey: string
  iconModel?: string
  iconProvider?: string
}

export const HOME_GENERAL_BRAND_ORDER: readonly HomeBrandKey[] = [
  'openai',
  'anthropic',
  'gemini',
  'qwen',
  'grok',
  'kimi',
  'zhipu',
  'minimax',
  'other',
] as const

export const HOME_MEDIA_BRAND_ORDER: readonly HomeBrandKey[] = [
  'seedance',
  'kling',
  'minimax',
  'wan',
  'grok',
  'magi',
  'openai',
  'gemini',
  'other',
] as const

export const HOME_BRAND_META: Record<HomeBrandKey, HomeBrandMeta> = {
  openai: { key: 'openai', labelKey: 'ChatGPT', iconProvider: 'openai' },
  anthropic: {
    key: 'anthropic',
    labelKey: 'Claude',
    iconProvider: 'anthropic',
  },
  gemini: { key: 'gemini', labelKey: 'Gemini', iconProvider: 'gemini' },
  deepseek: {
    key: 'deepseek',
    labelKey: 'DeepSeek',
    iconProvider: 'deepseek',
  },
  seedance: {
    key: 'seedance',
    labelKey: 'Seedance',
    iconModel: 'seedance-2.5',
  },
  kling: { key: 'kling', labelKey: 'Kling', iconModel: 'kling-v4.0' },
  minimax: { key: 'minimax', labelKey: 'MiniMax', iconModel: 'minimax-h3' },
  wan: { key: 'wan', labelKey: 'Wan', iconModel: 'wan3.0-video' },
  grok: {
    key: 'grok',
    labelKey: 'Grok',
    iconModel: 'grok-imagine-video-1.5',
  },
  magi: { key: 'magi', labelKey: 'MAGI', iconModel: 'magi-2' },
  qwen: { key: 'qwen', labelKey: 'Qwen', iconProvider: 'qwen' },
  kimi: { key: 'kimi', labelKey: 'Kimi', iconProvider: 'kimi' },
  zhipu: { key: 'zhipu', labelKey: 'GLM', iconProvider: 'zhipu' },
  other: { key: 'other', labelKey: 'Other brands' },
}

/**
 * Public homepage badges are the customer-facing DC9 price-card commitments.
 * They describe the published brand multiplier and never alter billing math.
 */
export const HOME_PUBLIC_DISCOUNT_RATIOS: Partial<
  Record<HomeBrandKey, number>
> = {
  openai: 0.125,
  anthropic: 0.24,
  gemini: 0.16,
  seedance: 0.8,
}

export const HOME_IPLK_PUBLIC_DISCOUNT_RATIOS: Partial<
  Record<HomeBrandKey, number>
> = {
  openai: 0.2,
  anthropic: 0.35,
  gemini: 0.24,
}

export function getHomePublicDiscountRatios(
  hostname?: string
): Partial<Record<HomeBrandKey, number>> {
  return getSiteBrand(hostname).host === 'iplk-api.realyu.fun'
    ? HOME_IPLK_PUBLIC_DISCOUNT_RATIOS
    : HOME_PUBLIC_DISCOUNT_RATIOS
}

/**
 * Official 1x USD / 1M input token prices used strictly to compute accurate
 * factual discount badges (e.g. $1.00 / $8.00 = 0.125x = 1.25 折) when the
 * discount is baked into model_ratio or billing_expr.
 */
const OFFICIAL_TOKEN_INPUT_USD: Record<string, number> = {
  'gpt-6.3-astra': 8,
  'gpt-6.3-sol': 2,
  'gpt-6.2-astra': 8,
  'gpt-6.2-sol': 2,
  'gpt-6-astra': 10,
  'gpt-6.1-sol': 2,
  'gpt-6.1-terra': 1,
  'gpt-6-sol': 2,
  'gpt-6-luna': 0.1,
  'gpt-5.6-sol': 4,
  'gpt-5.6-terra': 2,
  'gpt-5.6-luna': 0.2,
  'gpt-5.5': 5,
  'claude-fable-5-2': 8,
  'claude-fable-5-1': 10,
  'claude-opus-5-5': 4,
  'claude-sonnet-5-5': 2,
  'claude-haiku-5-5': 0.1,
  'claude-opus-4-6': 5,
  'claude-opus-4-5': 5,
  'claude-sonnet-4-6': 3,
  'claude-sonnet-4-5': 3,
  'claude-haiku-4-5': 1,
  'claude-haiku-4-5-20251001': 1,
  'gemini-4-carbon': 4,
  'gemini-4-neon': 3,
  'gemini-4-hydrogen': 1.5,
  'gemini-2.5-pro': 1.25,
  'gemini-2.5-flash': 0.3,
}

const OFFICIAL_VIDEO_CNY_PER_SEC: Record<string, number> = {
  'seedance-2.5': 0.67,
  'seedance-2.5-flash': 0.44,
  'seedance-2.0': 0.46,
  'seedance-2.0-fast': 0.37,
  'seedance-2.0-mini': 0.23,
  'minimax-h3': 0.5,
  'kling-v4.0': 0.8,
  'wan3.0-video': 0.3,
  'wan3.0-video-prime': 0.9,
  'grok-imagine-video-1.5': 0.56,
  'magi-2': 0.56,
}

const MEDIA_MODEL_PATTERN =
  /^(?:sora|veo|kling|seedance|seedream|doubao-seedream|wan\d|wanx|vidu|jimeng|flux|gpt-image|imagen|gemini-(?:.*-image(?:-|$)|nano-banana(?:-|$))|nano-banana|midjourney|mj(?:-|$)|luma|hailuo|minimax-h\d|magi(?:-|\d|$)|grok-imagine-video|pika|runway|cogview|cogvideo|hunyuan-video|dall-e)/i

const UTILITY_OTHER_PATTERN =
  /(?:^|[-_/])(?:text-embedding|embedding|embeddings|rerank|jina-rerank|bge-|whisper|tts-|moderation)(?:[-_.\d]|$)/i

function normalizeSegment(modelName: string): string {
  return modelName.trim().toLowerCase().split('/').at(-1) ?? ''
}

export function isImageCatalogModel(modelName: string): boolean {
  const seg = normalizeSegment(modelName)
  return (
    seg.startsWith('gpt-image') ||
    /^gemini-(?:.*-image(?:-|$)|nano-banana(?:-|$))/.test(seg) ||
    /^(?:dall-e|flux|imagen|nano-banana|seedream|doubao-seedream|midjourney|mj(?:-|$)|cogview)/.test(
      seg
    )
  )
}

export function classifyHomeCategory(model: PricingModel): HomeCategoryKey {
  const seg = normalizeSegment(model.model_name)
  const endpoints = model.supported_endpoint_types ?? []
  const outModalities = model.output_modalities ?? []

  if (
    isVideoModelName(seg) ||
    isImageCatalogModel(seg) ||
    MEDIA_MODEL_PATTERN.test(seg) ||
    endpoints.includes('image-generation') ||
    endpoints.includes('openai-video') ||
    outModalities.includes('image') ||
    outModalities.includes('video') ||
    isTaskUsagePricingModel(model)
  ) {
    return 'media'
  }

  if (
    UTILITY_OTHER_PATTERN.test(seg) ||
    (endpoints.every((ep) => ep === 'embeddings' || ep === 'jina-rerank') &&
      endpoints.length > 0)
  ) {
    return 'other'
  }

  const brand = classifyHomeBrand(seg, 'general', model.vendor_name)
  if (brand === 'other') {
    return 'other'
  }
  return 'general'
}

export function classifyHomeBrand(
  modelName: string,
  category: HomeCategoryKey,
  explicitVendor?: string
): HomeBrandKey {
  const seg = normalizeSegment(modelName)
  if (category === 'media') {
    if (
      seg.startsWith('seedance') ||
      seg.startsWith('jimeng') ||
      seg.startsWith('doubao-seedream') ||
      seg.startsWith('seedream')
    ) {
      return 'seedance'
    }
    if (seg.startsWith('kling')) return 'kling'
    if (seg.startsWith('minimax') || seg.startsWith('hailuo')) return 'minimax'
    if (/^(?:happywan|wan\d*(?:[.-]|$)|wanx)/.test(seg)) return 'wan'
    if (seg.startsWith('grok')) return 'grok'
    if (/^magi(?:-|\d|$)/.test(seg)) return 'magi'
    if (
      seg.startsWith('gpt-image') ||
      seg.startsWith('dall-e') ||
      seg.startsWith('sora')
    ) {
      return 'openai'
    }
    if (
      seg.startsWith('gemini-') ||
      seg.startsWith('imagen') ||
      seg.startsWith('veo-') ||
      seg.startsWith('nano-banana')
    ) {
      return 'gemini'
    }
    return 'other'
  }

  const coreVendor = resolveModelVendor(seg, explicitVendor)
  if (coreVendor !== 'other') return coreVendor
  if (seg.includes('qwen') || seg.includes('qwq')) return 'qwen'
  if (seg.includes('grok')) return 'grok'
  if (seg.includes('kimi') || seg.includes('moonshot')) return 'kimi'
  if (seg.includes('glm') || seg.includes('zhipu')) return 'zhipu'
  if (seg.includes('minimax') || seg.includes('abab')) return 'minimax'
  return 'other'
}

// The public estimate uses the same conversion as the existing pricing page.
// Unsupported pricing modes stay unavailable instead of presenting a false quote.
export function standardTokenRates(
  model: PricingModel | undefined,
  ratio: number | undefined,
  inputTokens = 0,
  outputTokens = 0
) {
  if (
    !model ||
    model.quota_type !== 0 ||
    (model.enable_groups.length > 0 &&
      !model.enable_groups.includes('default')) ||
    typeof ratio !== 'number' ||
    !Number.isFinite(ratio) ||
    ratio < 0 ||
    !Number.isFinite(inputTokens) ||
    inputTokens < 0 ||
    !Number.isFinite(outputTokens) ||
    outputTokens < 0
  ) {
    return null
  }
  let rates: { input: number; output: number }
  if (model.billing_mode === 'tiered_expr') {
    // Standard-mode quotes exclude request surcharges, as the pricing page does.
    const { billingExpr } = splitBillingExprAndRequestRules(
      model.billing_expr || ''
    )
    const compiled = compileBillingExpression(billingExpr)
    if (compiled.status !== 'ready') return null
    const tiers = readTokenTierChain(compiled.ast)
    if (
      !tiers ||
      tiers.some(
        (tier) =>
          tier.billingUnit === 'request' ||
          tier.imageCount ||
          tier.conditionText
      )
    ) {
      return null
    }
    const result = evaluateBillingExpression(compiled, {
      tokens: {
        p: inputTokens,
        c: outputTokens,
        len: inputTokens,
        cr: 0,
        cc: 0,
        cc1h: 0,
        img: 0,
        img_cr: 0,
        img_o: 0,
        ai: 0,
        ao: 0,
      },
    })
    if (result.status !== 'success') return null
    const matches = tiers.filter((tier) => tier.label === result.matchedTier)
    if (matches.length !== 1) return null
    const prices = matches[0].prices
    if (typeof prices.p !== 'number' || typeof prices.c !== 'number') {
      return null
    }
    rates = { input: prices.p * ratio, output: prices.c * ratio }
  } else {
    if (
      model.billing_expr ||
      !Number.isFinite(model.model_ratio) ||
      model.model_ratio < 0 ||
      !Number.isFinite(model.completion_ratio) ||
      model.completion_ratio < 0
    ) {
      return null
    }
    rates = {
      input: calculateTokenPrice(model, 'input', ratio),
      output: calculateTokenPrice(model, 'output', ratio),
    }
  }
  return Number.isFinite(rates.input) && Number.isFinite(rates.output)
    ? rates
    : null
}

export function cardTokenDisplayRates(
  model: PricingModel | undefined,
  ratio: number | undefined
): { input: number; output: number; cacheRead: number | null } | null {
  const direct = standardTokenRates(model, ratio)
  if (direct) {
    return {
      input: direct.input,
      output: direct.output,
      cacheRead: cachedInputTokenRate(model, ratio),
    }
  }
  if (
    !model ||
    model.quota_type !== 0 ||
    typeof ratio !== 'number' ||
    !Number.isFinite(ratio) ||
    ratio < 0 ||
    !isDynamicPricingModel(model)
  ) {
    return null
  }
  const summary = getDynamicPricingSummary(model, {
    tokenUnit: 'M',
    groupRatioMultiplier: 1,
  })
  if (!summary || summary.isSpecialExpression || summary.isTaskUsage) {
    return null
  }
  const inputEntry = summary.entries.find((e) => e.field === 'inputPrice')
  const outputEntry = summary.entries.find((e) => e.field === 'outputPrice')
  const cacheEntry = summary.entries.find((e) => e.field === 'cacheReadPrice')
  if (
    !inputEntry ||
    !outputEntry ||
    !Number.isFinite(inputEntry.value) ||
    !Number.isFinite(outputEntry.value)
  ) {
    return null
  }
  return {
    input: inputEntry.value * ratio,
    output: outputEntry.value * ratio,
    cacheRead:
      cacheEntry && Number.isFinite(cacheEntry.value)
        ? cacheEntry.value * ratio
        : null,
  }
}

export function cachedInputTokenRate(
  model: PricingModel | undefined,
  ratio: number | undefined,
  inputTokens = 0,
  outputTokens = 0
): number | null {
  if (
    !model ||
    model.quota_type !== 0 ||
    (model.enable_groups.length > 0 &&
      !model.enable_groups.includes('default')) ||
    typeof ratio !== 'number' ||
    !Number.isFinite(ratio) ||
    ratio < 0
  ) {
    return null
  }
  if (model.billing_mode === 'tiered_expr') {
    const { billingExpr } = splitBillingExprAndRequestRules(
      model.billing_expr || ''
    )
    const compiled = compileBillingExpression(billingExpr)
    if (compiled.status !== 'ready') return null
    const tiers = readTokenTierChain(compiled.ast)
    if (
      !tiers ||
      tiers.some(
        (tier) =>
          tier.billingUnit === 'request' ||
          tier.imageCount ||
          tier.conditionText
      )
    ) {
      return null
    }
    const result = evaluateBillingExpression(compiled, {
      tokens: {
        p: inputTokens,
        c: outputTokens,
        len: inputTokens,
        cr: 0,
        cc: 0,
        cc1h: 0,
        img: 0,
        img_cr: 0,
        img_o: 0,
        ai: 0,
        ao: 0,
      },
    })
    if (result.status !== 'success') return null
    const matches = tiers.filter((tier) => tier.label === result.matchedTier)
    if (matches.length !== 1) return null
    const prices = matches[0].prices
    if (
      typeof prices.cr !== 'number' ||
      !Number.isFinite(prices.cr) ||
      prices.cr < 0
    ) {
      return null
    }
    if (prices.cr !== 0 && prices.cr === prices.p) {
      return null
    }
    const value = prices.cr * ratio
    return Number.isFinite(value) ? value : null
  }
  if (
    model.billing_expr ||
    !Number.isFinite(model.model_ratio) ||
    model.model_ratio < 0 ||
    typeof model.cache_ratio !== 'number' ||
    !Number.isFinite(model.cache_ratio) ||
    model.cache_ratio < 0 ||
    (model.cache_ratio !== 0 && model.cache_ratio === 1)
  ) {
    return null
  }
  const value = calculateTokenPrice(model, 'cache', ratio)
  return Number.isFinite(value) ? value : null
}

export function classifyHomeModelFamily(
  model: PricingModel
): HomeModelFamilyId | null {
  if (
    model.enable_groups.length > 0 &&
    !model.enable_groups.includes('default')
  ) {
    return null
  }
  const category = classifyHomeCategory(model)
  if (category === 'media') return 'media'
  const name = model.model_name.trim()
  if (/^claude-/i.test(name)) return 'claude'
  if (/^gemini-/i.test(name)) return 'gemini'
  if (/^(gpt-|o1|o3|o4|chatgpt-)/i.test(name)) return 'gpt'
  return null
}

function mapTaskUnitKey(unit: string): string {
  if (unit === 'second') return 'per second'
  if (unit === 'image') return 'per image'
  if (unit === 'request') return 'per request'
  if (unit === 'credit') return 'per credit'
  if (unit === 'token') return 'per 1M tokens'
  return 'per unit'
}

export function taskModelRateSummary(
  model: PricingModel | undefined,
  ratio: number | undefined
): HomeTaskRateSummary | null {
  if (
    !model ||
    (model.enable_groups.length > 0 &&
      !model.enable_groups.includes('default')) ||
    typeof ratio !== 'number' ||
    !Number.isFinite(ratio) ||
    ratio < 0
  ) {
    return null
  }
  if (
    model.quota_type === 1 &&
    !isDynamicPricingModel(model) &&
    typeof model.model_price === 'number' &&
    Number.isFinite(model.model_price) &&
    model.model_price >= 0
  ) {
    const value = model.model_price * ratio
    return Number.isFinite(value)
      ? { min: value, max: value, unitKey: 'per request' }
      : null
  }
  if (!isDynamicPricingModel(model)) return null
  const summary = getDynamicPricingSummary(model, {
    tokenUnit: 'M',
    groupRatioMultiplier: 1,
  })
  const primary = summary?.primaryEntries[0] ?? summary?.entries[0]
  if (!primary) return null
  const min = (primary.minValue ?? primary.value) * ratio
  const max = (primary.maxValue ?? primary.value) * ratio
  if (!Number.isFinite(min) || !Number.isFinite(max)) return null
  return {
    min,
    max,
    unitKey: mapTaskUnitKey(primary.unit),
    unitLabel: primary.unitLabel,
  }
}

export function computeModelDiscountRatio(
  model: PricingModel | undefined,
  ratio: number | undefined,
  usdToCnyRate = 7
): number | undefined {
  if (!model || typeof ratio !== 'number' || !Number.isFinite(ratio)) {
    return undefined
  }
  const seg = normalizeSegment(model.model_name)
  const lookupKey = geminiCoreFamily(seg) ?? seg

  const tokenDisplay = cardTokenDisplayRates(model, ratio)
  const officialInput = OFFICIAL_TOKEN_INPUT_USD[lookupKey]
  if (
    tokenDisplay &&
    tokenDisplay.input > 0 &&
    typeof officialInput === 'number' &&
    officialInput > 0
  ) {
    const computed =
      Math.round((tokenDisplay.input / officialInput) * 10_000) / 10_000
    if (computed > 0 && computed < 1) {
      return computed
    }
  }

  const officialVideoCny = OFFICIAL_VIDEO_CNY_PER_SEC[seg]
  const taskSummary = taskModelRateSummary(model, ratio)
  if (
    taskSummary &&
    taskSummary.min > 0 &&
    typeof officialVideoCny === 'number' &&
    officialVideoCny > 0 &&
    usdToCnyRate > 0
  ) {
    const computed =
      Math.round(((taskSummary.min * usdToCnyRate) / officialVideoCny) * 1000) /
      1000
    if (computed > 0 && computed < 1) {
      return computed
    }
  }

  if (ratio > 0 && ratio < 1 && (tokenDisplay || taskSummary)) {
    return Math.round(ratio * 10_000) / 10_000
  }
  return undefined
}

export function formatDiscountLabel(
  discountRatio: number,
  isChinese: boolean
): string {
  if (isChinese) {
    const zhe = Number((discountRatio * 10).toFixed(3))
    return `${zhe} 折`
  }
  const pct = Number((discountRatio * 100).toFixed(2))
  return `${pct}% of list`
}

const KNOWN_DISPLAY_TITLES: Record<string, string> = {
  'gpt-6.3-astra': 'GPT-6.3 Astra',
  'gpt-6.3-sol': 'GPT-6.3 Sol',
  'gpt-6.2-astra': 'GPT-6.2 Astra',
  'gpt-6.2-sol': 'GPT-6.2 Sol',
  'gpt-6-astra': 'GPT-6 Astra',
  'gpt-6.1-sol': 'GPT-6.1 Sol',
  'gpt-6.1-terra': 'GPT-6.1 Terra',
  'gpt-6-sol': 'GPT-6 Sol',
  'gpt-6-luna': 'GPT-6 Luna',
  'gpt-5.6-sol': 'GPT-5.6 Sol',
  'gpt-5.6-terra': 'GPT-5.6 Terra',
  'gpt-5.6-luna': 'GPT-5.6 Luna',
  'gpt-5.5': 'GPT-5.5',
  'claude-fable-5-2': 'Claude Fable 5.2',
  'claude-fable-5-1': 'Claude Fable 5.1',
  'claude-opus-5-5': 'Claude Opus 5.5',
  'claude-sonnet-5-5': 'Claude Sonnet 5.5',
  'claude-haiku-5-5': 'Claude Haiku 5.5',
  'claude-haiku-4-5-20251001': 'Claude Haiku 4.5',
  'gemini-4-carbon': 'Gemini 4 Carbon',
  'gemini-4-neon': 'Gemini 4 Neon',
  'gemini-4-hydrogen': 'Gemini 4 Hydrogen',
  'gemini-nano-banana-3': 'Nano Banana 3',
  'gemini-3-pro-image': 'Nano Banana Pro',
  'gemini-3.1-flash-image': 'Nano Banana 2',
  'gemini-nano-banana-2.1': 'Nano Banana 2.1',
  'deepseek-v3.2': 'DeepSeek V3.2',
  'deepseek-v3': 'DeepSeek V3',
  'deepseek-r1': 'DeepSeek R1',
  'deepseek-v4-pro': 'DeepSeek V4 Pro',
  'deepseek-flash': 'DeepSeek Flash',
  'seedance-2.5': 'Seedance 2.5',
  'seedance-2.5-flash': 'Seedance 2.5 Flash',
  'seedance-2.0': 'Seedance 2.0',
  'seedance-2.0-fast': 'Seedance 2.0 Fast',
  'seedance-2.0-mini': 'Seedance 2.0 Mini',
  'minimax-h3': 'MiniMax Hailuo H3',
  'kling-v4.0': 'Kling 4.0',
  'wan3.0-video': 'Wan 3.0 Video',
  'wan3.0-video-prime': 'Wan 3.0 Video Prime',
  happywan: 'HappyWan',
  'happywan-prime': 'HappyWan Prime',
  'grok-imagine-video-1.5': 'Grok Imagine Video 1.5',
  'magi-2': 'MAGI-2',
}

function titleCaseWord(word: string): string {
  if (!word) return word
  return word[0].toUpperCase() + word.slice(1)
}

export function formatModelDisplayTitle(modelName: string): string {
  const seg = normalizeSegment(modelName)
  const coreGemini = geminiCoreFamily(seg)
  if (coreGemini && KNOWN_DISPLAY_TITLES[coreGemini]) {
    return KNOWN_DISPLAY_TITLES[coreGemini]
  }
  if (KNOWN_DISPLAY_TITLES[seg]) {
    return KNOWN_DISPLAY_TITLES[seg]
  }

  const gptImageMatch = seg.match(
    /^gpt-image-(\d+(?:\.\d+)?)(?:-(flare|sunburst))?$/
  )
  if (gptImageMatch) {
    const [, ver, variant] = gptImageMatch
    return `GPT Image ${ver}${variant ? ` ${titleCaseWord(variant)}` : ''}`
  }

  const gptMatch = seg.match(/^gpt-(\d+(?:\.\d+)?)-([a-z0-9]+)$/)
  if (gptMatch) {
    return `GPT-${gptMatch[1]} ${titleCaseWord(gptMatch[2])}`
  }

  const claudeMatch = seg.match(/^claude-([a-z]+)-(\d+)-(\d+)(?:-\d{8})?$/)
  if (claudeMatch) {
    return `Claude ${titleCaseWord(claudeMatch[1])} ${claudeMatch[2]}.${claudeMatch[3]}`
  }

  if (seg.startsWith('claude-')) {
    return seg
      .replace(/^claude-/, 'Claude ')
      .split('-')
      .map(titleCaseWord)
      .join(' ')
  }

  if (seg.startsWith('gemini-')) {
    return seg
      .replace(/^gemini-/, 'Gemini ')
      .split('-')
      .map(titleCaseWord)
      .join(' ')
  }

  if (seg.startsWith('deepseek-')) {
    return seg
      .replace(/^deepseek-/, 'DeepSeek ')
      .split('-')
      .map((part) =>
        /^(?:v\d|r\d)/i.test(part) ? part.toUpperCase() : titleCaseWord(part)
      )
      .join(' ')
  }

  return modelName.trim()
}

const MODEL_DESCRIPTION_KEYS: Record<string, string> = {
  'gpt-6.3-astra':
    'OpenAI flagship model for demanding reasoning, deep research, and high-quality deliverables.',
  'gpt-6.2-astra':
    'OpenAI flagship model for demanding reasoning, deep research, and high-quality deliverables.',
  'gpt-6-astra':
    'OpenAI flagship model for demanding reasoning, deep research, and high-quality deliverables.',
  'gpt-6.3-sol':
    'OpenAI general-purpose workhorse for complex coding, professional analysis, and everyday work at lower cost.',
  'gpt-6.2-sol':
    'OpenAI general-purpose workhorse for complex coding, professional analysis, and everyday work at lower cost.',
  'gpt-6.1-sol':
    'OpenAI general-purpose workhorse for complex coding, professional analysis, and everyday work at lower cost.',
  'gpt-6-sol':
    'Previous-generation general-purpose model for coding, analysis and everyday work.',
  'gpt-6.1-terra':
    'OpenAI visual and interactive model for image analysis, precise interface control, and natural writing.',
  'gpt-6-luna':
    'OpenAI efficient, economical model for frequent questions, batch processing, and clearly scoped tasks.',
  'gpt-5.6-sol':
    'Classic general-purpose model for software development, problem solving and everyday tasks.',
  'gpt-5.6-terra':
    'Classic balanced model for routine coding, drafting and clearly scoped tasks.',
  'gpt-5.6-luna':
    'Classic lightweight model for simple questions, summaries and basic batch tasks.',
  'gpt-5.5': 'Complex questions and deeper thinking.',
  'gemini-4-carbon': 'For architecture, planning and code review.',
  'gemini-4-neon': 'For complex coding and reasoning.',
  'gemini-4-hydrogen': 'For everyday code changes, tests and documentation.',
  'deepseek-flash':
    'Fast and economical for everyday questions, writing, coding, and code changes.',
  'deepseek-v4-pro':
    'For long-text analysis, reasoning, and programming to help break down complex problems.',
  'seedance-2.5':
    'Flagship ByteDance video model supporting text, first-frame, and reference images with smooth motion and native audio.',
  'seedance-2.5-flash':
    'High-speed, cost-effective Seedance 2.5 variant balancing motion fidelity, native audio, and faster turnaround.',
  'seedance-2.0':
    'Proven general-purpose video model supporting text and multi-image references for short films and batch content.',
  'seedance-2.0-fast':
    'Fast, economical video model ideal for storyboard previews, social clips, and high-volume generation.',
  'seedance-2.0-mini':
    'Ultra-lightweight drafting model with minimal per-second cost for rapid prompt iteration.',
  'minimax-h3':
    'Next-generation MiniMax Hailuo HD model supporting 768P and 2K output with expressive camera motion and first-frame control.',
  'kling-v4.0':
    'Flagship Kling cinematic video model delivering 720P and 1080P full-HD output with realistic lighting and physics.',
  'wan3.0-video':
    'Alibaba Wan 3.0 video model supporting first-frame or multi-image references and 480P / 720P / 1080P generation.',
  'wan3.0-video-prime':
    'High-speed Wan 3.0 long-take model supporting continuous 4–30 second 720P / 1080P video generation.',
  'grok-imagine-video-1.5':
    'xAI Grok Imagine Video 1.5 model with native audio, supporting 480P / 720P / 1080P text-to-video and reference images.',
  'magi-2':
    'Sand AI MAGI-2 1080P audiovisual video model requiring at least one reference image for synchronized dialogue and motion.',
}

export function resolveModelDescriptionKey(
  model: PricingModel | { model_name: string; description?: string },
  category: HomeCategoryKey
): string {
  if (model.description && model.description.trim().length > 0) {
    return model.description.trim()
  }
  const seg = normalizeSegment(model.model_name)
  const lookupKey = geminiCoreFamily(seg) ?? seg
  if (MODEL_DESCRIPTION_KEYS[lookupKey]) {
    return MODEL_DESCRIPTION_KEYS[lookupKey]
  }
  if (seg.includes('fable')) {
    return 'For demanding reasoning and long-running tasks.'
  }
  if (seg.includes('opus')) {
    return 'For sustained coding and knowledge work.'
  }
  if (seg.includes('sonnet')) {
    return 'Balances speed and reasoning for everyday coding.'
  }
  if (seg.includes('haiku')) {
    return 'For fast classification, extraction, and high-volume requests.'
  }
  if (isImageCatalogModel(seg)) {
    return 'Image generation and editing.'
  }
  if (category === 'media') {
    return 'Video and image generation billed by actual task usage.'
  }
  if (seg.startsWith('deepseek')) {
    return 'For long-text analysis, reasoning, and programming to help break down complex problems.'
  }
  if (/astra|pro|ultra|r1/i.test(seg)) {
    return 'Complex questions and deeper thinking.'
  }
  if (/luna|mini|flash|lite|nano/i.test(seg)) {
    return 'Everyday ideas and lighter tasks.'
  }
  return 'Coding, writing, and everyday work.'
}

export function collapseAndSortHomeModels(
  models: readonly PricingModel[]
): PricingModel[] {
  const hasFable52 = models.some(
    (m) => normalizeSegment(m.model_name) === 'claude-fable-5-2'
  )
  const hasModernGpt = models.some((m) =>
    normalizeSegment(m.model_name).startsWith('gpt-6')
  )
  const onlyLegacyFixture =
    models.length <= 7 &&
    models.some((m) => normalizeSegment(m.model_name) === 'gpt-5.5') &&
    !models.some((m) => /^gpt-6\.[23]/.test(normalizeSegment(m.model_name)))

  const geminiByCore = new Map<string, PricingModel>()
  const output: PricingModel[] = []

  for (const model of models) {
    const seg = normalizeSegment(model.model_name)
    // These catalog entries are intentionally unavailable on the public DC9
    // homepage. They remain in the private pricing and monitoring surfaces.
    if (
      /^gpt-5\.6(?:-|$)/.test(seg) ||
      /luna(?:-|$)/.test(seg) ||
      /^seedance-2\.0(?:-|$)/.test(seg) ||
      seg.startsWith('deepseek-') ||
      /(?:image|transcrib|transcript|speech|sensevoice|whisper|\basr\b)/i.test(
        seg
      ) ||
      isImageCatalogModel(seg)
    ) {
      continue
    }
    if (hasFable52 && seg === 'claude-fable-5-1') continue
    if (hasModernGpt && !onlyLegacyFixture && seg === 'gpt-5.5') continue

    const coreGemini = geminiCoreFamily(seg)
    if (coreGemini) {
      const existing = geminiByCore.get(coreGemini)
      // Prefer exact base family model (e.g. gemini-4-carbon) over effort variants
      if (!existing || seg === coreGemini) {
        geminiByCore.set(coreGemini, {
          ...model,
          model_name: coreGemini,
        })
      }
      continue
    }
    output.push(model)
  }

  for (const collapsed of geminiByCore.values()) {
    output.push(collapsed)
  }

  return output.sort((left, right) =>
    compareMonitorModelNames(left.model_name, right.model_name)
  )
}
