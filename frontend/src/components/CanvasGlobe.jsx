import { useEffect, useRef, useState } from 'react';
import { geoOrthographic, geoDistance } from 'd3-geo';

// Inverse orthographic projection of the same equirectangular artwork as WebGL.
function paint(canvas, texture, lon, lat, size) {
  canvas.width = canvas.height = size;
  const ctx = canvas.getContext('2d');
  const output = ctx.createImageData(size, size);
  const tilt = lat * Math.PI / 180;
  const c = Math.cos(tilt), s = Math.sin(tilt);
  for (let row = 0; row < size; row++) {
    const y = 1 - (row + .5) * 2 / size;
    for (let col = 0; col < size; col++) {
      const x = (col + .5) * 2 / size - 1;
      const depth = 1 - x*x - y*y;
      if (depth < 0) continue;
      const z = Math.sqrt(depth);
      const u = (1.5 + lon/360 + Math.atan2(x, z*c-y*s)/(2*Math.PI)) % 1;
      const v = .5 - Math.asin(Math.min(1, Math.max(-1, y*c+z*s)))/Math.PI;
      const index = Math.floor(u*texture.width) + Math.min(texture.height-1, Math.floor(v*texture.height))*texture.width;
      const edge = Math.min(1,texture.data[index*4+3]/70);
      const light = 14 + 14*z - 6*x + 5*y + 38*(1-z)**4;
      const offset = (row*size+col)*4;
      output.data[offset] = light + edge*93;
      output.data[offset+1] = light*1.22 + edge*105;
      output.data[offset+2] = light*1.45 + edge*120;
      output.data[offset+3] = 255;
    }
  }
  ctx.putImageData(output,0,0);
}

export default function CanvasGlobe({hotspots, onSelectHotspot, onUnavailable}) {
  const canvas = useRef(null);
  const drag = useRef(null);
  const [texture,setTexture] = useState(null);
  const [[lon,lat],rotate] = useState([18,24]);
  const [moving,setMoving] = useState(false);
  const [zoom,setZoom] = useState(1);
  useEffect(() => {
    const img = new Image();
    img.onload = () => {
      const source = document.createElement('canvas');
      source.width = 2048;
      source.height = 1024;
      const ctx = source.getContext('2d');
      ctx.drawImage(img,0,0,2048,1024);
      setTexture(ctx.getImageData(0,0,2048,1024));
    };
    img.onerror = onUnavailable;
    img.src = '/borders.png';
    return () => { img.onload = img.onerror = null; };
  },[onUnavailable]);
  useEffect(() => {
    if (!texture) return;
    const frame = requestAnimationFrame(() => paint(canvas.current,texture,lon,lat,moving ? 360 : 1000));
    return () => cancelAnimationFrame(frame);
  },[texture,lon,lat,moving]);
  const projection = geoOrthographic().rotate([-lon,-lat]).translate([50,50]).scale(50);
  const groups = new Map();
  for (const story of hotspots) {
    const key = story.lat + '/' + story.lon;
    if (!groups.has(key)) groups.set(key,[]);
    groups.get(key).push(story);
  }
  return <section className="sphere-stage" aria-label="Interactive world globe">
    <div className="sphere" style={{transform:'scale('+zoom+')'}}>
      <canvas ref={canvas} aria-label="Drag to rotate" onPointerDown={e => {
        e.currentTarget.setPointerCapture(e.pointerId);
        drag.current = [e.clientX,e.clientY,lon,lat];
        setMoving(true);
      }} onLostPointerCapture={() => {drag.current=null;setMoving(false);}}
      onPointerMove={e => {
        if (!drag.current) return;
        const [x,y,a,b] = drag.current;
        const k = 145 / e.currentTarget.getBoundingClientRect().width;
        rotate([((a+(x-e.clientX)*k)%360+540)%360-180,Math.max(-90,Math.min(90,b+(e.clientY-y)*k))]);
      }}/>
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
