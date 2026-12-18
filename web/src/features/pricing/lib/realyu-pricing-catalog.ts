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
  isVideoModelName,
  resolveModelVendor,
  type RealYuVendorKey,
} from '@/lib/realyu-brand'
import { formatNumber } from '@/lib/format'

import type { ModelPriceCellOptions } from '../components/model-price-cell'
import { DEFAULT_TOKEN_UNIT } from '../constants'
import type { ParsedTier } from './billing-expr'
import {
  getDynamicDisplayGroupRatio,
  getDynamicPriceEntries,
  getDynamicPricingSummary,
  getDynamicPricingTiers,
  isTaskUsagePricingModel,
  isUnconfiguredTaskUsageModel,
  type DynamicPricingTier,
} from './dynamic-price'
import { isTokenBasedModel } from './model-helpers'
import { withBasePricing } from './plugin-pricing'
import { formatPrice, stripTrailingZeros } from './price'
import type { PricingModel } from '../types'

export type PricingModalityTab = 'all' | 'text' | 'image' | 'video' | 'audio'
export type PricingBrandTab =
  | 'all'
  | 'openai'
  | 'anthropic'
  | 'gemini'
  | 'deepseek'
  | 'other'

export function resolveModelModality(
  model: PricingModel
): Exclude<PricingModalityTab, 'all'> {
  const rawName = (model.model_name || '').trim().toLowerCase()
  const baseName = rawName.split('/').pop() || rawName

  if (
    model.output_modalities?.includes('video') ||
    isVideoModelName(baseName)
  ) {
    return 'video'
  }

  if (
    model.output_modalities?.includes('image') ||
    /^(?:gpt-image-|dall-e|imagen-|flux|midjourney|mj-|ideogram|recraft|cogview)/.test(
      baseName
    ) ||
    /^gemini-(?:.*-image(?:-|$)|nano-banana)/.test(baseName)
  ) {
    return 'image'
  }

  if (
    model.output_modalities?.includes('audio') ||
    /(?:^|[-_/])(?:whisper|tts-|gpt-4o-audio|gpt-audio|suno|udio|elevenlabs|minimax-speech|cosyvoice|fish-speech)/.test(
      baseName
    )
  ) {
    return 'audio'
  }

  return 'text'
}

export function resolvePricingBrand(
  model: PricingModel
): Exclude<RealYuVendorKey, 'video'> {
  return resolveModelVendor(model.model_name, model.vendor_name)
}

const SPECIAL_MODEL_TITLES: Record<string, string> = {
  'gemini-nano-banana-3': 'Nano Banana 3',
  'gemini-nano-banana-2.1': 'Nano Banana 2.1',
  'gemini-3-pro-image': 'Nano Banana Pro',
  'gemini-3.1-flash-image': 'Nano Banana 2',
}

export function formatRealYuModelTitle(modelName: string): string {
  const trimmed = (modelName || '').trim()
  if (!trimmed) return ''
  const lower = trimmed.toLowerCase().split('/').pop() || ''
  if (SPECIAL_MODEL_TITLES[lower]) {
    return SPECIAL_MODEL_TITLES[lower]
  }

  const gptMatch = /^gpt-(\d+(?:\.\d+)?)(?:-([a-z0-9-]+))?$/i.exec(lower)
  if (gptMatch && !lower.startsWith('gpt-image-')) {
    const ver = gptMatch[1]
    const rest = gptMatch[2]
      ? gptMatch[2]
          .split('-')
          .map((w) =>
            w.length <= 2
              ? w.toUpperCase()
              : `${w.charAt(0).toUpperCase()}${w.slice(1)}`
          )
          .join(' ')
      : ''
    return rest ? `GPT-${ver} ${rest}` : `GPT-${ver}`
  }

  const gptImageMatch =
    /^gpt-image-(\d+(?:\.\d+)?)(?:-([a-z0-9-]+))?$/i.exec(lower)
  if (gptImageMatch) {
    const ver = gptImageMatch[1]
    const rest = gptImageMatch[2]
      ? ` ${gptImageMatch[2]
          .split('-')
          .map((w) => `${w.charAt(0).toUpperCase()}${w.slice(1)}`)
          .join(' ')}`
      : ''
    return `GPT Image ${ver}${rest}`
  }

  if (lower.startsWith('claude-')) {
    const parts = lower.slice('claude-'.length).split('-')
    const words: string[] = ['Claude']
    let i = 0
    while (i < parts.length) {
      const curr = parts[i]
      const next = parts[i + 1]
      if (/^\d+$/.test(curr) && next && /^\d+$/.test(next) && next.length <= 2) {
        words.push(`${curr}.${next}`)
        i += 2
        continue
      }
      words.push(`${curr.charAt(0).toUpperCase()}${curr.slice(1)}`)
      i += 1
    }
    return words.join(' ')
  }

  if (lower.startsWith('gemini-')) {
    return lower
      .split('-')
      .map((w) =>
        w === 'xhigh'
          ? 'XHigh'
          : `${w.charAt(0).toUpperCase()}${w.slice(1)}`
      )
      .join(' ')
  }

  if (lower.startsWith('deepseek-')) {
    return lower
      .split('-')
      .map((w, idx) => {
        if (idx === 0) return 'DeepSeek'
        if (/^v?\d/i.test(w) || w === 'r1' || w === 'v3') {
          return w.toUpperCase()
        }
        return `${w.charAt(0).toUpperCase()}${w.slice(1)}`
      })
      .join(' ')
  }

  return trimmed
}

export interface InlineContextPriceTier {
  key: string
  contextLabel: string
  input: string
  output: string
  cacheRead: string
  isPrimary: boolean
}

function isParsedTokenTier(tier: DynamicPricingTier): tier is ParsedTier {
  return !Object.hasOwn(tier, 'unitPrices')
}

export function extractInlineContextPriceTiers(
  rawModel: PricingModel,
  options: ModelPriceCellOptions,
  locale: string
): InlineContextPriceTier[] | null {
  const model = withBasePricing(rawModel)
  if (isUnconfiguredTaskUsageModel(model) || isTaskUsagePricingModel(model)) {
    return null
  }

  const tokenUnit = options.tokenUnit ?? DEFAULT_TOKEN_UNIT
  const groupRatioMultiplier = getDynamicDisplayGroupRatio(
    model,
    options.selectedGroup
  )
  const dynamicOptions = {
    tokenUnit,
    priceRate: options.priceRate,
    usdExchangeRate: options.usdExchangeRate,
    showRechargePrice: options.showRechargePrice,
    groupRatioMultiplier,
  }

  const summary = getDynamicPricingSummary(model, dynamicOptions)
  if (summary) {
    if (
      summary.isSpecialExpression ||
      summary.isTaskUsage ||
      summary.isMixedBilling
    ) {
      return null
    }
    const rawTiers = getDynamicPricingTiers(model).filter(isParsedTokenTier)
    if (
      rawTiers.length === 0 ||
      rawTiers.some((tier) => tier.billingUnit === 'request')
    ) {
      return null
    }

    // Deduplicate identical time-branch tiers if time pricing is active, otherwise show context tiers
    let tiersToRender = rawTiers
    if (summary.isTimePricing) {
      if (summary.tier && isParsedTokenTier(summary.tier)) {
        tiersToRender = [summary.tier]
      } else {
        tiersToRender = rawTiers.slice(0, 1)
      }
    }

    const splitSet = new Set<number>()
    let hasUpperCond = false
    let hasLowerCond = false
    for (const tier of tiersToRender) {
      const cond = tier.conditions.find((c) => c.var === 'len' || c.var === 'p')
      if (!cond) continue
      if (cond.op === '<=' || cond.op === '<') {
        hasUpperCond = true
        const bound =
          cond.op === '<' ? Math.max(1, cond.value - 1) : cond.value
        if (bound > 0) splitSet.add(bound)
      } else if (cond.op === '>' || cond.op === '>=') {
        hasLowerCond = true
        const bound =
          cond.op === '>=' ? Math.max(0, cond.value - 1) : cond.value
        if (bound > 0) splitSet.add(bound)
      }
    }
    const splits = [...splitSet].sort((a, b) => a - b)

    const unsortedRows: Array<
      Omit<InlineContextPriceTier, 'isPrimary'> & {
        sortOrder: number
        originalIdx: number
      }
    > = []

    for (let idx = 0; idx < tiersToRender.length; idx++) {
      const tier = tiersToRender[idx]
      const entries = getDynamicPriceEntries(tier, dynamicOptions)
      const inputEntry = entries.find((e) => e.field === 'inputPrice')
      const outputEntry = entries.find((e) => e.field === 'outputPrice')
      const cacheEntry = entries.find((e) => e.field === 'cacheReadPrice')
      if (!inputEntry && !outputEntry) {
        return null
      }

      let contextLabel = model.context_length
        ? `1 – ${formatNumber(model.context_length, locale)}`
        : '—'
      let sortOrder = idx
      const lenCond = tier.conditions.find(
        (c) => c.var === 'len' || c.var === 'p'
      )
      if (lenCond) {
        if (lenCond.op === '<=' || lenCond.op === '<') {
          const upper =
            lenCond.op === '<' ? Math.max(1, lenCond.value - 1) : lenCond.value
          const splitIdx = splits.indexOf(upper)
          const lower = splitIdx > 0 ? splits[splitIdx - 1] + 1 : 1
          sortOrder = lower
          contextLabel = `${formatNumber(lower, locale)} – ${formatNumber(upper, locale)}`
        } else if (lenCond.op === '>' || lenCond.op === '>=') {
          const threshold =
            lenCond.op === '>=' ? Math.max(0, lenCond.value - 1) : lenCond.value
          const splitIdx = splits.indexOf(threshold)
          const nextUpper =
            splitIdx >= 0 && splitIdx + 1 < splits.length
              ? splits[splitIdx + 1]
              : null
          sortOrder = threshold + 1
          contextLabel =
            nextUpper !== null
              ? `${formatNumber(threshold + 1, locale)} – ${formatNumber(nextUpper, locale)}`
              : `> ${formatNumber(threshold, locale)}`
        }
      } else if (splits.length > 0) {
        const firstSplit = splits[0]
        const lastSplit = splits.at(-1) ?? firstSplit
        if (hasLowerCond && !hasUpperCond) {
          sortOrder = 1
          contextLabel = `1 – ${formatNumber(firstSplit, locale)}`
        } else {
          sortOrder = lastSplit + 1
          contextLabel = `> ${formatNumber(lastSplit, locale)}`
        }
      }

      unsortedRows.push({
        key: `${tier.label || 'tier'}-${idx}`,
        contextLabel,
        input: inputEntry ? inputEntry.formatted : '—',
        output: outputEntry ? outputEntry.formatted : '—',
        cacheRead: cacheEntry ? stripTrailingZeros(cacheEntry.formatted) : '—',
        sortOrder,
        originalIdx: idx,
      })
    }

    const rows: InlineContextPriceTier[] = unsortedRows
      .sort((a, b) => a.sortOrder - b.sortOrder || a.originalIdx - b.originalIdx)
      .map((row, sortedIdx) => ({
        key: row.key,
        contextLabel: row.contextLabel,
        input: row.input,
        output: row.output,
        cacheRead: row.cacheRead,
        isPrimary: sortedIdx === 0,
      }))

    return rows.length > 0 ? rows : null
  }

  if (!isTokenBasedModel(model) || !Number.isFinite(model.model_ratio)) {
    return null
  }

  return [
    {
      key: 'base',
      contextLabel: model.context_length
        ? `1 – ${formatNumber(model.context_length, locale)}`
        : '—',
      input: formatPrice(
        model,
        'input',
        tokenUnit,
        options.showRechargePrice,
        options.priceRate,
        options.usdExchangeRate,
        options.selectedGroup
      ),
      output: formatPrice(
        model,
        'output',
        tokenUnit,
        options.showRechargePrice,
        options.priceRate,
        options.usdExchangeRate,
        options.selectedGroup
      ),
      cacheRead:
        model.cache_ratio != null
          ? stripTrailingZeros(
              formatPrice(
                model,
                'cache',
                tokenUnit,
                options.showRechargePrice,
                options.priceRate,
                options.usdExchangeRate,
                options.selectedGroup
              )
            )
          : '—',
      isPrimary: true,
    },
  ]
}
