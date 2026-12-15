// Use the latest day in the inbox so archived updates never appear as today's news.
export function inboxBrief(notifications) {
  const dated = notifications
    .filter(item => item.eventUpdatedAt)
    .map(item => ({ item, time: Date.parse(item.eventUpdatedAt) }))
    .filter(entry => Number.isFinite(entry.time))
    .sort((a, b) => b.time - a.time);
  if (!dated.length) return { day: null, items: [], priority: 0, unread: 0 };

  const day = new Date(dated[0].time);
  const items = dated
    .filter(entry => new Date(entry.time).toDateString() === day.toDateString())
    .map(entry => entry.item);
  const urgent = items.filter(item => item.priority === 'HIGH');
  return {
    day,
    items: [...urgent, ...items.filter(item => item.priority !== 'HIGH')],
    priority: urgent.length,
    unread: items.filter(item => !item.readAt).length,
  };
}
