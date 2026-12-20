/*
Copyright (C) 2023-2026 QuantumNous

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program. If not, see <https://www.gnu.org/licenses/>.
*/
import { describe, expect, it } from 'vitest'

import { applySiteBrandToDom, getSiteBrand } from '@/lib/site-brand'

describe('mirror site branding', () => {
  it.each([
    ['iplk.realyu.fun', 'IPLK API', '/brand/iplk-wordmark.png'],
    ['dian.realyu.fun', 'Dian API', '/brand/dian-general.svg'],
    [
      'computebolt.realyu.fun',
      'ComputeBolt API',
      '/brand/computebolt-wordmark.webp',
    ],
  ])('maps %s to its original brand', (host, name, logo) => {
    const brand = getSiteBrand(host)
    expect(brand.name).toBe(name)
    expect(brand.logo).toBe(logo)
  })

  it('normalizes a trailing dot and applies the favicon and title', () => {
    document.head.innerHTML =
      '<link rel="icon" href="data:,"><meta name="title" content="">'

    const brand = getSiteBrand('IPLK.REALYU.FUN.')
    applySiteBrandToDom(brand)

    expect(document.documentElement.dataset.brandSite).toBe('iplk')
    expect(document.querySelector('link[rel="icon"]')).toHaveAttribute(
      'href',
      '/brand/iplk-icon.svg'
    )
    expect(document.title).toBe('IPLK API')
    expect(document.querySelector('meta[name="title"]')).toHaveAttribute(
      'content',
      'IPLK API'
    )
  })
})
