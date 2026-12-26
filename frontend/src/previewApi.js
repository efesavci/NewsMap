import { inArea } from './coverage.mjs';
// A browser-local preview, isolated from the real account and pipeline APIs.
import axios from 'axios';
const here = globalThis.location;
export const previewMode = import.meta.env?.VITE_PREVIEW_MODE === 'true' || (here != null && (here.hostname.startsWith('newsmap-preview-') || here.hostname === 'newsmap-atlas-supdewdz.vercel.app' || new URLSearchParams(here.search).get('archive') === '1'));
const key = 'newsmap-archive-nov22-v1';
const fresh = () => ({ userId: 'preview', displayName: 'Guest', onboardingComplete: false, follows: [], radarFeedback: [], savedEvents: [], reviews: [], reads: {}, preferences: { deliveryEnabled: false, minimumPriority: 'NORMAL', quietHoursEnabled: false, quietStart: '22:00', quietEnd: '08:00', timezone: 'Europe/Berlin' } });
let state;
try { state = JSON.parse(localStorage.getItem(key)) || fresh(); } catch { state = fresh(); }
let archive;
function getArchive() {
  archive ??= fetch('/preview/nov22.json').then(response => {
    if (!response.ok) throw new Error('Archive unavailable');
    return response.json();
  }).catch(error => { archive = null; throw error; });
  return archive;
}
const save = () => { try { localStorage.setItem(key, JSON.stringify(state)); } catch { /* storage unavailable: keep in memory */ } };
const account = () => ({ userId: 'preview', displayName: 'Guest' });
const matches = (event, follow) => follow.type === 'EVENT' ? event.id === follow.value
  : follow.type === 'CATEGORY' ? event.category === follow.value
  : follow.type === 'AREA' ? inArea(event,follow.value)
  : follow.type === 'LOCATION' ? event.location === follow.value
  : follow.type === 'SOURCE' ? event.sources.includes(follow.value)
  : follow.type === 'ENTITY' ? (event.entities || []).includes(follow.value) : false;

// Preview inbox: one notification per followed archive event, dated by its latest report.
const followLabel = { AREA: 'area', CATEGORY: 'category', LOCATION: 'location', SOURCE: 'source', ENTITY: 'entity', EVENT: 'event' };
const latestReport = event => Math.max(...(event.articles || []).map(article => Date.parse(article.publishTime)).filter(Number.isFinite));
export function previewInbox(snapshot, { follows = [], reads = {} } = {}) {
  const notifications = (snapshot?.events || []).flatMap(event => {
    const time = latestReport(event);
    if (!Number.isFinite(time)) return [];
    const priority = new Set(event.sources || []).size > 1 ? 'HIGH' : 'NORMAL';
    const matched = follows.filter(follow => matches(event, follow)
      && follow.notificationLevel !== 'MUTED'
      && (follow.notificationLevel !== 'IMPORTANT' || priority === 'HIGH'));
    if (!matched.length) return [];
    const reports = (event.articles || []).length;
    const sources = new Set(event.sources || []).size;
    const notificationId = `preview-${event.id}`;
    return [{
      notificationId,
      userId: 'preview',
      eventId: event.id,
      updateId: `${event.id}@${new Date(time).toISOString()}`,
      type: priority === 'HIGH' ? 'NEW_INDEPENDENT_SOURCE' : 'EVENT_UPDATED',
      priority,
      title: event.title,
      body: `${reports} ${reports === 1 ? 'report' : 'reports'} from ${sources} ${sources === 1 ? 'source' : 'sources'}${event.location ? ` · ${event.location}` : ''}`,
      reasons: [...new Set(matched.map(follow => `Followed ${followLabel[follow.type] || 'topic'}: ${follow.value}`))],
      eventUpdatedAt: new Date(time).toISOString(),
      createdAt: new Date(time).toISOString(),
      readAt: reads[notificationId] ?? null,
    }];
  }).sort((a, b) => Date.parse(b.eventUpdatedAt) - Date.parse(a.eventUpdatedAt) || a.notificationId.localeCompare(b.notificationId));
  return { userId: 'preview', unreadCount: notifications.filter(item => !item.readAt).length, notifications };
}

if (previewMode) {
  const networkAdapter = axios.getAdapter(axios.defaults.adapter);
  axios.defaults.adapter = async config => {
    if (!config.url.startsWith('/api/')) return networkAdapter(config);
    const url = new URL(config.url, location.origin);
    const path = url.pathname;
    const method = config.method || 'get';
    const body = typeof config.data === 'string' ? JSON.parse(config.data) : config.data || {};
    let data;
    if (path === '/api/auth/csrf') data = { headerName: 'X-Preview', token: 'local-preview' };
    else if (path === '/api/auth/me') data = account();
    else if (path === '/api/auth/logout') { const savedEvents = state.savedEvents; state = { ...fresh(), savedEvents }; save(); data = {}; }
    else if (path === '/api/notifications' || path.startsWith('/api/notifications/')) {
      const snapshot = await getArchive();
      const inbox = previewInbox(snapshot, state);
      const now = new Date().toISOString();
      state.reads ??= {};
      const readOne = path.match(/^\/api\/notifications\/([^/]+)\/read$/);
      if (path === '/api/notifications/read-all') inbox.notifications.forEach(item => { state.reads[item.notificationId] ??= now; });
      else if (readOne) {
        const notificationId = decodeURIComponent(readOne[1]);
        if (!inbox.notifications.some(item => item.notificationId === notificationId)) throw new Error('Notification not found');
        state.reads[notificationId] ??= now;
      } else if (path !== '/api/notifications') throw new Error(`Unsupported preview action: ${path}`);
      if (path !== '/api/notifications') save();
      data = previewInbox(snapshot, state);
    }
    else if (path === '/api/event-quality/feedback') { state.reviews.push(body); save(); data = {}; }
    else if (/^\/api\/users\/preview\/saved-events(?:\/|$)/.test(path)) {
      const eventId = decodeURIComponent(path.split('/')[5] || '');
      if (method === 'put') {
        const snapshot = await getArchive();
        const event = snapshot.events.find(item => item.id === eventId);
        if (!event) throw new Error('Event not found');
        if (!state.savedEvents.some(item => item.eventId === eventId))
          state.savedEvents.unshift({ eventId, savedAt: new Date().toISOString(), archived: false, event: structuredClone(event) });
      } else if (method === 'patch') {
        state.savedEvents = state.savedEvents.map(item => item.eventId === eventId ? { ...item, archived: body.archived } : item);
      } else if (method === 'delete') state.savedEvents = state.savedEvents.filter(item => item.eventId !== eventId);
      save(); data = state.savedEvents;
    }
    else if (path.startsWith('/api/users/')) {
      if (path.endsWith('/onboarding')) {
        state.onboardingComplete = true;
        const previous = state.follows;
        state.follows = [
          ...previous.filter(f => f.type !== 'CATEGORY'),
          ...body.categories.map(value => previous.find(f => f.type === 'CATEGORY' && f.value === value)
            ?? { type: 'CATEGORY', value, notificationLevel: 'ALL' }),
        ];
      } else if (path.endsWith('/follows')) {
        if (method === 'delete') state.follows = state.follows.filter(f=>f.type!==config.params.type || f.value!==config.params.value);
        else if (!state.follows.some(f => f.type === body.type && f.value === body.value)) state.follows.push({ ...body, notificationLevel: 'ALL' });
      } else if (path.endsWith('/radar-feedback')) {
        const target = method === 'delete' ? config.params : body;
        state.radarFeedback = (state.radarFeedback || []).filter(f => !(f.type === target.type && f.value === target.value));
        if (method === 'post') state.radarFeedback.push({ type: body.type, value: body.value, action: body.action });
      } else if (path.endsWith('/follows/notification-level')) {
        state.follows = state.follows.map(f => f.type === body.type && f.value === body.value ? { ...f, notificationLevel: body.notificationLevel } : f);
      } else if (path.endsWith('/notification-preferences')) {
        if (method === 'put') state.preferences = body;
        data = state.preferences;
      }
      save();
      data ??= state;
    } else if (path === '/api/events' || path.startsWith('/api/events/') || path === '/api/radar') {
      const snapshot = await getArchive();
      if (path === '/api/radar') data = { generatedAt: snapshot.generatedAt, items: snapshot.events.flatMap(event => {
        const feedback = state.radarFeedback || [];
        if (feedback.some(f => f.action === 'MUTE' && matches(event, f))) return [];
        const follows = state.follows.filter(f => matches(event, f));
        return follows.length ? [{ event, score: follows.length, reasons: follows.map(f => `Following ${f.value}`) }] : []; }) };
      else if (path === '/api/events') data = snapshot;
      else data = snapshot.events.find(event => event.id === decodeURIComponent(path.split('/').pop()));
    } else throw new Error(`Unsupported preview action: ${path}`);
    return { data, status: 200, statusText: 'OK', headers: {}, config };
  };
}
