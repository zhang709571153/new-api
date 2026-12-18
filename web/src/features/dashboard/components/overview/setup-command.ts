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
export type SetupPlatform = 'windows' | 'unix'
export type SetupScope = 'personal' | 'team'
export type SetupClient = 'codex' | 'claude' | 'antigravity' | 'workbuddy'
export type SetupClientTab = SetupClient | 'other'

export const MASKED_SETUP_KEY = 'sk-••••••••••••••••'
const DEFAULT_SETUP_ORIGIN = 'https://api.realyu.fun'

export function isValidSetupKey(key: string): boolean {
  return /^sk-[A-Za-z0-9_-]{16,256}$/.test(key)
}

function formatClientSetupCommand(
  platform: SetupPlatform,
  key: string,
  client: SetupClient = 'codex',
  scope: SetupScope = 'personal',
  origin: string = DEFAULT_SETUP_ORIGIN
): string {
  const cleanOrigin = origin.replace(/\/+$/, '') || DEFAULT_SETUP_ORIGIN

  if (client === 'codex') {
    if (platform === 'windows') {
      return `& ([scriptblock]::Create((irm '${cleanOrigin}/downloads/realyu/setup.ps1?v=2' -ea Stop).TrimStart([char]65279))) '${key}'`
    }
    return `bash -o pipefail -c 'curl -fsS ${cleanOrigin}/downloads/realyu/setup.sh?v=2 | sh -s -- "$1"' -- '${key}'`
  }

  if (client === 'claude') {
    const teamArg = scope === 'team' ? " 'team'" : ''
    if (platform === 'windows') {
      return `& ([scriptblock]::Create((irm '${cleanOrigin}/downloads/realyu/setup-claude.ps1?v=1' -ea Stop).TrimStart([char]65279))) '${key}'${teamArg}`
    }
    return `(ry_script=$(curl -fsSL '${cleanOrigin}/downloads/realyu/setup-claude.sh?v=1') && printf '%s\\n' '${key}' | /bin/bash -c "$ry_script" --${teamArg})`
  }

  if (client === 'antigravity') {
    if (platform === 'windows') {
      return `& ([scriptblock]::Create((irm '${cleanOrigin}/downloads/realyu/setup-antigravity.ps1?v=1' -TimeoutSec 15 -ea Stop).TrimStart([char]65279))) '${key}'`
    }
    return `(ry_script=$(curl -fsSL '${cleanOrigin}/downloads/realyu/setup-antigravity.sh?v=1') && printf '%s\\n' '${key}' | /bin/bash -c "$ry_script")`
  }

  if (platform === 'windows') {
    return `& ([scriptblock]::Create((irm '${cleanOrigin}/downloads/realyu/setup-workbuddy.ps1?v=3' -ea Stop).TrimStart([char]65279))) '${key}'`
  }
  return `bash -o pipefail -c 'curl -fsS ${cleanOrigin}/downloads/realyu/setup-workbuddy.sh?v=2 | sh -s -- "$1"' -- '${key}'`
}

export const setupCommandPreviews: Record<SetupPlatform, string> = {
  windows: formatClientSetupCommand('windows', MASKED_SETUP_KEY, 'codex'),
  unix: formatClientSetupCommand('unix', MASKED_SETUP_KEY, 'codex'),
}

export function getSetupCommandPreview(
  platform: SetupPlatform,
  client: SetupClient = 'codex',
  scope: SetupScope = 'personal',
  origin: string = DEFAULT_SETUP_ORIGIN
): string {
  return formatClientSetupCommand(platform, MASKED_SETUP_KEY, client, scope, origin)
}

export function buildSetupCommand(
  platform: SetupPlatform,
  key: string,
  client: SetupClient = 'codex',
  scope: SetupScope = 'personal',
  origin: string = DEFAULT_SETUP_ORIGIN
): string {
  if (!isValidSetupKey(key)) {
    throw new Error('Invalid API key format')
  }
  if (scope !== 'personal' && scope !== 'team') {
    throw new Error('Invalid setup scope')
  }
  return formatClientSetupCommand(platform, key, client, scope, origin)
}
