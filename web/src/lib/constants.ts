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
/**
 * Application-wide constants
 */

// System Configuration Defaults. Resolve these from the current mirror host so
// the first render already uses the site's original identity before /api/status
// completes.
import { getSiteBrand } from './site-brand'

const DEFAULT_SITE_BRAND = getSiteBrand()
export const DEFAULT_SYSTEM_NAME = DEFAULT_SITE_BRAND.name
export const DEFAULT_LOGO = DEFAULT_SITE_BRAND.logo
export const DEFAULT_FAVICON = DEFAULT_SITE_BRAND.favicon

// LocalStorage Keys
export const STORAGE_KEYS = {
  SYSTEM_NAME: 'system_name',
  LOGO: 'logo',
  FOOTER_HTML: 'footer_html',
} as const
