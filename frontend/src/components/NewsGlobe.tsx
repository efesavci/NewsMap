import React, { useRef, useEffect, useState, useMemo, useCallback } from 'react';
import Globe from 'react-globe.gl';
import * as THREE from 'three';
import useClustering, { DETAIL_ZOOM } from '../hooks/useClustering';
import useGlobeCamera from '../hooks/useGlobeCamera';

const HOME = { lat: 25, lng: 15, altitude: 1.8 };
const motionTime = (ms: number) => window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : ms;

// --- Types ---
export interface Hotspot {
  lat: number;
  lon: number;
  point_count?: number;
  [key: string]: any;
}

interface NewsGlobeProps {
  hotspots: Hotspot[];
  onSelectHotspot: (spot: Hotspot) => void;
}

export default function NewsGlobe({ hotspots, onSelectHotspot }: NewsGlobeProps) {
  const globeEl = useRef<any>(null);

  const stage = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState<{width: number; height: number} | null>(null);

  useEffect(() => {
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      if (width && height) setSize({ width, height });
    });
    observer.observe(stage.current!);
    return () => observer.disconnect();
  }, []);

  function navigate(factor?: number) {
    const globe = globeEl.current;
    if (!globe) return;
    const target = factor
      ? { altitude: Math.min(5, Math.max(0.045, globe.pointOfView().altitude * factor)) }
      : HOME;
    globe.pointOfView(target, motionTime(factor ? 280 : 550));
  }

  // Camera Controller — debounced
  const { zoomLevel, onCameraChange, setCameraAltitude } = useGlobeCamera(1.5);

  // Clustering
  const clusteredData = useClustering(hotspots, zoomLevel);

  // Stable marker array
  const allMarkers = useMemo(() => {
    return clusteredData.map((feature: any) => {
      const [lon, lat] = feature.geometry.coordinates;
      if (feature.properties.cluster) {
        return {
          lat, lon,
          point_count: feature.properties.point_count,
          cluster_id: feature.properties.cluster_id,
          expansionZoom: feature.properties.expansion_zoom,
          isCluster: true,
        };
      }
      return { ...feature.properties, lat, lon, isCluster: false };
    });
  }, [clusteredData]);

  // Composite the far side first, then the brighter near-side borders.
  const baseGlobeMaterial = useMemo(() => {
    const material = new THREE.MeshBasicMaterial({
      color: '#162430',
      transparent: true,
      opacity: 0.12,
      side: THREE.DoubleSide,
      depthWrite: false,
    });
    material.onBeforeCompile = shader => {
      shader.fragmentShader = shader.fragmentShader.replace('#include <map_fragment>', `
        #ifdef USE_MAP
          float edge = smoothstep(0.0, 0.105, texture2D(map, vMapUv).a);
          vec3 ocean = vec3(0.009, 0.019, 0.028);
          vec3 border = vec3(0.28, 0.39, 0.43);
          diffuseColor.rgb = mix(ocean, border, edge);
          // Three flips winding in the back pass, so gl_FrontFacing
          // can be true in both passes of a transparent DoubleSide mesh.
          #ifdef FLIP_SIDED
            diffuseColor.a = mix(0.015, 0.095, edge);
          #else
            diffuseColor.a = mix(0.12, 0.54, edge);
          #endif
        #endif
      `);
    };
    return material;
  }, []);

  const handleGlobeReady = useCallback(() => {
    if (!globeEl.current) return;

    globeEl.current.pointOfView(HOME);

    const controls = globeEl.current.controls();
    controls.enableDamping = true;
    controls.dampingFactor = 0.12;
  }, []);
  const trackCamera = useCallback(() => onCameraChange(globeEl), [onCameraChange]);

  // Click handler
  const handleMarkerClick = useCallback((marker: any) => {
    if (!globeEl.current) return;
    if (marker.isCluster) {
      const expansionZoom = marker.expansionZoom ?? DETAIL_ZOOM;
      const targetAltitude = Math.max(0.045, 1.5 / Math.pow(2, expansionZoom - 2));
      setCameraAltitude(targetAltitude);
      globeEl.current.pointOfView(
        { lat: marker.lat, lng: marker.lon, altitude: targetAltitude },
        motionTime(800)
      );
    } else {
      onSelectHotspot(marker);
    }
  }, [onSelectHotspot, setCameraAltitude]);

  // Stable callbacks
  const ringLat = useCallback((d: any) => d.lat, []);
  const ringLng = useCallback((d: any) => d.lon, []);
  const ringColor = useCallback((d: any) => d.isCluster ? '#b9d98b' : d.radarScore ? '#f3c969' : '#f27d5f', []);
  const ringMaxRadius = useCallback((d: any) => d.isCluster
    ? Math.min(0.34 + Math.log2(d.point_count + 1) * 0.13, 0.82)
    : 0.58, []);
  const ringSpeed = useCallback((d: any) => d.isCluster ? 0.35 : 0.55, []);
  const ringPeriod = useCallback((d: any) => d.isCluster ? 1900 : 1600, []);
  const pointLat = useCallback((d: any) => d.lat, []);
  const pointLng = useCallback((d: any) => d.lon, []);
  const pointColor = useCallback(() => 'rgba(0, 0, 0, 0)', []);
  const pointAlt = useCallback(() => 0.01, []);
  // Transparent points provide hit targets for the animated rings.
  const pointRadius = useCallback((d: any) => d.isCluster ? 1.1 : 0.56, []);
  const pointLabel = useCallback((d: any) => d.isCluster
    ? `${d.point_count} events — select to expand`
    : d.locationStack
      ? `${d.point_count} events at ${d.location}`
      : `${d.eventTitle || d.location} — ${d.articles?.length ?? 0} reports${d.radarScore ? ` · Radar ${Math.round(d.radarScore * 100)}%` : ''}`, []);
  const htmlLat = useCallback((d: any) => d.lat, []);
  const htmlLng = useCallback((d: any) => d.lon, []);
  const htmlAltitude = useCallback(() => 0.015, []);
  const htmlElement = useCallback((d: any) => {
    const marker = document.createElement('button');
    const label = pointLabel(d);
    marker.type = 'button';
    marker.title = label;
    marker.setAttribute('aria-label', label);
    marker.dataset.expansionZoom = String(d.expansionZoom ?? '');
    marker.dataset.clusterId = String(d.cluster_id ?? '');
    marker.className = d.isCluster ? 'hotspot-target cluster-target' : 'hotspot-target event-target';
    marker.textContent = d.isCluster ? String(d.point_count) : '';
    marker.style.width = d.isCluster ? '24px' : '18px';
    marker.style.height = d.isCluster ? '24px' : '18px';
    marker.style.padding = '0';
    marker.style.border = '0';
    marker.style.cursor = 'pointer';
    marker.style.pointerEvents = 'auto';
    marker.style.transform = 'translate(-50%, -50%)';
    marker.addEventListener('click', event => {
      event.stopPropagation();
      handleMarkerClick(d);
    });
    return marker;
  }, [handleMarkerClick, pointLabel]);

  return (
    <div className="map-container globe-view">
      <div className="globe-stage" ref={stage}>
      {size && <Globe
        width={size.width}
        height={size.height}
        onZoom={trackCamera}
        ref={globeEl}
        backgroundColor="#080b0f"
        onGlobeReady={handleGlobeReady}
        globeMaterial={baseGlobeMaterial}
        globeImageUrl="/borders.png"

        showAtmosphere={true}
        atmosphereColor="#7498a6"
        atmosphereAltitude={0.1}

        ringsData={allMarkers}
        ringLat={ringLat}
        ringLng={ringLng}
        ringColor={ringColor}
        ringMaxRadius={ringMaxRadius}
        ringPropagationSpeed={ringSpeed}
        ringRepeatPeriod={ringPeriod}

        pointsData={allMarkers}
        pointLat={pointLat}
        pointLng={pointLng}
        pointColor={pointColor}
        pointAltitude={pointAlt}
        pointRadius={pointRadius}
        pointLabel={pointLabel}
        onPointClick={handleMarkerClick}

        htmlElementsData={allMarkers}
        htmlLat={htmlLat}
        htmlLng={htmlLng}
        htmlAltitude={htmlAltitude}
        htmlElement={htmlElement}
      />}
      </div>
      <div className="atlas-controls" role="group" aria-label="Globe controls">
        <button aria-label="Zoom out" onClick={() => navigate(1.7)}>−</button>
        <button className="globe-reset" onClick={() => navigate()}>Reset</button>
        <button aria-label="Zoom in" onClick={() => navigate(1 / 1.7)}>+</button>
        <a href="?map=2d">2D map</a>
      </div>
    </div>
  );
}
