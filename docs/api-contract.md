# API contract (static JSON)

The web app reads only these files, served from `/data/` on the site (copied
from the `data` branch at build time). The same contract later maps 1:1 to a
real HTTP API (`/now`, `/history`, `/series/{id}`) — only `web/src/lib/api.js`
would change.

All timestamps ISO 8601 UTC (`...Z`). Units: price EUR/MWh, generation/flow MW,
co2_intensity gCO2eq/kWh.

## `GET /data/now.json` — current verdict

```json
{
  "price": { "ts": "2026-12-21T19:00:00Z", "value": 111.55, "unit": "EUR/MWh" },
  "co2_intensity": {
    "ts": "2026-12-21T19:00:00Z", "value": 258.1, "unit": "gCO2eq/kWh", "flags": []
  },
  "verdict": { "cleanliness": "moderate", "price_level": "moderate" },
  "thresholds": {
    "co2_clean_max": 100, "co2_moderate_max": 300,
    "price_basis": "fallback absolute bands (insufficient price history)",
    "price_cheap_max": 60, "price_expensive_min": 120
  },
  "best_hours": [{ "ts": "2026-12-22T03:00:00Z", "price_eur_mwh": 41.2 }],
  "data_age_minutes": 60,
  "generated_at": "2026-12-21T20:00:00Z",
  "demo": false
}
```

- `cleanliness`: `clean | moderate | dirty | unknown`
- `price_level`: `cheap | moderate | expensive | unknown`
- `flags`: `partial`, `no-domestic-data`, `no-<SRC>-data`, `no-flow-data`
- `placeholder: true` = committed default before the first collector run
- `demo: true` = synthetic data (demo runs never push, so never on the public site)
- `price` / `co2_intensity` may be `null` when no data exists yet

### Dashboard v2 fields: `mix` and `trade` in now.json

```json
"mix": {
  "ts": "2026-12-22T12:15:00Z",
  "total_mw": 115.0,
  "sources": [{ "fuel": "biomass", "mw": 35.2, "share": 30.6 }]
},
"trade": {
  "ts": "2026-12-22T13:45:00Z",
  "imports_mw": 572.3, "exports_mw": 0.0, "net_mw": 572.3,
  "flags": ["stale-export-data"]
}
```

- `mix`: latest LU **domestic** generation by fuel (MW + share of the domestic total). Imports not included. `null` when no generation data exists.
- `trade`: physical flows summed per direction; `net_mw` = imports − exports. Nulls are **unknown, not zero**: `no-import-data` / `no-export-data` (no series at all), `stale-*-data` (newest point >1 h old — values up to 24 h old are still included but flagged). Creos publishes export points sparsely, so `stale-export-data` alongside exports ≈ 0 is common.
- Generation series also get rolling 30-day snapshots: `series/generation__LU__<fuel>__-.json`.

### Dashboard v3 field: `countries` in now.json

```json
"countries": {
  "LU": { "price_eur_mwh": 198.7, "price_ts": "...", "co2_g_co2eq_kwh": 257.4, "co2_ts": "..." },
  "DE": { "...": "..." }, "FR": {}, "BE": {}, "NL": {}
}
```

- One entry per map country (LU, DE, FR, BE, NL): latest wholesale price of its
  bidding zone + latest CO₂ intensity. LU/DE share the DE-LU zone price.
  LU CO₂ = blended consumption mix; neighbors = domestic generation mix
  (related but not identical metrics — see methodology.md). Missing values are
  absent from the entry (UI shows "—"); `co2_flags` carried when present.
- Map boundaries: Natural Earth 50m, filtered to the 5 countries, committed at
  `web/src/lib/countries.json` (public domain, ~33 KB); rendered as an SVG
  choropleth via d3-geo — no tile server, works offline.

## `GET /data/history-48h.json` — dashboard charts

```json
{
  "generated_at": "2026-12-21T20:00:00Z",
  "demo": false,
  "series": {
    "day_ahead_price__DE-LU__-__-": { "unit": "EUR/MWh", "points": [{ "ts": "...", "v": 85.2 }] },
    "co2_intensity__LU__-__-": { "unit": "gCO2eq/kWh", "points": [{ "ts": "...", "v": 210.5 }] }
  }
}
```

Series included: `day_ahead_price__DE-LU__-__-` and all `co2_intensity__*`.

## `GET /data/series/<slug>.json` — rolling 30 days per series

```json
{
  "slug": "co2_intensity__LU__-__-",
  "metric": "co2_intensity",
  "unit": "gCO2eq/kWh",
  "generated_at": "2026-12-21T20:00:00Z",
  "points": [{ "ts": "...", "v": 210.5, "f": "partial" }]
}
```

Generated for slugs starting with `day_ahead_price`, `co2_intensity`, `flow`.
Full history is **not** served here — it lives in the `history/` shards on the
`data` branch and in `build_db.py` output ([queries.md](queries.md)).

## Series slugs

`<metric>__<entity>__<fuel>__<direction>`, `-` = not applicable; `>` in
directions is sanitised to `-to-` in slugs/filenames.

Examples: `day_ahead_price__DE-LU__-__-` · `generation__LU__wind__-` ·
`flow__LU__-__DE-to-LU` · `co2_intensity__LU__-__-`

## Freshness & errors

- Freshness = `generated_at` of the last collector run (hourly schedule).
- Before the first run: placeholder files (HTTP 200, `placeholder: true`).
- The app handles missing fields gracefully (nulls render as "—").
