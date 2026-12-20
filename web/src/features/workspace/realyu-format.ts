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
import { toIntlLocale } from '@/i18n/languages'

/**
 * Formats large token counts using RealYu Chinese/English compact units
 * (`79.89亿` / `62.53百万` / `17.83万` in zh, compact `M`/`B` in other locales).
 * Always passes language codes through `toIntlLocale` before `Intl.*`.
 */
export function formatRealYuTokens(
  value: number,
  rawLanguageOrLocale?: string
): string {
  if (!Number.isFinite(value) || value < 0) return '—'
  const locale = toIntlLocale(rawLanguageOrLocale) ?? 'en'
  if (locale.toLowerCase().startsWith('zh')) {
    if (value >= 100_000_000) {
      return `${(value / 100_000_000).toFixed(2)}亿`
    }
    if (value >= 1_000_000) {
      return `${(value / 1_000_000).toFixed(2)}百万`
    }
    if (value >= 10_000) {
      return `${(value / 10_000).toFixed(2)}万`
    }
  }
  if (value >= 10_000) {
    return new Intl.NumberFormat(locale, {
      notation: 'compact',
      maximumFractionDigits: 2,
    }).format(value)
  }
  return new Intl.NumberFormat(locale).format(value)
}

export const REALYU_PRIMARY_PILL_CLASS =
  'inline-flex items-center justify-center gap-1.5 rounded-full bg-[#0077b6] px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs transition-colors hover:bg-[#00649a] focus-visible:ring-2 focus-visible:ring-sky-500 focus-visible:outline-none disabled:pointer-events-none disabled:opacity-50 dark:bg-sky-600 dark:hover:bg-sky-500'

export const REALYU_SECONDARY_PILL_CLASS =
  'inline-flex items-center justify-center gap-1.5 rounded-full border border-border bg-background px-3.5 py-1.5 text-xs font-medium text-foreground shadow-2xs transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:ring-2 focus-visible:ring-sky-500 focus-visible:outline-none disabled:pointer-events-none disabled:opacity-50'
