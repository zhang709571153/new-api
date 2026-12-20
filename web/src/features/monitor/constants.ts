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
import type {
  MonitorConcreteBrand,
  MonitorHealthState,
  MonitorProviderTab,
  MonitorStatusFilter,
  MonitorWindowKey,
  MonitorWindowSpec,
} from './types'

// The historical bridge restores hourly availability buckets. Start from a
// window that can include those buckets after a cutover, while keeping the
// short live window available as an explicit choice.
export const DEFAULT_MONITOR_WINDOW: MonitorWindowKey = '7d'

export const MONITOR_AUTO_REFRESH_SECONDS = 30
export const MONITOR_DEFAULT_LAG_MINUTES = 2
export const MONITOR_MAX_DETAIL_PREFETCH = 24

export const MONITOR_WINDOWS: readonly MonitorWindowSpec[] = [
  {
    key: '90m',
    labelKey: 'Last 90 minutes',
    queryHours: 2,
    durationSeconds: 90 * 60,
    barCount: 90,
    barSeconds: 60,
    intervalUnit: 'minute',
    intervalCount: 1,
  },
  {
    key: '24h',
    labelKey: 'Last 24 hours',
    queryHours: 24,
    durationSeconds: 24 * 3600,
    barCount: 96,
    barSeconds: 900,
    intervalUnit: 'minute',
    intervalCount: 15,
  },
  {
    key: '7d',
    labelKey: 'Last 7 days',
    queryHours: 168,
    durationSeconds: 7 * 24 * 3600,
    barCount: 84,
    barSeconds: 7200,
    intervalUnit: 'hour',
    intervalCount: 2,
  },
] as const

export const MONITOR_WINDOW_BY_KEY: Record<
  MonitorWindowKey,
  MonitorWindowSpec
> = {
  '90m': MONITOR_WINDOWS[0],
  '24h': MONITOR_WINDOWS[1],
  '7d': MONITOR_WINDOWS[2],
}

export const MONITOR_BRAND_TAB_ORDER: readonly MonitorConcreteBrand[] = [
  'openai',
  'anthropic',
  'gemini',
  'deepseek',
  'video',
  'other',
] as const

export const MONITOR_BRAND_LABELS: Record<MonitorProviderTab, string> = {
  all: 'All brands',
  openai: 'OpenAI',
  anthropic: 'Claude',
  gemini: 'Gemini',
  deepseek: 'DeepSeek',
  video: 'Video',
  other: 'Other brands',
}

export const MONITOR_STATUS_FILTERS: readonly {
  key: MonitorStatusFilter
  labelKey: string
}[] = [
  { key: 'all', labelKey: 'All models' },
  { key: 'attention', labelKey: 'Needs attention' },
  { key: 'unknown', labelKey: 'No status' },
] as const

export const MONITOR_LEGEND_ITEMS: readonly {
  state: Exclude<MonitorHealthState, 'unknown'>
  labelKey: string
}[] = [
  { state: 'healthy', labelKey: 'Normal' },
  { state: 'warning', labelKey: 'Some failures' },
  { state: 'critical', labelKey: 'Failing' },
] as const

export const MONITOR_STATUS_LABELS: Record<MonitorHealthState, string> = {
  healthy: 'Normal',
  warning: 'Some failures',
  critical: 'Failing',
  unknown: '—',
}
