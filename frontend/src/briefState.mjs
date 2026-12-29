// Why a list or map of stories is empty. Loading and failing must not read as "there is no news".
export function emptyReason({ status, total, radar, follows, hours, category = 'ALL' }) {
  if (status === 'loading') return 'Loading stories…';
  if (status === 'failed' && !total) return 'Could not load stories. NewsMap tries again every minute.';
  if (!total && radar) return follows
    ? 'Nothing from the last 48 hours matches what you follow.'
    : 'Follow a story, place or topic from World to see it here.';
  if (!total) return 'No stories from the last 48 hours yet. New reports appear here after the next feed check.';
  const topic = category === 'ALL' ? '' : ` in ${category.toLowerCase()}`;
  return `No stories${topic} from the last ${hours === 1 ? 'hour' : `${hours} hours`}. Try ${
    [hours < 48 && 'a wider time window', topic && 'another category'].filter(Boolean).join(' or ') || 'again later'}.`;
}
