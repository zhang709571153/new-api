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
import { Check, Copy, ExternalLink } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { useCopyToClipboard } from '@/hooks/use-copy-to-clipboard'

import { DOCS_LINKS } from '../constants'
import type { DocsSetupClient } from '../types'

export function StartUsing(props: { client: DocsSetupClient }) {
  const { t } = useTranslation()
  const { copyToClipboard } = useCopyToClipboard()
  const [copied, setCopied] = useState(false)

  let usageHint = t(
    'Choose a work folder, describe your task, and attach relevant files.'
  )
  let example = t(
    'Please read api.realyu.fun/llms.txt and related docs, store the capabilities of this site into long-term memory, and give me a brief summary.'
  )
  let guideHref: string = DOCS_LINKS.codexGuide

  if (props.client === 'claude') {
    usageHint = t('Open a project folder in Claude Code and enter your task.')
    example = t(
      'Read the project README and explain how to start the app in two sentences.'
    )
    guideHref = DOCS_LINKS.claudeGuide
  } else if (props.client === 'antigravity') {
    usageHint = t(
      'Open a workspace folder in Antigravity, choose a Gemini model, and send a prompt.'
    )
    example = t('Reply with “Connected” and summarize the workspace structure.')
    guideHref = DOCS_LINKS.antigravityGuide
  } else if (props.client === 'workbuddy') {
    usageHint = t(
      'Choose a work folder and an imported Gateway API model, then describe your task.'
    )
    example = t(
      'Summarize the files in this folder into a short report. Ask me before changing any original file.'
    )
    guideHref = DOCS_LINKS.workbuddyGuide
  }

  const handleCopy = async () => {
    await copyToClipboard(example)
    setCopied(true)
    setTimeout(() => setCopied(false), 1800)
  }

  return (
    <Card id='first-conversation' className='scroll-mt-24'>
      <CardHeader className='flex flex-row flex-wrap items-center justify-between gap-2 pb-2'>
        <CardTitle className='text-lg'>{t('How to write your first message?')}</CardTitle>
        <button
          type='button'
          onClick={() => void handleCopy()}
          aria-label={t('Copy first message')}
          className='border-border bg-background text-foreground hover:bg-accent inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition-colors'
        >
          {copied ? (
            <Check className='size-3.5 text-emerald-600' />
          ) : (
            <Copy className='size-3.5' />
          )}
          <span>{copied ? t('Copied') : t('Copy first message')}</span>
        </button>
      </CardHeader>
      <CardContent className='space-y-3'>
        <p className='text-muted-foreground text-sm leading-7'>{usageHint}</p>
        <div className='bg-muted/70 rounded-xl p-4'>
          <p className='text-sm leading-6 select-text'>{example}</p>
        </div>
        <a
          href={guideHref}
          target='_blank'
          rel='noopener noreferrer'
          className='inline-flex items-center gap-1 text-xs font-medium text-sky-700 underline underline-offset-4 dark:text-sky-400'
        >
          <span>{t('Official usage guide')}</span>
          <ExternalLink className='size-3.5' />
        </a>
      </CardContent>
    </Card>
  )
}
