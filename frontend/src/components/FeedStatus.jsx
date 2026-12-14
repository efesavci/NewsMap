import { useEffect, useState } from 'react';
import axios from 'axios';

export default function FeedStatus({ failed }) {
  const [health, setHealth] = useState(null);
  useEffect(() => {
    const controller = new AbortController();
    const check = async () => {
      try {
        const { data } = await axios.get('/api/health/feed', {
          signal: controller.signal, timeout: 10000,
        });
        if (!controller.signal.aborted) setHealth(data);
      } catch {
        if (!controller.signal.aborted) setHealth({});
      }
    };
    check();
    const interval = window.setInterval(check, 60000);
    return () => {
      controller.abort();
      window.clearInterval(interval);
    };
  }, []);

  let label = 'Checking feed…';
  if (failed) label = 'Feed unavailable';
  else if (health?.state === 'WAITING') label = 'Awaiting first check';
  else if (health?.state === 'OK') label = health.ageMinutes ? `Checked ${health.ageMinutes}m ago` : 'Just checked';
  else if (health?.state === 'STALE') label = 'Refresh delayed';
  else if (health?.state === 'OVERDUE') label = 'Feed overdue';
  else if (health) label = 'Status unavailable';

  return <span className="brand-kicker" role="status"
    title={health?.lastCheck ? `Last successful check · ${new Date(health.lastCheck).toLocaleString()}` : undefined}>
    <i style={{ background: !failed && health?.state === 'OK' ? '#88d6aa' : '#e5b775' }} /> {label}
  </span>;
}
