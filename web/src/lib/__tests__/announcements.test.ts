import { describe, expect, it } from 'vitest'

import { getAnnouncementContent, isAnnouncementActive } from '../announcements'

describe('announcement migration compatibility helpers', () => {
  it('prefers the complete legacy body over the validator-safe preview', () => {
    expect(
      getAnnouncementContent({
        content: 'preview...',
        legacyContent: '完整历史正文',
      })
    ).toBe('完整历史正文')
  })

  it('falls back to native content when no legacy body exists', () => {
    expect(getAnnouncementContent({ content: 'native body' })).toBe(
      'native body'
    )
  })

  it('hides announcements after an explicit end timestamp', () => {
    expect(isAnnouncementActive({ endsAt: '2000-01-01T00:00:00Z' })).toBe(false)
    expect(isAnnouncementActive({ endsAt: '2999-01-01T00:00:00Z' })).toBe(true)
  })

  it('keeps malformed historical timestamps visible', () => {
    expect(isAnnouncementActive({ endsAt: 'legacy-date' })).toBe(true)
    expect(isAnnouncementActive({})).toBe(true)
  })
})
