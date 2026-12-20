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
    ['gemini-3-pro-image', 'image'],
    ['kling-v4.0', 'video'],
    ['suno-v4', 'audio'],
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
    (name, expected, extra = undefined) => {
      expect(resolveModelModality(model(name, extra || {}))).toBe(expected)
    }
  )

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
