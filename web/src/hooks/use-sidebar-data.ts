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
import {
  Activity,
  BarChart3,
  BookOpen,
  ClipboardList,
  CreditCard,
  FlaskConical,
  FolderKanban,
  Globe,
  Key,
  LayoutDashboard,
  LayoutGrid,
  ListTodo,
  MessageSquare,
  PlugZap,
  Radio,
  ServerCog,
  Share2,
  Settings,
  ShieldCheck,
  Tag,
  Ticket,
  User,
  Users,
  Workflow,
} from 'lucide-react'
import { useTranslation } from 'react-i18next'

import type {
  NavCollapsible,
  SidebarBadges,
  SidebarData,
} from '@/components/layout/types'
import { hasPermission } from '@/lib/admin-permissions'
import { ROLE } from '@/lib/roles'
import { useAuthStore } from '@/stores/auth-store'

/**
 * Root navigation groups for the application sidebar.
 *
 * Follows the exact Sub2API left-sidebar structure and item ordering:
 * 1. `平台管理` (`Platform Management`, admin/root only — placed at top for admins)
 * 2. `我的账户` (`My Account`, visible to all signed-in users)
 */
export function useSidebarData(badges: SidebarBadges = {}): SidebarData {
  const { t } = useTranslation()
  const userRole = useAuthStore((state) => state.auth.user?.role)
  const canReadTeams = useAuthStore((state) => {
    const currentUser = state.auth.user
    if (!currentUser) return false
    if (
      currentUser.role >= ROLE.ADMIN &&
      !currentUser.permissions?.admin_permissions
    ) {
      return true
    }
    return hasPermission(currentUser, 'team', 'read')
  })
  const isSuperAdmin =
    userRole === undefined ? true : userRole >= ROLE.SUPER_ADMIN

  const advancedSubItems: NavCollapsible['items'] = [
    {
      title: t('Audit Logs'),
      url: '/usage-logs/audit',
      icon: ClipboardList,
    },
    ...(isSuperAdmin
      ? [
          {
            title: t('Auto Groups'),
            url: '/system-settings/billing/group-pricing',
            activeUrls: ['/auto-groups'],
            icon: FolderKanban,
            requiredRole: ROLE.SUPER_ADMIN,
          },
          {
            title: t('Task Plugins'),
            url: '/task-plugins',
            icon: PlugZap,
            requiredRole: ROLE.SUPER_ADMIN,
          },
          {
            title: t('Request Processing'),
            url: '/request-processing',
            icon: Workflow,
            requiredRole: ROLE.SUPER_ADMIN,
          },
          {
            title: t('Performance Metrics'),
            url: '/system-settings/operations/alerts',
            activeUrls: ['/performance-metrics'],
            icon: Activity,
            requiredRole: ROLE.SUPER_ADMIN,
          },
          {
            title: t('System Settings'),
            url: '/system-settings/site/system-info',
            activeUrls: ['/system-settings', '/system-settings/site'],
            icon: Settings,
            requiredRole: ROLE.SUPER_ADMIN,
            // Model pricing lives in System Settings.
            badge: badges.modelPricing,
          },
          {
            title: t('System Info'),
            url: '/system-info',
            icon: ServerCog,
            requiredRole: ROLE.SUPER_ADMIN,
          },
        ]
      : []),
  ]

  return {
    navGroups: [
      {
        id: 'admin',
        title: t('Platform Management'),
        items: [
          {
            title: t('Operations Overview'),
            url: '/dashboard/models',
            icon: LayoutDashboard,
          },
          {
            title: t('All Usage Logs'),
            url: '/usage-logs/common',
            inactiveUrls: ['/usage-logs/common?scope=self'],
            icon: BarChart3,
          },
          {
            title: t('Task Logs'),
            url: '/usage-logs/task',
            activeUrls: ['/usage-logs/drawing'],
            configUrls: ['/usage-logs/drawing', '/usage-logs/task'],
            icon: ListTodo,
          },
          {
            title: t('User Management'),
            url: '/users',
            icon: Users,
          },
          ...(canReadTeams
            ? [
                {
                  title: t('Team Management'),
                  url: '/supplier',
                  icon: Users,
                },
              ]
            : []),
          {
            title: t('Upstream Accounts'),
            url: '/channels',
            icon: Globe,
          },
          {
            title: t('Models & Pricing'),
            url: '/models/metadata',
            activeUrls: ['/models', '/models/vendors', '/models/deployments'],
            icon: Tag,
          },
          {
            title: t('Subscription Plans'),
            url: '/subscriptions',
            icon: CreditCard,
          },
          {
            title: t('Redemption Codes'),
            url: '/redemption-codes',
            icon: Ticket,
          },
          {
            title: t('Advanced & Diagnostics'),
            icon: Settings,
            items: advancedSubItems,
          },
        ],
      },
      {
        id: 'account',
        title: t('My Account'),
        items: [
          {
            title: t('Workspace'),
            url: '/dashboard/overview',
            activeUrls: ['/dashboard'],
            icon: LayoutGrid,
          },
          {
            title: t('Documentation'),
            url: '/docs',
            icon: BookOpen,
          },
          {
            title: t('Usage Records'),
            url: '/usage',
            activeUrls: ['/usage-logs/common?scope=self'],
            configUrls: ['/usage', '/usage-logs/common'],
            icon: BarChart3,
          },
          {
            title: t('Top Up'),
            url: '/wallet',
            activeUrls: ['/purchase', '/orders'],
            icon: CreditCard,
          },
          {
            title: t('Referral Program'),
            url: '/affiliate',
            icon: Share2,
          },
          {
            title: t('Model Price Card'),
            url: '/pricing',
            icon: Tag,
          },
          {
            title: t('My Team'),
            url: '/team',
            icon: Users,
          },
          {
            title: t('API Keys'),
            url: '/keys',
            icon: Key,
          },
          {
            title: t('Model Availability'),
            url: '/monitor',
            icon: Radio,
          },
          {
            title: t('Playground'),
            url: '/playground',
            icon: FlaskConical,
          },
          {
            title: t('Chat'),
            icon: MessageSquare,
            type: 'chat-presets',
          },
          {
            title: t('Profile'),
            url: '/profile',
            icon: User,
          },
          {
            title: t('Security & Access'),
            url: '/security',
            icon: ShieldCheck,
          },
        ],
      },
    ],
  }
}
