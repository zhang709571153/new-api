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
import { Download, ExternalLink } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { CopyButton } from '@/components/copy-button'
import { SetupClientIcon } from '@/components/realyu-brand-icons'
import { Card, CardContent } from '@/components/ui/card'

import { DOCS_LINKS } from '../constants'
import type { DocsPlatform, DocsSetupClient } from '../types'

const CLI_INSTALL_COMMAND = 'npm install -g @anthropic-ai/claude-code'
const ANTIGRAVITY_VERSION = '2.39.0'

interface PackageSpec {
  file: string
  labelKey: string
  size: string
}

const CLIENT_PACKAGES: Record<
  Exclude<DocsSetupClient, 'workbuddy'>,
  Record<DocsPlatform, PackageSpec[]>
> = {
  codex: {
    windows: [
      {
        file: 'Codex-Windows-x64-26.908.4834.0.msix',
        labelKey: 'Download Windows x64',
        size: '775 MB',
      },
      {
        file: 'Codex-Windows-arm64-26.1201.5006.0.msix',
        labelKey: 'Download Windows ARM64',
        size: '752 MB',
      },
    ],
    mac: [
      {
        file: 'Codex-macOS-AppleSilicon-26.1120.50957.dmg',
        labelKey: 'Download macOS Apple Silicon',
        size: '531 MB',
      },
      {
        file: 'Codex-macOS-Intel-26.1120.50957.dmg',
        labelKey: 'Download macOS Intel',
        size: '572 MB',
      },
    ],
  },
  claude: {
    windows: [
      {
        file: 'Claude-win32-x64-4.4212.0.msix',
        labelKey: 'Download Windows x64',
        size: '2.14 GB',
      },
      {
        file: 'Claude-win32-arm64-4.4212.0.msix',
        labelKey: 'Download Windows ARM64',
        size: '2.06 GB',
      },
    ],
    mac: [
      {
        file: 'Claude-darwin-arm64-4.4212.0.dmg',
        labelKey: 'Download macOS Apple Silicon',
        size: '1.92 GB',
      },
      {
        file: 'Claude-darwin-x64-4.4212.0.dmg',
        labelKey: 'Download macOS Intel',
        size: '1.99 GB',
      },
    ],
  },
  antigravity: {
    windows: [
      {
        file: `Antigravity-Windows-x64-${ANTIGRAVITY_VERSION}.exe`,
        labelKey: 'Download Windows x64',
        size: '172 MB',
      },
      {
        file: `Antigravity-Windows-arm64-${ANTIGRAVITY_VERSION}.exe`,
        labelKey: 'Download Windows ARM64',
        size: '162 MB',
      },
    ],
    mac: [
      {
        file: `Antigravity-macOS-arm64-${ANTIGRAVITY_VERSION}.dmg`,
        labelKey: 'Download macOS Apple Silicon',
        size: '242 MB',
      },
      {
        file: `Antigravity-macOS-x64-${ANTIGRAVITY_VERSION}.dmg`,
        labelKey: 'Download macOS Intel',
        size: '253 MB',
      },
    ],
  },
}

const COMPAT_WINDOWS_PACKAGES: Record<'codex' | 'claude', PackageSpec[]> = {
  codex: [
    {
      file: 'Install-Codex-26.908.4834.0-1.0.2.cmd',
      labelKey: 'Download Windows compatibility installer',
      size: '10 KB',
    },
  ],
  claude: [
    {
      file: 'Install-Claude-4.4212.0.0-1.0.2.cmd',
      labelKey: 'Download Windows compatibility installer',
      size: '10 KB',
    },
  ],
}

function getClientMeta(client: DocsSetupClient) {
  switch (client) {
    case 'claude':
      return {
        title: 'Claude App',
        href: DOCS_LINKS.claudeDownload,
      }
    case 'antigravity':
      return {
        title: `Antigravity App ${ANTIGRAVITY_VERSION}`,
        href: DOCS_LINKS.antigravityDownload,
      }
    case 'workbuddy':
      return {
        title: 'WorkBuddy',
        href: DOCS_LINKS.workbuddyDownload,
      }
    default:
      return {
        title: 'ChatGPT',
        href: DOCS_LINKS.codexDownload,
      }
  }
}

export function DownloadCard(props: {
  client: DocsSetupClient
  platform: DocsPlatform
  children?: React.ReactNode
}) {
  const { t } = useTranslation()
  const windows = props.platform === 'windows'
  const meta = getClientMeta(props.client)
  const [compatMode, setCompatMode] = useState(false)

  const client = props.client
  const canUseCompat =
    windows && (client === 'codex' || client === 'claude')
  let packages: PackageSpec[] = []
  if (client !== 'workbuddy') {
    if (
      windows &&
      compatMode &&
      (client === 'codex' || client === 'claude')
    ) {
      packages = COMPAT_WINDOWS_PACKAGES[client]
    } else {
      packages = CLIENT_PACKAGES[client][props.platform]
    }
  }

  let description = windows
    ? t('Switch to compatibility mode at top right if double-click MSIX install fails.')
    : t('Open the downloaded package and drag the app into Applications.')

  if (props.client === 'claude') {
    description = t(
      'Install Claude App or the Claude Code CLI. One command configures both.'
    )
  } else if (props.client === 'antigravity') {
    description = windows
      ? t(
          'Requires Windows 10 or later. Save your work and close Antigravity before running setup.'
        )
      : t(
          'Install the official Antigravity app, save your work, then run the setup command.'
        )
  } else if (props.client === 'workbuddy') {
    description = t(
      'Install WorkBuddy 5.6.2 or later, open it once, then run the setup command.'
    )
  }

  return (
    <Card className='min-w-0' id='downloads' data-testid='docs-downloads'>
      <CardContent className='space-y-4 p-5'>
        {/* App Icon + Title + Optional Compatibility Mode Toggle */}
        <div className='flex items-start justify-between gap-2'>
          <div className='flex min-w-0 items-center gap-3'>
            <div className='bg-background flex size-12 shrink-0 items-center justify-center rounded-xl border shadow-2xs'>
              <SetupClientIcon client={props.client} size={32} />
            </div>
            <div className='min-w-0'>
              <p className='text-muted-foreground text-xs'>
                {t('Download and install')}
              </p>
              <h2 className='flex flex-wrap items-baseline gap-x-2 gap-y-0.5 text-lg font-bold tracking-tight'>
                <span>{meta.title}</span>
                <span className='text-muted-foreground text-xs font-normal'>
                  {windows ? 'Windows' : 'macOS'}
                </span>
              </h2>
            </div>
          </div>

          {canUseCompat && (
            <button
              type='button'
              aria-pressed={compatMode}
              onClick={() => setCompatMode((prev) => !prev)}
              className='border-border bg-muted/50 text-muted-foreground hover:text-foreground shrink-0 rounded-lg border px-2.5 py-1 text-xs font-medium transition-colors'
            >
              {compatMode ? t('Standard package') : t('Compatibility mode')}
            </button>
          )}
        </div>

        {/* Prominent Sky-Blue Download Buttons matching Screenshot 6 */}
        {props.client !== 'workbuddy' ? (
          <div className='space-y-2.5'>
            {packages.map((pkg) => (
              <a
                key={pkg.file}
                href={`/downloads/realyu/${pkg.file}`}
                download={pkg.file}
                data-testid='docs-local-download'
                className='flex min-h-11 w-full items-center justify-between gap-3 rounded-xl bg-[#00649a] px-4 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-[#00527f] dark:bg-sky-700 dark:hover:bg-sky-600'
              >
                <span className='flex min-w-0 items-center gap-2'>
                  <Download className='size-4 shrink-0' />
                  <span className='truncate'>{t(pkg.labelKey)}</span>
                </span>
                <span className='shrink-0 text-xs font-normal opacity-85 tabular-nums'>
                  {pkg.size}
                </span>
              </a>
            ))}
          </div>
        ) : (
          <a
            href={meta.href}
            target='_blank'
            rel='noopener noreferrer'
            className='flex min-h-11 w-full items-center justify-center gap-2 rounded-xl bg-[#00649a] px-4 py-2.5 text-sm font-semibold text-white shadow-xs transition-colors hover:bg-[#00527f] dark:bg-sky-700 dark:hover:bg-sky-600'
          >
            <span>{t('Visit official download website')}</span>
            <ExternalLink className='size-4' />
          </a>
        )}

        <p className='text-muted-foreground text-xs leading-relaxed'>
          {description}
        </p>

        {props.client === 'claude' && (
          <div className='bg-muted/60 flex min-w-0 items-center gap-2 rounded-lg border px-3 py-2 text-xs'>
            <code className='min-w-0 flex-1 font-mono break-all'>
              {CLI_INSTALL_COMMAND}
            </code>
            <CopyButton
              value={CLI_INSTALL_COMMAND}
              variant='outline'
              size='sm'
              aria-label={t('Copy CLI install command')}
            />
          </div>
        )}

        {props.client !== 'workbuddy' && (
          <a
            href={meta.href}
            target='_blank'
            rel='noopener noreferrer'
            className='inline-flex items-center gap-1 text-xs font-medium text-sky-700 underline underline-offset-4 dark:text-sky-400'
          >
            <span>{t('Official download page')}</span>
            <ExternalLink className='size-3.5' />
          </a>
        )}

        {props.children && (
          <div className='border-border border-t pt-4'>{props.children}</div>
        )}
      </CardContent>
    </Card>
  )
}
