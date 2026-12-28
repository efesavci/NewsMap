import { useEffect, useState } from 'react';
import { feedLabel, watchFeed } from '../feedStatus.mjs';
import axios from 'axios';

export default function FeedStatus({ failed }) {
  const [health, setHealth] = useState(null);
  useEffect(() => {
    const check = async (signal) => {
      try {
        const { data } = await axios.get('/api/health/feed', {
          signal, timeout: 10000,
        });
        if (!signal.aborted) setHealth(data);
      } catch {
        if (!signal.aborted) setHealth({});
      }
    };
    return watchFeed(document, window, check);
  }, []);

  const label = feedLabel(health, failed);

  return <span className="brand-kicker" role="status"
    title={health?.lastCheck ? `Last successful check · ${new Date(health.lastCheck).toLocaleString()}` : undefined}>
    <i style={{ background: !failed && health?.state === 'OK' ? '#88d6aa' : '#e5b775' }} /> {label}
  </span>;
}
