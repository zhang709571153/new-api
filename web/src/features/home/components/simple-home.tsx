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
import { ChartNoAxesColumn, Link2, Users } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { ModelBrandIcon } from '@/components/realyu-brand-icons'
import { ModelAvailabilityBoard } from '@/features/monitor'
import { cn } from '@/lib/utils'

import { HomeAtmosphere } from './home-atmosphere'
import { HomeModels } from './home-models'

import './home-atmosphere.css'

const HERO_PROVIDERS = [
  { key: 'openai', label: 'OpenAI' },
  { key: 'anthropic', label: 'Anthropic' },
  { key: 'gemini', label: 'Gemini' },
] as const

const HERO_MARQUEE_MODELS = [
  { id: 'seedance-2.5', name: 'Seedance 2.5' },
  { id: 'seedance-2.5-flash', name: 'Seedance 2.5 Flash' },
  { id: 'seedance-2.0', name: 'Seedance 2.0' },
  { id: 'seedance-2.0-fast', name: 'Seedance 2.0 Fast' },
  { id: 'seedance-2.0-mini', name: 'Seedance 2.0 Mini' },
  { id: 'gpt-6.3-astra', name: 'GPT-6.3 Astra' },
  { id: 'claude-opus-5-5', name: 'Claude Opus 5.5' },
  { id: 'gemini-4-carbon', name: 'Gemini 4 Carbon' },
  { id: 'deepseek-v3.2', name: 'DeepSeek V3.2' },
  { id: 'kling-v4.0', name: 'Kling 4.0' },
  { id: 'minimax-h3', name: 'MiniMax Hailuo H3' },
  { id: 'wan3.0-video', name: 'Wan 3.0 Video' },
  { id: 'grok-imagine-video-1.5', name: 'Grok Video 1.5' },
  { id: 'magi-2', name: 'MAGI-2' },
] as const

function jumpToHomeModel(modelId: string) {
  if (typeof window === 'undefined') return
  window.dispatchEvent(
    new CustomEvent('realyu:select-home-model', { detail: { id: modelId } })
  )
  document
    .querySelector('#models')
    ?.scrollIntoView?.({ behavior: 'smooth', block: 'start' })
}

export function SimpleHome(props: { isAuthenticated: boolean }) {
  const { t } = useTranslation()

  const benefits = [
    {
      icon: Link2,
      title: t('Easy connection'),
      text: t('A few simple steps, and you are ready to go.'),
    },
    {
      icon: ChartNoAxesColumn,
      title: t('Clear usage'),
      text: t('A clear view of usage, whenever you need it.'),
    },
    {
      icon: Users,
      title: t('Simple collaboration'),
      text: t('Share access. Keep everything organized.'),
    },
  ] as const

  return (
    <main className='realyu-home' data-testid='realyu-home'>
      <HomeAtmosphere />

      <section className='realyu-home-hero mx-auto flex max-w-5xl flex-col items-center px-4 text-center sm:px-6'>
        <ul
          aria-label={t('Model providers')}
          data-testid='hero-vendor-brands'
          className='grid grid-cols-3 items-center gap-x-5 sm:flex sm:justify-center sm:gap-x-10 lg:gap-x-12'
        >
          {HERO_PROVIDERS.map((provider) => (
            <li
              key={provider.key}
              className='flex flex-col items-center gap-1.5 text-sm font-semibold whitespace-nowrap sm:flex-row sm:gap-3 sm:text-xl'
            >
              <ModelBrandIcon
                provider={provider.key}
                size='clamp(2.15rem, 4.5vw, 2.75rem)'
              />
              <span>{provider.label}</span>
            </li>
          ))}
        </ul>

        <div className='realyu-home-intro flex w-full min-w-0 flex-1 flex-col items-center justify-center pt-8'>
          <h1 className='realyu-home-title font-bold text-balance'>
            {t('Enterprise AI gateway')}
          </h1>
          <p className='realyu-home-muted mt-4 text-xl leading-relaxed font-medium text-balance sm:mt-5 sm:text-3xl'>
            {t('AI within reach.')}
          </p>

          <div className='mt-9 flex flex-wrap items-center justify-center gap-4 sm:mt-10'>
            {props.isAuthenticated ? (
              <Link
                to='/dashboard/$section'
                params={{ section: 'overview' }}
                className='realyu-home-primary inline-flex min-h-13 items-center justify-center px-8 py-3 text-base font-semibold sm:min-h-14 sm:text-lg'
              >
                {t('My workspace')}
              </Link>
            ) : (
              <Link
                to='/sign-in'
                className='realyu-home-primary inline-flex min-h-13 items-center justify-center px-8 py-3 text-base font-semibold sm:min-h-14 sm:text-lg'
              >
                {t('My workspace')}
              </Link>
            )}

            <Link
              to='/wallet'
              search={{ tab: 'subscription' }}
              className='realyu-home-secondary-pill inline-flex min-h-13 items-center justify-center px-7 py-3 text-base font-semibold sm:min-h-14 sm:text-lg'
            >
              {t('Plans')}
            </Link>
          </div>
        </div>

        <div
          data-testid='hero-model-marquee'
          className='realyu-video-showcase mt-10 w-full max-w-4xl sm:mt-12'
        >
          <div className='realyu-brand-marquee'>
            <div className='realyu-brand-marquee-track'>
              {(['primary', 'clone'] as const).map((copyIdx) => (
                <div
                  key={copyIdx}
                  aria-hidden={copyIdx === 'clone' ? 'true' : undefined}
                  data-testid={
                    copyIdx === 'clone'
                      ? 'hero-marquee-clone'
                      : 'hero-marquee-primary'
                  }
                  className={cn(
                    'realyu-brand-list',
                    copyIdx === 'clone' && 'realyu-brand-clone'
                  )}
                >
                  {HERO_MARQUEE_MODELS.map((item) => (
                    <button
                      key={`${copyIdx}-${item.id}`}
                      type='button'
                      tabIndex={copyIdx === 'clone' ? -1 : 0}
                      onClick={() => jumpToHomeModel(item.id)}
                      className='realyu-video-pill'
                    >
                      <ModelBrandIcon model={item.id} size={20} />
                      <span className='font-semibold'>{item.name}</span>
                    </button>
                  ))}
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      <section className='mx-auto grid max-w-6xl gap-4 px-6 pb-16 sm:px-8 sm:pb-20 md:grid-cols-3 lg:gap-6'>
        {benefits.map((item) => (
          <div
            key={item.title}
            className='realyu-home-benefit flex min-w-0 items-center gap-4 p-6'
          >
            <div className='realyu-home-icon flex size-12 shrink-0 items-center justify-center rounded-2xl'>
              <item.icon className='size-6' aria-hidden='true' />
            </div>
            <div className='min-w-0'>
              <h2 className='text-lg font-semibold'>{item.title}</h2>
              <p className='realyu-home-muted mt-1.5 text-sm leading-relaxed'>
                {item.text}
              </p>
            </div>
          </div>
        ))}
      </section>

      <HomeModels />

      <section
        data-testid='home-model-availability'
        className='mx-auto max-w-6xl px-6 pb-20 sm:px-8'
      >
        <ModelAvailabilityBoard embedded />
      </section>
    </main>
  )
}
