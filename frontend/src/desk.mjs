const key = (id, part) => JSON.stringify(['newsmap.desk.v1', id, part]);
function read(id, part) {
  try { return JSON.parse(localStorage.getItem(key(id, part))); }
  catch { return null; }
}
export function save(id, part, value) {
  try { localStorage.setItem(key(id, part), JSON.stringify(value)); return true; }
  catch { return false; }
}
export function defaults(id) {
  const d = read(id, 'defaults');
  return {
    map: d?.map === '2d' ? '2d' : '3d',
    view: d?.view === 'RADAR' ? 'RADAR' : 'WORLD',
    hours: [6,12,24,48].includes(d?.hours) ? d.hours : 48,
  };
}
export function previousVisit(id, view, now) {
  const t = read(id, view);
  return Number.isFinite(t) && t > 0 && t < now ? t : null;
}
export function updated(stories, since) {
  if (!since) return [];
  return stories.filter(s => s.articles.some(a => a.timestamp > since));
}
export function clearDesk(id) {
  try {
    for (const part of ['defaults','WORLD','RADAR']) localStorage.removeItem(key(id,part));
    return true;
  } catch { return false; }
}
