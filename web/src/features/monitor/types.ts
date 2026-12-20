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
export type MonitorWindowKey = '90m' | '24h' | '7d'

export type MonitorProviderTab =
  | 'all'
  | 'openai'
  | 'anthropic'
  | 'gemini'
  | 'deepseek'
  | 'video'
  | 'other'

export type MonitorConcreteBrand = Exclude<MonitorProviderTab, 'all'>

export type MonitorStatusFilter = 'all' | 'attention' | 'unknown'

export type MonitorHealthState = 'healthy' | 'warning' | 'critical' | 'unknown'

export type MonitorSeriesPoint = {
  ts: number
  success_rate: number
  avg_ttft_ms?: number
  avg_latency_ms?: number
  avg_tps?: number
  request_count?: number
  success_count?: number
  failure_count?: number
}

export type MonitorTickPoint = {
  index: number
  startSec: number
  endSec: number
  state: MonitorHealthState
  successRate: number | null
  requestCount: number | null
  failureCount: number | null
  hasObservedTraffic: boolean
  avgTtftMs: number | null
  avgLatencyMs: number | null
  avgTps: number | null
}

export type MonitorBoardRow = {
  key: string
  modelName: string
  sourceModels: string[]
  brand: MonitorConcreteBrand
  state: MonitorHealthState
  successRate: number | null
  requestCount: number | null
  avgLatencyMs: number | null
  avgTps: number | null
  ticks: MonitorTickPoint[]
  series: MonitorSeriesPoint[]
}

export type MonitorWindowSpec = {
  key: MonitorWindowKey
  labelKey: string
  queryHours: number
  durationSeconds: number
  barCount: number
  barSeconds: number
  intervalUnit: 'minute' | 'hour'
  intervalCount: number
}
