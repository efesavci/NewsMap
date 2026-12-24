import { PureComponent, lazy, Suspense, useLayoutEffect, useRef, useState } from 'react';
import './MapSurface.css';

const NewsGlobe = lazy(() => import('./NewsGlobe'));
const CanvasGlobe = lazy(() => import('./CanvasGlobe'));

function FlatMap({ hotspots, onSelectHotspot }) {
  const [zoom, setZoom] = useState(1);
  const viewport = useRef(null);
  const center = useRef([0.5, 0.5]);

  function changeZoom(next) {
    const view = viewport.current;
    center.current = [
      (view.scrollLeft + view.clientWidth / 2) / view.scrollWidth,
      (view.scrollTop + view.clientHeight / 2) / view.scrollHeight,
    ];
    setZoom(next);
  }

  useLayoutEffect(() => {
    const view = viewport.current;
    view.scrollLeft = center.current[0] * view.scrollWidth - view.clientWidth / 2;
    view.scrollTop = center.current[1] * view.scrollHeight - view.clientHeight / 2;
  }, [zoom]);

  const groups = new Map();
  for (const story of hotspots) {
    const key = story.lat + '/' + story.lon;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(story);
  }
  return <section className="flat-atlas" aria-label="World map">
    <div className="atlas-window" ref={viewport} tabIndex={0} role="region" aria-label="Scroll to explore the map">
    <div className="atlas-sheet" style={{'--zoom': zoom}}>
      <img src="/borders.png" alt="World borders" />
      {Array.from(groups, ([key, stories]) => {
        const first = stories[0];
        const stacked = stories.length > 1;
        return <button key={key} style={{left: (first.lon+180)/3.6+'%', top:(90-first.lat)/1.8+'%'}}
          aria-label={stacked ? stories.length+' stories · '+first.location : first.eventTitle}
          onClick={() => onSelectHotspot(stacked ? {...first, locationStack:true, containedHotspots:stories, point_count:stories.length} : first)}>
          {stacked ? stories.length : ''}
        </button>;
      })}
    </div>
    </div>
    <div className="atlas-controls" role="group" aria-label="Map controls">
      <button aria-label="Zoom out" disabled={zoom === 1} onClick={() => changeZoom(zoom / 2)}>−</button>
      <button aria-label="Reset map" disabled={zoom === 1} onClick={() => changeZoom(1)}>
        <span aria-live="polite">{zoom}×</span>
      </button>
      <button aria-label="Zoom in" disabled={zoom === 8} onClick={() => changeZoom(zoom * 2)}>+</button>
      <a href="?map=3d">Try globe</a>
    </div>
  </section>;
}

export default class MapSurface extends PureComponent {
  mode = this.props.preferredMode;
  state = {flat: this.mode === '2d', canvas: this.mode === 'canvas'};
  useFlat = () => this.setState({flat:true});
  static getDerivedStateFromError() { return {flat:true}; }
  render() {
    if (this.state.flat) return <FlatMap {...this.props} />;
    return <Suspense fallback={
      <div className="map-progress" role="status">
        Loading globe…
        <button onClick={this.useFlat}>Use flat map</button>
      </div>
    }>
      {this.state.canvas ? <CanvasGlobe {...this.props} onUnavailable={this.useFlat}/> : <NewsGlobe {...this.props} />}
    </Suspense>;
  }
}
