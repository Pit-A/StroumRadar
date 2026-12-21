# StroumRadar — Project Notes

*Real-time view of how clean and how cheap Luxembourg's electricity is.*

This document collects the full project discussion: inspiration, methodology, data sources, architecture, and roadmap. Drop it into your repo (e.g. as `docs/PROJECT-NOTES.md`).

---

## 1. Origin & inspiration

The NZZ runs an interactive Stromtracker for Germany: a live map showing the generation mix, CO₂ intensity, day-ahead wholesale price, and a colour-coded "how dirty is your power right now" verdict for households ([NZZ Stromtracker](https://www.nzz.ch/visuals/stromtracker-strommix-deutschland-live-ld.10011948), [NZZ price map](https://www.nzz.ch/visuals/warum-ist-strom-in-deutschland-so-teuer-alle-zahlen-ld.1683901)).

**How the NZZ does it (three layers):**

1. **Data ingestion** — polls public APIs continuously: mainly the ENTSO-E Transparency Platform (day-ahead prices, per-country generation by fuel, imports/exports in 15–60 min resolution) plus SMARD (Bundesnetzagentur).
2. **Derived metrics** — converts the mix to CO₂ intensity (g CO₂/kWh) using emission factors per source, then applies editorial thresholds. The NZZ's "very clean" boundary follows EU green-investment (taxonomy) rules; the price scale is based on the historical distribution of day-ahead prices in Germany's neighbouring countries.
3. **Visualisation** — interactive map/tracker (JS, Leaflet/D3-style) with per-region prices and a live cleanliness indicator.

**Why nothing like it exists in Luxembourg:** tiny newsroom data teams; Luxembourg's story (imports dominate) is less dramatic than Germany's energiewende; fragmented multilingual audience; and the data holder (Creos/ILR) isn't a communicator while the media lack the data. The gap is real and fillable by an independent project.

---

## 2. Core principle: price ≠ mix

> The DE-LU **bidding zone** sets the **price**, not the **mix**. ENTSO-E does *not* assume Luxembourg's electricity is German — it publishes separate data for the Creos (LU) control area.

Facts to keep straight:

- Luxembourg consumes ~6.5 TWh/yr but produces only ~1.8 TWh on its own territory; it imports ~75% of its power, mainly from Germany (~2.6 TWh), France (~1.2 TWh) and Belgium (~0.9 TWh).
- Luxembourg's domestic mix is clean: wind, solar, hydro, biomass, no coal or nuclear. Germany still burns coal and gas.
- **Vianden pumped-storage plant (~1.1 GW)** makes Luxembourg a net *exporter* at some hours.
- The electricity a Luxembourger actually consumes is a **flow-weighted blend**: domestic generation + imports, each import mixed with the exporting country's hourly generation mix.

So neither "Luxembourg = Germany's mix" nor "Luxembourg = its domestic mix" is correct. The blend is.

---

## 3. How hard is real-time "cleanliness"?

- **Tier 1 (hours of work):** use electricityMap's API for Luxembourg's CO₂ intensity. Dependent on their methodology; their API is **paid** after trial.
- **Tier 2 (a weekend project):** poll ENTSO-E yourself. Blended intensity = domestic mix + imports weighted by each source country's hourly mix. Honest to ±20–30%, updates hourly/quarter-hourly. **This is the chosen target.**
- **Tier 3 (research-grade):** full flow tracing with re-export loops, actual vs scheduled flows, uncertainty bands. What NZZ-level rigor would require.

Data delay reality: 15-min data typically arrives 15 minutes to a few hours late; actual physical flows arrive later than schedules. "Real-time" always means "recent estimate".

---

## 4. Data sources & costs

| Source | What it gives | Granularity | Cost |
|---|---|---|---|
| ENTSO-E Transparency Platform | DE-LU day-ahead price, per-country generation by fuel, cross-border flows, LU (Creos) control-area data | 15–60 min | **Free** (registration token) |
| SMARD (Bundesnetzagentur) | Backup / cross-check for LU and DE generation | 15 min | **Free**, no token |
| Leneda (Creos) / data.public.lu / data.europa.eu | Luxembourg national energy data, domestic production | 15 min | **Free** (open data) |
| electricityMap | Cross-check for CO₂ intensity (methodology reference; their historical open dataset on GitHub is free) | 15–30 min | API **paid** — don't depend on it |
| Government fuel / heating-oil prices | Luxembourg price angle | daily | **Free** |

Notes:

- EPEX SPOT's own API is commercial; use ENTSO-E's price endpoint instead (same DE-LU data, free).
- ENTSO-E fair-use limits (~400 calls/day on some endpoints) are irrelevant at this project's polling rate.
- **Total data budget: 0 €.**

---

## 5. Architecture: the token lives only in the collector

The app never calls external APIs.

```mermaid
flowchart LR
  A["ENTSO-E / SMARD / Leneda (free APIs)"] -->|hourly, token here only| B["Collector job"]
  B --> C["SQLite store + full history"]
  C --> D["Blend calculator: price + CO2 intensity"]
  D --> E["API: /now, /history, /series"]
  E --> F["SvelteKit PWA + MapLibre"]
```

- **Collector** (one small scheduled job): holds the ENTSO-E token, pulls new data every hour or quarter-hour, appends to the local store. Only place a token is ever needed.
- **App/dashboard**: reads exclusively from the local store. No tokens, no rate limits, keeps working if ENTSO-E is down.
- **Historize from day one**: every poll is kept; ENTSO-E also allows querying past periods, so backfill several years of history in batch calls on day one. Enables offline re-runs with improved methodology, historical charts, "cleanest hour of day" statistics, negative-price alerts.

---

## 6. Storage: SQLite

**Sizing reality:** ~200 quantities (price, per-fuel generation for LU/DE/FR/BE, 6 cross-border flows, intensity) at hourly resolution ≈ 1.8 M rows/year; at 15 min ≈ 7 M rows/year. **Under 1 GB per year.** No "tons of TB", no over-engineering.

A single SQLite database, measurement-table layout:

```sql
-- dimension: what is measured
CREATE TABLE series (
  series_id INTEGER PRIMARY KEY,
  metric TEXT,        -- 'day_ahead_price','generation','flow','co2_intensity'
  entity TEXT,        -- 'DE-LU','LU','FR','BE'
  fuel TEXT,          -- 'solar','wind','gas',... NULL for price/flow
  direction TEXT,     -- for flows: 'DE>LU' etc. NULL otherwise
  unit TEXT          -- 'EUR/MWh','MW','gCO2eq/kWh'
);
CREATE UNIQUE INDEX idx_series ON series(metric, entity, fuel, direction);

-- facts: time-series values
CREATE TABLE measurements (
  series_id INTEGER NOT NULL REFERENCES series,
  ts_utc TEXT NOT NULL,          -- ISO 8601, UTC
  value REAL,
  PRIMARY KEY (series_id, ts_utc)
) WITHOUT ROWID;
```

Why it wins:

- Composite PK → "price for last 48 h" or "LU wind 2026" in milliseconds, no index tuning.
- `WITHOUT ROWID` + REAL values → compact (a few hundred MB/year).
- Zero ops: one file, back up by copying, embeds anywhere (Python script to server).
- Adding a metric = one row in `series`, no migrations.

Add a small `meta` table (fetch timestamp, source, gap flags). Publish a read-only snapshot of the `.db` to the app, or export recent data as compact JSON for the frontend. If it ever outgrows SQLite: **DuckDB** reads the same SQL and is superb for analytics (years away).

---

## 7. Frontend

**Recommendation: SvelteKit + MapLibre GL JS + PWA manifest, with Capacitor as the native escape hatch.**

- **SvelteKit**: small bundles (fast on phones), simple state model for a "one number, one colour, one map" dashboard, renders to static files → nearly-free hosting.
- **MapLibre GL JS** (open-source, free): the map layer; Luxembourg communes as a GeoJSON overlay, colour-coded.
- **PWA**: installable on phone home screens, offline-capable, push notifications, one codebase, no app-store bureaucracy. Covers ~95% of "app" needs.
- **Capacitor**: wrap the same app for true native distribution later if ever needed.
- Charts: **uPlot** (buttery time-series zooming) or **Chart.js**. Styling: Tailwind or plain CSS.

**Decide the API contract before UI code:** `GET /now` (current verdict), `GET /history?hours=48`, `GET /series/{id}`. Keeps frontend and backend decoupled; a server or static exports can be swapped in without touching the UI.

---

## 8. Features & roadmap (Tier 2, four weeks)

Deliverables:

- Live CO₂ intensity of Luxembourg's blended electricity (g CO₂/kWh)
- Live day-ahead / intraday wholesale price (€/MWh)
- Traffic-light verdict: clean/dirty, cheap/expensive (thresholds documented, NZZ-style editorial rationale)
- "Best hours" hints: when to run the washing machine or charge the EV (Smarty smart meters + dynamic tariffs make this increasingly useful)

Week-by-week:

1. **Week 1** — ENTSO-E fetcher (price + LU generation + import flows), SQLite store, backfill.
2. **Week 2** — blend calculator, emission factors, CO₂ intensity, thresholds.
3. **Week 3** — traffic-light verdict + "best hours" logic, API/CLI output.
4. **Week 4** — web front end (MapLibre over Luxembourg communes), deploy.

---

## 9. Repo layout

```
StroumRadar/
├── README.md
├── docs/       # methodology, emission factors, threshold rationale
├── scripts/    # fetchers (ENTSO-E, Leneda), blending/flow-tracing, price logic
└── data/       # SQLite store + cached snapshots (gitignored)
```

## 10. Status

- [ ] ENTSO-E API key obtained (free at transparency.entsoe.eu)
- [ ] First price data pulled (DE-LU day-ahead)
- [ ] First LU control-area generation data pulled
- [ ] Backfill of historical data
- [ ] Blend calculation prototype (Tier 2)
- [ ] CO₂ intensity, live
- [ ] Traffic-light verdict + best-hours hints
- [ ] Web dashboard (SvelteKit + MapLibre PWA)

---

## 11. Naming & positioning

**StroumRadar** — Luxembourgish for "electricity radar": implies seeing what's coming at you in real time. Short, works as a domain (`stroumradar.lu`), parallel to Creos' StroumMonitor without copying it. Alternatives discussed: Mäi Stroum (consumer feel), StroumWieder ("electricity weather" forecast metaphor), Propper Stroum (clean power).

Practical tips: check `stroumradar.lu` / `.eu` availability early; keep logo/typography visually distinct from StroumMonitor so people don't assume it's a Creos product.

Independent project. Not affiliated with Creos, StroumMonitor, the NZZ, or electricityMap.