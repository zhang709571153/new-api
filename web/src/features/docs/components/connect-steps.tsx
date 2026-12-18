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
import { Check, Copy } from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { OsBrandIcon } from '@/components/realyu-brand-icons'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'

import type { SetupCommandState } from '../hooks/use-setup-command'
import { TemplateText } from '../lib/template-text'
import type { DocsPlatform, DocsScope, DocsSetupClient } from '../types'

const STEP_NUMBER_CLASS =
  'bg-sky-500/15 text-[#0077b6] dark:text-sky-300 flex size-7 shrink-0 items-center justify-center rounded-full text-sm font-semibold'

export function ConnectSteps(props: {
  client: DocsSetupClient
  platform: DocsPlatform
  authenticated: boolean
  scope: DocsScope
  teamReady: boolean
  loginHref: string
  setup: SetupCommandState
}) {
  const { t } = useTranslation()
  const windows = props.platform === 'windows'
  const copyLabel = windows
    ? t('Copy PowerShell command')
    : t('Copy macOS / Linux command')

  const values: Record<string, ReactNode> = {
    chatgpt: t('ChatGPT'),
    claudeCode: 'Claude Code',
    antigravity: 'Antigravity',
    workbuddy: 'WorkBuddy',
    windows: t('Windows'),
    macOS: t('macOS / Linux'),
    copyCommand: t('Copy command'),
    windowsKey: (
      <span className='inline-flex items-center gap-1 align-middle'>
        <OsBrandIcon os='windows' size={13} />
        {t('Windows key')}
      </span>
    ),
    powershellCommand: t('PowerShell'),
    shell: windows ? 'Windows PowerShell' : t('Terminal'),
    searchShortcut: t('Command + Space'),
    enterKey: t('Enter'),
    modelSelector: t('model selector'),
    modelNames: t('expected model names'),
    newChat: t('start a new chat'),
    hello: t('“Hello”'),
  }
  const scopeValues: Record<string, ReactNode> = {
    personalUse: t('Personal use'),
    teamUse: t('Team use'),
    joinTeam: t('enter an invitation code to join the team'),
  }

  let stepTwoTemplate = windows
    ? t(
        'Choose {chatgpt} and {windows}, then {copyCommand}. Press the {windowsKey}, search for {powershellCommand}, select {shell} and press {enterKey}. Paste the command and press {enterKey}.'
      )
    : t(
        'Choose {chatgpt} and {macOS}, then {copyCommand}. Open {shell}, paste the command and press {enterKey}.'
      )

  let stepThreeTitle = t('Reopen the app and check the models')
  let stepThreeTemplate = t(
    'After setup finishes, reopen ChatGPT and check that the {modelSelector} shows the {modelNames}. Then {newChat} and send {hello}. Once you receive a reply, you are ready to go.'
  )

  if (props.client === 'claude') {
    stepTwoTemplate = windows
      ? t(
          'Copy the setup command, open {shell}, paste the command and press {enterKey} to configure Claude App and terminal {claudeCode}.'
        )
      : t(
          'Copy the setup command, open {shell}, paste the command and press {enterKey} to configure Claude App and terminal {claudeCode}.'
        )
    stepThreeTitle = t('Start using Claude Code')
    stepThreeTemplate = t(
      'Fully quit and reopen Claude App to start in Code, or open a terminal in your project folder and run claude.'
    )
  } else if (props.client === 'antigravity') {
    stepTwoTemplate = windows
      ? t(
          'Save your work in {antigravity}, open {shell}, paste the setup command and press {enterKey}.'
        )
      : t(
          'Save your work in {antigravity}, open {shell}, paste the setup command and press {enterKey}.'
        )
    stepThreeTemplate = t(
      'Open {antigravity}, choose a Gemini model and thinking level from the {modelSelector}, then {newChat} and send {hello}.'
    )
  } else if (props.client === 'workbuddy') {
    stepTwoTemplate = t(
      'Choose {workbuddy}, copy the setup command, paste it into {shell} and press {enterKey}. Wait for model import to finish.'
    )
    stepThreeTemplate = t(
      'Reopen {workbuddy}, check that the {modelSelector} lists the imported Gateway API models, then {newChat} and send {hello}.'
    )
  }

  return (
    <Card className='min-w-0'>
      <CardHeader>
        <CardTitle>{t('Connect to RealYu in three steps')}</CardTitle>
      </CardHeader>
      <CardContent>
        <ol className='flex flex-col gap-5'>
          <li className='flex gap-3'>
            <span aria-hidden='true' className={STEP_NUMBER_CLASS}>
              1
            </span>
            <div className='min-w-0 flex-1 space-y-1'>
              <h3 className='font-semibold'>{t('Choose your usage scope')}</h3>
              <p className='text-muted-foreground text-sm leading-6'>
                <TemplateText
                  template={t(
                    '{personalUse}: select “Personal use” in the setup area.'
                  )}
                  values={scopeValues}
                />
              </p>
              <p className='text-muted-foreground text-sm leading-6'>
                <TemplateText
                  template={t(
                    '{teamUse}: select “Team use” in the setup area. New members should {joinTeam} first.'
                  )}
                  values={scopeValues}
                />
              </p>
            </div>
          </li>
          <li className='flex gap-3'>
            <span aria-hidden='true' className={STEP_NUMBER_CLASS}>
              2
            </span>
            <div className='min-w-0 flex-1 space-y-2'>
              <h3 className='font-semibold'>{t('Copy and run the command')}</h3>
              <div className='flex flex-wrap items-center gap-2'>
                {props.authenticated && props.teamReady && (
                  <button
                    type='button'
                    disabled={props.setup.pending}
                    onClick={props.setup.copy}
                    className='inline-flex items-center gap-1.5 rounded-full bg-[#0077b6] px-3.5 py-1.5 text-xs font-semibold text-white shadow-xs transition-colors hover:bg-[#00649a] disabled:opacity-50 dark:bg-sky-600 dark:hover:bg-sky-500'
                  >
                    {props.setup.copied ? (
                      <Check className='size-3.5' />
                    ) : (
                      <Copy className='size-3.5' />
                    )}
                    <span>{props.setup.copied ? t('Copied') : copyLabel}</span>
                  </button>
                )}
                {!props.authenticated && (
                  <Button
                    size='sm'
                    role='link'
                    render={
                      <Link
                        to='/sign-in'
                        search={{ redirect: props.loginHref }}
                      />
                    }
                  >
                    {t('Sign in to copy')}
                  </Button>
                )}
              </div>
              {props.setup.error && (
                <p role='alert' className='text-destructive text-sm'>
                  {props.setup.error}
                </p>
              )}
              {props.authenticated && !props.teamReady && (
                <p className='text-primary text-sm'>
                  {t('Join or create a team before copying its setup command.')}
                </p>
              )}
              <p className='text-muted-foreground text-sm leading-6'>
                <TemplateText template={stepTwoTemplate} values={values} />
              </p>
            </div>
          </li>
          <li className='flex gap-3'>
            <span aria-hidden='true' className={STEP_NUMBER_CLASS}>
              3
            </span>
            <div className='min-w-0 flex-1 space-y-1'>
              <h3 className='font-semibold'>{stepThreeTitle}</h3>
              <p className='text-muted-foreground text-sm leading-6'>
                <TemplateText template={stepThreeTemplate} values={values} />
              </p>
            </div>
          </li>
        </ol>
      </CardContent>
    </Card>
  )
}
