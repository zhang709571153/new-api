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
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { Dialog } from '@/components/dialog'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  formatCurrencyFromUSD,
  getCurrencyLabel,
  getCurrencyDisplay,
} from '@/lib/currency'
import { parseQuotaFromDollars, quotaUnitsToDollars } from '@/lib/format'
import { getServerErrorMessage } from '@/lib/server-error-message'

import { updateWorkspaceMember, type WorkspaceMember } from './api'

const schema = (maximum: number) =>
  z.object({ amount: z.number().min(0).max(maximum) })
type MemberInput = z.infer<ReturnType<typeof schema>>

export function MemberSettings(props: {
  member: WorkspaceMember
  useWeeklyLimit?: boolean
  onClose: () => void
}) {
  const { t } = useTranslation()
  const client = useQueryClient()
  const { config } = getCurrencyDisplay()
  const maximum = quotaUnitsToDollars(100000 * config.quotaPerUnit)
  const legacyMaximum = quotaUnitsToDollars(4000 * config.quotaPerUnit)
  const isWeeklyMode =
    Boolean(props.useWeeklyLimit) || props.member.weekly_limit_usd !== undefined

  const initialWeeklyUsd = props.member.weekly_limit_usd ?? 0
  const [unlimited, setUnlimited] = useState(
    isWeeklyMode && initialWeeklyUsd < 0
  )

  const initialDisplayAmount = isWeeklyMode
    ? quotaUnitsToDollars(Math.max(0, initialWeeklyUsd) * config.quotaPerUnit)
    : quotaUnitsToDollars(props.member.allowance_usd * config.quotaPerUnit)

  const activeMax = isWeeklyMode ? maximum : legacyMaximum
  const form = useForm<MemberInput>({
    resolver: zodResolver(schema(activeMax)),
    defaultValues: {
      amount: initialDisplayAmount,
    },
  })

  const mutation = useMutation({
    meta: { errorToast: false },
    mutationFn: (input: MemberInput) => {
      if (isWeeklyMode) {
        if (unlimited) {
          return updateWorkspaceMember(props.member.user_id, {
            weekly_limit_usd: -1,
          })
        }
        const usdValue =
          input.amount <= 0
            ? 0
            : parseQuotaFromDollars(input.amount) / config.quotaPerUnit
        return updateWorkspaceMember(props.member.user_id, {
          weekly_limit_usd: usdValue,
        })
      }
      return updateWorkspaceMember(props.member.user_id, {
        allowance_usd:
          parseQuotaFromDollars(input.amount) / config.quotaPerUnit,
      })
    },
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ['workspace-team'] })
      props.onClose()
    },
  })

  const handleFormSubmit = form.handleSubmit((input) => {
    mutation.mutate(input)
  })

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !mutation.isPending) props.onClose()
      }}
      title={isWeeklyMode ? t('Set weekly limit') : t('Set allowance')}
      description={props.member.display_name || props.member.username}
    >
      <form
        className='space-y-4'
        onSubmit={(event) => {
          if (isWeeklyMode && unlimited) {
            event.preventDefault()
            mutation.mutate({ amount: 0 })
            return
          }
          void handleFormSubmit(event)
        }}
      >
        {isWeeklyMode && (
          <div className='flex items-center gap-2'>
            <Checkbox
              id='member-weekly-unlimited'
              checked={unlimited}
              disabled={mutation.isPending}
              onCheckedChange={(checked) => {
                setUnlimited(checked === true)
              }}
            />
            <Label
              htmlFor='member-weekly-unlimited'
              className='cursor-pointer text-sm font-normal'
            >
              {t('No separate limit (follow team quota)')}
            </Label>
          </div>
        )}

        {(!isWeeklyMode || !unlimited) && (
          <div className='space-y-2'>
            <div className='flex flex-wrap items-center justify-between gap-2'>
              <Label htmlFor='member-amount'>
                {isWeeklyMode
                  ? `${t('Weekly team limit')} (${getCurrencyLabel()})`
                  : `${t('Remaining allowance')} (${getCurrencyLabel()})`}
              </Label>
              {isWeeklyMode && (
                <Button
                  type='button'
                  variant='ghost'
                  size='sm'
                  className='h-7 px-2 text-xs'
                  disabled={mutation.isPending}
                  onClick={() =>
                    form.setValue('amount', 0, {
                      shouldDirty: true,
                      shouldValidate: true,
                    })
                  }
                >
                  {t('Pause team quota (0)')}
                </Button>
              )}
            </div>
            <Input
              id='member-amount'
              type='number'
              min='0'
              max={activeMax}
              step='0.01'
              disabled={mutation.isPending}
              aria-invalid={!!form.formState.errors.amount}
              {...form.register('amount', { valueAsNumber: true })}
            />
          </div>
        )}

        <p className='text-muted-foreground text-sm'>
          {isWeeklyMode
            ? t(
                'Set to 0 to pause team funding for this member; requests automatically fall back to their personal plan or personal wallet.'
              )
            : t(
                'Members share this balance. Their limits do not reserve funds.'
              )}
        </p>

        {!unlimited && form.formState.errors.amount && (
          <p role='alert' className='text-destructive text-sm'>
            {t('Enter an amount between {{min}} and {{max}}.', {
              min: formatCurrencyFromUSD(0),
              max: formatCurrencyFromUSD(isWeeklyMode ? 100000 : 4000),
            })}
          </p>
        )}
        {mutation.isError && (
          <p role='alert' className='text-destructive text-sm'>
            {getServerErrorMessage(mutation.error)}
          </p>
        )}
        <Button type='submit' disabled={mutation.isPending} className='w-full'>
          {t('Save')}
        </Button>
      </form>
    </Dialog>
  )
}
