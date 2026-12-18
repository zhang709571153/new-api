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
import { ShieldCheck } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { ErrorState } from '@/components/error-state'
import { SectionPageLayout } from '@/components/layout'
import {
  CardStaggerContainer,
  CardStaggerItem,
} from '@/components/page-transition'
import { Button } from '@/components/ui/button'
import { Skeleton } from '@/components/ui/skeleton'
import { AccountActionCard } from '@/features/security/components/account-action-card'
import { useStatus } from '@/hooks/use-status'
import { useAuthStore } from '@/stores/auth-store'

import { CheckinCalendarCard } from './components/checkin-calendar-card'
import { LanguagePreferencesCard } from './components/language-preferences-card'
import { ProfileHeader } from './components/profile-header'
import { ProfileSettingsCard } from './components/profile-settings-card'
import { SidebarModulesCard } from './components/sidebar-modules-card'
import { useProfile } from './hooks'

export function Profile() {
  const { t } = useTranslation()
  const { profile, loading, refreshProfile } = useProfile()
  const { status } = useStatus()
  const permissions = useAuthStore((state) => state.auth.user?.permissions)

  const checkinEnabled = status?.checkin_enabled === true
  const turnstileEnabled = Boolean(
    status?.turnstile_check && status?.turnstile_site_key
  )
  const turnstileSiteKey = status?.turnstile_site_key || ''
  const canConfigureSidebar = permissions?.sidebar_settings !== false
  // Older cached status payloads lack these fields, so use the site default.
  const quotaRemindEnabled = status?.quota_remind_enabled !== false
  const quotaRemindThreshold = status?.quota_remind_threshold ?? 0

  return (
    <SectionPageLayout>
      <SectionPageLayout.Title>{t('Profile')}</SectionPageLayout.Title>
      <SectionPageLayout.Actions>
        <Button variant='outline' role='link' render={<Link to='/security' />}>
          <ShieldCheck className='size-4' aria-hidden='true' />
          {t('Security & Access')}
        </Button>
      </SectionPageLayout.Actions>
      <SectionPageLayout.Content>
        <div className='mx-auto w-full max-w-7xl space-y-5'>
          {loading && !profile && <Skeleton className='h-40 w-full' />}
          {!loading && !profile && <ErrorState onRetry={refreshProfile} />}
          {profile && (
            <CardStaggerContainer className='flex flex-col gap-4 sm:gap-6'>
              <CardStaggerItem>
                <ProfileHeader profile={profile} loading={false} />
              </CardStaggerItem>

              <CardStaggerItem>
                <div className='grid gap-4 sm:gap-5 xl:grid-cols-[minmax(0,1fr)_minmax(360px,0.46fr)] xl:items-start'>
                  <div className='space-y-4 sm:space-y-6'>
                    <ProfileSettingsCard
                      profile={profile}
                      loading={false}
                      onProfileUpdate={refreshProfile}
                      quotaRemindEnabled={quotaRemindEnabled}
                      quotaRemindThreshold={quotaRemindThreshold}
                    />
                    <LanguagePreferencesCard
                      profile={profile}
                      onProfileUpdate={refreshProfile}
                    />
                  </div>

                  <div className='space-y-4 sm:space-y-6 xl:sticky xl:top-6'>
                    <AccountActionCard
                      action='password'
                      username={profile.username}
                      hasPassword={profile.has_password}
                      onUpdate={refreshProfile}
                    />
                    {checkinEnabled && (
                      <CheckinCalendarCard
                        checkinEnabled={checkinEnabled}
                        turnstileEnabled={turnstileEnabled}
                        turnstileSiteKey={turnstileSiteKey}
                      />
                    )}
                    {canConfigureSidebar && <SidebarModulesCard />}
                  </div>
                </div>
              </CardStaggerItem>
            </CardStaggerContainer>
          )}
        </div>
      </SectionPageLayout.Content>
    </SectionPageLayout>
  )
}
