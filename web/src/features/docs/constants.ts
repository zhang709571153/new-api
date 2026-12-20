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
import type { DocsClient, DocsGuideMode, DocsPlatform } from './types'

export const DOCS_CLIENTS: { value: DocsClient; labelKey: string }[] = [
  { value: 'codex', labelKey: 'ChatGPT / Codex' },
  { value: 'claude', labelKey: 'Claude Code' },
  { value: 'antigravity', labelKey: 'Antigravity' },
  { value: 'workbuddy', labelKey: 'WorkBuddy' },
  { value: 'other', labelKey: 'CC Switch / Other' },
]

export const DOCS_PLATFORMS: { value: DocsPlatform; labelKey: string }[] = [
  { value: 'windows', labelKey: 'Windows' },
  { value: 'mac', labelKey: 'macOS / Linux' },
]

export const DOCS_GUIDE_MODES: { value: DocsGuideMode; labelKey: string }[] = [
  { value: 'agent', labelKey: 'Client setup' },
  { value: 'video', labelKey: 'Video & Task API' },
]

export function parseDocsClient(value: unknown): DocsClient {
  if (
    value === 'codex' ||
    value === 'claude' ||
    value === 'antigravity' ||
    value === 'workbuddy' ||
    value === 'other'
  ) {
    return value
  }
  if (value === 'claude-code') return 'claude'
  return 'codex'
}

export function parseDocsPlatform(value: unknown): DocsPlatform | undefined {
  if (value === 'windows') return 'windows'
  if (value === 'mac' || value === 'unix' || value === 'linux') return 'mac'
  return undefined
}

export function parseDocsGuideMode(value: unknown): DocsGuideMode {
  return value === 'video' ? 'video' : 'agent'
}

export function defaultDocsPlatform(): DocsPlatform {
  if (typeof navigator === 'undefined') return 'windows'
  return /mac|linux|x11/i.test(navigator.userAgent) &&
    !/windows/i.test(navigator.userAgent)
    ? 'mac'
    : 'windows'
}

export const DOCS_LINKS = {
  codexDownload: 'https://chatgpt.com/download/',
  codexGuide: 'https://learn.chatgpt.com/docs/app',
  claudeDownload: 'https://claude.com/download',
  claudeGuide: 'https://docs.anthropic.com/en/docs/claude-code/overview',
  antigravityDownload: 'https://antigravity.google/download',
  antigravityGuide: 'https://antigravity.google/docs',
  workbuddyDownload: 'https://www.codebuddy.cn/work/',
  workbuddyGuide:
    'https://www.codebuddy.ai/docs/workbuddy/From-Beginner-to-Expert-Guide/Function-Description/Model',
  workspace: '/dashboard',
  team: '/team',
  pricing: '/pricing',
} as const
