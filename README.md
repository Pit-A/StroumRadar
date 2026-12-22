# StroumRadar

Real-time view of how clean and how cheap Luxembourg's electricity is.
Independent project — not affiliated with Creos, StroumMonitor, the NZZ or electricityMap.

Full background, methodology discussion and roadmap: [docs/PROJECT-NOTES.md](docs/PROJECT-NOTES.md).

**Status: live with real data.** The pipeline runs hourly on GitHub (Creos
open data + ENTSO-E); dashboard v3 is deployed: NZZ-style gauges (CO₂ /
wholesale price / trade balance), LU mix donut, 48 h charts, and a 5-country
comparison map (CO₂ / price toggle). See [docs/decisions.md](docs/decisions.md)
for open methodology decisions.

## The €0 architecture

Everything runs on GitHub — no server, no bill:

```
ENTSO-E / SMARD (free APIs)
        │  hourly cron — GitHub Actions (token in Actions secrets)
        ▼
collector (scripts/collector, Python stdlib)
        │  upserts measurements, computes blend + CO₂ + verdict
        ▼
`data` branch ── history/<slug>/<YYYY-MM>.jsonl    full history, append-only shards
                └─ snapshots/now.json · history-48h.json · series/<slug>.json
        │  push → collect.yml dispatches a redeploy
        ▼
deploy-pages.yml: SvelteKit static build + snapshots → GitHub Pages
        ▼
PWA at https://<user>.github.io/<repo>/ — the app fetches /data/*.json
```

Locally, anytime: `scripts/build_db.py` turns a data-branch checkout into a
queryable SQLite database with the full history — see [docs/queries.md](docs/queries.md).

Design rationale: [docs/architecture.md](docs/architecture.md) ·
Open decisions: [docs/decisions.md](docs/decisions.md).

## Quickstart (local, no token needed)

```bash
# 1. demo collection into a throwaway store (synthetic data!)
python scripts/collector/collect.py --store ./store --demo --lookback-hours 72

# 2. build a queryable SQLite DB from it
python scripts/build_db.py --store ./store --out ./stroumradar.db

# 3. web app (needs Node.js 20+)
cd web && npm install && npm run dev
```

Real Luxembourg data without any token (Creos open data, daily files):
`python scripts/collector/public_lu.py --store ./store --days 2` — see
[docs/data-sources.md](docs/data-sources.md).

`./store` and `*.db` are gitignored. **Never point `--demo` at a real
data-branch checkout** — demo data is synthetic (demo runs in Actions never push).

## Setup on GitHub (one time)

1. Create a **public** repo and push `main`. (Public = unlimited free Actions
   minutes; private repos get 2,000 min/month.)
2. Get a free ENTSO-E token: https://transparency.entsoe.eu → register →
   My Account → Account settings → Web API security token.
3. Repo → Settings → Secrets and variables → Actions → add secret
   `ENTSOE_TOKEN`.
4. Repo → Settings → Pages → Source: **GitHub Actions**.
5. Actions → "Collect data" → Run workflow. Optionally run once with
   `demo=true` first to watch the pipeline work (it never pushes). The first
   real run creates the `data` branch; each data push redeploys the site.
6. Later runs are automatic: collector hourly at `:07` UTC, deploy fallback at `:35`.
   Each run collects data.public.lu (no token needed) and ENTSO-E once the
   `ENTSOE_TOKEN` secret exists — until then the ENTSO-E step is skipped and
   the site shows real LU generation/flows data with price still empty.

Backfill history: Actions → "Collect data" → Run workflow with `start` / `end`
(e.g. `2024-01-01` / `2024-02-01`). ENTSO-E coverage starts ~2015 for some
datasets — see [docs/data-sources.md](docs/data-sources.md).

## Repo layout

```
├── .github/workflows/     collect.yml (hourly collector) · deploy-pages.yml (site)
├── config/                EIC area codes, emission factors, thresholds (PLACEHOLDERS)
├── docs/                  methodology · data sources · API contract · decisions · queries
├── scripts/
│   ├── collector/         collect.py · public_lu.py · entsoe.py · blend.py · store.py · demo.py
│   └── build_db.py        data branch → SQLite (full history)
├── web/                   SvelteKit static PWA (adapter-static)
└── docs/PROJECT-NOTES.md  original project notes & roadmap
```

The `data` branch (created by the first collector run) holds all measurements
and snapshots; `main` holds code only.

## Gotchas

- Pushes made with `GITHUB_TOKEN` don't trigger other workflows — collect.yml
  dispatches the redeploy explicitly; deploy-pages.yml also has an hourly fallback.
- GitHub disables scheduled workflows on public repos after 60 days of inactivity.
- Scheduled runs can be delayed by minutes — "real-time" means "recent estimate".
- No push notifications at €0 (needs a backend); best-hours hints are in-app.
- A single committed SQLite file would hit GitHub's 100 MB file limit within a
  year — hence JSONL shards + build_db.py. Yearly DB snapshots can be attached
  to GitHub Releases (2 GB per asset) if wanted.
- Thresholds and emission factors in `config/` are **placeholders** — settle
  docs/decisions.md before publishing numbers.

## Docs

- [architecture.md](docs/architecture.md) — the €0 design, branch strategy, security, escape hatch
- [data-sources.md](docs/data-sources.md) — ENTSO-E queries, verified codes, other sources
- [methodology.md](docs/methodology.md) — blend math, emission factors, thresholds, uncertainty
- [api-contract.md](docs/api-contract.md) — now.json / history-48h.json / series schemas
- [queries.md](docs/queries.md) — SQLite + DuckDB example queries
- [decisions.md](docs/decisions.md) — decision log (decided vs open)
- [PROJECT-NOTES.md](docs/PROJECT-NOTES.md) — original project notes & roadmap
