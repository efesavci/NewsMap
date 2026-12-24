import { updated } from '../desk.mjs';
import { useEffect, useRef, useState } from 'react';
import { ArrowUpRight, X, Search } from 'lucide-react';
import './Brief.css';

const PAGE = 30;

function normalize(text) {
  return text.toLowerCase().normalize('NFD').replace(/(\p{Script=Latin})\p{M}+/gu, '$1').replace(/ı/g, 'i');
}

function matches(story, terms) {
  if (!terms.length) return true;
  const text = normalize([
    story.eventTitle, story.location, story.category,
    ...story.articles.map(article => article.source),
  ].join(' '));
  return terms.every(term => text.includes(term));
}

export default function Brief({ since, stories, onPick, onClose, radar, hours, isMapped }) {
  const [limit, setLimit] = useState(PAGE);
  const panel = useRef(null);
  const [query, setQuery] = useState('');
  const [unmapped, setUnmapped] = useState(false);
  useEffect(() => {
    const dialog = panel.current;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  const [away, setAway] = useState(false);
  const changes = updated(stories, since);
  const terms = normalize(query).split(/\s+/).filter(Boolean);
  const visible = (away ? changes : stories).filter(story =>
    (!unmapped || !isMapped(story)) && matches(story, terms));

  function resetFilters() {
    setQuery('');
    setUnmapped(false);
    setAway(false);
    setLimit(PAGE);
  }

  return <dialog ref={panel} className="brief" aria-labelledby="brief-heading"
    onCancel={onClose} onClick={e => { if (e.target === panel.current) onClose(); }}>
    <div className="brief-inner">
      <header><span>{radar ? 'MY RADAR' : 'WORLD DESK'} / {hours}H</span>
        <button aria-label="Close briefing" onClick={onClose}><X size={20}/></button></header>
      <h2 id="brief-heading">The briefing</h2>
      {since && <button className="catchup" aria-pressed={away} onClick={() => {setAway(!away); setLimit(PAGE);}}>
        While you were away · {changes.length}
        <small>Stories with new reports since {new Date(since).toLocaleString()} in this view · {away ? 'Show all' : 'Filter'}</small>
      </button>}
      <label><Search size={16}/><input type="search" aria-label="Search stories" placeholder="Search stories, places or sources"
        value={query} onChange={e => {setQuery(e.target.value); setLimit(PAGE);}}/></label>
      <div className="brief-tools"><span aria-live="polite">{visible.length > limit ? `Showing ${limit} of ${visible.length}` : `${visible.length} ${visible.length === 1 ? "story" : "stories"}`}</span>
        <button aria-pressed={unmapped} onClick={() => {setUnmapped(!unmapped); setLimit(PAGE);}}>Off the map only</button></div>
      <div className="brief-list" key={JSON.stringify([query, unmapped, away])}>
        {(query || unmapped || away) && (
          <button type="button" onClick={resetFilters}>Clear search and filters</button>
        )}
        {visible.slice(0, limit).map(s => {
          const latest = new Date(Math.max(...s.articles.map(a => a.timestamp)));
          const sources = new Set(s.articles.map(a => a.source));
          return <button key={s.eventId} onClick={() => onPick(s)}>
            <small>{isMapped(s) ? s.location : 'Off the map'} · {latest.toLocaleString([], {day:'numeric', month:'short',hour:'2-digit',minute:'2-digit'})}</small>
            <strong>{s.eventTitle}</strong>
            <span>{s.articles[0].source.replace(/^www\./,'')}{sources.size > 1 && ' + ' + (sources.size - 1)} <ArrowUpRight size={15}/></span>
          </button>;
        })}
        {visible.length > limit && <button className="more-stories" onClick={() => setLimit(n => n + PAGE)}>
          Show {Math.min(PAGE, visible.length - limit)} more stories
        </button>}
        {!visible.length && <p>{radar && !stories.length ? 'Follow a story from World to see it here.' : 'No stories match. Try a wider time window or clear your filters.'}</p>}
      </div>
    </div>
  </dialog>;
}
