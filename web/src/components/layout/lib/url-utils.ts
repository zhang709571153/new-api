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
import type { LinkProps } from '@tanstack/react-router'

import type { NavItem, NavCollapsible } from '../types'

/**
 * Convert LinkProps['to'] to string
 * Handles both string URLs and object URLs (e.g., { pathname, search })
 */
function urlToString(url: LinkProps['to'] | (string & {})): string | null {
  if (typeof url === 'string') {
    return url
  }
  if (url && typeof url === 'object' && !Array.isArray(url)) {
    // Handle object URLs like { pathname: string, search?: string }
    const urlObj = url as Record<string, unknown>
    const pathname = typeof urlObj.pathname === 'string' ? urlObj.pathname : ''
    const search = typeof urlObj.search === 'string' ? urlObj.search : ''
    return pathname + search
  }
  return null
}

/**
 * Split a navigation href into pathname + optional search params map for TanStack Router `<Link>`.
 */
export function splitNavHref(href: string): {
  to: string
  search?: Record<string, string>
} {
  const [pathname, query] = href.split('?', 2)
  if (!query) {
    return { to: pathname || '/' }
  }
  const params = Object.fromEntries(new URLSearchParams(query).entries())
  if (Object.keys(params).length === 0) {
    return { to: pathname || '/' }
  }
  return { to: pathname || '/', search: params }
}

/**
 * Normalize URL by removing query parameters and trailing slashes
 */
export function normalizeHref(href: string): string {
  const withoutQuery = href.split('?')[0]
  return withoutQuery.length > 1
    ? withoutQuery.replace(/\/+$/, '')
    : withoutQuery
}

function matchesUrlPattern(href: string, pattern: string): boolean {
  const [hrefPath, hrefQuery = ''] = href.split('?', 2)
  const [patternPath, patternQuery] = pattern.split('?', 2)
  if (normalizeHref(hrefPath) !== normalizeHref(patternPath)) {
    return false
  }
  if (patternQuery === undefined) {
    return true
  }
  const hrefParams = new URLSearchParams(hrefQuery)
  const patternParams = new URLSearchParams(patternQuery)
  for (const [key, value] of patternParams.entries()) {
    if (hrefParams.get(key) !== value) {
      return false
    }
  }
  return true
}

/**
 * Check if a navigation item is active
 * @param href - Current URL
 * @param item - Navigation item
 * @param mainNav - Whether this is a main navigation item (matches first-level path)
 */
export function checkIsActive(
  href: string,
  item: NavItem,
  mainNav = false
): boolean {
  const hrefWithoutQuery = normalizeHref(href)

  if (
    item.inactiveUrls?.some((url) => {
      const target = urlToString(url)
      return target ? matchesUrlPattern(href, target) : false
    })
  ) {
    return false
  }

  if (
    item.activeUrls?.some((url) => {
      const target = urlToString(url)
      return target ? matchesUrlPattern(href, target) : false
    })
  ) {
    return true
  }

  // For collapsible items (NavCollapsible), check sub-items first
  if ('items' in item && item.items) {
    const collapsibleItem = item as NavCollapsible
    const items = collapsibleItem.items

    // Check if any sub-item matches
    if (
      items.some((subItem) => {
        if (!subItem?.url) return false
        return checkIsActive(href, subItem)
      })
    ) {
      return true
    }
  }

  // For regular link items, check the item's URL
  if (!item.url) return false

  const itemUrl = urlToString(item.url)
  if (!itemUrl) return false

  // Exact match
  if (href === itemUrl) return true

  const itemUrlWithoutQuery = normalizeHref(itemUrl)
  const itemUrlHasQuery = itemUrl.includes('?')

  // If both URLs have the same base path
  if (hrefWithoutQuery === itemUrlWithoutQuery) {
    // If item.url has no query params, pathname match is enough (current URL may have query params)
    if (!itemUrlHasQuery) return true
    // If item.url has query params, check subset/exact match
    return matchesUrlPattern(href, itemUrl)
  }

  // Sub-path match (e.g. /pricing/$modelId highlights /pricing)
  if (
    !itemUrlHasQuery &&
    itemUrlWithoutQuery !== '/' &&
    hrefWithoutQuery.startsWith(`${itemUrlWithoutQuery}/`)
  ) {
    return true
  }

  // Main navigation match (matches first-level path)
  if (mainNav && href.split('/')[1] && itemUrl) {
    const hrefFirstPath = href.split('/')[1]
    const itemFirstPath = itemUrl.split('/')[1]
    return hrefFirstPath === itemFirstPath
  }

  return false
}
