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

export const REALYU_WORDMARK_PATH = '/brand/realyu-wordmark.png'
export const REALYU_FAVICON_PATH = '/brand/favicon.ico'
export const GEMINI_COLOR_ICON_PATH = '/brand/gemini-color.png'
export const WORKBUDDY_ICON_PATH = '/brand/workbuddy-icon.webp'

export type RealYuVendorKey =
  | 'openai'
  | 'anthropic'
  | 'gemini'
  | 'deepseek'
  | 'video'
  | 'other'

export type SetupClientKey =
  | 'codex'
  | 'chatgpt'
  | 'claude'
  | 'antigravity'
  | 'gemini'
  | 'workbuddy'
  | 'other'

export type SetupOsKey = 'windows' | 'macos' | 'unix' | 'linux'

export function isRealYuWordmarkSource(src?: string | null): boolean {
  if (!src) return false
  const cleanPath = src.trim().split(/[?#]/, 1)[0]
  return (
    cleanPath === REALYU_WORDMARK_PATH ||
    cleanPath.endsWith('/brand/realyu-wordmark.png')
  )
}

const NON_OPENAI_RELAY_PREFIX =
  /^(?:seedance|jimeng|doubao|minimax|hailuo|kling|vidu|wan\d*(?:[.-]|$)|wanx|magi(?:-|\d|$)|veo-|grok)/

const VIDEO_MODEL_PATTERN =
  /(?:^|[-_/])(?:seedance|seedream|happywan|kling|hailuo|vidu|veo|sora|wan\d|wanx|cogvideo|jimeng[-_]?video|minimax[-_]?video|luma|runway|pika|pixverse|hunyuan[-_]?video|magi)(?:[-_.\d]|$)/i

export function isVideoModelName(
  model?: string,
  endpointType?: string
): boolean {
  if (endpointType && /video|task/i.test(endpointType)) return true
  if (!model) return false
  return VIDEO_MODEL_PATTERN.test(model.trim().toLowerCase())
}

export function resolveModelVendor(
  model?: string,
  explicitProvider?: string
): Exclude<RealYuVendorKey, 'video'> {
  const name = (model || '').trim().toLowerCase().split('/').pop() || ''
  if (explicitProvider) {
    const p = explicitProvider.trim().toLowerCase()
    if (p === 'antigravity') return resolveModelVendor(name)
    if (p === 'gemini' || (p === 'google' && name.startsWith('gemini-'))) {
      return 'gemini'
    }
    if (
      (p === 'openai' || p === 'chatgpt') &&
      NON_OPENAI_RELAY_PREFIX.test(name)
    ) {
      return 'other'
    }
    if (p === 'openai' || p === 'chatgpt') return 'openai'
    if (p === 'anthropic' || p === 'claude') return 'anthropic'
    if (p === 'deepseek') return 'deepseek'
  }
  if (
    name.startsWith('gemini-') ||
    name.includes('gemma') ||
    name.startsWith('imagen-') ||
    name.startsWith('veo-')
  ) {
    return 'gemini'
  }
  if (name.startsWith('deepseek') || name.includes('deepseek')) {
    return 'deepseek'
  }
  if (name.startsWith('claude') || name.includes('claude')) {
    return 'anthropic'
  }
  if (
    /^(?:gpt[-_\s]|chatgpt[-_\s]|o[134](?:[-_\s]|$)|dall-e|text-embedding|whisper|tts-|sora)/.test(
      name
    )
  ) {
    return 'openai'
  }
  return 'other'
}
