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
import { beforeEach, describe, expect, it } from 'vitest'

import {
  getSidebarGroupOpen,
  SIDEBAR_GROUP_STATE_STORAGE_KEY,
  setSidebarGroupOpen,
} from '../sidebar-group-state'

describe('sidebar group state persistence', () => {
  beforeEach(() => {
    window.localStorage.clear()
  })

  it('uses expanded as the default for a new group', () => {
    expect(getSidebarGroupOpen('admin')).toBe(true)
  })

  it('restores a collapsed group after a component remount', () => {
    setSidebarGroupOpen('admin', false)

    expect(
      JSON.parse(
        window.localStorage.getItem(SIDEBAR_GROUP_STATE_STORAGE_KEY) ?? '{}'
      )
    ).toEqual({ admin: false })
    expect(getSidebarGroupOpen('admin')).toBe(false)
  })

  it('keeps other group preferences when updating one group', () => {
    setSidebarGroupOpen('admin', false)
    setSidebarGroupOpen('account', false)

    expect(getSidebarGroupOpen('admin')).toBe(false)
    expect(getSidebarGroupOpen('account')).toBe(false)
  })
})
