/**
 * Shared announcement compatibility helpers.
 *
 * Historical Sub2API announcements may carry a validator-safe `content`
 * preview and the complete source post in `legacyContent`. NewAPI keeps
 * unknown JSON fields, so clients can render the full post without raising
 * the native 500-character validation limit.
 */
export function getAnnouncementContent(item: {
  content?: string
  legacyContent?: string
}): string {
  const legacyContent = item.legacyContent?.trim()
  return legacyContent || item.content || ''
}

export function isAnnouncementActive(item: { endsAt?: unknown }): boolean {
  if (typeof item.endsAt !== 'string' || !item.endsAt) return true
  const endsAt = Date.parse(item.endsAt)
  // Keep malformed legacy timestamps visible rather than silently hiding a
  // public announcement during migration.
  return Number.isNaN(endsAt) || endsAt > Date.now()
}
