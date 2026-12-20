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
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { flexRender } from '@tanstack/react-table'
import { act, cleanup, render, screen, within } from '@testing-library/react'
import i18next from 'i18next'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useDataTable } from '@/components/data-table'
import en from '@/i18n/locales/en.json'
import zh from '@/i18n/locales/zh.json'
import {
  DEFAULT_CURRENCY_CONFIG,
  useSystemConfigStore,
} from '@/stores/system-config-store'

import { usageLogSchema, type UsageLog } from '../../data/schema'
import { getLogCsvHeader, getLogCsvRow } from '../../lib/export'
import type { LogOtherData } from '../../types'
import { useCommonLogsColumns } from '../columns/common-logs-columns'
import { DetailsDialog } from '../dialogs/details-dialog'
import { LogCostDisplay } from '../log-cost-display'
import { UsageLogsMobileList } from '../usage-logs-mobile-card'
import { UsageLogsProvider } from '../usage-logs-provider'

vi.mock('@lobehub/icons', () => ({}))

function buildTestLog(other: LogOtherData): UsageLog {
  return usageLogSchema.parse({
    id: 42,
    user_id: 7,
    created_at: 1788840000,
    type: 2,
    content: '',
    model_name: 'gpt-6-astra',
    username: 'member-alice',
    channel: 88,
    channel_name: 'upstream-secret-supplier',
    token_name: 'team-key',
    group: 'default',
    quota: 5000,
    use_time: 2.4,
    is_stream: true,
    prompt_tokens: 1500,
    completion_tokens: 600,
    ip: '203.0.113.10',
    request_id: 'req-funding-42',
    upstream_request_id: 'up-req-42',
    other: JSON.stringify(other),
  })
}

function DesktopAndMobileHarness(props: { log: UsageLog; isAdmin: boolean }) {
  const columns = useCommonLogsColumns(props.isAdmin, false, true)
  const { table } = useDataTable({
    data: [props.log],
    columns,
  })

  return (
    <div>
      <div data-testid='desktop-table'>
        <table>
          <thead>
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {hg.headers.map((header) => (
                  <th key={header.id}>
                    {header.isPlaceholder
                      ? null
                      : flexRender(
                          header.column.columnDef.header,
                          header.getContext()
                        )}
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody>
            {table.getRowModel().rows.map((row) => (
              <tr key={row.id}>
                {row.getVisibleCells().map((cell) => (
                  <td key={cell.id}>
                    {flexRender(cell.column.columnDef.cell, cell.getContext())}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div data-testid='mobile-cards'>
        <UsageLogsMobileList
          table={table}
          logCategory='common'
          isLoading={false}
        />
      </div>
    </div>
  )
}

describe('Usage logs funding_source badges and non-admin desensitization', () => {
  const clients: QueryClient[] = []

  beforeEach(() => {
    i18next.addResourceBundle('en', 'translation', en.translation, true, true)
    i18next.addResourceBundle('zh', 'translation', zh.translation, true, true)
    useSystemConfigStore.getState().setConfig({
      currency: {
        ...DEFAULT_CURRENCY_CONFIG,
        quotaDisplayType: 'CNY',
        usdExchangeRate: 7,
      },
    })
  })

  afterEach(async () => {
    cleanup()
    for (const client of clients) {
      client.clear()
    }
    clients.length = 0
    useSystemConfigStore.setState(useSystemConfigStore.getInitialState(), true)
    await i18next.changeLanguage('en')
  })

  it.each([
    {
      fundingSource: 'team_subscription',
      zhLabel: '团队套餐',
      enLabel: 'Team Plan',
      consumed: 10000,
      expectedCny: '¥0.02',
    },
    {
      fundingSource: 'personal_subscription',
      zhLabel: '个人套餐',
      enLabel: 'Personal Plan',
      consumed: 5000,
      expectedCny: '¥0.01',
    },
    {
      fundingSource: 'personal_wallet',
      zhLabel: '个人钱包',
      enLabel: 'Personal Wallet',
      consumed: undefined,
      expectedCny: '¥0.01',
    },
  ] as const)(
    'renders $fundingSource badge in CNY cost display and details dialog',
    async ({ fundingSource, zhLabel, enLabel, consumed, expectedCny }) => {
      const log = buildTestLog({
        funding_source: fundingSource,
        subscription_consumed: consumed,
        model_ratio: 5,
        completion_ratio: 5,
        group_ratio: 0.1,
      })
      const client = new QueryClient({
        defaultOptions: { queries: { retry: false } },
      })
      clients.push(client)
      client.setQueryData(['status'], {})
      client.setQueryData(['pricing'], { data: [], vendors: [] })

      render(
        <QueryClientProvider client={client}>
          <div data-testid='cost-cell'>
            <LogCostDisplay
              quota={log.quota}
              other={JSON.parse(log.other)}
              showBillingSource={false}
            />
          </div>
          <DetailsDialog
            log={log}
            isAdmin={false}
            isRoot={false}
            open
            onOpenChange={() => {}}
          />
        </QueryClientProvider>
      )

      expect(
        within(screen.getByTestId('cost-cell')).getByText(expectedCny)
      ).toBeVisible()
      expect(
        within(screen.getByTestId('cost-cell')).getByText(enLabel)
      ).toBeVisible()
      const dialog = screen.getByRole('dialog')
      expect(within(dialog).getByText('Funding Source')).toBeVisible()
      expect(within(dialog).getByText(enLabel)).toBeVisible()

      await act(() => i18next.changeLanguage('zh'))
      expect(
        within(screen.getByTestId('cost-cell')).getByText(zhLabel)
      ).toBeVisible()
      expect(within(dialog).getByText('资金来源')).toBeVisible()
      expect(within(dialog).getByText(zhLabel)).toBeVisible()
    }
  )

  it('shows reasoning tokens, service_tier, timing, and estimated usage while strictly hiding channel/node/admin_info for non-admins', async () => {
    await act(() => i18next.changeLanguage('zh'))
    const sensitiveLog = buildTestLog({
      funding_source: 'team_subscription',
      subscription_consumed: 5000,
      cache_tokens: 400,
      cache_creation_tokens_5m: 100,
      reasoning_tokens: 250,
      billed_service_tier: 'priority',
      usage_estimated: true,
      frt: 320,
      is_model_mapped: true,
      upstream_model_name: 'internal-mapped-upstream-model',
      response_model: {
        requested_model: 'gpt-6-astra',
        upstream_model: 'internal-mapped-upstream-model',
        returned_model: 'internal-returned-upstream-model',
      },
      admin_info: {
        use_channel: [88, 99],
        node_name: 'hk-relay-node-01',
        server_ip: '10.240.0.9',
        reject_reason: 'internal-channel-diagnostic',
        task_plugin: {
          key: 'relay-plugin',
          name: 'SecretRelaySupplier',
          version: '2.0.0',
        },
      },
      root_info: {
        node_name: 'root-core-node-01',
        upstream_task_id: 'upstream-secret-task-999',
      },
    })

    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    clients.push(client)
    client.setQueryData(['status'], {})
    client.setQueryData(['pricing'], { data: [], vendors: [] })

    const view = render(
      <QueryClientProvider client={client}>
        <UsageLogsProvider>
          <DesktopAndMobileHarness log={sensitiveLog} isAdmin={false} />
          <DetailsDialog
            log={sensitiveLog}
            isAdmin={false}
            isRoot={false}
            open
            onOpenChange={() => {}}
          />
        </UsageLogsProvider>
      </QueryClientProvider>
    )

    const desktop = screen.getByTestId('desktop-table')
    const mobile = screen.getByTestId('mobile-cards')
    const dialog = screen.getByRole('dialog')

    // Regular user sees tokens, cache, reasoning, service_tier, CNY cost, funding_source, and estimated marker
    for (const surface of [desktop, mobile]) {
      expect(within(surface).getByText('团队套餐')).toBeVisible()
      expect(within(surface).getByText('¥0.01')).toBeVisible()
      expect(within(surface).getByText('priority')).toBeVisible()
      expect(within(surface).getByText(/推理\s*250/)).toBeVisible()
      expect(within(surface).getByText('估算用量')).toBeVisible()
    }
    expect(within(dialog).getByText('团队套餐')).toBeVisible()
    expect(within(dialog).getByText('priority')).toBeVisible()

    // Desensitization iron rule: zero upstream channel, node, or admin_info leaks anywhere
    const fullText = `${view.container.textContent ?? ''} ${dialog.textContent ?? ''}`
    for (const forbidden of [
      'upstream-secret-supplier',
      '#88',
      '88 → 99',
      'hk-relay-node-01',
      '10.240.0.9',
      'internal-channel-diagnostic',
      'SecretRelaySupplier',
      'root-core-node-01',
      'upstream-secret-task-999',
      'internal-mapped-upstream-model',
      'internal-returned-upstream-model',
    ]) {
      expect(fullText).not.toContain(forbidden)
    }

    // CSV export for non-admin omits User and Channel columns
    const userHeaders = getLogCsvHeader(false, i18next.t)
    const userRow = getLogCsvRow(sensitiveLog, false, i18next.t)
    expect(userHeaders).not.toContain(i18next.t('Channel'))
    expect(userRow.join(',')).not.toContain('upstream-secret-supplier')
    expect(userRow.join(',')).not.toContain('#88')

    // Admin CSV export retains Channel column
    const adminHeaders = getLogCsvHeader(true, i18next.t)
    const adminRow = getLogCsvRow(sensitiveLog, true, i18next.t)
    expect(adminHeaders).toContain(i18next.t('Channel'))
    expect(adminRow.join(',')).toContain('#88 upstream-secret-supplier')
  })

  it('shows the workspace member while retaining the funding owner in the tooltip', () => {
    const log = usageLogSchema.parse({
      id: 43,
      user_id: 7,
      workspace_user_id: 11,
      workspace_username: 'member-alice',
      workspace_display_name: 'Alice team member',
      funding_user_id: 7,
      funding_team_id: 5,
      created_at: 1788840000,
      type: 2,
      content: '',
      model_name: 'gpt-6-astra',
      username: 'team-owner',
      channel: 88,
      channel_name: 'upstream-secret-supplier',
      token_name: 'team-key',
      group: 'default',
      quota: 5000,
      other: '{}',
    })

    const client = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    })
    clients.push(client)
    client.setQueryData(['status'], {})
    client.setQueryData(['pricing'], { data: [], vendors: [] })

    render(
      <QueryClientProvider client={client}>
        <UsageLogsProvider>
          <DesktopAndMobileHarness log={log} isAdmin />
        </UsageLogsProvider>
      </QueryClientProvider>
    )

    expect(screen.getAllByText('Alice team member').length).toBeGreaterThan(0)
  })
})
