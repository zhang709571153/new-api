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
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { revealPersonalKey } from '@/features/workspace/api'

import { buildDocsSetupCommand } from '../lib/setup-command'
import type { DocsPlatform, DocsScope, DocsSetupClient } from '../types'

export interface SetupCommandState {
  copy: () => void
  copied: boolean
  pending: boolean
  error: string | null
  revealedCommand: string | null
  isRevealed: boolean
  toggleReveal: () => void
}

interface CopyTarget {
  client: DocsSetupClient
  platform: DocsPlatform
  scope: DocsScope
}

function targetSignature(target: CopyTarget): string {
  return `${target.client}:${target.platform}:${target.scope}`
}

export function useSetupCommand(
  platform: DocsPlatform,
  client: DocsSetupClient = 'codex',
  scope: DocsScope = 'personal'
): SetupCommandState {
  const { t } = useTranslation()
  const [copiedTarget, setCopiedTarget] = useState<string | null>(null)
  const [revealed, setRevealed] = useState<{
    signature: string
    command: string
  } | null>(null)
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const activeSignature = targetSignature({ client, platform, scope })

  useEffect(
    () => () => {
      if (timer.current) clearTimeout(timer.current)
      setRevealed(null)
    },
    []
  )

  const mutation = useMutation({
    gcTime: 0,
    mutationFn: async (input: {
      target: CopyTarget
      mode: 'copy' | 'reveal'
    }) => {
      const key = await revealPersonalKey()
      const command = buildDocsSetupCommand({
        client: input.target.client,
        platform: input.target.platform,
        key,
        scope: input.target.scope,
      })
      if (input.mode === 'copy') {
        // Keep credentials out of component/query state and DOM clipboard fallbacks.
        await navigator.clipboard.writeText(command)
        return { mode: 'copy' as const, signature: targetSignature(input.target) }
      }
      return {
        mode: 'reveal' as const,
        signature: targetSignature(input.target),
        command,
      }
    },
    onSuccess: (result) => {
      if (result.mode === 'copy') {
        setCopiedTarget(result.signature)
        if (timer.current) clearTimeout(timer.current)
        timer.current = setTimeout(() => setCopiedTarget(null), 2000)
      } else {
        setRevealed({ signature: result.signature, command: result.command })
      }
    },
  })

  const activeRevealedCommand =
    revealed?.signature === activeSignature ? revealed.command : null

  return {
    copy: () =>
      mutation.mutate({ target: { client, platform, scope }, mode: 'copy' }),
    copied: copiedTarget === activeSignature,
    pending: mutation.isPending,
    error: mutation.error
      ? t('Unable to copy setup command. Please try again.')
      : null,
    revealedCommand: activeRevealedCommand,
    isRevealed: Boolean(activeRevealedCommand),
    toggleReveal: () => {
      if (activeRevealedCommand) {
        setRevealed(null)
      } else {
        mutation.mutate({
          target: { client, platform, scope },
          mode: 'reveal',
        })
      }
    },
  }
}
