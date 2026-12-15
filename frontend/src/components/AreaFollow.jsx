import { useState } from 'react';
import { isPin } from '../coverage.mjs';

export default function AreaFollow({group, onFollow}) {
  const [radius, setRadius] = useState(100);
  const [message,setMessage] = useState('');
  const [busy,setBusy] = useState(false);
  if (!isPin(group)) return null;
  const value = radius+' km @ '+group.lat.toFixed(4)+','+group.lon.toFixed(4);
  return <details className="area-follow">
    <summary>Follow an area around this pin</summary>
    <p>Include mapped events near {group.location || 'this pin'} in My Radar. Country-wide stories are excluded. Pin locations can be approximate.</p>
    <div className="event-actions">
      <select aria-label="Radius" disabled={busy} value={radius} onChange={e=>{setRadius(Number(e.target.value));setMessage('');}}>
        {[25,100,250].map(k=><option key={k} value={k}>{k} km</option>)}
      </select>
      <button disabled={busy} onClick={async()=>{
        setBusy(true);
        try {await onFollow('AREA',value);setMessage('Following this area. Manage it in notification settings.');}
        catch {setMessage('Could not follow this area. Please retry.');}
        finally {setBusy(false);}
      }}>Follow area</button>
    </div>
    <span role="status">{message}</span>
  </details>;
}
