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

import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from '@/components/ui/sidebar'
import { useStatus } from '@/hooks/use-status'
import { useSystemConfig } from '@/hooks/use-system-config'
import { DEFAULT_FAVICON, DEFAULT_SYSTEM_NAME } from '@/lib/constants'
import { cn } from '@/lib/utils'

import { HeaderLogo } from './header-logo'

type SystemBrandProps = {
  defaultName?: string
  defaultVersion?: string
  /**
   * Visual layout:
   * - 'sidebar': brand header inside the left console sidebar; clicking navigates to home (/).
   * - 'inline': compact horizontal pill; clicking navigates to home (/).
   */
  variant?: 'sidebar' | 'inline'
}

/**
 * System brand component
 * Displays current system logo + name and links back to the public homepage (/).
 */
export function SystemBrand(props: SystemBrandProps) {
  const { status } = useStatus()
  const { logo } = useSystemConfig()

  const variant = props.variant ?? 'sidebar'
  const name = status?.system_name || props.defaultName || DEFAULT_SYSTEM_NAME

  if (variant === 'inline') {
    return (
      <Link
        to='/'
        aria-label={name}
        className={cn(
          'text-foreground inline-flex min-w-0 items-center rounded-md px-1.5 transition-colors outline-none select-none',
          'hover:bg-accent focus-visible:ring-ring/40 focus-visible:ring-2'
        )}
      >
        <HeaderLogo src={logo} alt={name} loading={false} logoLoaded />
      </Link>
    )
  }

  return <SidebarBrandLink logo={logo} name={name} />
}

function SidebarBrandLink(props: { logo: string; name: string }) {
  const { isMobile, setOpenMobile } = useSidebar()

  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <SidebarMenuButton
          size='lg'
          tooltip={props.name}
          className='hover:bg-sidebar-accent/50 px-2 transition-opacity hover:opacity-90 [&_svg]:h-7! [&_svg]:w-auto!'
          render={
            <Link
              to='/'
              aria-label={props.name}
              onClick={() => {
                if (isMobile) {
                  setOpenMobile(false)
                }
              }}
            />
          }
        >
          <div className='flex min-w-0 flex-1 items-center group-data-[collapsible=icon]:justify-center'>
            <HeaderLogo
              src={props.logo}
              alt={props.name}
              loading={false}
              logoLoaded
              className='h-7 w-auto group-data-[collapsible=icon]:hidden'
            />
            <img
              src={DEFAULT_FAVICON}
              alt=''
              aria-hidden='true'
              className='hidden size-6 shrink-0 rounded-md object-contain group-data-[collapsible=icon]:block'
            />
          </div>
        </SidebarMenuButton>
      </SidebarMenuItem>
    </SidebarMenu>
  )
}
