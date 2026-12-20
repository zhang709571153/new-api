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
import type { ReactNode } from 'react'

const PLACEHOLDER = /^\{(\w+)\}$/

/**
 * Renders a translated template whose `{name}` placeholders are replaced with
 * highlighted React nodes. Unknown placeholders stay as plain text.
 */
export function TemplateText(props: {
  template: string
  values: Record<string, ReactNode>
}) {
  const seen = new Map<string, number>()
  return (
    <>
      {props.template.split(/(\{\w+\})/g).map((part) => {
        const occurrence = seen.get(part) ?? 0
        seen.set(part, occurrence + 1)
        const key = `${part}#${occurrence}`
        const name = PLACEHOLDER.exec(part)?.[1]
        if (name && name in props.values) {
          return (
            <strong key={key} className='font-semibold'>
              {props.values[name]}
            </strong>
          )
        }
        return <span key={key}>{part}</span>
      })}
    </>
  )
}
