/* Host-based public brand mapping for the RealYu mirror sites. */

export type SiteBrand = {
  host: string
  name: string
  shortName: string
  logo: string
  favicon: string
  colorScheme?: 'tech' | 'blue-violet'
  defaultTheme?: 'dark' | 'light'
}

export const SITE_BRANDS: Record<string, SiteBrand> = {
  'api.realyu.fun': {
    host: 'api.realyu.fun',
    name: 'Realyu API',
    shortName: 'Realyu',
    logo: '/brand/realyu-wordmark.png',
    favicon: '/brand/favicon.ico',
  },
  'dian.realyu.fun': {
    host: 'dian.realyu.fun',
    name: 'Dian API',
    shortName: 'Dian',
    logo: '/brand/dian-general.svg',
    favicon: '/brand/dian-symbol.svg',
  },
  'iplk.realyu.fun': {
    host: 'iplk.realyu.fun',
    name: 'IPLK API',
    shortName: 'IPLK',
    logo: '/brand/iplk-wordmark.png',
    favicon: '/brand/iplk-icon.svg',
    colorScheme: 'tech',
    defaultTheme: 'dark',
  },
  'iplk-api.realyu.fun': {
    host: 'iplk-api.realyu.fun',
    name: 'IPLK API',
    shortName: 'IPLK',
    logo: '/brand/iplk-wordmark.png',
    favicon: '/brand/iplk-icon.svg',
    colorScheme: 'tech',
    defaultTheme: 'dark',
  },
  'computebolt.realyu.fun': {
    host: 'computebolt.realyu.fun',
    name: 'ComputeBolt API',
    shortName: 'ComputeBolt',
    logo: '/brand/computebolt-wordmark.webp',
    favicon: '/brand/computebolt-icon.png',
    colorScheme: 'blue-violet',
    defaultTheme: 'dark',
  },
}

const DEFAULT_SITE = SITE_BRANDS['api.realyu.fun']

export function getSiteBrand(hostname?: string): SiteBrand {
  const host = (
    hostname ?? (typeof window === 'undefined' ? '' : window.location.hostname)
  )
    .trim()
    .toLowerCase()
    .replace(/\.$/, '')

  return SITE_BRANDS[host] ?? DEFAULT_SITE
}

export function applySiteBrandToDom(brand = getSiteBrand()): void {
  if (typeof document === 'undefined') return

  const root = document.documentElement
  root.dataset.brandSite = brand.host.split('.')[0]
  if (brand.colorScheme) root.dataset.colorScheme = brand.colorScheme
  else delete root.dataset.colorScheme

  const themeKey = 'newapi:theme:v1:mode'
  let savedTheme = ''
  try {
    savedTheme = window.localStorage.getItem(themeKey) || ''
  } catch {
    savedTheme = ''
  }
  if (!savedTheme && brand.defaultTheme === 'dark') {
    root.classList.add('dark')
  }

  const icon = document.querySelector<HTMLLinkElement>('link[rel="icon"]')
  if (icon) icon.href = brand.favicon

  document.title = brand.name
  const metaTitle =
    document.querySelector<HTMLMetaElement>('meta[name="title"]')
  if (metaTitle) metaTitle.content = brand.name
}
