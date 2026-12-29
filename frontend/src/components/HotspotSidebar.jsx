import AreaFollow from './AreaFollow';
import { coverage } from '../coverage.mjs';
import { credit } from '../credits.mjs';
import { useState } from 'react';

const percent = value => `${Math.round((value || 0) * 100)}%`;

function cleanSource(source = '') {
  return (source || 'Unknown publisher').toLowerCase().replace(/^www\./, '');
}

function locationLabel(group) {
  const { location, locationScope, locationMethod, lat, lon } = group;
  if (locationScope === 'GLOBAL') return 'Global story · No single event location';
  if (!location || locationMethod === 'unresolved' || !Number.isFinite(lat) ||
      !Number.isFinite(lon) || (lat === 0 && lon === 0)) return 'Off the map · Location unresolved';
  const scope = locationScope === 'COUNTRY' ? 'Country only' :
    locationScope === 'CITY' ? 'City area' : 'Approximate location';
  const method = ['openrouter', 'local-model'].includes(locationMethod) ? 'AI estimate' : 'Estimated';
  return [location, scope, method].join(' · ');
}

function confidenceLabel(value = 0) {
  if (value >= 0.9) return 'High confidence';
  if (value >= 0.82) return 'Good confidence';
  return 'Review suggested';
}

function Credit({ article, excerpt = false }) {
  const { author, licence, url } = credit(article) || {};
  if (!licence) return null;
  return <p className="article-credit">
    {excerpt && <>Excerpt from <a href={article.url} target="_blank" rel="noopener noreferrer">{cleanSource(article.source)}</a> · </>}
    {author && `By ${author} · `}
    <a href={url} target="_blank" rel="license noopener noreferrer">{licence}</a>
  </p>;
}

function EventGroup({ group, stacked, onFollow, onRadarFeedback, onQualityFeedback, onSave, savedIds }) {
  const reports = [...(group.articles || [])].sort((a, b) => a.timestamp - b.timestamp);
  const notes = coverage(reports);
  const sources = [...new Set(reports.map(article => cleanSource(article.source)))];
  const latestBySource = new Map(reports.map(article => [cleanSource(article.source), article]));
  const [savedFollow, setSavedFollow] = useState('');
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState('');
  const [reviewed, setReviewed] = useState({});
  const [radarFeedback, setRadarFeedback] = useState('');
  const recentChanges = [...(group.updates || [])].reverse().slice(0, 4);

  const follow = async (type, value) => {
    await onFollow(type, value);
    setSavedFollow(`${type}:${value}`);
  };

  const tuneRadar = async (type, value, action, confirmation) => {
    try {
      await onRadarFeedback(type, value, action);
      setRadarFeedback(confirmation);
    } catch {
      setRadarFeedback('Could not update your radar. Please try again.');
    }
  };

  const review = async (articleId, verdict) => {
    await onQualityFeedback(group.eventId, articleId, verdict);
    setReviewed(current => ({ ...current, [articleId]: verdict }));
  };

  return (
    <section className="hotspot-group">
      {stacked && <h3 className="event-title">{group.eventTitle}</h3>}

      {group.radarReasons?.length > 0 && (
        <details className="radar-explanation">
          <summary>Why am I seeing this?</summary>
          <div className="radar-reasons">
            {group.radarReasons.map(reason => <span key={reason}>{reason}</span>)}
          </div>
        </details>
      )}

      <div className="event-overview">
        <div className="event-stat">
          <strong>{reports.length}</strong>
          <span>{reports.length === 1 ? 'report' : 'reports'}</span>
        </div>
        <div className="event-stat">
          <strong>{sources.length}</strong>
          <span>{sources.length === 1 ? 'source' : 'sources'}</span>
        </div>
        <div className="event-stat event-confidence">
          <strong>{Number.isFinite(group.confidence) ? percent(group.confidence) : '—'}</strong>
          <span title={confidenceLabel(group.confidence)}>Event match</span>
        </div>
      </div>

      {stacked && <p className="event-location">{locationLabel(group)}</p>}
      {recentChanges.length > 0 && (
        <>
          <div className="event-section-label change-heading">What changed?</div>
          <div className="event-changes">
            {recentChanges.map(change => (
              <div key={change.updateId}>
                <i />
                <span>
                  <strong>{change.summary}</strong>
                  <small>{new Date(change.createdAt).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}</small>
                </span>
              </div>
            ))}
          </div>
        </>
      )}

      {group.tags?.length > 0 && <>
        <div className="event-section-label">Topics</div>
        <div className="source-chips">{group.tags.map(tag => <span className="source-chip" key={tag}>{tag.replaceAll('-', ' ')}</span>)}</div>
      </>}
      {group.locationEvidence?.length > 0 && <>
        <div className="event-section-label">Location evidence</div>
        {group.locationEvidence.map((item, index) => <blockquote className="location-evidence" key={`${item.articleId}-${index}`}>
          {item.quote}
          <Credit article={reports.find(article => article.articleId === item.articleId)} excerpt />
        </blockquote>)}
      </>}
      {sources.length > 1 && <details className="publisher-review">
        <summary>Compare {sources.length} publishers</summary>
        <p>Latest headline from each outlet. {notes.some(n => n.similar)
          ? 'Similar wording is marked in the timeline.' : 'Independent reporting has not been verified.'}</p>
        {sources.map(source => {
          const article = latestBySource.get(source);
          return <a key={source} href={article.url} target="_blank" rel="noopener noreferrer">
            <small>{source} ↗</small>{article.title}
          </a>;
        })}
      </details>}
      <AreaFollow group={group} onFollow={onFollow} />
      {saveError && <p role="alert">{saveError}</p>}
      <div className="event-actions" aria-label="Follow event interests">
        <button disabled={saving || savedIds.includes(group.eventId)} onClick={async () => {
          setSaving(true); setSaveError('');
          try { await onSave(group.eventId); } catch { setSaveError('Could not save this story. Please try again.'); }
          finally { setSaving(false); }
        }}>{savedIds.includes(group.eventId) ? 'Saved to library' : saving ? 'Saving…' : 'Save story'}</button>
        <button onClick={() => follow('EVENT', group.eventId)}>
          {savedFollow === `EVENT:${group.eventId}` ? 'Following event' : 'Follow event'}
        </button>
        <button onClick={() => follow('CATEGORY', group.category)}>
          {savedFollow === `CATEGORY:${group.category}` ? `Following ${group.category}` : `+ ${group.category}`}
        </button>
        {group.locationMethod !== 'unresolved' && group.location && (group.lat !== 0 || group.lon !== 0) && <button onClick={() => follow('LOCATION', group.location)}>
          {savedFollow === `LOCATION:${group.location}` ? `Following ${group.location}` : `+ ${group.location}`}
        </button>}
      </div>

      <details className="publisher-review"><summary>Tune My Radar</summary>
      <div className="event-actions radar-tuning" aria-label="Tune My Radar">
        <button onClick={() => tuneRadar('EVENT', group.eventId, 'MUTE', 'Event muted on My Radar')}>Not interested · Mute event</button>
        <button onClick={() => tuneRadar('CATEGORY', group.category, 'LESS', `Showing less ${group.category}`)}
          title={`Rank ${group.category} events lower on My Radar`}>Show less like this</button>
        {(group.entities || []).slice(0, 3).map(entity => (
          <button key={entity} onClick={() => tuneRadar('ENTITY', entity, 'MUTE', `${entity} muted on My Radar`)}>
            Mute {entity}
          </button>
        ))}
      </div>
      </details>
      {radarFeedback && <p className="radar-tuning-status" role="status">{radarFeedback}</p>}

      <div className="event-section-label timeline-heading">Event timeline</div>
      <div className="event-timeline">
        {reports.map((article, index) => {
          const signals = article.matchSignals || {};
          const isSeed = signals.seed === 1;
          return (
            <article className="timeline-item" key={article.articleId || `${article.url}-${index}`}>
              <span className="timeline-dot" aria-hidden="true" />
              <div className="timeline-card">
                <div className="timeline-topline">
                  <span>{index === 0 ? 'EARLIEST SHOWN' : notes[index].first ? 'NEW PUBLISHER' : 'FOLLOW-UP'}</span>
                  <time dateTime={article.publishTime}>
                    {new Date(article.timestamp).toLocaleString([], {
                      month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit'
                    })}
                  </time>
                </div>
                {notes[index].similar && <p className="coverage-note">Possible reprint · Wording overlaps with {notes[index].similar}</p>}
                <h4 className="article-title">
                  <a href={article.url} target="_blank" rel="noopener noreferrer">
                    {article.title}
                  </a>
                </h4>
                <div className="article-meta">
                  <span className="article-source">{cleanSource(article.source)}</span>
                  <span>{isSeed ? 'Initial cluster report' : `${percent(article.matchScore)} event match`}</span>
                </div>
                <Credit article={article} />
                {!isSeed && (
                  <>
                    <div className="match-evidence" aria-label="Event match evidence">
                      <span>Semantic {percent(signals.semantic)}</span>
                      {signals.lexical > 0 && <span>Wording {percent(signals.lexical)}</span>}
                      {signals.entities > 0 && <span>Entities {percent(signals.entities)}</span>}
                      <span>Recency {percent(signals.time)}</span>
                    </div>
                    <div className="match-review" aria-label="Review event match">
                      <span>Same event?</span>
                      <button className={reviewed[article.articleId] === 'SAME_EVENT' ? 'active' : ''} onClick={() => review(article.articleId, 'SAME_EVENT')}>Yes</button>
                      <button className={reviewed[article.articleId] === 'WRONG_EVENT' ? 'active warn' : ''} onClick={() => review(article.articleId, 'WRONG_EVENT')}>No</button>
                    </div>
                  </>
                )}
              </div>
            </article>
          );
        })}
      </div>

      {group.eventId && <div className="event-id">Stable ID · {group.eventId}</div>}
    </section>
  );
}

function HotspotSidebarContent({ hotspot, onClose, onFollow, onRadarFeedback, onQualityFeedback, onSave, savedIds }) {
  const isOpen = !!hotspot;
  const eventGroups = hotspot?.containedHotspots || [hotspot];
  const stacked = !!hotspot?.locationStack;
  const [visibleEvents, setVisibleEvents] = useState(20);

  return (
    <aside className={`sidebar ${isOpen ? 'open' : ''}`} aria-label="Event details">
      {hotspot && (
        <>
          <div className="sidebar-header">
            <div>
              <h2 className="sidebar-title">{stacked ? hotspot.location : hotspot.eventTitle}</h2>
              <div className="sidebar-category">
                {stacked ? `${hotspot.point_count} EVENTS HERE` : hotspot.category}
              </div>
              {!stacked && (
                <div className="event-location">{locationLabel(hotspot)}</div>
              )}
            </div>
            <button className="close-btn" onClick={onClose} aria-label="Close sidebar">
              <span aria-hidden="true">×</span>
            </button>
          </div>

          <div className="sidebar-content">
            {eventGroups.slice(0, visibleEvents).map(group => (
              <EventGroup group={group} stacked={stacked} onFollow={onFollow} onRadarFeedback={onRadarFeedback} onQualityFeedback={onQualityFeedback} onSave={onSave} savedIds={savedIds} key={group.eventId || group.eventTitle} />
            ))}
            {eventGroups.length > visibleEvents && (
              <button type="button" className="account-trigger" onClick={() => setVisibleEvents(count => count + 20)}>
                Show more events ({eventGroups.length - visibleEvents} remaining)
              </button>
            )}
          </div>
        </>
      )}
    </aside>
  );
}

export default function HotspotSidebar(props) {
  const { hotspot } = props;
  return <HotspotSidebarContent key={hotspot?.eventId ?? 'closed'} {...props} />;
}
