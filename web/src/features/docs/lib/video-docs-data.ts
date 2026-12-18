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
export type VideoScenarioTab = 't2v' | 'i2v' | 'tasks' | 'response'
export type VideoCodeLang = 'curl' | 'python'

export interface VideoModelRow {
  id: string
  resolutions: string
  seconds: string
  ratios: string
  inputModeKey: string
}

export interface VideoParamRow {
  name: string
  type: string
  requiredKey: string
  descriptionKey: string
}

export interface VideoEndpointRow {
  method: 'POST' | 'GET'
  path: string
  copyPath: string
  labelKey: string
}

export const VIDEO_MODEL_ROWS: readonly VideoModelRow[] = [
  {
    id: 'seedance-2.5',
    resolutions: '480p / 720p / 1080p',
    seconds: '4–30s',
    ratios: '16:9 / 9:16 / 1:1 / 4:3 / 3:4 / 21:9',
    inputModeKey: 'Text & image/video references',
  },
  {
    id: 'seedance-2.5-flash',
    resolutions: '480p / 720p',
    seconds: '4–30s',
    ratios: '16:9 / 9:16 / 1:1 / 4:3 / 3:4 / 21:9',
    inputModeKey: 'Text & image/video references',
  },
  {
    id: 'seedance-2.0',
    resolutions: '480p / 720p / 1080p / 4k',
    seconds: '4–15s',
    ratios: '16:9 / 9:16 / 1:1 / 4:3 / 3:4 / 21:9',
    inputModeKey: 'Text & image/video references',
  },
  {
    id: 'minimax-h3',
    resolutions: '768p / 2k',
    seconds: '4–15s',
    ratios: '16:9 / 9:16 / 1:1',
    inputModeKey: 'Text & first-frame image',
  },
  {
    id: 'kling-v4.0',
    resolutions: '720p / 1080p',
    seconds: '3–30s',
    ratios: '16:9 / 9:16 / 1:1',
    inputModeKey: 'Text & first-frame image',
  },
  {
    id: 'wan3.0-video',
    resolutions: '480p / 720p / 1080p',
    seconds: '4–30s',
    ratios: '16:9 / 9:16 / 1:1 / 4:3 / 3:4',
    inputModeKey: 'Text & multi-image references',
  },
  {
    id: 'grok-imagine-video-1.5',
    resolutions: '480p / 720p / 1080p',
    seconds: '1–15s',
    ratios: '16:9 / 9:16 / 1:1',
    inputModeKey: 'Text & multi-image references',
  },
]

export const VIDEO_PARAM_ROWS: readonly VideoParamRow[] = [
  {
    name: 'model',
    type: 'string',
    requiredKey: 'Required',
    descriptionKey: 'Standard video model ID (for example seedance-2.5).',
  },
  {
    name: 'prompt',
    type: 'string',
    requiredKey: 'Required for T2V',
    descriptionKey: 'Scene, subject, camera motion, and lighting instructions.',
  },
  {
    name: 'seconds',
    type: 'number',
    requiredKey: 'Optional',
    descriptionKey:
      'Target video duration in seconds (duration is also accepted as an alias).',
  },
  {
    name: 'resolution',
    type: 'string',
    requiredKey: 'Optional',
    descriptionKey:
      'Output resolution tier such as 480p, 720p, 1080p, or 4k (or size WxH).',
  },
  {
    name: 'input_reference',
    type: 'string',
    requiredKey: 'Optional',
    descriptionKey:
      'Public HTTPS image URL or Base64 Data URL (data:image/jpeg;base64,...) for image-to-video.',
  },
  {
    name: 'metadata',
    type: 'object',
    requiredKey: 'Optional',
    descriptionKey:
      'Extended multimodal options such as content reference items or audio flags.',
  },
]

export const VIDEO_ENDPOINT_ROWS: readonly VideoEndpointRow[] = [
  {
    method: 'POST',
    path: '/v1/videos',
    copyPath: '/v1/videos',
    labelKey: 'Create video task (OpenAI Video)',
  },
  {
    method: 'POST',
    path: '/v1/video/generations',
    copyPath: '/v1/video/generations',
    labelKey: 'Create video generation task',
  },
  {
    method: 'GET',
    path: '/v1/videos/{task_id}',
    copyPath: '/v1/videos/',
    labelKey: 'Poll OpenAI Video task status',
  },
  {
    method: 'GET',
    path: '/v1/video/generations/{task_id}',
    copyPath: '/v1/video/generations/',
    labelKey: 'Poll video generation task status',
  },
  {
    method: 'GET',
    path: '/v1/videos/{task_id}/content',
    copyPath: '/v1/videos/',
    labelKey: 'Download MP4 video stream',
  },
  {
    method: 'GET',
    path: '/v1/tasks/{task_id}',
    copyPath: '/v1/tasks/',
    labelKey: 'Query generic async task status',
  },
  {
    method: 'GET',
    path: '/v1/tasks/{task_id}/artifacts',
    copyPath: '/v1/tasks/',
    labelKey: 'List multimodal task artifacts',
  },
]

export function buildVideoExampleCode(
  scenario: VideoScenarioTab,
  lang: VideoCodeLang,
  origin: string
): string {
  if (scenario === 'response') {
    return JSON.stringify(
      {
        video_status: {
          id: 'task_01j8x9v2example',
          object: 'video',
          model: 'seedance-2.5',
          status: 'completed',
          progress: 100,
          created_at: 1796782097,
          completed_at: 1796782369,
        },
        task_artifacts: {
          task_id: 'task_01j8x9v2example',
          artifacts: [
            {
              key: 'video',
              type: 'video',
              mime_type: 'video/mp4',
              content_url: `${origin}/v1/tasks/task_01j8x9v2example/artifacts/video/content`,
            },
          ],
        },
      },
      null,
      2
    )
  }

  if (scenario === 'i2v') {
    if (lang === 'curl') {
      return [
        `curl -X POST "${origin}/v1/video/generations" \\`,
        '  -H "Authorization: Bearer $API_KEY" \\',
        '  -H "Content-Type: application/json" \\',
        '  -d \'{"model":"kling-v4.0","prompt":"Gentle camera push-in with warm ripples","resolution":"1080p","seconds":5,"input_reference":"https://example.com/opening-frame.jpg"}\'',
        '',
        `curl "${origin}/v1/video/generations/task_01j8x9v2example" \\`,
        '  -H "Authorization: Bearer $API_KEY"',
      ].join('\n')
    }
    return [
      'import os, time, requests',
      '',
      `ORIGIN = "${origin}"`,
      'HEADERS = {"Authorization": f"Bearer {os.environ[\'API_KEY\']}"}',
      '',
      'created = requests.post(',
      '    f"{ORIGIN}/v1/video/generations",',
      '    headers=HEADERS,',
      '    json={',
      '        "model": "kling-v4.0",',
      '        "prompt": "Gentle camera push-in with warm ripples",',
      '        "resolution": "1080p",',
      '        "seconds": 5,',
      '        "input_reference": "https://example.com/opening-frame.jpg",',
      '    },',
      '    timeout=60,',
      ').json()',
      'task_id = created.get("id") or created.get("task_id")',
      '',
      'while True:',
      '    info = requests.get(f"{ORIGIN}/v1/video/generations/{task_id}", headers=HEADERS, timeout=30).json()',
      '    if info.get("status") in ("completed", "SUCCESS", "failed", "FAILURE"):',
      '        break',
      '    time.sleep(5)',
    ].join('\n')
  }

  if (scenario === 'tasks') {
    if (lang === 'curl') {
      return [
        `# 1. Query unified async task status`,
        `curl "${origin}/v1/tasks/task_01j8x9v2example" \\`,
        '  -H "Authorization: Bearer $API_KEY"',
        '',
        `# 2. List multimodal artifacts and signed download URLs`,
        `curl "${origin}/v1/tasks/task_01j8x9v2example/artifacts" \\`,
        '  -H "Authorization: Bearer $API_KEY"',
      ].join('\n')
    }
    return [
      'import os, requests',
      '',
      `ORIGIN = "${origin}"`,
      'HEADERS = {"Authorization": f"Bearer {os.environ[\'API_KEY\']}"}',
      'TASK_ID = "task_01j8x9v2example"',
      '',
      'status = requests.get(f"{ORIGIN}/v1/tasks/{TASK_ID}", headers=HEADERS, timeout=30).json()',
      'if status["status"] == "SUCCESS":',
      '    artifacts = requests.get(f"{ORIGIN}/v1/tasks/{TASK_ID}/artifacts", headers=HEADERS, timeout=30).json()',
      '    for item in artifacts["artifacts"]:',
      '        media = requests.get(item["content_url"], headers=HEADERS, timeout=180).content',
      '        open(f"{item[\'key\']}.mp4", "wb").write(media)',
    ].join('\n')
  }

  if (lang === 'curl') {
    return [
      `# 1. Submit async video task`,
      `curl -X POST "${origin}/v1/videos" \\`,
      '  -H "Authorization: Bearer $API_KEY" \\',
      '  -H "Content-Type: application/json" \\',
      '  -d \'{"model":"seedance-2.5","prompt":"A paper boat drifting on a calm lake at sunrise","resolution":"720p","seconds":5}\'',
      '',
      `# 2. Poll task status (queued -> in_progress -> completed)`,
      `curl "${origin}/v1/videos/task_01j8x9v2example" \\`,
      '  -H "Authorization: Bearer $API_KEY"',
      '',
      `# 3. Download generated MP4`,
      `curl -L "${origin}/v1/videos/task_01j8x9v2example/content" \\`,
      '  -H "Authorization: Bearer $API_KEY" -o output.mp4',
    ].join('\n')
  }

  return [
    'import os, time, requests',
    '',
    `BASE = "${origin}/v1/videos"`,
    'HEADERS = {"Authorization": f"Bearer {os.environ[\'API_KEY\']}"}',
    '',
    'task = requests.post(',
    '    BASE,',
    '    headers=HEADERS,',
    '    json={',
    '        "model": "seedance-2.5",',
    '        "prompt": "A paper boat drifting on a calm lake at sunrise",',
    '        "resolution": "720p",',
    '        "seconds": 5,',
    '    },',
    '    timeout=60,',
    ').json()',
    '',
    'while task["status"] not in ("completed", "failed"):',
    '    time.sleep(5)',
    '    task = requests.get(f"{BASE}/{task[\'id\']}", headers=HEADERS, timeout=30).json()',
    '',
    'if task["status"] != "completed":',
    '    raise RuntimeError(task)',
    'video = requests.get(f"{BASE}/{task[\'id\']}/content", headers=HEADERS, timeout=180).content',
    'open("output.mp4", "wb").write(video)',
  ].join('\n')
}
