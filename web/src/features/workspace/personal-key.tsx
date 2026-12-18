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
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Eye, EyeOff, KeyRound } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ConfirmDialog } from '@/components/confirm-dialog'
import { CopyButton } from '@/components/copy-button'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Input } from '@/components/ui/input'
import { useCopyToClipboard } from '@/hooks/use-copy-to-clipboard'

import {
  createPersonalKey,
  revealPersonalKey,
  type PersonalKey as KeyInfo,
} from './api'

export function PersonalKeyCard(props: {
  apiKey: KeyInfo | null
  userId: number
}) {
  const { t } = useTranslation()
  const client = useQueryClient()
  const [secret, setSecret] = useState('')
  const [confirmReset, setConfirmReset] = useState(false)
  const { copyToClipboard } = useCopyToClipboard()
  useEffect(() => {
    setSecret('')
  }, [props.userId, props.apiKey?.id])
  const create = useMutation({
    gcTime: 0,
    mutationFn: createPersonalKey,
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ['workspace'] })
    },
  })
  const reveal = useMutation({
    gcTime: 0,
    mutationFn: async (action: 'show' | 'copy' | 'reset') => {
      const key = await revealPersonalKey(action === 'reset')
      if (action === 'copy') {
        await copyToClipboard(key)
        return
      }
      setSecret(key)
      if (action === 'reset') {
        setConfirmReset(false)
        void client.invalidateQueries({ queryKey: ['workspace'] })
      }
    },
  })
  const pending = reveal.isPending || create.isPending
  const error = reveal.error || create.error
  return (
    <Card className='min-w-0'>
      <CardHeader>
        <CardTitle className='flex items-center gap-2'>
          <KeyRound className='size-5' />
          {t('My API key')}
        </CardTitle>
        <CardDescription>
          {t('Use this key to connect your apps. Keep it private.')}
        </CardDescription>
      </CardHeader>
      <CardContent className='space-y-4'>
        {props.apiKey?.id ? (
          <>
            <div className='flex min-w-0 items-center gap-2'>
              <Input
                readOnly
                value={secret || props.apiKey.masked_key}
                type={secret ? 'text' : 'password'}
                aria-label={t('My API key')}
                className='min-w-0 font-mono'
              />
              <Button
                size='icon'
                variant='outline'
                disabled={pending}
                aria-label={secret ? t('Hide key') : t('Show key')}
                onClick={() => (secret ? setSecret('') : reveal.mutate('show'))}
              >
                {secret ? <EyeOff /> : <Eye />}
              </Button>
              {secret ? (
                <CopyButton
                  value={secret}
                  variant='outline'
                  aria-label={t('Copy API key')}
                />
              ) : (
                <Button
                  variant='outline'
                  disabled={pending}
                  onClick={() => reveal.mutate('copy')}
                >
                  {t('Copy API key')}
                </Button>
              )}
            </div>
            <div className='flex justify-end'>
              <Button
                variant='ghost'
                size='sm'
                disabled={pending}
                onClick={() => setConfirmReset(true)}
              >
                {t('Reset key')}
              </Button>
            </div>
          </>
        ) : (
          <Button disabled={pending} onClick={() => create.mutate()}>
            {t('Create my API key')}
          </Button>
        )}
        {error && (
          <p role='alert' className='text-destructive text-sm'>
            {error.message}
          </p>
        )}
      </CardContent>
      <ConfirmDialog
        open={confirmReset}
        onOpenChange={setConfirmReset}
        title={t('Reset API key?')}
        desc={t(
          'The old key will stop working. Update connected apps with the new key.'
        )}
        destructive
        confirmText={t('Reset key')}
        isLoading={pending}
        handleConfirm={() => reveal.mutate('reset')}
      />
    </Card>
  )
}
