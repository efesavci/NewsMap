import { useState } from 'react';
import './InterestOnboarding.css';

const INTERESTS = [
  { value: 'POLITICS', index: '01', title: 'Politics', note: 'Elections, policy and diplomacy' },
  { value: 'WAR', index: '02', title: 'Conflict', note: 'Wars, security and displacement' },
  { value: 'BUSINESS', index: '03', title: 'Business', note: 'Markets, industry and trade' },
  { value: 'TECHNOLOGY', index: '04', title: 'Technology', note: 'AI, science and digital power' },
  { value: 'HEALTH', index: '05', title: 'Health', note: 'Outbreaks, medicine and wellbeing' },
  { value: 'CRIME', index: '06', title: 'Crime', note: 'Criminal cases and investigations' },
  { value: 'ENVIRONMENT', index: '07', title: 'Environment', note: 'Climate, disasters and conservation' },
  { value: 'SPORTS', index: '08', title: 'Sports', note: 'Matches, tournaments and competitions' },
];

export default function InterestOnboarding({ displayName, onComplete, onCancel, initialTopics = [] }) {
  const [selected, setSelected] = useState(initialTopics);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  const toggle = value => setSelected(current => current.includes(value)
    ? current.filter(item => item !== value)
    : [...current, value]);

  const complete = async categories => {
    setBusy(true);
    setError('');
    try {
      await onComplete(categories);
    } catch {
      setError('Could not save your radar. Try once more.');
      setBusy(false);
    }
  };

  return (
    <main className="interest-shell">
      <header><span>NEWSMAP</span><b>MY RADAR</b></header>
      <section>
        <p className="interest-kicker"><i /> {onCancel ? 'Your topics' : `Welcome, ${displayName}`}</p>
        <h1>What do you follow?</h1>
        <p className="interest-copy">Pick topics for My Radar. You can also follow places, sources and stories from the map.</p>

        <div className="interest-grid">
          {INTERESTS.map(interest => {
            const active = selected.includes(interest.value);
            return (
              <button disabled={busy} aria-pressed={active} className={active ? 'active' : ''} onClick={() => toggle(interest.value)} key={interest.value}>
                <span aria-hidden="true">{interest.index}</span>
                <strong>{interest.title}</strong>
                <small>{interest.note}</small>
                <b aria-hidden="true">{active ? '✓' : '+'}</b>
              </button>
            );
          })}
        </div>

        <div className="interest-actions">
          {error && <div role="alert" className="interest-error">{error}</div>}
          <button className="interest-skip" disabled={busy} onClick={onCancel || (() => complete([]))}>{onCancel ? 'Cancel' : 'Skip for now'}</button>
          <button className="interest-continue" disabled={busy || (!initialTopics.length && !selected.length)} onClick={() => complete(selected)}>
            {busy ? 'Building radar…' : `${initialTopics.length ? 'Save topics' : 'Build my radar'} · ${selected.length}`} <span>→</span>
          </button>
        </div>
      </section>
    </main>
  );
}
