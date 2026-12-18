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
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { CopyButton } from '@/components/copy-button'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'

import { DOCS_LINKS } from '../constants'
import { getDocsSiteOrigin } from '../lib/setup-command'
import {
  buildVideoExampleCode,
  VIDEO_ENDPOINT_ROWS,
  VIDEO_MODEL_ROWS,
  VIDEO_PARAM_ROWS,
  type VideoCodeLang,
  type VideoScenarioTab,
} from '../lib/video-docs-data'

export function VideoDocsGuide() {
  const { t } = useTranslation()
  const origin = getDocsSiteOrigin()
  const [scenario, setScenario] = useState<VideoScenarioTab>('t2v')
  const [codeLang, setCodeLang] = useState<VideoCodeLang>('curl')

  const code = buildVideoExampleCode(scenario, codeLang, origin)

  let scenarioHint = t(
    'Submit via POST /v1/videos, poll GET /v1/videos/{task_id} until completed, then download the MP4 from /content.'
  )
  if (scenario === 'i2v') {
    scenarioHint = t(
      'Submit via POST /v1/video/generations with input_reference (HTTPS URL or Base64 Data URL) and poll GET /v1/video/generations/{task_id}.'
    )
  } else if (scenario === 'tasks') {
    scenarioHint = t(
      'Use GET /v1/tasks/{task_id} for unified async task tracking and GET /v1/tasks/{task_id}/artifacts to retrieve generated media URLs.'
    )
  } else if (scenario === 'response') {
    scenarioHint = t(
      'Task lifecycle: queued → in_progress → completed (or SUCCESS on /v1/tasks) / failed.'
    )
  }

  return (
    <div className='min-w-0 space-y-6'>
      <section id='video-models' className='scroll-mt-24 space-y-4'>
        <Card className='min-w-0'>
          <CardHeader className='flex flex-wrap items-start justify-between gap-3 sm:flex-row'>
            <div className='space-y-1'>
              <CardTitle>{t('Supported video models')}</CardTitle>
              <CardDescription>
                {t(
                  'Use your existing personal or team API key. Copy any standard model ID below.'
                )}
              </CardDescription>
            </div>
            <div className='flex flex-wrap gap-2'>
              <Button
                size='sm'
                variant='outline'
                role='link'
                render={<Link to={DOCS_LINKS.pricing} />}
              >
                {t('View pricing')}
              </Button>
              <Button
                size='sm'
                role='link'
                render={<Link to={DOCS_LINKS.workspace} />}
              >
                {t('Get API key')}
              </Button>
            </div>
          </CardHeader>
          <CardContent className='space-y-4'>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t('Model ID')}</TableHead>
                  <TableHead>{t('Resolutions')}</TableHead>
                  <TableHead>{t('Duration')}</TableHead>
                  <TableHead>{t('Aspect ratios')}</TableHead>
                  <TableHead>{t('Input modes')}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {VIDEO_MODEL_ROWS.map((row) => (
                  <TableRow key={row.id}>
                    <TableCell>
                      <div className='flex items-center gap-1.5'>
                        <code className='font-mono text-xs'>{row.id}</code>
                        <CopyButton
                          value={row.id}
                          size='sm'
                          variant='ghost'
                          aria-label={t('Copy {{model}}', { model: row.id })}
                        />
                      </div>
                    </TableCell>
                    <TableCell className='font-mono text-xs'>
                      {row.resolutions}
                    </TableCell>
                    <TableCell className='font-mono text-xs'>
                      {row.seconds}
                    </TableCell>
                    <TableCell className='text-muted-foreground font-mono text-xs'>
                      {row.ratios}
                    </TableCell>
                    <TableCell className='text-xs'>
                      {t(row.inputModeKey)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </section>

      <section id='video-quickstart' className='scroll-mt-24'>
        <Card className='min-w-0'>
          <CardHeader className='space-y-3'>
            <div className='flex flex-wrap items-center justify-between gap-3'>
              <CardTitle>{t('Quickstart & async workflow')}</CardTitle>
              {scenario !== 'response' && (
                <Tabs
                  value={codeLang}
                  onValueChange={(value) => setCodeLang(value as VideoCodeLang)}
                >
                  <TabsList aria-label={t('Code language')}>
                    <TabsTrigger value='curl'>cURL</TabsTrigger>
                    <TabsTrigger value='python'>Python</TabsTrigger>
                  </TabsList>
                </Tabs>
              )}
            </div>
            <Tabs
              value={scenario}
              onValueChange={(value) => setScenario(value as VideoScenarioTab)}
            >
              <TabsList
                className='h-auto flex-wrap'
                aria-label={t('Video API example')}
              >
                <TabsTrigger value='t2v'>{t('Text-to-Video')}</TabsTrigger>
                <TabsTrigger value='i2v'>{t('Image-to-Video')}</TabsTrigger>
                <TabsTrigger value='tasks'>
                  {t('Task & Artifacts')}
                </TabsTrigger>
                <TabsTrigger value='response'>{t('Response JSON')}</TabsTrigger>
              </TabsList>
            </Tabs>
            <CardDescription>{scenarioHint}</CardDescription>
          </CardHeader>
          <CardContent className='space-y-4'>
            <div className='bg-muted flex min-w-0 items-start gap-2 rounded-lg p-4'>
              <pre className='min-w-0 flex-1 overflow-x-auto font-mono text-xs leading-6'>
                <code>{code}</code>
              </pre>
              <CopyButton
                value={code}
                variant='outline'
                size='sm'
                aria-label={t('Copy code example')}
              />
            </div>
            <div className='bg-primary/5 border-primary/20 rounded-lg border px-4 py-3 text-xs leading-6'>
              <strong className='font-semibold'>
                {t('Billing & settlement')}:{' '}
              </strong>
              {t(
                'Tasks are settled strictly according to the actual completed output specification (resolution, duration, or billing tokens). Invalid requests, failed tasks, status polling, and artifact downloads are never charged.'
              )}
            </div>
          </CardContent>
        </Card>
      </section>

      <section id='video-parameters' className='scroll-mt-24'>
        <Card className='min-w-0'>
          <CardHeader>
            <CardTitle>{t('Request parameters')}</CardTitle>
          </CardHeader>
          <CardContent>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>{t('Parameter')}</TableHead>
                  <TableHead>{t('Type')}</TableHead>
                  <TableHead>{t('Requirement')}</TableHead>
                  <TableHead>{t('Description')}</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {VIDEO_PARAM_ROWS.map((param) => (
                  <TableRow key={param.name}>
                    <TableCell>
                      <code className='font-mono text-xs'>{param.name}</code>
                    </TableCell>
                    <TableCell className='font-mono text-xs'>
                      {param.type}
                    </TableCell>
                    <TableCell className='text-xs'>
                      {t(param.requiredKey)}
                    </TableCell>
                    <TableCell className='text-muted-foreground text-xs whitespace-normal'>
                      {t(param.descriptionKey)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </CardContent>
        </Card>
      </section>

      <section id='video-endpoints' className='scroll-mt-24'>
        <Card className='min-w-0'>
          <CardHeader>
            <CardTitle>{t('Video & async task endpoints')}</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className='divide-border divide-y text-sm'>
              {VIDEO_ENDPOINT_ROWS.map((endpoint) => {
                const displayUrl = `${origin}${endpoint.path}`
                const copyUrl = `${origin}${endpoint.copyPath}`
                return (
                  <div
                    key={`${endpoint.method}-${endpoint.path}`}
                    className='grid gap-2 py-3 sm:grid-cols-[210px_minmax(0,1fr)] sm:items-center'
                  >
                    <dt className='font-medium'>{t(endpoint.labelKey)}</dt>
                    <dd className='flex min-w-0 items-center gap-2'>
                      <Badge variant='secondary' className='font-mono'>
                        {endpoint.method}
                      </Badge>
                      <code className='min-w-0 flex-1 break-all text-xs sm:text-sm'>
                        {displayUrl}
                      </code>
                      <CopyButton
                        value={copyUrl}
                        variant='outline'
                        size='sm'
                        aria-label={t('Copy {{endpoint}} URL', {
                          endpoint: endpoint.path,
                        })}
                      />
                    </dd>
                  </div>
                )
              })}
            </dl>
          </CardContent>
        </Card>
      </section>
    </div>
  )
}
