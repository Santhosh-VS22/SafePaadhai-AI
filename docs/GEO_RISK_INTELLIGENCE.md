# SafePaadhai AI — Geographical Risk Intelligence

*Graph → real map → risk detail → route comparison. Built on top of the
existing V3 system; nothing was rebuilt or removed.*

## The workflow (what judges should try)

1. **Open the network graph** (top dashboard) — 17 Chennai zones, node
   colour/size = explainable flood-risk score.
2. **Click a node, e.g. Velachery** — the page smooth-scrolls to the
   **Geographical Risk Intelligence** map and the map flies (`flyTo`,
   zoom ≈13.5) to Velachery's real latitude/longitude
   (12.981, 80.218), with a pulsing highlight marker.
3. **View risk details** in the sidebar: coordinates, score, category,
   water depth now → 60 min, top risk factors, recent reports (from the
   database in full-stack mode), precautions, last-updated time, data
   source label, historical trend sparkline, and nearby locations with
   risk scores (clickable — the map flies there too).
4. **Select a destination / compare routes** — *Compare routes* (or Find
   safe route) shows the recommended lowest-risk corridor vs the
   shortest-distance alternative: distance, estimated time, max/avg
   risk, high-risk zones on each route, warnings, OSRM real-road
   alternatives, route lines drawn on the geo map, the exact road route
   with turn-by-turn steps, and **Open in Google Maps** following the
   safe waypoints.
5. **Explore the map** — floating search with suggestions, 📍 My
   location (browser permission), zoom/pan/fullscreen/scale controls,
   layer selector (Streets OSM / Dark CARTO / Light CARTO / Satellite
   Esri), dark/light theme toggle, risk filters, heatmap toggle,
   risk-zone circles toggle, and marker clustering.

## How it is built

| Layer | Implementation |
|---|---|
| Map rendering | **MapLibre GL JS 4.7.1** (CDN) with raster basemaps: OpenStreetMap, CARTO dark/light, Esri World Imagery. Real interactive map — not a static image. |
| Risk markers | MapLibre GeoJSON source with clustering (`cluster: true`); unclustered points coloured by category; heatmap layer weighted by `risk_score`; translucent risk-zone circles. |
| Categories | Same thresholds as the existing engine (`app/risk_engine.risk_level`): **CRITICAL ≥75 red, HIGH 55–74.9 orange, MODERATE 35–54.9 yellow, LOW <35 green**. |
| Graph → map | One funnel, `selectLocation(id)`: graph node, marker, search result and nearby button all set the selected zone, update the persona/detail panels, scroll to the map and `flyTo` the zone's real coordinates. |
| Backend | New `app/geo.py` + endpoints in `app/server.py` (see `docs/API.md`): locations, location detail, nearby (haversine), GeoJSON risk zones, history, route comparison, live-data status. Validation, rate limiting and structured errors follow existing patterns. |
| Routing | Existing risk-weighted Dijkstra (`app/routing.safest_route`) vs new distance-only `shortest_route` for honest comparison; OSRM (`router.project-osrm.org`) for real road geometry, turn-by-turn steps and alternatives; Google Maps directions URL carries the safe waypoints. |
| Standalone build | `index.html` / `OPEN-THIS-APP.html` run the identical map UI from inline demo data (no backend), with deterministic demo history and local route comparison. |
| Failure handling | If MapLibre/tiles fail to load, a clickable location list fallback appears with the reason. If geo APIs fail in full-stack mode, the panel falls back to segment data and says so. If OSRM fails, the Google Maps waypoint link still works. Loading skeletons/status text throughout. |

## Data sources and honesty

- **Coordinates** are approximate area centroids for the 17 demo zones
  (`app/data.py`) — real places, demo precision.
- **Risk/sensor values are simulated** in this build and labelled
  `demo (simulated sensors, approximate zone centroids)` in every API
  payload (`data_source`) and in the UI. They are never presented as
  live information.
- **History**: if sensor readings exist in SQLite
  (`sensor_readings`, via `POST /api/sensors/ingest`), the trend is
  built from them (risk derived transparently as depth/45 cm × 100,
  source + timestamps shown; simulated sources stay labelled demo).
  With no readings, a deterministic **demo** series ending at the
  current score is returned with `source: "demo"`, `is_demo: true`.
- **Live-data integration** (`GET /api/live-data`) reports each source
  honestly: rainfall, weather, waterlogging sensors, citizen reports,
  authority reports. Weather can be enabled with
  `SAFEPAADHAI_WEATHER_ENDPOINT` + `SAFEPAADHAI_WEATHER_API_KEY`
  (same env-var pattern as the optional LLM); any feed failure falls
  back to labelled demo status. Citizen reports are real rows in the
  local database — still demo-deployment data, not a city-wide feed.
- **Routes are never claimed completely safe.** Every comparison
  carries a disclaimer: the recommendation is the lowest-risk option
  computable from available data; follow official IMD/municipal
  advisories. ETAs are labelled estimates (corridor distance ÷
  28 km/h, or OSRM road duration when available).

## APIs added

```
GET /api/locations
GET /api/locations/{id}
GET /api/nearby?lat=&lng=&radius_km=
GET /api/risk-zones            (GeoJSON FeatureCollection + counts)
GET /api/history?zone={id}&hours=24
GET /api/routes/compare?from=&to=
GET /api/live-data
```
All scenario parameters (`rainfall_mm_hr`, `tide_m`, `blockage_delta`)
work on the geo endpoints exactly as on `/api/segments`. Full table in
`docs/API.md`; machine-readable spec at `/api/openapi.json`.

## Testing

`tests/test_geo_api.py` (14 tests) covers: locations/coords/category/
source labels, detail factors+reports+precautions, nearby sorting and
radius, nearby/history/compare validation errors, haversine sanity,
GeoJSON shape/counts, demo-history labelling + determinism,
DB-readings history, route comparison (safest ≤ shortest peak risk,
disclaimer, Google Maps URL), live-data demo labelling, weather-feed
failure fallback, and OpenAPI coverage. Frontend JS is syntax-checked
with `node --check`; endpoints are curl-verified against a locally
running server. Actual results: `docs/TESTING_REPORT.md`.
