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
import { render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import { api } from '@/lib/api'
import { useAuthStore } from '@/stores/auth-store'

import { LogStatCards } from '../log-stat-cards'

afterEach(() => {
  useAuthStore.setState(useAuthStore.getInitialState(), true)
  vi.restoreAllMocks()
})

test('an administrator viewing personal trends uses the personal endpoint', async () => {
  useAuthStore.getState().auth.setUser({ id: 1, role: 10, username: 'admin' })
  const get = vi.spyOn(api, 'get').mockResolvedValue({
    data: {
      success: true,
      data: [{ created_at: 1, quota: 500000, count: 12, token_used: 1200 }],
    },
  })
  render(<LogStatCards viewScope='self' />)
  expect(await screen.findByText('1,200')).toBeVisible()
  expect(get).toHaveBeenCalledWith('/api/data/self', expect.anything())
  expect(get).not.toHaveBeenCalledWith('/api/data', expect.anything())
})

test('a regular user cannot select the administrator statistics endpoint', async () => {
  useAuthStore.getState().auth.setUser({ id: 2, role: 1, username: 'member' })
  const get = vi
    .spyOn(api, 'get')
    .mockResolvedValue({ data: { success: true, data: [] } })
  render(<LogStatCards viewScope='all' />)
  await waitFor(() =>
    expect(get).toHaveBeenCalledWith('/api/data/self', expect.anything())
  )
  expect(get).not.toHaveBeenCalledWith('/api/data', expect.anything())
})

test('failed statistics do not display a zero bill as a successful result', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({
    data: { success: false, message: 'Statistics unavailable' },
  })
  render(<LogStatCards viewScope='self' />)
  const unavailableValues = await screen.findAllByText('--')
  expect(unavailableValues.length).toBeGreaterThanOrEqual(5)
  expect(unavailableValues.length).toBe(screen.getAllByRole('group').length)
  expect(screen.queryByText('$0')).not.toBeInTheDocument()
})
