export function isPin(e) {
  return Number.isFinite(e.lat) && Number.isFinite(e.lon) && Math.abs(e.lat)<=90 && Math.abs(e.lon)<=180 &&
    (e.lat !== 0 || e.lon !== 0) && e.locationMethod !== 'unresolved' &&
    !['COUNTRY','GLOBAL'].includes(e.locationScope);
}

export function inArea(e, value) {
  const match = /^(25|100|250) km @ (-?\d{1,2}\.\d{4}),(-?\d{1,3}\.\d{4})$/.exec(value);
  if (!match || !isPin(e)) return false;
  const [radius,lat,lon] = match.slice(1).map(Number);
  if (!isPin({lat,lon})) return false;
  const rad = Math.PI/180;
  const h = Math.sin((e.lat-lat)*rad/2)**2 + Math.cos(lat*rad)*Math.cos(e.lat*rad)*Math.sin((e.lon-lon)*rad/2)**2;
  return 12742*Math.asin(Math.sqrt(Math.min(1,h))) <= radius;
}

function shingles(text) {
  const words = (text || '').toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
  if (words.length < 35) return new Set();
  return new Set(words.slice(0,-4).map((_,i)=>words.slice(i,i+5).join(' ')));
}

// Compare published wording only. Attribution, ownership and independence are unknown.
export function coverage(reports) {
  const seen = new Set(), prior = [];
  return reports.map(article => {
    const source = (article.source || '').toLowerCase().replace(/^www\./,'');
    const words = shingles(article.excerpt);
    const first = !seen.has(source);
    seen.add(source);
    let similar;
    if (source && words.size >= 25) {
      similar = prior.find(p => p.source !== source &&
        [...words].filter(w=>p.words.has(w)).length >= 0.8*Math.min(words.size,p.words.size));
      prior.push({source,words});
    }
    return {first,similar:similar?.source};
  });
}
