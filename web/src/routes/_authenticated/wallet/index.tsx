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
import { createFileRoute, Navigate, useNavigate } from '@tanstack/react-router'
import { z } from 'zod'

import { Wallet } from '@/features/wallet'

const walletSearchSchema = z.object({
  show_history: z.boolean().optional().catch(undefined),
  affiliate: z.boolean().optional().catch(undefined),
  tab: z
    .enum(['recharge', 'subscription', 'orders'])
    .optional()
    .catch(undefined),
  scope: z.enum(['personal', 'team']).optional().catch(undefined),
  pay: z.enum(['success', 'fail', 'pending']).optional().catch(undefined),
})

export const Route = createFileRoute('/_authenticated/wallet/')({
  component: RouteComponent,
  validateSearch: walletSearchSchema,
})

function RouteComponent() {
  const search = Route.useSearch()
  const navigate = useNavigate({ from: '/wallet/' })
  if (search.affiliate) {
    return <Navigate to='/affiliate' replace />
  }
  return (
    <Wallet
      initialShowHistory={search.show_history}
      initialTab={search.tab}
      initialScope={search.scope}
      payStatus={search.pay}
      onClearPayStatus={() =>
        void navigate({
          search: (prev) => ({ ...prev, pay: undefined }),
          replace: true,
        })
      }
      onNavigateToTeam={() => void navigate({ to: '/team' })}
    />
  )
}
