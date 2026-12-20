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
import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ConfirmDialog } from '@/components/confirm-dialog'
import { CopyButton } from '@/components/copy-button'
import { Dialog } from '@/components/dialog'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'

import { revealMemberKey, type WorkspaceMember } from './api'

export function MemberKey(props: {
  member: WorkspaceMember
  onClose: () => void
}) {
  const { t } = useTranslation()
  const [secret, setSecret] = useState('')
  const [reset, setReset] = useState(false)
  const mutation = useMutation({
    gcTime: 0,
    mutationFn: async (rotate: boolean) => {
      setSecret(await revealMemberKey(props.member.user_id, rotate))
      setReset(false)
    },
  })
  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open && !mutation.isPending) props.onClose()
      }}
      title={t('Member API key')}
      description={props.member.display_name || props.member.username}
    >
      <div className='space-y-4'>
        <Input
          readOnly
          value={secret || props.member.masked_key || '••••••••'}
          type={secret ? 'text' : 'password'}
          aria-label={t('Member API key')}
        />
        <div className='flex flex-wrap gap-2'>
          {secret ? (
            <CopyButton
              value={secret}
              size='default'
              variant='default'
              aria-label={t('Copy API key')}
            >
              {t('Copy API key')}
            </CopyButton>
          ) : (
            <Button
              disabled={mutation.isPending}
              onClick={() => mutation.mutate(false)}
            >
              {t('Show key')}
            </Button>
          )}
          <Button
            variant='outline'
            disabled={mutation.isPending}
            onClick={() => setReset(true)}
          >
            {t('Reset key')}
          </Button>
        </div>
        {mutation.isError && (
          <p role='alert' className='text-destructive text-sm'>
            {mutation.error.message}
          </p>
        )}
      </div>
      <ConfirmDialog
        open={reset}
        onOpenChange={setReset}
        title={t('Reset API key?')}
        desc={t(
          'The old key will stop working. Update connected apps with the new key.'
        )}
        destructive
        confirmText={t('Reset key')}
        isLoading={mutation.isPending}
        handleConfirm={() => mutation.mutate(true)}
      />
    </Dialog>
  )
}
