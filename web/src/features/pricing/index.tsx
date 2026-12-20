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
import { useCallback, useMemo, useState } from 'react'

import { PublicLayout } from '@/components/layout'
import { PageTransition } from '@/components/page-transition'

import {
  EmptyState,
  LoadingSkeleton,
  ModelCardGrid,
  ModelDetailsDrawer,
  PricingBrandHeader,
  PricingTable,
} from './components'
import { VIEW_MODES } from './constants'
import { useFilters } from './hooks/use-filters'
import { usePricingData } from './hooks/use-pricing-data'
import {
  resolveModelModality,
  resolvePricingBrand,
  type PricingBrandTab,
  type PricingModalityTab,
} from './lib/realyu-pricing-catalog'

export function Pricing() {
  const [selectedModelName, setSelectedModelName] = useState<string | null>(
    null
  )
  const [modality, setModality] = useState<PricingModalityTab>('all')
  const [brand, setBrand] = useState<PricingBrandTab>('all')

  const {
    models,
    groupRatio,
    usableGroup,
    endpointMap,
    autoGroups,
    modelOrder,
    isLoading,
    priceRate,
    usdExchangeRate,
  } = usePricingData()

  const {
    searchInput,
    groupFilter,
    tokenUnit,
    viewMode,
    showRechargePrice,
    setSearchInput,
    setTokenUnit,
    setViewMode,
    filteredModels,
    hasActiveFilters,
    clearFilters,
    clearSearch,
  } = useFilters(models || [], modelOrder)

  const hasOtherBrandModels = useMemo(
    () => (models || []).some((m) => resolvePricingBrand(m) === 'other'),
    [models]
  )

  const displayedModels = useMemo(() => {
    return filteredModels.filter((model) => {
      if (modality !== 'all' && resolveModelModality(model) !== modality) {
        return false
      }
      if (brand !== 'all' && resolvePricingBrand(model) !== brand) {
        return false
      }
      return true
    })
  }, [filteredModels, modality, brand])

  const handleModelClick = useCallback((modelName: string) => {
    setSelectedModelName(modelName)
  }, [])

  const selectedModel = useMemo(
    () =>
      selectedModelName
        ? (models || []).find(
            (model) => model.model_name === selectedModelName
          ) || null
        : null,
    [models, selectedModelName]
  )

  const anyActiveFilter =
    hasActiveFilters || modality !== 'all' || brand !== 'all'

  const handleClearAll = useCallback(() => {
    clearFilters()
    clearSearch()
    setModality('all')
    setBrand('all')
  }, [clearFilters, clearSearch])

  const renderPricingContent = () => {
    if (displayedModels.length === 0) {
      return (
        <EmptyState
          searchQuery={searchInput}
          hasActiveFilters={anyActiveFilter}
          onClearFilters={handleClearAll}
        />
      )
    }

    if (viewMode === VIEW_MODES.CARD) {
      return (
        <ModelCardGrid
          models={displayedModels}
          onModelClick={handleModelClick}
          priceRate={priceRate}
          usdExchangeRate={usdExchangeRate}
          tokenUnit={tokenUnit}
          showRechargePrice={showRechargePrice}
          selectedGroup={groupFilter}
        />
      )
    }

    return (
      <PricingTable
        models={displayedModels}
        priceRate={priceRate}
        usdExchangeRate={usdExchangeRate}
        tokenUnit={tokenUnit}
        showRechargePrice={showRechargePrice}
        selectedGroup={groupFilter}
        onModelClick={handleModelClick}
      />
    )
  }

  if (isLoading) {
    return (
      <PublicLayout showMainContainer={false}>
        <div className='mx-auto w-full max-w-6xl px-4 pt-20 pb-10 sm:px-6'>
          <LoadingSkeleton viewMode={viewMode} />
        </div>
      </PublicLayout>
    )
  }

  return (
    <PublicLayout showMainContainer={false}>
      <PageTransition className='mx-auto w-full max-w-6xl space-y-5 px-4 pt-20 pb-12 sm:px-6'>
        <PricingBrandHeader
          modality={modality}
          onModalityChange={setModality}
          brand={brand}
          onBrandChange={setBrand}
          hasOtherBrandModels={hasOtherBrandModels}
          searchValue={searchInput}
          onSearchChange={setSearchInput}
          onClearSearch={clearSearch}
          tokenUnit={tokenUnit}
          onTokenUnitChange={setTokenUnit}
          viewMode={viewMode}
          onViewModeChange={setViewMode}
        />

        <main className='min-w-0'>{renderPricingContent()}</main>

        {selectedModel && (
          <ModelDetailsDrawer
            open={Boolean(selectedModel)}
            onOpenChange={(open) => {
              if (!open) setSelectedModelName(null)
            }}
            model={selectedModel}
            groupRatio={groupRatio || {}}
            usableGroup={usableGroup || {}}
            endpointMap={
              (endpointMap as Record<
                string,
                { path?: string; method?: string }
              >) || {}
            }
            autoGroups={autoGroups || []}
            priceRate={priceRate ?? 1}
            usdExchangeRate={usdExchangeRate ?? 1}
            tokenUnit={tokenUnit}
            showRechargePrice={showRechargePrice}
          />
        )}
      </PageTransition>
    </PublicLayout>
  )
}
