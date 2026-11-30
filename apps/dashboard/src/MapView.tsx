import { useEffect, useRef, useState } from 'react';
import * as maplibregl from 'maplibre-gl';
import type { GeoJSONSource, Map as MapLibreMap, LngLatLike, Marker } from 'maplibre-gl';
import 'maplibre-gl/dist/maplibre-gl.css';

export type Coordinate = [number, number];
const colombo: Coordinate = [79.8612, 6.9271];
const numberOr = (value: string | undefined, fallback: number) => value && Number.isFinite(Number(value)) ? Number(value) : fallback;
const center: Coordinate = [numberOr(import.meta.env.VITE_MAP_CENTER_LON, colombo[0]), numberOr(import.meta.env.VITE_MAP_CENTER_LAT, colombo[1])];
const zoom = numberOr(import.meta.env.VITE_MAP_ZOOM, 12);
const tileUrl = import.meta.env.VITE_TILE_URL || 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
const attribution = import.meta.env.VITE_TILE_ATTRIBUTION || '© OpenStreetMap contributors';

type Props = {
  vehicle?: Coordinate;
  destination?: Coordinate;
  route?: Coordinate[];
  follow: boolean;
  onDestination: (coordinate: Coordinate) => void;
};

export function MapView({ vehicle, destination, route, follow, onDestination }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const vehicleMarker = useRef<Marker | null>(null);
  const destinationMarker = useRef<Marker | null>(null);
  const destinationCallback = useRef(onDestination);
  const [ready, setReady] = useState(false);
  destinationCallback.current = onDestination;

  useEffect(() => {
    if (!container.current) return;
    const map = new maplibregl.Map({
      container: container.current,
      center, zoom,
      style: {
        version: 8,
        sources: { osm: { type: 'raster', tiles: [tileUrl], tileSize: 256, attribution } },
        layers: [{ id: 'osm', type: 'raster', source: 'osm' }],
      },
    });
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl(), 'top-right');
    map.on('click', event => destinationCallback.current([event.lngLat.lng, event.lngLat.lat]));
    map.on('load', () => {
      map.addSource('route', { type: 'geojson', data: { type: 'Feature', properties: {},
        geometry: { type: 'LineString', coordinates: [] } } });
      map.addLayer({ id: 'route-line', type: 'line', source: 'route',
        paint: { 'line-color': '#f05b36', 'line-width': 5 } });
      setReady(true);
    });
    return () => {
      vehicleMarker.current?.remove();
      destinationMarker.current?.remove();
      vehicleMarker.current = null;
      destinationMarker.current = null;
      map.remove();
      mapRef.current = null;
      setReady(false);
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (!vehicle) { vehicleMarker.current?.remove(); vehicleMarker.current = null; return; }
    if (!vehicleMarker.current) {
      const dot = document.createElement('div');
      dot.className = 'vehicle-marker';
      dot.title = 'Simulated vehicle';
      vehicleMarker.current = new maplibregl.Marker({ element: dot }).setLngLat(vehicle as LngLatLike).addTo(map);
    } else vehicleMarker.current.setLngLat(vehicle as LngLatLike);
    if (follow) map.easeTo({ center: vehicle, duration: 450 });
  }, [vehicle?.[0], vehicle?.[1], follow]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    destinationMarker.current?.remove();
    destinationMarker.current = destination
      ? new maplibregl.Marker({ color: '#f05b36' }).setLngLat(destination).addTo(map)
      : null;
  }, [destination?.[0], destination?.[1]]);

  useEffect(() => {
    if (!ready) return;
    const source = mapRef.current?.getSource('route') as GeoJSONSource | undefined;
    source?.setData({ type: 'Feature', properties: {},
      geometry: { type: 'LineString', coordinates: route ?? [] } });
  }, [route, ready]);

  return <div className="map" ref={container} aria-label="Map of Sri Lanka; click to select destination" />;
}
