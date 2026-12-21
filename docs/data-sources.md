# Data sources

## ENTSO-E Transparency Platform (primary, free)

- Register: https://transparency.entsoe.eu → create account → My Account →
  Account settings → "Web API security token" (free, instant).
- Base URL: `https://web-api.tp.entsoe.eu/api?securityToken=...&documentType=...&periodStart=yyyyMMddHHmm&periodEnd=yyyyMMddHHmm` (UTC).
- The collector (`scripts/collector/entsoe.py`) implements this with the Python
  standard library only.

### Verified query shapes

Verified 2026-12-21 against entsoe-py (EnergieID/entsoe-py, which mirrors the
official Web API guide) and the official EIC code CSV.

| Data | documentType | domains | notes |
|---|---|---|---|
| DE-LU day-ahead price | `A44` | `in_Domain`=`out_Domain`=`10Y1001A1001A82H` | EUR/MWh, hourly |
| Actual generation per type | `A75` + `processType=A16` | `in_Domain=<control area>` | MW per psrType |
| Physical cross-border flow | `A11` | `in_Domain=<destination>`, `out_Domain=<origin>` | MW |

### Area codes (`config/areas.json`)

| Area | EIC |
|---|---|
| DE-LU bidding zone | `10Y1001A1001A82H` |
| LU control area (Creos) | `10YLU-CEGEDEL-NQ` |
| DE | `10Y1001A1001A83F` |
| FR | `10YFR-RTE------C` |
| BE | `10YBE----------2` |

### psrType → fuel (`config/psr_types.json`)

Verified list. Highlights: `B04` fossil gas, `B05` hard coal, `B02` lignite,
`B10` hydro **pumped storage** (Vianden!), `B14` nuclear, `B16` solar,
`B18` wind offshore, `B19` wind onshore, `B01` biomass, `B17` waste.

### Practical notes

- Long ranges are chunked (`config/entsoe.json`: `chunk_days=7`) — the API
  limits period length per request.
- 1 s pause between calls; retries with backoff on HTTP 429/5xx.
- "No matching data" answers are normal (e.g. future hours) — treated as empty, not errors.
- Fair use: our polling rate (hourly, ~10 calls) is far below ENTSO-E limits.
- Data arrives late: 15-min data can lag 15 min to hours → the collector
  re-polls a 48 h lookback window and upserts by timestamp.
- Historical coverage varies by dataset (some from ~2015). Backfill via
  workflow_dispatch `start`/`end`.
- Re-verify codes anytime: official EIC CSV
  https://eepublicdownloads.entsoe.eu/eic-codes-csv/Y_eiccodes.csv and the Web API guide
  https://transparency.entsoe.eu/content/static_content/Static%20content/web%20api/Guide.html

## data.public.lu — Creos open data (second source, implemented, no token)

Verified 2026-12-21 against the live API and by downloading real files.
Fetcher: `scripts/collector/public_lu.py` (reuses `entsoe.parse_timeseries` —
the files share the IEC/ENTSO-E tag names; only the root element differs).

| Dataset (slug) | Content | Format | Cadence |
|---|---|---|---|
| `electricity-in-luxembourg-actual-generation-per-production-type` | LU actual generation per production type (GL_MarketDocument, type A75 / process A16, area `10YLU-CEGEDEL-NQ`) | XML, **15-min resolution**, one file per local day | daily, ~08:50 UTC for the previous local day |
| `electricity-in-luxembourg-cross-border-physical-flows` | physical flows per border **and direction** (DE⇄LU, BE⇄LU — imports and exports) | XML per direction per day | daily, same schedule |
| `electricity-in-luxembourg-cross-border-physical-flows-2022-2025` | archive, for backfill | XML | static |

- **No token**: open udata API (`https://data.public.lu/api/1/datasets/<slug>/`) + direct download URLs.
- Usage: `python scripts/collector/public_lu.py --store PATH [--days 2]` — fetches files published within the last N days, upserts, recomputes derived series + snapshots. Idempotent.
- Observed 2026-12-21: fuels present B01/B04/B11/B12/B16/B17/B19 (**no B10 Vianden** in that day's file); flow resources for DE and BE borders only (no FR that day); some export directions sparse (1 point on some days).
- Caveats: daily cadence, not live (`data_age_minutes` ≈ a day is normal); Vianden (B10) location TBD; overlap with ENTSO-E LU series → source-preference rule is an open decision (see decisions.md).

## Other sources (roadmap, not yet wired)

- **SMARD** (Bundesnetzagentur) — free, no token; cross-check DE/LU generation.
- **Leneda developer API** (leneda.eu) — needs an API key, but serves metering-point/market-party data; not needed for this project. Creos's open datasets live on data.public.lu (above).
- **electricityMap** — paid API; use only their free historical open dataset
  (GitHub) to validate our CO₂ numbers (see [methodology.md](methodology.md) §6).
- **EPEX SPOT** API is commercial — don't use; ENTSO-E carries the same DE-LU prices.

**Total data budget: 0 €.**
