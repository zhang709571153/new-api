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
import { useMemo } from 'react'

import { useStatus } from '@/hooks/use-status'
import { requireServerSuccess } from '@/lib/server-error-message'
import { getSiteBrand } from '@/lib/site-brand'

import { getPricing } from '../api'
import { IPLK_API_PRICING_OVERRIDES } from '../lib/iplk-api-pricing-overrides'
import type { PricingModel } from '../types'

function minConfiguredGroupRatio(model: PricingModel): number {
  const enabled = Array.isArray(model.enable_groups) ? model.enable_groups : []
  const ratios = enabled
    .map((group) => model.group_ratio?.[group])
    .filter((ratio): ratio is number => Number.isFinite(ratio))
  return Math.min(...ratios, 1)
}

function priceTerm(variable: string, price: number | null | undefined, ratio: number): string | null {
  if (price == null || !Number.isFinite(price)) return null
  const coefficient = Number((price / ratio).toPrecision(12))
  return `${variable} * ${coefficient}`
}

function buildIplkApiExpression(
  model: PricingModel,
  override: (typeof IPLK_API_PRICING_OVERRIDES)[string]
): string {
  const ratio = minConfiguredGroupRatio(model)
  const terms = (entry: typeof override) =>
    [
      priceTerm('p', entry.input_price, ratio),
      priceTerm('c', entry.output_price, ratio),
      priceTerm('cr', entry.cache_read_price, ratio),
      priceTerm('cc', entry.cache_write_price, ratio),
      priceTerm('cc1h', entry.cache_write_1h_price, ratio),
    ]
      .filter((term): term is string => Boolean(term))
      .join(' + ')

  if (override.intervals && override.intervals.length > 1) {
    const [first, second] = override.intervals
    const firstTerms = terms({ ...override, ...first })
    const secondTerms = terms({ ...override, ...second })
    const boundary = first.max_tokens ?? second.min_tokens
    return `len <= ${boundary} ? tier("standard", ${firstTerms}) : tier("long_context", ${secondTerms})`
  }
  return `tier("base", ${terms(override)})`
}

function applyIplkApiPricing(model: PricingModel): PricingModel {
  if (getSiteBrand().host !== 'iplk-api.realyu.fun') return model
  const override = IPLK_API_PRICING_OVERRIDES[model.model_name]
  if (!override) return model
  return {
    ...model,
    billing_mode: 'tiered_expr',
    billing_expr: buildIplkApiExpression(model, override),
  }
}

export function usePricingData(enabled = true) {
  const { status } = useStatus()

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ['pricing'],
    queryFn: async () => requireServerSuccess(await getPricing()),
    staleTime: 5 * 60 * 1000,
    enabled,
  })

  // Ensure rates never reach zero to prevent division errors
  const priceRate = useMemo(
    () => Math.max((status?.price as number) ?? 1, 0.001),
    [status?.price]
  )
  const usdExchangeRate = useMemo(
    () => Math.max((status?.usd_exchange_rate as number) ?? priceRate, 0.001),
    [status?.usd_exchange_rate, priceRate]
  )

  const models = useMemo(() => {
    if (!data?.data || !data?.vendors) return []

    const vendorMap = new Map(data.vendors.map((v) => [v.id, v]))

    return data.data.map((model) => {
      const vendor = model.vendor_id
        ? vendorMap.get(model.vendor_id)
        : undefined
      return applyIplkApiPricing({
        ...model,
        key: model.model_name,
        vendor_name: vendor?.name,
        vendor_icon: vendor?.icon,
        vendor_description: vendor?.description,
        group_ratio: data.group_ratio,
      })
    })
  }, [data])

  return {
    models,
    vendors: data?.vendors ?? [],
    groupRatio: data?.group_ratio ?? {},
    usableGroup: data?.usable_group ?? {},
    endpointMap: data?.supported_endpoint ?? {},
    autoGroups: data?.auto_groups ?? [],
    modelOrder: data?.model_order,
    isLoading,
    error,
    refetch,
    priceRate,
    usdExchangeRate,
  }
}
