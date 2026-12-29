import AccountSettings from './components/AccountSettings';
import { defaults, previousVisit, save } from './desk.mjs';
import { useState, useEffect, useMemo, useCallback } from 'react';
import axios from 'axios';
import Brief from './components/Brief';
import { emptyReason } from './briefState.mjs';
import FeedStatus from './components/FeedStatus';
import MapSurface from './components/MapSurface';
import HotspotSidebar from './components/HotspotSidebar';
import TimelineSlider from './components/TimelineSlider';
import CategoryFilters from './components/CategoryFilters';
import NotificationPanel from './components/NotificationPanel';
import AuthScreen from './components/AuthScreen';
import EnginePanel from './components/EnginePanel';
import InterestOnboarding from './components/InterestOnboarding';
import SavedLibrary from './components/SavedLibrary';

import { previewMode } from './previewApi';

const EMPTY_EVENTS = [];
const API_BASE = '';
axios.defaults.withCredentials = true;

function hasMapLocation(event) {
  return event.locationMethod !== 'unresolved' && Number.isFinite(event.lat) && Number.isFinite(event.lon)
    && (event.lat !== 0 || event.lon !== 0);
}

function eventToHotspot(event, radar = {}) {
  return {
    eventId: event.id,
    eventTitle: event.title,
    lat: event.lat,
    lon: event.lon,
    location: event.location,
    locationConfidence: event.locationConfidence,
    locationMethod: event.locationMethod,
    locationScope: event.locationScope,
    locationEvidence: event.locationEvidence || [],
    entities: event.entities || [],
    tags: event.tags || [],
    category: event.category || 'OTHER',
    confidence: event.confidence,
    sources: event.sources,
    updates: event.updates || [],
    radarScore: radar.score,
    radarReasons: radar.reasons || [],
    articles: (event.articles || []).map(article => ({
      ...article,
      timestamp: Date.parse(article.publishTime),
    })),
  };
}

function App() {
  const [briefOpen, setBriefOpen] = useState(false);
  const [setup, setSetup] = useState(false);
  const [savedEvents, setSavedEvents] = useState([]);
  const [libraryOpen, setLibraryOpen] = useState(false);
  const [feedTime, setFeedTime] = useState(null);
  const [now, setNow] = useState(Date.now);
  const [libraryError, setLibraryError] = useState('');
  const [account, setAccount] = useState(undefined);
  const [startFailed, setStartFailed] = useState(false);
  const [profileFailed, setProfileFailed] = useState(false);
  const [feed, setFeed] = useState(null);
  const [selectedHotspot, setSelectedHotspot] = useState(null);
  const [hoursRange, setHoursRange] = useState(48);
  const [selectedCategory, setSelectedCategory] = useState('ALL');
  const [viewMode, setViewMode] = useState('WORLD');
  const [refreshKey, setRefreshKey] = useState(0);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [inboxOpen, setInboxOpen] = useState(false);
  const [notificationPreferences, setNotificationPreferences] = useState(null);
  const [profile, setProfile] = useState(null);
  const [engineOpen, setEngineOpen] = useState(false);
  const userId = account?.userId;
  const [mapMode, setMapMode] = useState('3d');
  const [visits, setVisits] = useState({});
  const [alertSettings, setAlertSettings] = useState(0);
  const applyDefaults = useCallback(d => {
    const url = new URL(window.location.href);
    if (url.searchParams.has('map')) {
      url.searchParams.delete('map');
      window.history.replaceState(window.history.state, '', url);
    }
    setMapMode(d.map);
    setHoursRange(d.hours);
    setViewMode(d.view);
    setSelectedHotspot(null);
    setSelectedCategory('ALL');
  }, []);
  const login = useCallback(user => {
    const saved = defaults(user.userId);
    setMapMode(new URLSearchParams(window.location.search).get('map') || saved.map);
    setHoursRange(saved.hours);
    setViewMode(saved.view);
    setSelectedHotspot(null);
    setSelectedCategory('ALL');
    setVisits(previewMode ? {} : Object.fromEntries(['WORLD','RADAR'].map(view =>
      [view,previousVisit(user.userId,view,Date.now())])));
    setAccount(user);
  }, []);
  const scope = JSON.stringify([userId, viewMode]);
  const allHotspots = feed?.scope === scope ? feed.events : EMPTY_EVENTS;

  const restoreSession = useCallback(() => {
    axios.get(`${API_BASE}/api/auth/csrf`)
      .then(response => {
        axios.defaults.headers.common[response.data.headerName] = response.data.token;
        return axios.get(`${API_BASE}/api/auth/me`);
      })
      .then(response => login(response.data))
      .catch(error => {
        if (error.response?.status === 401) { setAccount(null); return; }
        // Not signed out, only unreachable. A sign-up form here would look like a lost account.
        console.error('Error restoring account session:', error);
        setStartFailed(true);
      });
  }, [login]);
  useEffect(() => { restoreSession(); }, [restoreSession]);

  const loadInbox = useCallback(async () => {
    if (!userId) return;
    try {
      const response = await axios.get(`${API_BASE}/api/notifications?userId=${encodeURIComponent(userId)}`);
      setNotifications(response.data.notifications || []);
      setUnreadCount(response.data.unreadCount || 0);
    } catch (error) {
      console.error('Error fetching notifications:', error);
    }
  }, [userId]);

  const loadNotificationPreferences = useCallback(async () => {
    if (!userId) return;
    try {
      const response = await axios.get(`${API_BASE}/api/users/${encodeURIComponent(userId)}/notification-preferences`);
      setNotificationPreferences(response.data);
    } catch (error) {
      console.error('Error fetching notification preferences:', error);
    }
  }, [userId]);

  const loadProfile = useCallback(async () => {
    if (!userId) return;
    try {
      const response = await axios.get(`${API_BASE}/api/users/${encodeURIComponent(userId)}`);
      setProfile(response.data);
      setProfileFailed(false);
    } catch (error) {
      console.error('Error fetching profile:', error);
      setProfileFailed(true);
    }
  }, [userId]);

  useEffect(() => {
    if (!userId) return;
    const controller = new AbortController();
    const loadEvents = async () => {
      const requestedAt = Date.now();
      setNow(requestedAt);
      const radar = viewMode === 'RADAR';
      const url = radar
        ? `${API_BASE}/api/radar?userId=${encodeURIComponent(userId)}&limit=250`
        : `${API_BASE}/api/events?status=ACTIVE&minArticles=1`;
      try {
        const { data } = await axios.get(url, { signal: controller.signal, timeout: 15000 });
        if (controller.signal.aborted) return;
        const events = radar
          ? data.items.map(item => eventToHotspot(item.event, item))
          : data.events.map(event => eventToHotspot(event));
        setFeedTime(data.generatedAt || null);
        setFeed({ scope, events, failed: false, requestedAt });
      } catch {
        if (controller.signal.aborted) return;
        setFeed(previous => ({
          scope, failed: true,
          events: previous?.scope === scope ? previous.events : EMPTY_EVENTS,
        }));
      }
    };
    loadEvents();
    const interval = window.setInterval(loadEvents, 60_000);
    return () => {
      controller.abort();
      window.clearInterval(interval);
    };
  }, [scope, viewMode, userId, refreshKey]);

  const loadSaved = useCallback(async () => {
    if (!userId) return;
    try {
      const response = await axios.get(`/api/users/${encodeURIComponent(userId)}/saved-events`);
      setSavedEvents(response.data);
      setLibraryError('');
    } catch { setLibraryError('Could not load saved news. Reopen your library to retry.'); }
  }, [userId]);
  useEffect(() => {
    const initial = window.setTimeout(loadSaved, 0);
    return () => window.clearTimeout(initial);
  }, [loadSaved]);
  const saveEvent = useCallback(async eventId => {
    const response = await axios.put(`/api/users/${encodeURIComponent(userId)}/saved-events/${encodeURIComponent(eventId)}`);
    setSavedEvents(response.data);
  }, [userId]);
  const archiveEvent = useCallback(async (eventId, archived) => {
    const response = await axios.patch(`/api/users/${encodeURIComponent(userId)}/saved-events/${encodeURIComponent(eventId)}`, { archived });
    setSavedEvents(response.data);
  }, [userId]);
  const removeSavedEvent = useCallback(async eventId => {
    const response = await axios.delete(`/api/users/${encodeURIComponent(userId)}/saved-events/${encodeURIComponent(eventId)}`);
    setSavedEvents(response.data);
  }, [userId]);

  useEffect(() => {
    if (!userId) return undefined;
    const initialLoad = window.setTimeout(() => {
      loadInbox();
      loadNotificationPreferences();
      loadProfile();
    }, 0);
    const interval = window.setInterval(loadInbox, 60_000);
    return () => {
      window.clearTimeout(initialLoad);
      window.clearInterval(interval);
    };
  }, [loadInbox, loadNotificationPreferences, loadProfile, userId]);

  const saveNotificationPreferences = useCallback(async preferences => {
    const {
      deliveryEnabled,
      minimumPriority,
      quietHoursEnabled,
      quietStart,
      quietEnd,
      timezone,
    } = preferences;
    const response = await axios.put(
      `${API_BASE}/api/users/${encodeURIComponent(userId)}/notification-preferences`,
      { deliveryEnabled, minimumPriority, quietHoursEnabled, quietStart, quietEnd, timezone }
    );
    setNotificationPreferences(response.data);
    return response.data;
  }, [userId]);

  const follow = useCallback(async (type, value) => {
    const response = await axios.post(`${API_BASE}/api/users/${encodeURIComponent(userId)}/follows`, { type, value });
    setProfile(response.data);
    setViewMode('RADAR');
    setRefreshKey(key => key + 1);
    await loadInbox();
  }, [loadInbox, userId]);

  const updateFollowNotificationLevel = useCallback(async (type, value, notificationLevel) => {
    const response = await axios.put(`${API_BASE}/api/users/${encodeURIComponent(userId)}/follows/notification-level`, {
      type,
      value,
      notificationLevel,
    });
    setProfile(response.data);
    return response.data;
  }, [userId]);

  const addRadarFeedback = useCallback(async (type, value, action) => {
    const response = await axios.post(`${API_BASE}/api/users/${encodeURIComponent(userId)}/radar-feedback`, { type, value, action });
    setProfile(response.data);
    if (action === 'MUTE' && viewMode === 'RADAR') setSelectedHotspot(null);
    setRefreshKey(key => key + 1);
  }, [userId, viewMode]);

  const removeRadarFeedback = useCallback(async (type, value) => {
    const response = await axios.delete(`${API_BASE}/api/users/${encodeURIComponent(userId)}/radar-feedback`, {
      params: { type, value },
    });
    setProfile(response.data);
    setRefreshKey(key => key + 1);
  }, [userId]);

  const submitQualityFeedback = useCallback(async (eventId, articleId, verdict) => {
    await axios.post(`${API_BASE}/api/event-quality/feedback`, { eventId, articleId, verdict });
  }, []);

  const openNotification = useCallback(async notification => {
    const response = await axios.post(
      `${API_BASE}/api/notifications/${notification.notificationId}/read?userId=${encodeURIComponent(userId)}`
    );
    setNotifications(response.data.notifications || []);
    setUnreadCount(response.data.unreadCount || 0);
    setInboxOpen(false);

    const visible = allHotspots.find(event => event.eventId === notification.eventId);
    if (visible) {
      setSelectedHotspot(visible);
      return;
    }
    try {
      const eventResponse = await axios.get(`${API_BASE}/api/events/${notification.eventId}`);
      setSelectedHotspot(eventToHotspot(eventResponse.data));
    } catch (error) {
      console.error('Could not open notification event:', error);
    }
  }, [allHotspots, userId]);

  const markAllRead = useCallback(async () => {
    const response = await axios.post(`${API_BASE}/api/notifications/read-all?userId=${encodeURIComponent(userId)}`);
    setNotifications(response.data.notifications || []);
    setUnreadCount(0);
  }, [userId]);

  const signOut = useCallback(async () => {
    await axios.post(`${API_BASE}/api/auth/logout`);
    const csrf = await axios.get(`${API_BASE}/api/auth/csrf`);
    axios.defaults.headers.common[csrf.data.headerName] = csrf.data.token;
    setAccount(null);
    setBriefOpen(false);
    setInboxOpen(false);
    setFeed(null);
    setNotificationPreferences(null);
    setSavedEvents([]);
    setLibraryOpen(false);
    setProfile(null);
    setNotifications([]);
    setUnreadCount(0);
  }, []);

  const completeOnboarding = useCallback(async categories => {
    const response = await axios.post(
      `${API_BASE}/api/users/${encodeURIComponent(userId)}/onboarding`,
      { categories }
    );
    setProfile(response.data);
    setSetup(false);
    if (categories.length) setViewMode('RADAR');
    setRefreshKey(key => key + 1);
    await loadInbox();
  }, [loadInbox, userId]);

  // Filter hotspots dynamically based on the slider and category
  const filteredHotspots = useMemo(() => {
    if (allHotspots.length === 0) return [];
    
    // Live uses wall-clock time; the dated preview has an explicit snapshot clock.
    const referenceTime = previewMode && feedTime ? Date.parse(feedTime) : now;
    const cutoffTime = referenceTime - (hoursRange * 60 * 60 * 1000);

    return allHotspots
      .map(hotspot => {
        // Filter articles inside the hotspot by time
        const validArticles = hotspot.articles.filter(a => a.timestamp >= cutoffTime && a.timestamp <= referenceTime);
        return { ...hotspot, articles: validArticles };
      })
      .filter(hotspot => {
        // Only keep hotspots that have at least one valid article
        if (hotspot.articles.length === 0) return false;
        // Filter by category
        if (selectedCategory !== 'ALL' && hotspot.category !== selectedCategory) return false;
        return true;
      });
  }, [allHotspots, hoursRange, selectedCategory, feedTime, now]);

  const ready = !!profile?.onboardingComplete && !setup && feed?.scope === scope && !feed.failed;
  useEffect(() => {
    if (previewMode || !ready || !userId) return;
    function remember() {
      if (document.visibilityState === 'visible') save(userId, viewMode, feed.requestedAt);
    }
    remember();
    document.addEventListener('visibilitychange', remember);
    return () => document.removeEventListener('visibilitychange', remember);
  }, [ready, userId, viewMode, feed]);

  const feedStatus = feed?.scope !== scope ? 'loading' : feed.failed ? 'failed' : 'ready';
  const empty = emptyReason({ status: feedStatus, total: allHotspots.length, radar: viewMode === 'RADAR',
    follows: profile?.follows?.length, hours: hoursRange, category: selectedCategory });

  const mapped = useMemo(() => filteredHotspots.filter(hasMapLocation), [filteredHotspots]);

  if (startFailed || (account && profile === null && profileFailed)) {
    return <main className="auth-loading-screen" role="alert"><i /><span>Could not reach NewsMap</span>
      <button type="button" onClick={() => {
        if (startFailed) { setStartFailed(false); restoreSession(); }
        else { setProfileFailed(false); loadProfile(); }
      }}>Try again</button></main>;
  }

  if (account === undefined) {
    return <main className="auth-loading-screen"><i /><span>Resolving your NewsMap</span></main>;
  }

  if (account === null) {
    return <AuthScreen apiBase={API_BASE} onAuthenticated={login} />;
  }

  if (profile === null) {
    return <main className="auth-loading-screen"><i /><span>Preparing your radar</span></main>;
  }

  if (setup || (!previewMode && !profile.onboardingComplete)) {
    return <InterestOnboarding displayName={account.displayName} onComplete={completeOnboarding}
      initialTopics={setup ? profile.follows?.filter(f => f.type === 'CATEGORY').map(f => f.value) : []}
      onCancel={setup ? () => setSetup(false) : undefined} />;
  }

  return (
    <div className="app-container">
      {previewMode && <div className="preview-banner">{feed?.failed ? 'Archive unavailable · Retrying' : feedTime ? 'Archive · ' + feedTime.slice(0,10) + ' · Not live' : 'Loading archive…'}</div>}
      <div className="app-header">
        <div className="brand-block">
          {previewMode
            ? <span className="brand-kicker"><i /> {feedTime ? 'Archive · ' + feedTime.slice(0,10) : 'Event atlas preview'}</span>
            : <FeedStatus failed={feed?.scope === scope && feed.failed} />}
          <span className="app-logo">NEWSMAP</span>
          <span className="header-scope">
            {viewMode === 'RADAR' ? 'Personal radar' : 'World desk'} · {feedStatus === 'loading' ? 'Loading…' : `${mapped.length} ${mapped.length === 1 ? 'signal' : 'signals'}`}
          </span>
        </div>
        <div className="view-switch" aria-label="Map view">
          <button className={viewMode === 'WORLD' ? 'active' : ''} onClick={() => setViewMode('WORLD')}>
            <span>01</span> World
          </button>
          <button className={viewMode === 'RADAR' ? 'active' : ''} onClick={() => setViewMode('RADAR')}>
            <span>02</span> My Radar
          </button>
        </div>
        <button className="brief-open" onClick={() => {setSelectedHotspot(null); setBriefOpen(true);}}>
          The briefing <span>{feedStatus === 'loading' ? '…' : filteredHotspots.length} ↗</span>
        </button>
        <button
          className={`notification-trigger ${inboxOpen ? 'active' : ''}`}
          onClick={() => {setAlertSettings(0); setInboxOpen(open => !open);}}
          aria-label={`${unreadCount} unread notifications`}
        >
          <span className="notification-label">Updates</span>
          <b>{unreadCount > 99 ? '99+' : unreadCount}</b>
        </button>
        <button className="account-trigger" onClick={() => { setLibraryOpen(true); loadSaved(); }}>
          <span>Saved news</span><b>{savedEvents.length}</b>
        </button>
        {previewMode && <button className="account-trigger" onClick={() => setSetup(true)}>Choose topics</button>}
        <AccountSettings key={userId} userId={userId} name={account.displayName}
          preview={previewMode} apiBase={API_BASE} signOut={signOut}
          renamed={user => {
            setAccount(user);
            setProfile(current => current && ({ ...current, displayName: user.displayName }));
          }}
          apply={applyDefaults} alerts={() => {setAlertSettings(n => n + 1); setInboxOpen(true);}} />
        {!previewMode && <button className="engine-trigger" onClick={() => setEngineOpen(open => !open)}>
          <span>Engine</span><b>Health →</b>
        </button>}
      </div>

      {briefOpen && <Brief since={visits[viewMode]} stories={filteredHotspots} empty={empty} stale={feedStatus === 'failed' && allHotspots.length > 0} hours={hoursRange} radar={viewMode === 'RADAR'}
        isMapped={hasMapLocation} onClose={() => setBriefOpen(false)}
        onPick={story => {setBriefOpen(false); setSelectedHotspot(story);}} />}
      {libraryOpen && <SavedLibrary items={savedEvents} onClose={() => setLibraryOpen(false)}
        onOpen={event => { setSelectedHotspot(eventToHotspot(event)); setLibraryOpen(false); }}
        onArchive={archiveEvent} onRemove={removeSavedEvent} />}
      {libraryOpen && libraryError && <div role="alert" className="library-load-error">{libraryError}</div>}

      <EnginePanel open={engineOpen} onClose={() => setEngineOpen(false)} />

      <NotificationPanel key={userId + String(alertSettings)} initialSettings={!!alertSettings}
        open={inboxOpen}
        notifications={notifications}
        unreadCount={unreadCount}
        preferences={notificationPreferences}
        follows={profile?.follows || []}
        radarFeedback={profile?.radarFeedback || []}
        onRemoveRadarFeedback={removeRadarFeedback}
        onOpen={openNotification}
        onMarkAllRead={markAllRead}
        onSavePreferences={saveNotificationPreferences}
        onRemoveArea={async value => {
          const response = await axios.delete(`${API_BASE}/api/users/${encodeURIComponent(userId)}/follows`, {params:{type:'AREA',value}});
          setProfile(response.data);
          setSelectedHotspot(null);
          setRefreshKey(key=>key+1);
          await loadInbox();
        }}
        onUpdateFollowLevel={updateFollowNotificationLevel}
      />

      <CategoryFilters 
        selectedCategory={selectedCategory} 
        setSelectedCategory={setSelectedCategory} 
      />

      <MapSurface key={mapMode} preferredMode={mapMode}
        hotspots={mapped}
        onSelectHotspot={setSelectedHotspot}
      />

      {!filteredHotspots.length && <p className="map-empty" role="status">{empty}</p>}

      <TimelineSlider 
        hoursRange={hoursRange} 
        setHoursRange={setHoursRange} 
      />

      <HotspotSidebar 
        hotspot={selectedHotspot} 
        onClose={() => setSelectedHotspot(null)} 
        onFollow={follow}
        onRadarFeedback={addRadarFeedback}
        onQualityFeedback={submitQualityFeedback}
        onSave={saveEvent}
        savedIds={savedEvents.map(item => item.eventId)}
      />
    </div>
  );
}

export default App;
