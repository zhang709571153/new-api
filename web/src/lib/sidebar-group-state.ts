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

/**
 * Storage key for the expanded/collapsed state of the top-level sidebar groups.
 *
 * The navigation tree can be remounted when a route changes. Keeping this
 * preference outside React state makes a user's choice survive that remount
 * and a full page refresh.
 */
export const SIDEBAR_GROUP_STATE_STORAGE_KEY = 'sidebar_group_state'

type SidebarGroupState = Record<string, boolean>

function readSidebarGroupState(): SidebarGroupState {
  if (typeof window === 'undefined') return {}

  try {
    const raw = window.localStorage.getItem(SIDEBAR_GROUP_STATE_STORAGE_KEY)
    if (!raw) return {}

    const parsed: unknown = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      return {}
    }

    return Object.fromEntries(
      Object.entries(parsed).filter(
        ([key, value]) => key.length > 0 && typeof value === 'boolean'
      )
    )
  } catch {
    // Storage can be unavailable in privacy modes. The sidebar remains usable
    // with its default state when persistence cannot be read.
    return {}
  }
}

/** Read a saved state, falling back to the default for a new group. */
export function getSidebarGroupOpen(
  groupKey: string,
  defaultOpen = true
): boolean {
  return readSidebarGroupState()[groupKey] ?? defaultOpen
}

/** Persist one group while retaining the other groups' preferences. */
export function setSidebarGroupOpen(groupKey: string, open: boolean): void {
  if (typeof window === 'undefined' || !groupKey) return

  try {
    const state = readSidebarGroupState()
    state[groupKey] = open
    window.localStorage.setItem(
      SIDEBAR_GROUP_STATE_STORAGE_KEY,
      JSON.stringify(state)
    )
  } catch {
    // Keep navigation functional when localStorage is blocked or full.
  }
}
