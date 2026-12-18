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
import { useTranslation } from 'react-i18next'

import { CopyButton } from '@/components/copy-button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'

import { getDocsSiteOrigin } from '../lib/setup-command'

export function ApiAddresses() {
  const { t } = useTranslation()
  const origin = getDocsSiteOrigin()
  const addresses = [
    { label: 'Claude Code / Claude App', url: origin },
    { label: 'Codex / OpenAI API', url: `${origin}/v1` },
    { label: 'Gemini / Antigravity App', url: origin },
    { label: 'WorkBuddy', url: `${origin}/v1/chat/completions` },
    {
      label: t('Video Generation API (/v1/videos)'),
      url: `${origin}/v1/videos`,
    },
    {
      label: t('Async Task API (/v1/tasks)'),
      url: `${origin}/v1/tasks`,
    },
  ]
  return (
    <section id='api-addresses' className='scroll-mt-24'>
      <Card>
        <CardHeader>
          <CardTitle>{t('API addresses')}</CardTitle>
          <CardDescription>
            {t('For manual setup, use the address expected by your client.')}
          </CardDescription>
        </CardHeader>
        <CardContent className='space-y-4'>
          <dl className='divide-border divide-y text-sm'>
            {addresses.map((address) => (
              <div
                key={address.label}
                className='grid gap-2 py-3 sm:grid-cols-[190px_minmax(0,1fr)] sm:items-center'
              >
                <dt className='font-medium'>{address.label}</dt>
                <dd className='flex min-w-0 items-center gap-2'>
                  <code className='min-w-0 flex-1 break-all'>
                    {address.url}
                  </code>
                  <CopyButton
                    value={address.url}
                    variant='outline'
                    size='sm'
                    aria-label={t('Copy {{client}} address', {
                      client: address.label,
                    })}
                  />
                </dd>
              </div>
            ))}
          </dl>
          <p className='text-muted-foreground text-sm leading-6'>
            {t(
              'Personal and team access use separate API keys. Team usage is charged to the selected team.'
            )}
          </p>
        </CardContent>
      </Card>
    </section>
  )
}
