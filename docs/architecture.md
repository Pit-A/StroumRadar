# Architecture — the €0 GitHub design

## Principles

- Total cost: 0 €. No server, no paid API, no app store.
- The ENTSO-E token exists only inside the collector (GitHub Actions secret).
- The web app never calls external APIs; it reads static JSON snapshots.
- Full history is kept from day one; a queryable SQLite DB can be rebuilt anytime.

## Components

| Component | What it does | Where |
|---|---|---|
| Collector | polls ENTSO-E, upserts shards, computes blend/CO₂/verdict, writes snapshots | GitHub Actions cron (`collect.yml`), Python stdlib |
| Data branch | full history as JSONL shards + derived snapshots | orphan branch `data` in this repo |
| Site builder | SvelteKit static build, copies snapshots into `static/data` | `deploy-pages.yml` |
| Hosting | static PWA | GitHub Pages |
| Local DB | `build_db.py` → `stroumradar.db` | your machine, on demand |

## Data flow

1. cron `:07` UTC → `collect.yml` (ubuntu runner)
2. clone the `data` branch (or create it as an orphan branch on first run)
3. `python scripts/collector/collect.py --store store [--lookback-hours 48]`
   - ENTSO-E queries in 7-day chunks, 1 s pause, retries on HTTP 429/5xx
   - upsert raw measurements by (series, ts) — late/revised data overwrites
   - recompute `co2_intensity` series for the last 7 days (idempotent)
   - write snapshots (`now.json`, `history-48h.json`, `series/*.json` rolling 30 d)
4. commit + push `data` (skipped if no changes; demo mode never pushes)
5. dispatch `deploy-pages.yml` — pushes with `GITHUB_TOKEN` do **not** trigger
   other workflows (GitHub security rule), so this is explicit
6. `deploy-pages.yml`: checkout `main` + `data`, copy snapshots into
   `web/static/data`, `npm run build` with `BASE_PATH`, upload Pages artifact, deploy
7. Fallbacks: `deploy-pages.yml` also runs hourly at `:35` and on every push to `main`

## Branch strategy

- `main`: code, config, docs, workflows, placeholder snapshots.
- `data`: orphan branch, bot commits only (`data <timestamp>`). History shards
  are append-only month files; upserts rewrite only the affected months.

## Storage format

- `history/<slug>/<YYYY-MM>.jsonl` — one `{"ts","v","f"?}` object per line, sorted by ts.
- slug = `metric__entity__fuel__direction`, `-` = not applicable; `>` in
  directions is sanitised to `-to-` (illegal in Windows filenames).
- Units derive from the metric (`UNIT_BY_METRIC` in `scripts/collector/store.py`).
- `snapshots/` = exactly what the web app serves (contract: [api-contract.md](api-contract.md)).

## Security

- ENTSO-E token: Actions secret `ENTSOE_TOKEN`, env var only inside the collector
  step. Never in the repo, never in the data branch, never in the web app.
- `GITHUB_TOKEN`: `contents: write` for the data push; `pages: write` +
  `id-token: write` only in `deploy-pages.yml`.
- Demo mode refuses to push (guard in `collect.yml` + warning in `collect.py`).

## Failure modes

- ENTSO-E down/late: collector warns per query and keeps old data; snapshots
  expose `data_age_minutes`. The site keeps working (it is static).
- Actions delayed: cron is best-effort; hourly fallback deploy at `:35`.
- Repo inactive 60 days: GitHub disables schedules — re-enable in the Actions tab.
- Data branch lost: history is rebuildable from ENTSO-E backfill (`--start/--end`).

## Deviations from [PROJECT-NOTES.md](PROJECT-NOTES.md) (and why)

- §5 "SQLite store" → JSONL shards on a git branch + `build_db.py` on demand.
  Reason: GitHub blocks repo files > 100 MB; the notes' own sizing (~1 GB/yr)
  would break within a year. The SQLite schema is preserved exactly in `build_db.py`.
- §5 "API: /now, /history, /series" → static JSON snapshots with the same
  contract ([api-contract.md](api-contract.md)). Reason: no server at €0. Swappable later.
- §7 "static files" vs live API contradiction → resolved: static site + snapshots
  copied at build time.
- §9 repo layout → adds `web/`, `config/`, `.github/`; `data/` is now the `data` branch.

## Escape hatch (later, not now)

If you ever need sub-hourly freshness, push notifications or a live query API:
a ~€4–5/month VPS running collector + SQLite + tiny API + the same static
frontend. The web app only changes `web/src/lib/api.js`. DuckDB can replace
SQLite for analytics if the DB ever outgrows it.
