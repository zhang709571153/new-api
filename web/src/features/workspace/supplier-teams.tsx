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
import { useQuery } from '@tanstack/react-query'
import { ArrowDown, Users } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { StaticDataTable } from '@/components/data-table'
import { ErrorState } from '@/components/error-state'
import { StatusBadge } from '@/components/status-badge'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Button } from '@/components/ui/button'
import {
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { toIntlLocale } from '@/i18n/languages'
import { hasPermission } from '@/lib/admin-permissions'
import { api } from '@/lib/api'
import { formatCurrencyFromUSD, formatDC9UsageAmount } from '@/lib/currency'
import { formatNumber } from '@/lib/format'
import { requireServerSuccess } from '@/lib/server-error-message'
import { useAuthStore } from '@/stores/auth-store'

import type { WorkspaceMember, WorkspaceTeam } from './api'
import { SubscriptionBalance } from './subscription-balance'

export function SupplierTeams() {
  const { t, i18n } = useTranslation()
  const locale = toIntlLocale(i18n.resolvedLanguage || i18n.language)
  const user = useAuthStore((state) => state.auth.user)
  const teams = useQuery({
    queryKey: ['supplier-teams', user?.id],
    enabled: Boolean(user?.id) && hasPermission(user, 'team', 'read'),
    queryFn: async () =>
      requireServerSuccess(
        (
          await api.get<{ success: boolean; data: { teams: WorkspaceTeam[] } }>(
            '/api/team/workspaces'
          )
        ).data
      ).data.teams,
    refetchInterval: 30000,
  })

  if (teams.isError) {
    return (
      <ErrorState
        className='min-h-36 py-6'
        title={t('Unable to load teams')}
        onRetry={() => void teams.refetch()}
      />
    )
  }

  if (!teams.data?.length) return null

  const renderWeeklyLimit = (member: WorkspaceMember) => {
    const limit = member.weekly_limit_usd
    if (limit === -1 || (limit == null && member.is_owner)) {
      return (
        <span className='text-muted-foreground text-xs'>
          {t('No separate limit')}
        </span>
      )
    }
    if (limit === 0 || limit == null) {
      return (
        <span className='text-muted-foreground text-xs'>
          {formatCurrencyFromUSD(0, { locale })} · {t('Paused')}
        </span>
      )
    }
    return (
      <span>
        {formatDC9UsageAmount(member.weekly_used_usd ?? 0, {
          locale,
          digitsSmall: 4,
        })}{' '}
        / {formatCurrencyFromUSD(limit, { locale })}
      </span>
    )
  }

  return (
    <div className='space-y-4'>
      <Card>
        <CardHeader>
          <CardTitle>{t('All Teams')}</CardTitle>
          <p className='text-muted-foreground text-sm'>
            {t('Review team owners, member counts, balances, and status.')}
          </p>
        </CardHeader>
        <CardContent className='p-0'>
          <StaticDataTable>
            <TableHeader>
              <TableRow>
                <TableHead>{t('Team')}</TableHead>
                <TableHead>{t('Owner')}</TableHead>
                <TableHead>{t('Members')}</TableHead>
                <TableHead>{t('Status')}</TableHead>
                <TableHead>{t('Shared balance')}</TableHead>
                <TableHead className='text-right'>{t('Manage')}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {teams.data.map((item) => {
                const owner = item.members.find((member) => member.is_owner)
                const seatLimit = Number(item.team?.seat_limit || 0)
                const seatUsed = Number(
                  item.team?.seat_used ?? item.members.length
                )
                const closed = Number(item.team?.closed_at || 0) > 0
                return (
                  <TableRow key={`directory-${item.team?.id}`}>
                    <TableCell className='font-medium'>
                      {item.team?.name || `#${item.team?.id}`}
                    </TableCell>
                    <TableCell>
                      <div>{owner?.display_name || owner?.username || '—'}</div>
                      {owner && (
                        <div className='text-muted-foreground text-xs'>
                          {owner.username} · #{owner.user_id}
                        </div>
                      )}
                    </TableCell>
                    <TableCell className='tabular-nums'>
                      {seatLimit > 0
                        ? `${seatUsed} / ${seatLimit}`
                        : seatUsed}
                    </TableCell>
                    <TableCell>
                      <StatusBadge
                        label={closed ? t('Closed') : t('Active')}
                        variant={closed ? 'neutral' : 'success'}
                        copyable={false}
                      />
                    </TableCell>
                    <TableCell className='tabular-nums'>
                      {formatCurrencyFromUSD(item.pool_balance_usd ?? 0, {
                        locale,
                      })}
                    </TableCell>
                    <TableCell className='text-right'>
                      <Button
                        type='button'
                        size='sm'
                        variant='outline'
                        className='gap-1.5'
                        onClick={() =>
                          document
                            .getElementById(`supplier-team-${item.team?.id}`)
                            ?.scrollIntoView({ behavior: 'smooth', block: 'start' })
                        }
                      >
                        {t('Manage')}
                        <ArrowDown className='size-3.5' />
                      </Button>
                    </TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </StaticDataTable>
        </CardContent>
      </Card>
      {teams.data.map((item) => {
        const seatLimit = Number(item.team?.seat_limit || 0)
        const seatUsed = Number(item.team?.seat_used ?? item.members.length)
        const hasSubscriptions = Boolean(
          item.subscriptions && item.subscriptions.length > 0
        )
        const showWeeklyColumn =
          hasSubscriptions ||
          item.members.some((m) => m.weekly_limit_usd !== undefined)

        return (
          <Card
            key={item.team?.id}
            id={`supplier-team-${item.team?.id}`}
            className='scroll-mt-4 overflow-hidden'
          >
            <CardHeader className='space-y-2'>
              <div className='flex flex-wrap items-center justify-between gap-2'>
                <div className='flex flex-wrap items-center gap-2'>
                  <CardTitle>{item.team?.name}</CardTitle>
                  <StatusBadge
                    variant={seatLimit > 0 ? 'info' : 'neutral'}
                    copyable={false}
                  >
                    <Users className='h-3 w-3' />
                    {seatLimit > 0
                      ? t('{{used}} / {{limit}} seats used', {
                          used: seatUsed,
                          limit: seatLimit,
                        })
                      : t('{{count}} members', { count: item.members.length })}
                  </StatusBadge>
                </div>
                {!hasSubscriptions && (
                  <StatusBadge
                    label={t('No active team subscription')}
                    variant='neutral'
                    copyable={false}
                  />
                )}
              </div>
              <p className='text-muted-foreground text-sm'>
                {t('Shared balance')}:{' '}
                {formatCurrencyFromUSD(item.pool_balance_usd ?? 0, { locale })}
              </p>
            </CardHeader>

            {hasSubscriptions && (
              <div className='px-4 pb-4'>
                <SubscriptionBalance
                  title={t('Team subscription')}
                  subscriptions={item.subscriptions}
                />
              </div>
            )}

            <CardContent className='p-0'>
              <StaticDataTable>
                <TableHeader>
                  <TableRow>
                    <TableHead>{t('Member')}</TableHead>
                    {showWeeklyColumn && (
                      <TableHead>{t('Weekly limit')}</TableHead>
                    )}
                    <TableHead>{t('Available balance')}</TableHead>
                    <TableHead>{t('Total spent')}</TableHead>
                    <TableHead>{t('Tokens used')}</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {item.members.map((member) => {
                    let memberBadge = t('Paused')
                    if (member.is_owner) {
                      memberBadge = t('Owner')
                    } else if (member.status === 1) {
                      memberBadge = t('Active')
                    }
                    return (
                      <TableRow key={member.user_id}>
                        <TableCell>
                          <div className='min-w-0'>
                            <div className='truncate'>
                              {member.display_name || member.username}
                            </div>
                            <div className='text-muted-foreground mt-0.5 truncate text-xs'>
                              {member.username} · #{member.user_id} ·{' '}
                              {memberBadge}
                            </div>
                          </div>
                        </TableCell>
                        {showWeeklyColumn && (
                          <TableCell className='tabular-nums'>
                            {renderWeeklyLimit(member)}
                          </TableCell>
                        )}
                        <TableCell className='tabular-nums'>
                          {formatCurrencyFromUSD(member.balance_usd, {
                            locale,
                          })}
                        </TableCell>
                        <TableCell className='tabular-nums'>
                          {formatDC9UsageAmount(member.used_usd, {
                            locale,
                            digitsSmall: 4,
                          })}
                        </TableCell>
                        <TableCell className='tabular-nums'>
                          {formatNumber(
                            member.prompt_tokens + member.completion_tokens,
                            locale
                          )}
                        </TableCell>
                      </TableRow>
                    )
                  })}
                </TableBody>
              </StaticDataTable>
            </CardContent>
          </Card>
        )
      })}
    </div>
  )
}
