// Wording for report details that publishers leave out, and for dates on stories kept a long time.
export function reportTime(value, { now = Date.now(), locale, timeZone } = {}) {
  const date = new Date(value ?? NaN);
  if (Number.isNaN(date.getTime())) return { label: 'Date not given', full: undefined };
  const year = moment => new Intl.DateTimeFormat('en', { year: 'numeric', timeZone }).format(moment);
  return {
    label: date.toLocaleString(locale, {
      ...(year(date) !== year(now) && { year: 'numeric' }),
      month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', timeZone,
    }),
    // Shown on hover, so the reader can tell which time zone applies.
    full: date.toLocaleString(locale, { dateStyle: 'full', timeStyle: 'long', timeZone }),
  };
}

// Oldest first. Reports without a usable date go last, where they can't pose as the earliest.
export function byTime(reports) {
  const time = report => Number.isFinite(report.timestamp) ? report.timestamp : Infinity;
  return [...(reports || [])].sort((a, b) => (time(a) === time(b) ? 0 : time(a) - time(b)));
}

export function matchText({ matchScore, matchSignals } = {}) {
  if (matchSignals?.seed === 1) return 'Initial cluster report';
  return Number.isFinite(matchScore) ? `${Math.round(matchScore * 100)}% event match` : '';
}
