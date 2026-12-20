import { describe, expect, it } from 'vitest'

import {
  resolveModelModality,
  resolvePricingBrand,
} from '../lib/realyu-pricing-catalog'
import type { PricingModel } from '../types'

function model(
  modelName: string,
  overrides: Partial<PricingModel> = {}
): PricingModel {
  return {
    id: 1,
    model_name: modelName,
    quota_type: 0,
    model_ratio: 1,
    completion_ratio: 1,
    enable_groups: ['default'],
    ...overrides,
  }
}

describe('RealYu pricing catalogue modality and brand routing', () => {
  it.each([
    ['gpt-6.2-sol', 'text'],
    ['gpt-image-2', 'image'],
    ['gpt-image-2.6-sunburst', 'image'],
    ['seedream-5.5', 'text'],
    ['qwen-image-2', 'text'],
    ['gemini-3-pro-image', 'image'],
    ['kling-v4.0', 'video'],
    ['suno-v4', 'audio'],
    ['yue2-cover', 'text'],
    ['gpt-4o-mini-transcribe', 'text'],
    ['minimax-h3', 'video'],
    [
      'happywan',
      'text',
      {
        billing_plugin_variants: [
          {
            plugin_key: 'alibaba',
            plugin_name: 'Alibaba Bailian',
            billing_expr: '',
            billing_usage_schema: {
              resolution: { enum: ['480p'] },
              seconds: { type: 'number' },
            },
          },
        ],
      },
    ],
    [
      'MiniMax-H3',
      'video',
      {
        billing_plugin_variants: [
          {
            plugin_key: 'hailuo',
            plugin_name: 'Hailuo Video',
            billing_expr: '',
            billing_usage_schema: {
              resolution: { enum: ['2K'] },
              seconds: { type: 'number' },
            },
          },
        ],
      },
    ],
    [
      'gemini-omni-1.2-flash',
      'text',
      {
        billing_plugin_variants: [
          {
            plugin_key: 'realyu-video',
            plugin_name: 'RealYu Video',
            billing_expr: '',
            billing_usage_schema: {
              resolution: { enum: ['720p'] },
              seconds: { type: 'number' },
            },
          },
        ],
      },
    ],
    [
      'vidu-q4',
      'video',
      {
        billing_plugin_variants: [
          {
            plugin_key: 'vidu',
            plugin_name: 'Vidu',
            billing_expr: '',
            billing_usage_schema: {
              resolution: { enum: ['720p'] },
              duration: { type: 'number' },
            },
          },
        ],
      },
    ],
    [
      'catalog-video-alias',
      'text',
      {
        billing_usage_schema: {
          resolution: { enum: ['1080p'] },
          duration_seconds: { type: 'number' },
        },
      },
    ],
    [
      'endpoint-video-alias',
      'text',
      { supported_endpoint_types: ['openai-video'] },
    ],
    [
      'endpoint-image-alias',
      'text',
      { supported_endpoint_types: ['image-generation'] },
    ],
    [
      'endpoint-audio-alias',
      'text',
      { supported_endpoint_types: ['audio-transcription'] },
    ],
    [
      'vendor-native-audio',
      'audio',
      { output_modalities: ['audio'] as PricingModel['output_modalities'] },
    ],
    [
      'provider-task',
      'video',
      { output_modalities: ['video'] as PricingModel['output_modalities'] },
    ],
  ] as const)(
    'classifies %s as the %s pricing tab',
    (name, expected, extra) => {
      expect(resolveModelModality(model(name, extra || {}))).toBe(expected)
    }
  )

  it('does not promote a token model into a media tab from task-plugin metadata', () => {
    expect(
      resolveModelModality(
        model('gemini-omni-1.2-flash', {
          billing_mode: 'tiered_expr',
          billing_usage_schema: {
            resolution: { enum: ['720p'] },
            seconds: { type: 'number' },
          },
          billing_plugin_variants: [
            {
              plugin_key: 'realyu-video',
              plugin_name: 'RealYu Video',
              billing_expr: '',
              billing_usage_schema: {
                resolution: { enum: ['720p'] },
                seconds: { type: 'number' },
              },
            },
          ],
        })
      )
    ).toBe('text')
  })

  it.each([
    ['gpt-6.2-sol', 'openai'],
    ['claude-sonnet-5-5', 'anthropic'],
    ['gemini-3.1-pro', 'gemini'],
    ['deepseek-v3.2', 'deepseek'],
    ['kling-v4.0', 'other'],
  ] as const)('keeps %s in the %s brand group', (name, expected) => {
    expect(resolvePricingBrand(model(name))).toBe(expected)
  })

  it('honors explicit providers while retaining model-name safety routing', () => {
    expect(
      resolvePricingBrand(model('custom-chat', { vendor_name: 'Claude' }))
    ).toBe('anthropic')
    expect(
      resolvePricingBrand(model('kling-v4.0', { vendor_name: 'OpenAI' }))
    ).toBe('other')
  })
})
