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

const QUESTIONS = [
  {
    question: 'Cannot copy the command?',
    answer:
      'Use the copy button on this page, or select the command in the box and copy it manually. Never share sk-**** or a screenshot of a key.',
  },
  {
    question: 'Setup failed or the app still asks you to sign in?',
    answer:
      'Fully quit the app, copy a fresh command from the correct personal or team setup panel and run it again. If it still fails, submit the error or a screenshot through Feedback. Hide your API key.',
  },
  {
    question: 'Connected, but cannot send a message?',
    answer:
      'Check your personal or team allowance. You can complete setup with a zero balance, but sending messages requires funds. Team members also need an allowance from the owner.',
  },
  {
    question: 'Why are model prices and usage records in different currencies?',
    answer:
      'Model cards label their currency. Account charges, plan allowances and usage records follow the site currency set by the administrator. Your usage records show actual charges.',
  },
  {
    question: 'How do I purchase a plan?',
    answer:
      'Sign in and open Plans or Wallet, then choose a plan or top-up amount and payment method. Your balance can buy subscriptions directly. If it is insufficient, top up or choose another available payment method.',
  },
] as const

export function Faq() {
  const { t } = useTranslation()
  return (
    <section id='common-questions' className='scroll-mt-24 space-y-2'>
      <h2 className='font-semibold'>{t('Need help?')}</h2>
      {QUESTIONS.map((item) => (
        <details
          key={item.question}
          className='border-border border-b py-3'
        >
          <summary className='cursor-pointer text-sm font-medium'>
            {t(item.question)}
          </summary>
          <p className='text-muted-foreground mt-3 text-sm leading-7'>
            {t(item.answer)}
          </p>
        </details>
      ))}
    </section>
  )
}
