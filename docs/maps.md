# Sri Lankan map data and navigation

## Sources and licenses

- Road graph: [Geofabrik Sri Lanka OpenStreetMap PBF](https://download.geofabrik.de/asia/sri-lanka.html), cropped locally to the Colombo bounding box. OpenStreetMap data is © OpenStreetMap contributors and licensed under the [Open Database License](https://www.openstreetmap.org/copyright). Retain attribution and check ODbL obligations for derived databases.
- Development tiles: [OpenStreetMap Standard tile service](https://operations.osmfoundation.org/policies/tiles/). The dashboard shows visible attribution. This public service is intended only for modest development use here; provide a suitable tile service for production, observe the tile policy and do not bulk download or prefetch.
- Offline place names: the fixed mock list in `backend/app/services/navigation.py` (Colombo Fort, Galle Face Green, Kandy, Galle, Negombo). These are sample coordinates entered for testing, not a downloaded geocoding dataset or live place service.
- Offline routes: synthetic straight lines from the mock router. These are **not road routes** and carry `road_validated=false`.
- Road routes: a self-hosted [OSRM backend](https://github.com/Project-OSRM/osrm-backend) using the cropped OSM graph. OSRM returns GeoJSON route geometry, distance and duration via its [route API](https://project-osrm.org/docs/v5.5.1/api/). No public OSRM demo endpoint is used.

## Local setup

Install Docker and [osmium-tool](https://osmcode.org/osmium-tool/), then run from the repository root:

```powershell
./scripts/prepare-osrm.ps1
$env:ROUTING_PROVIDER = 'osrm'
docker compose --profile osrm up --build
```

The preparation script downloads Geofabrik's Sri Lanka PBF to `maps/osrm`,
extracts a default Colombo box (`79.78,6.85,80.02,7.05`) and runs OSRM
extract, partition and customize. OSRM's car profile and
`--driving-side-index=on` determine left-hand traffic from OSM way tags and
coordinates. The API marks routes `traffic_side=left` for Sri Lanka. Verify
local OSM mapping, one-way restrictions and routes before using research
results. The extracted graph covers only the selected bounding box; choose
destinations inside it or prepare a larger extract.

The optional Compose service listens at `localhost:5000`. A backend running
outside Compose should use `OSRM_URL=http://localhost:5000`; inside Compose it
uses `http://osrm:5000`. For offline map tiles, set `VITE_TILE_URL` to a local
tile endpoint and provide its attribution using `VITE_TILE_ATTRIBUTION`.
The script and Compose image use OSRM `v26.7.3-debian`; keep them on the same
version if updating.

## Limits

The map uses WGS84 `[longitude, latitude]` geometry. The mock vehicle follows
route geometry using distance interpolation; GPS position is simulated, not a
map-matched sensor fix. Remaining time scales OSRM's original duration by
remaining route distance, so it is an estimate rather than live traffic ETA.
The mock geocoder is intentionally small; implement another `Geocoder`
provider to use a local gazetteer. The default public tiles require a network
connection even when mock routing and geocoding run offline.
