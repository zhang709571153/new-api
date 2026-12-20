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
import type { UserSubscriptionRecord } from '@/features/subscriptions/types'
import { api } from '@/lib/api'
import {
  getServerErrorSources,
  getServerErrorStatus,
  requireServerSuccess,
} from '@/lib/server-error-message'

export interface PersonalKey {
  id: number
  masked_key: string
  status: number
}
export interface TeamInfo {
  id: number
  name: string
  owner_user_id: number
  seat_limit?: number
  seat_used?: number
  closed_at?: number
}
export interface WorkspaceInfo {
  mode: 'personal' | 'owner' | 'member'
  balance_usd: number
  used_usd: number
  prompt_tokens: number
  completion_tokens: number
  requests: number
  api_key: PersonalKey | null
  team: TeamInfo | null
  personal_balance_usd?: number
  paygo_balance_usd?: number
  subscriptions?: UserSubscriptionRecord[]
}
export interface WorkspaceMember {
  user_id: number
  username: string
  display_name: string
  status: number
  is_owner: boolean
  balance_usd: number
  allowance_usd: number
  used_usd: number
  prompt_tokens: number
  completion_tokens: number
  requests: number
  masked_key: string
  weekly_limit_usd?: number
  weekly_used_usd?: number
  weekly_reset_at?: number
}
export interface WorkspaceTeam {
  team: TeamInfo | null
  pool_balance_usd?: number
  members: WorkspaceMember[]
  subscriptions?: UserSubscriptionRecord[]
}
export interface WorkspaceInviteInfo {
  code: string | null
  expires_at: number
  has_legacy_hash?: boolean
}
export interface WorkspaceUsageLogItem {
  id: number
  created_at: number
  model_name: string
  prompt_tokens: number
  completion_tokens: number
  cost_usd: number
}
export interface WorkspaceUsageLogPage {
  items: WorkspaceUsageLogItem[]
  total: number
}
interface Response<T> {
  success: boolean
  message?: string
  data: T
}

export function isTeamSeatsFullError(error: unknown): boolean {
  if (getServerErrorStatus(error) === 409) {
    const sources = getServerErrorSources(error)
    const hasExplicitOtherCode = sources.some(
      (source) =>
        typeof source.code === 'string' &&
        source.code.length > 0 &&
        source.code !== 'TEAM_SEATS_FULL'
    )
    if (!hasExplicitOtherCode) {
      return true
    }
  }
  return getServerErrorSources(error).some(
    (source) =>
      source.code === 'TEAM_SEATS_FULL' || source.message === 'TEAM_SEATS_FULL'
  )
}

export async function getWorkspace(): Promise<WorkspaceInfo> {
  return requireServerSuccess(
    (await api.get<Response<WorkspaceInfo>>('/api/workspace')).data
  ).data
}
export async function createPersonalKey(): Promise<PersonalKey> {
  return requireServerSuccess(
    (await api.post<Response<PersonalKey>>('/api/workspace/key')).data
  ).data
}
export async function revealPersonalKey(rotate = false): Promise<string> {
  return requireServerSuccess(
    (
      await api.post<Response<{ api_key: string }>>(
        `/api/workspace/key/${rotate ? 'rotate' : 'reveal'}`
      )
    ).data
  ).data.api_key
}
export async function getWorkspaceTeam(): Promise<WorkspaceTeam | null> {
  return requireServerSuccess(
    (await api.get<Response<WorkspaceTeam | null>>('/api/workspace/team')).data
  ).data
}
export async function createWorkspaceTeam(name: string) {
  return requireServerSuccess(
    (await api.post('/api/workspace/team', { name })).data
  )
}
export async function joinWorkspaceTeam(code: string) {
  return requireServerSuccess(
    (await api.post('/api/workspace/team/join', { code })).data
  )
}
export async function getWorkspaceTeamInvite(): Promise<WorkspaceInviteInfo> {
  try {
    const raw = requireServerSuccess(
      (
        await api.get<Response<Partial<WorkspaceInviteInfo> | null>>(
          '/api/workspace/team/invite'
        )
      ).data
    ).data
    return {
      code:
        typeof raw?.code === 'string' && raw.code.trim().length > 0
          ? raw.code
          : null,
      expires_at: typeof raw?.expires_at === 'number' ? raw.expires_at : 0,
      has_legacy_hash: Boolean(raw?.has_legacy_hash),
    }
  } catch (error) {
    if (getServerErrorStatus(error) === 404) {
      return { code: null, expires_at: 0, has_legacy_hash: false }
    }
    throw error
  }
}
export async function inviteWorkspaceMember(): Promise<{
  code: string
  expires_at: number
}> {
  return requireServerSuccess(
    (
      await api.post<Response<{ code: string; expires_at: number }>>(
        '/api/workspace/team/invites'
      )
    ).data
  ).data
}
export async function updateWorkspaceMember(
  id: number,
  input: { allowance_usd?: number; weekly_limit_usd?: number; status?: number }
) {
  return requireServerSuccess(
    (await api.patch(`/api/workspace/team/members/${id}`, input)).data
  )
}
export async function removeWorkspaceMember(id: number) {
  return requireServerSuccess(
    (await api.delete(`/api/workspace/team/members/${id}`)).data
  )
}
export async function leaveWorkspaceTeam() {
  return requireServerSuccess(
    (await api.post('/api/workspace/team/leave')).data
  )
}
export async function revealMemberKey(
  id: number,
  rotate = false
): Promise<string> {
  return requireServerSuccess(
    (
      await api.post<Response<{ api_key: string }>>(
        `/api/workspace/team/members/${id}/key/${rotate ? 'rotate' : 'reveal'}`
      )
    ).data
  ).data.api_key
}
export async function getWorkspaceUsageLogs(): Promise<WorkspaceUsageLogPage> {
  return requireServerSuccess(
    (await api.get<Response<WorkspaceUsageLogPage>>('/api/workspace/usage'))
      .data
  ).data
}
