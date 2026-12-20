/*
Copyright (C) 2023-2026 QuantumNous

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU Affero General Public License as
published by the Free Software Foundation, either version 3
of the License, or (at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
GNU Affero General Public License for more details.

You should have received a copy of the GNU Affero General Public License
along with this program. If not, see <https://www.gnu.org/licenses/>.
*/
import { Copy, RefreshCw } from 'lucide-react'
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { useCopyToClipboard } from '@/hooks/use-copy-to-clipboard'
import { formatNumber, formatQuota, formatTimestampToDate } from '@/lib/format'

import { getAffiliateLedger, getAffiliateSummary } from '../api'
import type {
  AffiliateInviteeSummary,
  AffiliateLedgerRow,
  AffiliateSummary,
} from '../types'

function formatDate(timestamp?: number) {
  return timestamp ? formatTimestampToDate(timestamp) : '—'
}

function formatPaid(amount: number, currency?: string) {
  if (!amount) return '0'
  return `${formatNumber(amount)}${currency ? ` ${currency}` : ''}`
}

function inviteeStatus(
  item: AffiliateInviteeSummary,
  translate: (key: string) => string
) {
  return item.rebate_count > 0
    ? translate('rebated')
    : translate('Pending recharge')
}

export function AffiliateDetailsPage() {
  const { t } = useTranslation()
  const { copyToClipboard } = useCopyToClipboard()
  const [summary, setSummary] = useState<AffiliateSummary | null>(null)
  const [ledger, setLedger] = useState<AffiliateLedgerRow[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [nowSeconds] = useState(() => Math.floor(Date.now() / 1000))

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [summaryResponse, ledgerResponse] = await Promise.all([
        getAffiliateSummary(),
        getAffiliateLedger({ page: 1, pageSize: 100, action: 'accrue' }),
      ])
      if (!summaryResponse.success || !summaryResponse.data) {
        throw new Error(
          summaryResponse.message || 'Failed to load referral data'
        )
      }
      setSummary(summaryResponse.data)
      setLedger(ledgerResponse.success ? ledgerResponse.data?.items || [] : [])
    } catch (reason) {
      setSummary(null)
      setLedger([])
      setError(
        reason instanceof Error
          ? reason.message
          : 'Failed to load referral data'
      )
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load()
  }, [load])

  const inviteLink = useMemo(() => {
    if (!summary?.aff_code) return ''
    if (typeof window === 'undefined') {
      return `/register?aff=${summary.aff_code}`
    }
    return `${window.location.origin}/register?aff=${encodeURIComponent(summary.aff_code)}`
  }, [summary?.aff_code])

  return (
    <div className='flex flex-col gap-5'>
      <div className='flex items-center justify-end'>
        <Button
          variant='outline'
          size='sm'
          onClick={() => void load()}
          disabled={loading}
        >
          <RefreshCw className={loading ? 'animate-spin' : ''} />
          {t('Refresh')}
        </Button>
      </div>

      {error ? (
        <div className='border-destructive/40 bg-destructive/5 text-destructive rounded-lg border p-4 text-sm'>
          {error}
        </div>
      ) : null}

      {/* eslint-disable-next-line no-nested-ternary */}
      {summary ? (
        <>
          <div className='grid gap-3 sm:grid-cols-2 lg:grid-cols-4'>
            {[
              [
                t('Rebate rate'),
                `${summary.effective_rebate_rate_percent || 0}%`,
              ],
              [t('Invited users'), formatNumber(summary.aff_count)],
              [
                t('Total invitee paid'),
                formatPaid(
                  summary.total_invitee_paid_amount,
                  summary.total_invitee_paid_currency
                ),
              ],
              [t('Total rebate'), formatQuota(summary.aff_history_quota)],
            ].map(([label, value]) => (
              <div key={label} className='bg-muted/30 rounded-lg border p-3'>
                <div className='text-muted-foreground text-xs'>{label}</div>
                <div className='mt-1 text-lg font-semibold tabular-nums'>
                  {value}
                </div>
              </div>
            ))}
          </div>

          <div className='bg-muted/30 flex flex-wrap items-center gap-2 rounded-lg border p-3'>
            <code className='min-w-0 flex-1 truncate font-mono text-sm font-semibold'>
              {summary.aff_code || '—'}
            </code>
            <Button
              variant='outline'
              size='sm'
              disabled={!summary.aff_code}
              onClick={() => void copyToClipboard(summary.aff_code)}
            >
              <Copy />
              {t('Copy code')}
            </Button>
            <Button
              variant='outline'
              size='sm'
              disabled={!inviteLink}
              onClick={() => void copyToClipboard(inviteLink)}
            >
              <Copy />
              {t('Copy referral link')}
            </Button>
          </div>

          <section className='flex flex-col gap-2'>
            <div className='flex items-center justify-between gap-2'>
              <h3 className='text-sm font-semibold'>{t('Invited users')}</h3>
              <span className='text-muted-foreground text-xs'>
                {summary.rebated_invitee_count || 0} {t('rebated')}
              </span>
            </div>
            <div className='overflow-x-auto rounded-lg border'>
              <table className='w-full min-w-[760px] text-sm'>
                <thead className='bg-muted/50 text-muted-foreground text-left'>
                  <tr>
                    <th className='px-3 py-2 font-medium'>{t('User')}</th>
                    <th className='px-3 py-2 font-medium'>{t('Joined')}</th>
                    <th className='px-3 py-2 font-medium'>{t('Status')}</th>
                    <th className='px-3 py-2 text-right font-medium'>
                      {t('Total paid')}
                    </th>
                    <th className='px-3 py-2 text-right font-medium'>
                      {t('Rebate')}
                    </th>
                    <th className='px-3 py-2 font-medium'>
                      {t('Last payment')}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {(summary.invitees || []).map((item) => (
                    <tr key={item.user_id} className='border-t'>
                      <td className='px-3 py-2'>
                        <div className='font-medium'>
                          {item.username || `#${item.user_id}`}
                        </div>
                        <div className='text-muted-foreground text-xs'>
                          {item.email || '—'}
                        </div>
                      </td>
                      <td className='px-3 py-2 whitespace-nowrap'>
                        {formatDate(item.created_at)}
                      </td>
                      <td className='px-3 py-2'>
                        <Badge
                          variant={
                            item.rebate_count > 0 ? 'secondary' : 'outline'
                          }
                        >
                          {inviteeStatus(item, t)}
                        </Badge>
                      </td>
                      <td className='px-3 py-2 text-right tabular-nums'>
                        {formatPaid(
                          item.total_paid_amount,
                          item.total_paid_currency
                        )}
                      </td>
                      <td className='px-3 py-2 text-right font-semibold tabular-nums'>
                        {formatQuota(item.total_rebate)}
                      </td>
                      <td className='px-3 py-2 whitespace-nowrap'>
                        {formatDate(item.last_paid_at)}
                      </td>
                    </tr>
                  ))}
                  {!summary.invitees?.length && (
                    <tr>
                      <td
                        colSpan={6}
                        className='text-muted-foreground px-3 py-8 text-center'
                      >
                        {t('No invited users yet')}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>

          <section className='flex flex-col gap-2'>
            <div className='flex items-center justify-between gap-2'>
              <h3 className='text-sm font-semibold'>
                {t('Recharge rebate records')}
              </h3>
              <span className='text-muted-foreground text-xs'>
                {summary.total_rebate_orders || ledger.length} {t('records')}
              </span>
            </div>
            <div className='overflow-x-auto rounded-lg border'>
              <table className='w-full min-w-[760px] text-sm'>
                <thead className='bg-muted/50 text-muted-foreground text-left'>
                  <tr>
                    <th className='px-3 py-2 font-medium'>{t('Date')}</th>
                    <th className='px-3 py-2 font-medium'>{t('Invitee')}</th>
                    <th className='px-3 py-2 font-medium'>
                      {t('Source order')}
                    </th>
                    <th className='px-3 py-2 text-right font-medium'>
                      {t('Payment')}
                    </th>
                    <th className='px-3 py-2 text-right font-medium'>
                      {t('Rebate')}
                    </th>
                    <th className='px-3 py-2 font-medium'>{t('Status')}</th>
                  </tr>
                </thead>
                <tbody>
                  {ledger.map((row) => (
                    <tr key={row.id} className='border-t'>
                      <td className='px-3 py-2 whitespace-nowrap'>
                        {formatDate(row.created_at)}
                      </td>
                      <td className='px-3 py-2'>
                        {row.invitee_username ||
                          (row.source_user_id ? `#${row.source_user_id}` : '—')}
                      </td>
                      <td className='px-3 py-2'>
                        {row.source_order_type || '—'}
                        {row.source_order_id ? ` #${row.source_order_id}` : ''}
                      </td>
                      <td className='px-3 py-2 text-right tabular-nums'>
                        {formatPaid(
                          row.payment_amount || 0,
                          row.payment_currency
                        )}
                      </td>
                      <td className='px-3 py-2 text-right font-semibold tabular-nums'>
                        {formatQuota(row.amount)}
                      </td>
                      <td className='px-3 py-2'>
                        <Badge
                          variant={
                            row.frozen_until && row.frozen_until > nowSeconds
                              ? 'warning'
                              : 'secondary'
                          }
                        >
                          {row.frozen_until && row.frozen_until > nowSeconds
                            ? t('Frozen')
                            : t('Credited')}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                  {!ledger.length && (
                    <tr>
                      <td
                        colSpan={6}
                        className='text-muted-foreground px-3 py-8 text-center'
                      >
                        {t('No recharge rebates yet')}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </section>
        </>
      ) : loading ? (
        <div className='text-muted-foreground py-10 text-center'>
          {t('Loading...')}
        </div>
      ) : null}
    </div>
  )
}
