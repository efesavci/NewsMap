export function feedLabel(health, failed) {
  if (failed) return 'Feed unavailable';
  if (!health) return 'Checking feed…';
  if (health.state === 'WAITING') return 'Awaiting first check';
  const minutes = health.ageMinutes;
  const valid = Number.isInteger(minutes) && minutes >= 0;
  const age = minutes < 60 ? minutes + 'm' : minutes < 1440
    ? Math.floor(minutes / 60) + 'h' : Math.floor(minutes / 1440) + 'd';
  if (health.state === 'OK' && valid) return minutes ? 'Checked ' + age + ' ago' : 'Just checked';
  if (['STALE', 'OVERDUE'].includes(health.state))
    return valid ? 'Delayed · checked ' + age + ' ago' : 'Refresh delayed';
  return 'Status unavailable';
}

export function watchFeed(doc, clock, check) {
  let timer, controller;
  function refresh() {
    clock.clearInterval(timer);
    controller?.abort();
    if (doc.hidden) return;
    controller = new AbortController();
    const { signal } = controller;
    check(signal);
    timer = clock.setInterval(() => check(signal), 60000);
  }
  doc.addEventListener('visibilitychange', refresh);
  refresh();
  return () => {
    doc.removeEventListener('visibilitychange', refresh);
    clock.clearInterval(timer);
    controller?.abort();
  };
}
