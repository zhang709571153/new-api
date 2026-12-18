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
import type { DocsPlatform, DocsSetupClient } from '../types'

interface ManualBlock {
  label: string
  pathHint: string
  snippet: string
}

function buildManualBlocks(
  client: DocsSetupClient,
  platform: DocsPlatform,
  origin: string,
  t: (key: string) => string
): ManualBlock[] {
  const windows = platform === 'windows'

  if (client === 'claude') {
    const filePath = windows
      ? '%USERPROFILE%\\.claude\\settings.json'
      : '~/.claude/settings.json'
    const settingsJson = JSON.stringify(
      {
        env: {
          ANTHROPIC_BASE_URL: origin,
          ANTHROPIC_AUTH_TOKEN: 'sk-your-api-key',
        },
        model: 'opus',
      },
      null,
      2
    )
    const envCommands = windows
      ? `$env:ANTHROPIC_BASE_URL = "${origin}"\n$env:ANTHROPIC_AUTH_TOKEN = "sk-your-api-key"`
      : `export ANTHROPIC_BASE_URL="${origin}"\nexport ANTHROPIC_AUTH_TOKEN="sk-your-api-key"`
    return [
      {
        label: t('Configuration file'),
        pathHint: filePath,
        snippet: settingsJson,
      },
      {
        label: t('Environment variables'),
        pathHint: windows ? 'Windows PowerShell' : 'bash / zsh',
        snippet: envCommands,
      },
    ]
  }

  if (client === 'antigravity') {
    const envSnippet = windows
      ? `[Environment]::SetEnvironmentVariable('AGY_LLM_GATEWAY_URL', '${origin}', 'User')\n[Environment]::SetEnvironmentVariable('AGY_LLM_GATEWAY_API_KEY', 'sk-your-api-key', 'User')\n[Environment]::SetEnvironmentVariable('AGY_LLM_GATEWAY_WIRE_PROTOCOL', 'genai', 'User')`
      : `export AGY_LLM_GATEWAY_URL="${origin}"\nexport AGY_LLM_GATEWAY_API_KEY="sk-your-api-key"\nexport AGY_LLM_GATEWAY_WIRE_PROTOCOL="genai"`
    return [
      {
        label: t('Environment variables'),
        pathHint: windows
          ? t('Windows User Environment')
          : '~/.zshrc / ~/.config/environment.d/',
        snippet: envSnippet,
      },
    ]
  }

  if (client === 'workbuddy') {
    const filePath = windows
      ? '%USERPROFILE%\\.workbuddy\\models.json'
      : '~/.workbuddy/models.json'
    const modelsJson = JSON.stringify(
      [
        {
          id: 'gpt-6-astra',
          name: 'gpt-6-astra',
          vendor: 'Gateway API',
          url: `${origin}/v1/chat/completions`,
          apiKey: 'sk-your-api-key',
          maxInputTokens: 200000,
          maxOutputTokens: 4096,
          supportsToolCall: true,
        },
      ],
      null,
      2
    )
    return [
      {
        label: t('Configuration file'),
        pathHint: filePath,
        snippet: modelsJson,
      },
    ]
  }

  const codexPath = windows
    ? '%USERPROFILE%\\.codex\\config.toml'
    : '~/.codex/config.toml'
  const codexToml = [
    'model_provider = "realyu"',
    'model = "gpt-6-astra"',
    'model_reasoning_effort = "high"',
    '',
    '[model_providers.realyu]',
    'name = "Gateway API"',
    `base_url = "${origin}/v1"`,
    'wire_api = "responses"',
    'requires_openai_auth = true',
  ].join('\n')
  return [
    {
      label: t('Configuration file'),
      pathHint: codexPath,
      snippet: codexToml,
    },
  ]
}

export function ClientManualConfig(props: {
  client: DocsSetupClient
  platform: DocsPlatform
}) {
  const { t } = useTranslation()
  const origin = getDocsSiteOrigin()
  const blocks = buildManualBlocks(props.client, props.platform, origin, t)

  return (
    <section id='manual-config' className='scroll-mt-24'>
      <Card className='min-w-0'>
        <CardHeader>
          <CardTitle>
            {t('Manual configuration (environment variables & config files)')}
          </CardTitle>
          <CardDescription>
            {t(
              'Prefer manual setup? Replace sk-your-api-key with your personal or team API key.'
            )}
          </CardDescription>
        </CardHeader>
        <CardContent className='space-y-4'>
          {blocks.map((block) => (
            <div key={block.label} className='space-y-2'>
              <div className='flex flex-wrap items-center justify-between gap-2 text-xs'>
                <span className='font-medium'>{block.label}</span>
                <code className='text-muted-foreground'>{block.pathHint}</code>
              </div>
              <div className='bg-muted flex min-w-0 items-start gap-2 rounded-lg p-3'>
                <pre className='min-w-0 flex-1 overflow-x-auto text-xs leading-relaxed'>
                  <code>{block.snippet}</code>
                </pre>
                <CopyButton
                  value={block.snippet}
                  variant='outline'
                  size='sm'
                  aria-label={t('Copy {{label}}', { label: block.label })}
                />
              </div>
            </div>
          ))}
        </CardContent>
      </Card>
    </section>
  )
}
