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
export {
  ModelAvailabilityBoard,
  type ModelAvailabilityBoardProps,
} from './components/model-availability-board'
export {
  ModelAvailabilityPage,
  ModelAvailabilityPage as MonitorPage,
} from './components/model-availability-page'
export {
  buildTimelineTicks,
  classifyMonitorBrand,
  compareMonitorModelNames,
  computeWindowBounds,
  formatBucketTimestamp,
  GEMINI_CORE_FAMILIES,
  geminiCoreFamily,
  healthStateFromSuccessRate,
  mergeCatalogAndPerfMetrics,
  mergePerformanceSeries,
} from './lib/model-family'
export type {
  MonitorBoardRow,
  MonitorConcreteBrand,
  MonitorHealthState,
  MonitorProviderTab,
  MonitorSeriesPoint,
  MonitorStatusFilter,
  MonitorTickPoint,
  MonitorWindowKey,
  MonitorWindowSpec,
} from './types'
