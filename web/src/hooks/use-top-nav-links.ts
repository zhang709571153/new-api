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
import { useMemo } from 'react'
import { useTranslation } from 'react-i18next'

import { useStatus } from '@/hooks/use-status'
import { parseHeaderNavModulesFromStatus } from '@/lib/nav-modules'
import { useAuthStore } from '@/stores/auth-store'

export type TopNavLink = {
  title: string
  href: string
  disabled?: boolean
  requiresAuth?: boolean
  external?: boolean
}

/**
 * Generate public top navigation links matching Sub2API's public header order:
 * 1. Models & Pricing (/pricing)
 * 2. Documentation (/docs or configured external docs_link)
 * 3. Buy Plans (/wallet?tab=subscription)
 * 4. Model Availability (/monitor)
 * while still honoring HeaderNavModules flags from backend /api/status.
 */
export function useTopNavLinks(): TopNavLink[] {
  const { t } = useTranslation()
  const { status } = useStatus()
  const user = useAuthStore((state) => state.auth.user)

  const modules = useMemo(() => {
    return parseHeaderNavModulesFromStatus(
      status as Record<string, unknown> | null
    )
  }, [status])

  const rawDocsLink =
    typeof status?.docs_link === 'string' ? status.docs_link.trim() : ''
  const isDefaultUpstreamDocs = /^https?:\/\/docs\.newapi\.pro\/?$/i.test(
    rawDocsLink
  )
  const docsLink = isDefaultUpstreamDocs ? '' : rawDocsLink
  const isAuthed = Boolean(user)

  const links: TopNavLink[] = []

  const pricing = modules?.pricing
  const pricingEnabled = Boolean(
    pricing && typeof pricing === 'object' && pricing.enabled
  )
  const pricingRequiresAuth = Boolean(
    pricing && typeof pricing === 'object' && pricing.requireAuth && !isAuthed
  )

  if (pricingEnabled) {
    links.push({
      title: t('Models & Pricing'),
      href: '/pricing',
      requiresAuth: pricingRequiresAuth,
    })
  }

  if (modules?.docs !== false) {
    if (docsLink) {
      links.push({ title: t('Documentation'), href: docsLink, external: true })
    } else {
      links.push({ title: t('Documentation'), href: '/docs' })
    }
  }

  if (modules?.console !== false && modules?.plans !== false) {
    links.push({
      title: t('Buy Plans'),
      href: '/wallet?tab=subscription',
    })
  }

  if (pricingEnabled && modules?.monitor !== false) {
    links.push({
      title: t('Model Availability'),
      href: '/monitor',
      requiresAuth: pricingRequiresAuth,
    })
  }

  return links
}
