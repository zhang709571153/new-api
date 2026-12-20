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
import { ChevronLeft, ChevronRight, RefreshCw } from 'lucide-react'
import {
  type ReactNode,
  useCallback,
  useEffect,
  useMemo,
  useState,
} from 'react'
import { useTranslation } from 'react-i18next'

import { Dialog } from '@/components/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { formatQuota, formatNumber } from '@/lib/format'
import { getServerErrorMessage } from '@/lib/server-error-message'

import { getAffiliateLedger } from '../api'
import type { AffiliateLedgerAction, AffiliateLedgerRow } from '../types'

interface AffiliateLedgerDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  admin?: boolean
}

const PAGE_SIZE = 20

function formatDate(timestamp?: number) {
  if (!timestamp) return '—'
  const date = new Date(timestamp * 1000)
  return Number.isNaN(date.getTime()) ? '—' : date.toLocaleString()
}

function isFrozen(row: AffiliateLedgerRow) {
  return Boolean(row.frozen_until && row.frozen_until > Math.floor(Date.now() / 1000))
}

export function AffiliateLedgerDialog({
  open,
  onOpenChange,
  admin = false,
}: AffiliateLedgerDialogProps) {
  const { t } = useTranslation()
  const [page, setPage] = useState(1)
  const [action, setAction] = useState<AffiliateLedgerAction>('')
  const [rows, setRows] = useState<AffiliateLedgerRow[]>([])
  const [total, setTotal] = useState(0)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [userIdFilter, setUserIdFilter] = useState('')
  const [sourceUserIdFilter, setSourceUserIdFilter] = useState('')
  const [appliedUserId, setAppliedUserId] = useState<number>()
  const [appliedSourceUserId, setAppliedSourceUserId] = useState<number>()

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const response = await getAffiliateLedger({
        page,
        pageSize: PAGE_SIZE,
        action: action || undefined,
        admin,
        userId: appliedUserId,
        sourceUserId: appliedSourceUserId,
      })
      if (!response.success) {
        throw new Error(response.message || t('Failed to load affiliate ledger'))
      }
      setRows(response.data?.items || [])
      setTotal(response.data?.total || 0)
    } catch (reason) {
      setRows([])
      setTotal(0)
      setError(getServerErrorMessage(reason, t('Failed to load affiliate ledger')))
    } finally {
      setLoading(false)
    }
  }, [action, admin, appliedSourceUserId, appliedUserId, page, t])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (open) void load()
  }, [load, open])

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE))
  const pageLabel = useMemo(
    () => `${page} / ${totalPages}`,
    [page, totalPages]
  )

  const handleActionChange = (value: string) => {
    setAction(value === 'all' ? '' : (value as AffiliateLedgerAction))
    setPage(1)
  }

  const handleApplyFilters = () => {
    const parseFilter = (value: string) => {
      const parsed = Number.parseInt(value.trim(), 10)
      return Number.isInteger(parsed) && parsed > 0 ? parsed : undefined
    }
    setAppliedUserId(parseFilter(userIdFilter))
    setAppliedSourceUserId(parseFilter(sourceUserIdFilter))
    setPage(1)
  }

  const handleClearFilters = () => {
    setUserIdFilter('')
    setSourceUserIdFilter('')
    setAppliedUserId(undefined)
    setAppliedSourceUserId(undefined)
    setPage(1)
  }

  let tableBody: ReactNode
  if (loading) {
    tableBody = (
      <tr>
        <td
          colSpan={admin ? 8 : 7}
          className='text-muted-foreground px-3 py-10 text-center'
        >
          {t('Loading...')}
        </td>
      </tr>
    )
  } else if (rows.length === 0) {
    tableBody = (
      <tr>
        <td
          colSpan={admin ? 8 : 7}
          className='text-muted-foreground px-3 py-10 text-center'
        >
          {t('No affiliate ledger records')}
        </td>
      </tr>
    )
  } else {
    tableBody = rows.map((row) => (
      <tr key={row.id} className='border-t align-top'>
        {admin && (
          <td className='px-3 py-2 tabular-nums'>
            <div>{row.user_id}</div>
            {row.source_user_id ? (
              <div className='text-muted-foreground text-xs'>
                {t('Source')}: {row.source_user_id}
              </div>
            ) : null}
          </td>
        )}
        <td className='px-3 py-2'>
          <span className='rounded bg-muted px-2 py-1 text-xs'>
            {t(row.action)}
          </span>
        </td>
        <td className='px-3 py-2 font-medium tabular-nums'>
          {formatQuota(row.amount)}
          {isFrozen(row) && (
            <div className='text-amber-600 text-xs dark:text-amber-400'>
              {t('Frozen')}
            </div>
          )}
        </td>
        <td className='px-3 py-2'>
          {row.source_order_type || '—'}
          {row.source_order_id ? ` #${row.source_order_id}` : ''}
        </td>
        <td className='max-w-48 truncate px-3 py-2 font-mono text-xs'>
          {row.trade_no || '—'}
        </td>
        <td className='px-3 py-2 tabular-nums'>
          {row.payment_amount
            ? `${formatNumber(row.payment_amount)} ${row.payment_currency || ''}`
            : '—'}
        </td>
        <td className='px-3 py-2 text-xs'>{formatDate(row.frozen_until)}</td>
        <td className='px-3 py-2 text-xs'>{formatDate(row.created_at)}</td>
      </tr>
    ))
  }

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={admin ? t('Affiliate Ledger') : t('Referral Ledger')}
      description={
        admin
          ? t('Review referral rewards, frozen quota and order attribution.')
          : t('Review your referral rewards and order attribution.')
      }
      contentClassName='sm:max-w-6xl'
    >
      <div className='space-y-3'>
        <div className='flex flex-wrap items-center justify-between gap-2'>
          <div className='flex flex-wrap items-center gap-2'>
            <Select value={action || 'all'} onValueChange={handleActionChange}>
              <SelectTrigger className='w-40'>
                <SelectValue placeholder={t('All actions')} />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  <SelectItem value='all'>{t('All actions')}</SelectItem>
                  <SelectItem value='accrue'>{t('Accrual')}</SelectItem>
                  <SelectItem value='transfer'>{t('Transfer')}</SelectItem>
                  <SelectItem value='withdraw'>{t('Withdrawal')}</SelectItem>
                </SelectGroup>
              </SelectContent>
            </Select>
            {admin && (
              <>
                <Input
                  value={userIdFilter}
                  onChange={(event) => setUserIdFilter(event.target.value)}
                  placeholder={t('User ID')}
                  aria-label={t('Filter by user ID')}
                  inputMode='numeric'
                  className='w-28'
                />
                <Input
                  value={sourceUserIdFilter}
                  onChange={(event) =>
                    setSourceUserIdFilter(event.target.value)
                  }
                  placeholder={t('Invitee ID')}
                  aria-label={t('Filter by invitee ID')}
                  inputMode='numeric'
                  className='w-28'
                />
                <Button
                  variant='outline'
                  size='sm'
                  onClick={handleApplyFilters}
                  disabled={loading}
                >
                  {t('Filter')}
                </Button>
                {(userIdFilter || sourceUserIdFilter) && (
                  <Button
                    variant='ghost'
                    size='sm'
                    onClick={handleClearFilters}
                    disabled={loading}
                  >
                    {t('Clear')}
                  </Button>
                )}
              </>
            )}
          </div>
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
          <div className='rounded-lg border border-destructive/40 bg-destructive/5 p-4 text-sm text-destructive'>
            {error}
          </div>
        ) : (
          <div className='overflow-x-auto rounded-lg border'>
            <table className='w-full min-w-[980px] text-sm'>
              <thead className='bg-muted/50 text-muted-foreground text-left'>
                <tr>
                  {admin && <th className='px-3 py-2 font-medium'>{t('User')}</th>}
                  <th className='px-3 py-2 font-medium'>{t('Action')}</th>
                  <th className='px-3 py-2 font-medium'>{t('Amount')}</th>
                  <th className='px-3 py-2 font-medium'>{t('Source Order')}</th>
                  <th className='px-3 py-2 font-medium'>{t('Trade No.')}</th>
                  <th className='px-3 py-2 font-medium'>{t('Payment')}</th>
                  <th className='px-3 py-2 font-medium'>{t('Frozen Until')}</th>
                  <th className='px-3 py-2 font-medium'>{t('Created')}</th>
                </tr>
              </thead>
              <tbody>{tableBody}</tbody>
            </table>
          </div>
        )}

        <div className='flex items-center justify-between gap-2'>
          <span className='text-muted-foreground text-xs'>
            {t('{{total}} records', { total })}
          </span>
          <div className='flex items-center gap-1'>
            <Button
              variant='outline'
              size='icon-sm'
              onClick={() => setPage((value) => Math.max(1, value - 1))}
              disabled={page <= 1 || loading}
              aria-label={t('Previous page')}
            >
              <ChevronLeft />
            </Button>
            <span className='text-muted-foreground min-w-16 text-center text-xs tabular-nums'>
              {pageLabel}
            </span>
            <Button
              variant='outline'
              size='icon-sm'
              onClick={() => setPage((value) => Math.min(totalPages, value + 1))}
              disabled={page >= totalPages || loading}
              aria-label={t('Next page')}
            >
              <ChevronRight />
            </Button>
          </div>
        </div>
      </div>
    </Dialog>
  )
}
