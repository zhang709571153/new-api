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
import type { StatusVariant } from '@/components/status-badge'
import type {
  PlanRecord,
  UserSubscriptionRecord,
} from '@/features/subscriptions/types'

import type { FundingSourceType } from '../types'

export type FundingSourceMeta = {
  key: FundingSourceType
  labelKey: 'Team Plan' | 'Personal Plan' | 'Personal Wallet'
  variant: StatusVariant
  isSubscription: boolean
}

export function getFundingSourceMeta(
  fundingSource: string | undefined
): FundingSourceMeta | null {
  if (fundingSource === 'team_subscription') {
    return {
      key: 'team_subscription',
      labelKey: 'Team Plan',
      variant: 'info',
      isSubscription: true,
    }
  }
  if (fundingSource === 'personal_subscription') {
    return {
      key: 'personal_subscription',
      labelKey: 'Personal Plan',
      variant: 'purple',
      isSubscription: true,
    }
  }
  if (fundingSource === 'personal_wallet') {
    return {
      key: 'personal_wallet',
      labelKey: 'Personal Wallet',
      variant: 'neutral',
      isSubscription: false,
    }
  }
  return null
}

export function getServiceTierBadgeVariant(serviceTier: string): StatusVariant {
  const normalized = serviceTier.trim().toLowerCase()
  if (normalized === 'priority' || normalized === 'fast') {
    return 'purple'
  }
  if (normalized === 'flex') {
    return 'info'
  }
  return 'neutral'
}

interface BillingSourceVisibilityInput {
  isAdmin: boolean
  /** Admin view only: every system plan. */
  plans: PlanRecord[] | undefined
  /** Own-logs view only: active subscriptions returned by the self API. */
  subscriptions: UserSubscriptionRecord[] | undefined
}

/**
 * Every consume log carries `billing_source`, so the Wallet / Subscription
 * icon on the cost column is only a disambiguator. Admins see it when the
 * system has an enabled plan; own-logs views require an active subscription.
 */
export function shouldShowBillingSource(
  input: BillingSourceVisibilityInput
): boolean {
  if (input.isAdmin) {
    return (input.plans ?? []).some((record) => record.plan?.enabled === true)
  }
  return (input.subscriptions?.length ?? 0) > 0
}
