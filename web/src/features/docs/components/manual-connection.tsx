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
import { Link } from '@tanstack/react-router'
import { useTranslation } from 'react-i18next'

import { CopyButton } from '@/components/copy-button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'

import { DOCS_LINKS } from '../constants'
import { getDocsSiteOrigin } from '../lib/setup-command'

export function ManualConnection() {
  const { t } = useTranslation()
  const origin = getDocsSiteOrigin()
  const openaiBase = `${origin}/v1`
  const chatEndpoint = `${origin}/v1/chat/completions`
  const anthropicBase = origin
  const geminiBase = `${origin}/v1beta`

  return (
    <Card className='min-w-0'>
      <CardHeader>
        <CardTitle>{t('Manual connection details')}</CardTitle>
        <CardDescription>
          {t('For manual setup, use the address expected by your client.')}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <dl className='divide-border divide-y rounded-lg border px-3 text-sm'>
          <div className='grid gap-2 py-3 sm:grid-cols-[160px_minmax(0,1fr)] sm:items-center'>
            <dt className='text-muted-foreground'>{t('OpenAI Base URL')}</dt>
            <dd className='flex min-w-0 items-center gap-2'>
              <code className='min-w-0 flex-1 break-all'>{openaiBase}</code>
              <CopyButton
                value={openaiBase}
                variant='outline'
                size='sm'
                aria-label={t('Copy OpenAI Base URL')}
              />
            </dd>
          </div>
          <div className='grid gap-2 py-3 sm:grid-cols-[160px_minmax(0,1fr)] sm:items-center'>
            <dt className='text-muted-foreground'>{t('Request URL')}</dt>
            <dd className='flex min-w-0 items-center gap-2'>
              <code className='min-w-0 flex-1 break-all'>{chatEndpoint}</code>
              <CopyButton
                value={chatEndpoint}
                variant='outline'
                size='sm'
                aria-label={t('Copy URL')}
              />
            </dd>
          </div>
          <div className='grid gap-2 py-3 sm:grid-cols-[160px_minmax(0,1fr)] sm:items-center'>
            <dt className='text-muted-foreground'>
              {t('Anthropic Base URL')}
            </dt>
            <dd className='flex min-w-0 items-center gap-2'>
              <code className='min-w-0 flex-1 break-all'>{anthropicBase}</code>
              <CopyButton
                value={anthropicBase}
                variant='outline'
                size='sm'
                aria-label={t('Copy Anthropic Base URL')}
              />
            </dd>
          </div>
          <div className='grid gap-2 py-3 sm:grid-cols-[160px_minmax(0,1fr)] sm:items-center'>
            <dt className='text-muted-foreground'>{t('Gemini Base URL')}</dt>
            <dd className='flex min-w-0 items-center gap-2'>
              <code className='min-w-0 flex-1 break-all'>{geminiBase}</code>
              <CopyButton
                value={geminiBase}
                variant='outline'
                size='sm'
                aria-label={t('Copy Gemini Base URL')}
              />
            </dd>
          </div>
          <div className='grid gap-2 py-3 sm:grid-cols-[160px_minmax(0,1fr)] sm:items-center'>
            <dt className='text-muted-foreground'>{t('API key')}</dt>
            <dd>
              <Link
                to={DOCS_LINKS.workspace}
                className='underline underline-offset-4'
              >
                {t('View the current scope’s setup in My workspace')}
              </Link>
            </dd>
          </div>
          <div className='grid gap-2 py-3 sm:grid-cols-[160px_minmax(0,1fr)] sm:items-center'>
            <dt className='text-muted-foreground'>{t('Model')}</dt>
            <dd className='flex flex-wrap gap-2'>
              <code>gpt-6-astra</code>
              <code>claude-opus-5-5</code>
              <code>gemini-4-neon</code>
            </dd>
          </div>
        </dl>
      </CardContent>
    </Card>
  )
}
