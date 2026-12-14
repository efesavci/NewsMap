import { useEffect, useRef, useState } from 'react';
import { geoOrthographic, geoDistance, geoPath } from 'd3-geo';

export default function CanvasGlobe({hotspots, onSelectHotspot, onUnavailable}) {

  const drag = useRef(null);
  const [texture,setTexture] = useState(null);
  const [[lon,lat],rotate] = useState([18,24]);

  const [zoom,setZoom] = useState(1);
  useEffect(() => {
    const controller = new AbortController();
    fetch('/world-simplified.json', {signal:controller.signal})
      .then(response => response.json())
      .then(world => setTexture(world))
      .catch(() => { if (!controller.signal.aborted) onUnavailable(); });
    return () => controller.abort();
  },[onUnavailable]);
  const projection = geoOrthographic().rotate([-lon,-lat]).translate([50,50]).scale(50);
  const groups = new Map();
  for (const story of hotspots) {
    const key = story.lat + '/' + story.lon;
    if (!groups.has(key)) groups.set(key,[]);
    groups.get(key).push(story);
  }
  return <section className="sphere-stage" aria-label="Interactive world globe">
    <div className="sphere" style={{transform:'scale('+zoom+')'}}>
      <svg viewBox="0 0 100 100" aria-label="Drag to rotate" onPointerDown={e => {
        e.currentTarget.setPointerCapture(e.pointerId);
        drag.current = [e.clientX,e.clientY,lon,lat];

      }} onLostPointerCapture={() => {drag.current=null;}}
      onPointerMove={e => {
        if (!drag.current) return;
        const [x,y,a,b] = drag.current;
        const k = 145 / e.currentTarget.getBoundingClientRect().width;
        rotate([((a+(x-e.clientX)*k)%360+540)%360-180,Math.max(-90,Math.min(90,b+(e.clientY-y)*k))]);
      }}>
        {texture && <path d={geoPath(projection.precision(.06))(texture)} fill="none" stroke="#8599ab"
          strokeWidth=".095" strokeLinejoin="round" opacity=".8"/>}
      </svg>
      {Array.from(groups, ([key,stories]) => {
        const first=stories[0], coords=[first.lon,first.lat];
        if (geoDistance([lon,lat],coords)>Math.PI/2) return null;
        const [x,y]=projection(coords);
        const stacked=stories.length>1;
        return <button key={key} className={'hotspot-target '+(stacked?'cluster-target':'event-target')}
          style={{left:x+'%',top:y+'%',transform:'translate(-50%,-50%) scale('+1/zoom+')'}}
          aria-label={stacked ? stories.length+' stories · '+first.location : first.eventTitle}
          onClick={() => onSelectHotspot(stacked ? {...first,locationStack:true,containedHotspots:stories,point_count:stories.length} : first)}>
          {stacked ? stories.length : ''}
        </button>;
      })}
    </div>
    <div className="map-switch"><button aria-label="Zoom out" onClick={()=>setZoom(Math.max(1,zoom-.5))}>−</button>
      <button aria-label="Zoom in" onClick={()=>setZoom(Math.min(4,zoom+.5))}>+</button> <a href="?map=2d">2D map</a></div>
  </section>;
}
