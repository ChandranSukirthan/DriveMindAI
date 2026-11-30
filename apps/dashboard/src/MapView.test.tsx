// @vitest-environment jsdom
import { afterEach, expect, test, vi } from 'vitest';
import { cleanup, render, waitFor } from '@testing-library/react';
import { MapView } from './MapView';

const mocks = vi.hoisted(() => ({
  markerPositions: [] as number[][],
  mapCenters: [] as number[][],
  routeData: [] as unknown[],
}));

vi.mock('maplibre-gl', () => {
  class Marker {
    setLngLat(position: number[]) { mocks.markerPositions.push(position); return this; }
    addTo() { return this; }
    remove() { return this; }
  }
  class Map {
    constructor() {}
    addControl() {}
    on(name: string, callback: () => void) { if (name === 'load') callback(); }
    addSource() {}
    addLayer() {}
    getSource() { return { setData: (data: unknown) => mocks.routeData.push(data) }; }
    easeTo(options: { center: number[] }) { mocks.mapCenters.push(options.center); }
    remove() {}
  }
  return { Map, Marker, NavigationControl: class {} };
});

afterEach(() => {
  cleanup();
  mocks.markerPositions.length = 0;
  mocks.mapCenters.length = 0;
  mocks.routeData.length = 0;
});

test('telemetry moves the vehicle marker and follow center; route changes redraw the line', async () => {
  const start: [number, number] = [79.8612, 6.9271];
  const next: [number, number] = [79.862, 6.9273];
  const route: [number, number][] = [start, next];
  const onDestination = vi.fn();
  const view = render(<MapView vehicle={start} follow route={route} onDestination={onDestination} />);
  await waitFor(() => expect(mocks.routeData.length).toBeGreaterThan(0));
  view.rerender(<MapView vehicle={next} follow route={route} onDestination={onDestination} />);
  await waitFor(() => expect(mocks.markerPositions.at(-1)).toEqual(next));
  expect(mocks.mapCenters.at(-1)).toEqual(next);
  expect(mocks.routeData.at(-1)).toMatchObject({ geometry: { coordinates: route } });
});
