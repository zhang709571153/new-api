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
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { joinWorkspaceTeam, type TeamInfo } from '@/features/workspace/api'

const inviteSchema = z.object({
  code: z
    .string()
    .trim()
    .min(32)
    .max(128),
})

export function TeamScope(props: {
  team: TeamInfo | null
  loading: boolean
  failed: boolean
  onRetry: () => void
  createTeamHref: string
}) {
  const { t } = useTranslation()
  const client = useQueryClient()
  const form = useForm<z.infer<typeof inviteSchema>>({
    resolver: zodResolver(inviteSchema),
    defaultValues: { code: '' },
  })
  const join = useMutation({
    gcTime: 0,
    mutationFn: (code: string) => joinWorkspaceTeam(code),
    onSuccess: () => {
      form.reset()
      void client.invalidateQueries({ queryKey: ['workspace'] })
      void client.invalidateQueries({ queryKey: ['workspace-team'] })
    },
  })

  if (props.loading) {
    return (
      <p role='status' className='text-muted-foreground text-sm'>
        {t('Loading…')}
      </p>
    )
  }
  if (props.failed) {
    return (
      <div role='alert' className='space-y-2 text-sm'>
        <p>{t('Unable to load your teams. Please retry.')}</p>
        <Button size='sm' variant='outline' onClick={props.onRetry}>
          {t('Retry')}
        </Button>
      </div>
    )
  }
  if (props.team) {
    return (
      <p className='text-sm'>
        {t('Team')}: <strong className='font-semibold'>{props.team.name}</strong>
      </p>
    )
  }
  return (
    <form
      className='space-y-3'
      onSubmit={form.handleSubmit((input) => join.mutate(input.code.trim()))}
    >
      <div className='space-y-1.5'>
        <Label htmlFor='docs-invite-code'>{t('Invite code')}</Label>
        <Input
          id='docs-invite-code'
          type='password'
          autoComplete='off'
          minLength={32}
          maxLength={128}
          placeholder={t('Enter your team invite code')}
          disabled={join.isPending}
          aria-invalid={!!form.formState.errors.code || join.isError}
          {...form.register('code')}
        />
        {form.formState.errors.code && (
          <p role='alert' className='text-destructive text-sm'>
            {t('Enter a valid invite code')}
          </p>
        )}
        {join.isError && (
          <p role='alert' className='text-destructive text-sm'>
            {t(
              'Could not join the team. Check the invite code and available seats, then try again.'
            )}
          </p>
        )}
      </div>
      <div className='grid grid-cols-2 gap-2'>
        <Button type='submit' disabled={join.isPending}>
          {join.isPending ? t('Joining…') : t('Join team')}
        </Button>
        <Button variant='outline' role='link' render={<a href={props.createTeamHref} />}>
          {t('Create team')}
        </Button>
      </div>
    </form>
  )
}
