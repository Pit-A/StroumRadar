# Decision log

## Decided (this scaffold)

| Decision | Choice | Why |
|---|---|---|
| Hosting | €0 GitHub only: Actions + Pages + `data` branch | hard budget constraint |
| Collector language | Python 3.12, standard library only | data ecosystem, zero deps, runs anywhere |
| Storage | JSONL month shards on orphan `data` branch + snapshots | GitHub's 100 MB/file limit kills a single committed `.db` within a year |
| Queryable DB | `build_db.py` rebuilds SQLite (notes' schema) on demand | full history preserved; a real DB anytime |
| API contract | static JSON snapshots, same shapes as planned `/now`, `/history`, `/series` | no server at €0; swappable later |
| Web | SvelteKit `adapter-static` + PWA manifest on GitHub Pages | small bundles, free hosting |
| Redeploy on data push | explicit `gh workflow run` + hourly `:35` fallback | pushes with `GITHUB_TOKEN` don't trigger workflows |
| Demo mode | seeded synthetic data; never pushes | test the pipeline without a token |
| ENTSO-E codes | verified 2026-12-21 against official EIC CSV + entsoe-py | see docs/data-sources.md |
| Second source | `public_lu.py` fetches data.public.lu (Creos) daily XML — no token needed | real LU data before ENTSO-E approval; both flow directions; 15-min resolution |
| Hydro subtypes | B11/B12 mapped to separate fuels (run_of_river / reservoir) | found via real data: shared slug caused overwrites |
| CI wiring | `collect.yml` runs `public_lu.py` every run (no token) + ENTSO-E once the secret exists | real LU data live before ENTSO-E approval (done 2026-12-21) |
| Trade balance | net = Σ imports − Σ exports from physical-flow series; nulls flagged (`no-*`/`stale-*`), 24 h inclusion window; ENTSO-E export directions added to config | powers the third gauge (dashboard v2) |
| Mix in snapshots | `now.json` `mix` block + generation series in 30-day snapshots | powers the mix donut (dashboard v2) |

## Open (settle before publishing numbers)

| # | Decision | Where it lives | Placeholder today |
|---|---|---|---|
| 1 | Emission factor source & values | `config/emission_factors.json` | IPCC AR5 medians |
| 2 | Vianden pumped storage treatment | `blend.py` + factors | hydro factor 24 |
| 3 | Exports netting in the blend | `blend.py` | gross imports only |
| 4 | Scheduled vs actual flows | `config/entsoe.json` | physical flows (A11) |
| 5 | Missing/late data policy | `collect.py` lookback + flags | 48 h re-poll, upsert, `partial` flags |
| 6 | CO₂ thresholds (clean/moderate/dirty) | `config/thresholds.json` | 100 / 300 gCO2eq/kWh |
| 7 | Price bands (percentile window) | `config/thresholds.json` | p33/p67 trailing, fallback 60/120 |
| 8 | Map vs dashboard | `web/` | dashboard only — a commune choropleth would imply spatial variation that doesn't exist; a LU-vs-neighbours comparison would be honest |
| 9 | Backfill depth | workflow dispatch | none yet |
| 10 | Validation target vs electricityMap open data | `docs/methodology.md` §6 | not started |
| 11 | Source preference where ENTSO-E and data.public.lu overlap (LU generation/flows) | config + workflows | last writer wins per timestamp today; recommend data.public.lu authoritative for LU |
| 12 | Where Creos publishes Vianden pumped storage (B10) | docs/data-sources.md | not in the daily generation file checked 2026-12-21 |
| 13 | FR border flows on data.public.lu | `public_lu.py` | not present in resources checked 2026-12-21 (DE/BE only) |
| 14 | ~~Wire `public_lu.py` into the hourly Actions workflow~~ — done 2026-12-21 | `.github/workflows/collect.yml` | runs hourly; ENTSO-E step skips gracefully until `ENTSOE_TOKEN` secret exists |
| 15 | ~~Country map~~ — done 2026-12-22: NL area + FR/BE/NL price zones added; Natural Earth 50m boundaries (~33 KB) committed; rendered as SVG choropleth via **d3-geo** instead of MapLibre (smaller bundle, no tile server, offline-capable; MapLibre remains an option for pan/zoom later) | config + web | live; NL has no direct LU interconnection — map is a price/CO₂ comparison only; LU-blended vs neighbors-production-mix caveat shown in the UI |

## Revisit triggers

- Need push notifications / sub-hourly freshness / live API → VPS escape hatch
  (docs/architecture.md).
- Repo goes private → watch the 2,000 Actions min/month free quota.
- Data outgrows SQLite analytics → DuckDB reads the same shards/SQL.
