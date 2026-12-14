import { Component, lazy, Suspense } from 'react';
import './MapSurface.css';

const Globe = lazy(() => import('./NewsGlobe'));

function FlatMap({ hotspots, onSelectHotspot }) {
  const groups = new Map();
  for (const story of hotspots) {
    const key = story.lat + '/' + story.lon;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(story);
  }
  return <section className="flat-atlas" aria-label="World map">
    <div>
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
    <a href="?map=3d">2D map · Try globe</a>
  </section>;
}

export default class MapSurface extends Component {
  state = {flat: new URLSearchParams(location.search).get('map') === '2d'};
  static getDerivedStateFromError() { return {flat:true}; }
  render() {
    if (this.state.flat) return <FlatMap {...this.props} />;
    return <Suspense fallback={<div className="map-progress">Loading globe…</div>}>
      <Globe {...this.props} onUnavailable={() => this.setState({flat:true})}/>
    </Suspense>;
  }
}
