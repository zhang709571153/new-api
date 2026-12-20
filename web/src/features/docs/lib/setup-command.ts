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
import type { DocsPlatform, DocsScope, DocsSetupClient } from '../types'

const DEFAULT_ORIGIN = 'https://api.realyu.fun'
const MASKED_PREVIEW_KEY = 'sk-••••••••••••••••'
const SETUP_KEY_PATTERN = /^sk-[A-Za-z0-9_-]{16,256}$/

export function getDocsSiteOrigin(): string {
  if (typeof window !== 'undefined' && window.location.origin) {
    return window.location.origin.replace(/\/+$/, '')
  }
  return DEFAULT_ORIGIN
}

export function isValidDocsSetupKey(key: string): boolean {
  return SETUP_KEY_PATTERN.test(key)
}

function formatSetupCommand(options: {
  client: DocsSetupClient
  platform: DocsPlatform
  key: string
  scope: DocsScope
  origin: string
}): string {
  const origin = options.origin.replace(/\/+$/, '')
  const key = options.key
  const scope = options.scope

  if (options.client === 'codex') {
    if (options.platform === 'windows') {
      return `& ([scriptblock]::Create((irm '${origin}/downloads/realyu/setup.ps1?v=2' -ea Stop).TrimStart([char]65279))) '${key}' '${origin}'`
    }
    return `bash -o pipefail -c 'curl -fsS "$2/downloads/realyu/setup.sh?v=2" | sh -s -- "$1" "$2"' -- '${key}' '${origin}'`
  }

  if (options.client === 'claude') {
    if (options.platform === 'windows') {
      return `& ([scriptblock]::Create((irm '${origin}/downloads/realyu/setup-claude.ps1?v=1' -ea Stop).TrimStart([char]65279))) '${key}' '${scope}' '${origin}'`
    }
    return `bash -c 'ry_script=$(curl -fsSL "$3/downloads/realyu/setup-claude.sh?v=1") && printf "%s\\n" "$1" | bash -c "$ry_script" bash "$2" "$3"' -- '${key}' '${scope}' '${origin}'`
  }

  if (options.client === 'antigravity') {
    if (options.platform === 'windows') {
      return `& ([scriptblock]::Create((irm '${origin}/downloads/realyu/setup-antigravity.ps1?v=1' -TimeoutSec 15 -ea Stop).TrimStart([char]65279))) '${key}' '${origin}'`
    }
    return `bash -c 'ry_script=$(curl -fsSL "$2/downloads/realyu/setup-antigravity.sh?v=1") && printf "%s\\n" "$1" | bash -c "$ry_script" bash "$2"' -- '${key}' '${origin}'`
  }

  if (options.platform === 'windows') {
    return `& ([scriptblock]::Create((irm '${origin}/downloads/realyu/setup-workbuddy.ps1?v=3' -ea Stop).TrimStart([char]65279))) '${key}' '${origin}'`
  }
  return `bash -o pipefail -c 'curl -fsS "$2/downloads/realyu/setup-workbuddy.sh?v=2" | sh -s -- "$1" "$2"' -- '${key}' '${origin}'`
}

export function getDocsSetupCommandPreview(options: {
  client: DocsSetupClient
  platform: DocsPlatform
  scope?: DocsScope
  origin?: string
}): string {
  return formatSetupCommand({
    client: options.client,
    platform: options.platform,
    key: MASKED_PREVIEW_KEY,
    scope: options.scope ?? 'personal',
    origin: options.origin ?? getDocsSiteOrigin(),
  })
}

export function buildDocsSetupCommand(options: {
  client: DocsSetupClient
  platform: DocsPlatform
  key: string
  scope?: DocsScope
  origin?: string
}): string {
  if (!isValidDocsSetupKey(options.key)) {
    throw new Error('Invalid API key format')
  }
  const scope = options.scope ?? 'personal'
  if (scope !== 'personal' && scope !== 'team') {
    throw new Error('Invalid setup scope')
  }
  return formatSetupCommand({
    client: options.client,
    platform: options.platform,
    key: options.key,
    scope,
    origin: options.origin ?? getDocsSiteOrigin(),
  })
}
