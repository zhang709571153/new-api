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
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { ConfirmDialog } from '@/components/confirm-dialog'
import { Dialog } from '@/components/dialog'
import { ErrorState } from '@/components/error-state'
import { Button } from '@/components/ui/button'
import {
  Field,
  FieldGroup,
  FieldLabel,
  FieldError,
} from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import {
  getUserSubscriptions,
  invalidateUserSubscription,
} from '@/features/subscriptions/api'
import type { UserSubscription } from '@/features/subscriptions/types'
import { api } from '@/lib/api'
import { getCurrencyLabel } from '@/lib/currency'
import { quotaUnitsToDollars, parseQuotaFromDollars } from '@/lib/format'
import {
  getServerErrorMessage,
  requireServerSuccess,
} from '@/lib/server-error-message'
import { useSystemConfigStore } from '@/stores/system-config-store'

import { SubscriptionBalance } from './subscription-balance'

const schema = (maximum: number) =>
  z
    .object({
      monthly_amount: z.number().positive().max(maximum),
      weekly_amount: z.number().positive().max(maximum),
    })
    .refine((v) => v.weekly_amount <= v.monthly_amount, {
      path: ['weekly_amount'],
    })
type AllowanceInput = { monthly_usd: number; weekly_usd: number }
type AllowanceFormInput = z.infer<ReturnType<typeof schema>>

function AllowanceForm(props: {
  subscription?: UserSubscription
  onSubmit: (input: AllowanceInput) => void
  pending: boolean
  error: Error | null
}) {
  const { t } = useTranslation()
  const quotaPerUnit = useSystemConfigStore(
    (state) => state.config.currency.quotaPerUnit
  )
  const maximum = quotaUnitsToDollars(1000000 * quotaPerUnit)
  const form = useForm<AllowanceFormInput>({
    resolver: zodResolver(schema(maximum)),
    defaultValues: {
      monthly_amount: quotaUnitsToDollars(
        props.subscription?.amount_total ?? 200 * quotaPerUnit
      ),
      weekly_amount: quotaUnitsToDollars(
        props.subscription?.weekly_amount ?? 50 * quotaPerUnit
      ),
    },
  })
  return (
    <form
      className='space-y-4'
      onSubmit={form.handleSubmit((values) =>
        props.onSubmit({
          monthly_usd:
            parseQuotaFromDollars(values.monthly_amount) / quotaPerUnit,
          weekly_usd:
            parseQuotaFromDollars(values.weekly_amount) / quotaPerUnit,
        })
      )}
    >
      <FieldGroup>
        {(['monthly_amount', 'weekly_amount'] as const).map((name) => (
          <Field key={name} data-invalid={!!form.formState.errors[name]}>
            <FieldLabel htmlFor={name}>
              {name === 'monthly_amount'
                ? t('Monthly allowance')
                : t('Weekly allowance')}{' '}
              ({getCurrencyLabel()})
            </FieldLabel>
            <Input
              id={name}
              type='number'
              min='0.01'
              max={maximum}
              step='0.01'
              disabled={props.pending}
              aria-invalid={!!form.formState.errors[name]}
              {...form.register(name, { valueAsNumber: true })}
            />
            {form.formState.errors[name] && (
              <FieldError>
                {t(
                  'Enter a positive amount. Weekly allowance cannot exceed monthly allowance.'
                )}
              </FieldError>
            )}
          </Field>
        ))}
      </FieldGroup>
      <p className='text-muted-foreground text-sm'>
        {t(
          'Valid for one month. Refreshes every 7 days. Changing limits preserves usage and expiry. No automatic payment or renewal.'
        )}
      </p>
      {props.error && (
        <p role='alert' className='text-destructive text-sm'>
          {getServerErrorMessage(props.error)}
        </p>
      )}
      <Button type='submit' disabled={props.pending}>
        {props.subscription
          ? t('Save limits')
          : t('Activate monthly allowance')}
      </Button>
    </form>
  )
}

export function AllowanceDialog(props: {
  user: { id: number; username: string }
  onClose: () => void
  onSuccess: () => void
}) {
  const { t } = useTranslation()
  const client = useQueryClient()
  const [openedAt] = useState(() => Date.now() / 1000)
  const [confirmEnd, setConfirmEnd] = useState(false)
  const submitting = useRef(false)
  const query = useQuery({
    queryKey: ['user-allowance', props.user.id],
    queryFn: async () =>
      requireServerSuccess(await getUserSubscriptions(props.user.id)).data ??
      [],
  })
  const active = query.data?.find(
    (row) =>
      row.subscription.status === 'active' &&
      row.subscription.end_time > openedAt
  )?.subscription
  const saved = () => {
    void client.invalidateQueries({ queryKey: ['workspace'] })
    void client.invalidateQueries({ queryKey: ['workspace-team'] })
    void client.invalidateQueries({
      queryKey: ['user-allowance', props.user.id],
    })
    props.onSuccess()
    props.onClose()
  }
  const save = useMutation({
    mutationFn: async (input: AllowanceInput) =>
      requireServerSuccess(
        (
          await api.put(
            `/api/subscription/admin/users/${props.user.id}/allowance`,
            input
          )
        ).data
      ),
    meta: { errorToast: false },
    onSuccess: saved,
    onSettled: () => {
      submitting.current = false
    },
  })
  const cancel = useMutation({
    mutationFn: async (subscriptionId: number) =>
      requireServerSuccess(await invalidateUserSubscription(subscriptionId)),
    meta: { errorToast: false },
    onSuccess: saved,
    onSettled: () => {
      submitting.current = false
    },
  })
  const pending = save.isPending || cancel.isPending
  return (
    <>
      <Dialog
        open
        onOpenChange={(open) => {
          if (!open && !submitting.current) props.onClose()
        }}
        showCloseButton={!pending}
        title={t('Monthly allowance')}
        description={props.user.username}
      >
        {query.isPending && <Skeleton className='h-48' />}
        {query.isError && <ErrorState onRetry={() => void query.refetch()} />}
        {query.isSuccess && (
          <div className='space-y-5'>
            <SubscriptionBalance
              subscriptions={active ? [{ subscription: active }] : []}
            />
            <AllowanceForm
              key={`${props.user.id}-${active?.id ?? 'new'}`}
              subscription={active}
              pending={pending}
              error={save.error}
              onSubmit={(input) => {
                if (submitting.current) return
                submitting.current = true
                save.mutate(input)
              }}
            />
            {active && (
              <Button
                variant='outline'
                disabled={pending}
                onClick={() => {
                  cancel.reset()
                  setConfirmEnd(true)
                }}
              >
                {t('End monthly allowance')}
              </Button>
            )}
            <p className='text-muted-foreground text-xs'>
              {t(
                'PAYGO balance can be adjusted in Edit user. Team subscriptions belong to the team owner.'
              )}
            </p>
          </div>
        )}
      </Dialog>
      <ConfirmDialog
        open={confirmEnd}
        onOpenChange={(open) => {
          if (!submitting.current) setConfirmEnd(open)
        }}
        title={t('End monthly allowance?')}
        desc={t(
          'The remaining allowance will become unavailable immediately. PAYGO balance is unchanged.'
        )}
        destructive
        confirmText={t('End monthly allowance')}
        isLoading={pending}
        handleConfirm={() => {
          if (!active || submitting.current) return
          submitting.current = true
          cancel.mutate(active.id)
        }}
      >
        {cancel.error && (
          <p role='alert' className='text-destructive text-sm'>
            {getServerErrorMessage(cancel.error)}
          </p>
        )}
      </ConfirmDialog>
    </>
  )
}
