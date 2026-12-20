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
import { Check, Copy } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { revealPersonalKey } from '@/features/workspace/api'
import { useAuthStore } from '@/stores/auth-store'

import {
  buildSetupCommand,
  setupCommandPreviews,
  type SetupPlatform,
} from './setup-command'

export function CodexGuide({
  hasKey,
  userId,
}: {
  hasKey: boolean
  userId: number
}) {
  const { t } = useTranslation()
  const [platform, setPlatform] = useState<SetupPlatform>('windows')
  const copy = useMutation({
    gcTime: 0,
    mutationFn: async (selectedPlatform: SetupPlatform) => {
      try {
        if (
          !hasKey ||
          !userId ||
          useAuthStore.getState().auth.user?.id !== userId
        ) {
          throw new Error('No current API key')
        }
        const key = await revealPersonalKey()
        if (useAuthStore.getState().auth.user?.id !== userId) {
          throw new Error('Account changed')
        }
        // Keep credentials out of component/query state and DOM clipboard fallbacks.
        await navigator.clipboard.writeText(
          buildSetupCommand(selectedPlatform, key)
        )
      } catch {
        throw new Error(t('Unable to copy setup command. Please try again.'))
      }
    },
  })
  return (
    <Card className='min-w-0'>
      <CardHeader>
        <CardTitle>{t('One-click setup')}</CardTitle>
        <CardDescription>
          {t('The copied command includes your current API key.')}
        </CardDescription>
      </CardHeader>
      <CardContent className='flex min-w-0 flex-col gap-4'>
        <Tabs
          value={platform}
          onValueChange={(value) => {
            setPlatform(value as SetupPlatform)
            copy.reset()
          }}
        >
          <TabsList className='h-auto max-w-full flex-wrap'>
            <TabsTrigger value='windows' disabled={copy.isPending}>
              Windows
            </TabsTrigger>
            <TabsTrigger value='unix' disabled={copy.isPending}>
              macOS / Linux
            </TabsTrigger>
          </TabsList>
        </Tabs>
        <div
          role='group'
          aria-label={t('Setup command')}
          className='bg-muted flex min-w-0 flex-col overflow-hidden rounded-lg'
        >
          <pre className='max-w-full overflow-x-auto p-4 text-xs leading-relaxed'>
            <code>{setupCommandPreviews[platform]}</code>
          </pre>
          <div className='flex justify-end px-3 pb-3'>
            <Button
              size='sm'
              variant='outline'
              disabled={!hasKey || copy.isPending}
              aria-label={
                copy.isSuccess ? t('Copied') : t('Copy setup command')
              }
              onClick={() => copy.mutate(platform)}
            >
              {copy.isSuccess ? <Check /> : <Copy />}
              {copy.isSuccess ? t('Copied') : t('Copy command')}
            </Button>
          </div>
        </div>
        {!hasKey && (
          <p className='text-muted-foreground text-sm'>
            {t('Create your API key first.')}
          </p>
        )}
        {copy.error && (
          <p role='alert' className='text-destructive text-sm'>
            {copy.error.message}
          </p>
        )}
        <div className='text-muted-foreground space-y-1 text-sm'>
          <p>{t('Restart Codex after setup.')}</p>
          <p>
            {t('Set up once per computer. After changing keys, sign in again.')}
          </p>
        </div>
      </CardContent>
    </Card>
  )
}
