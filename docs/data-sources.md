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

## Other sources (roadmap, not yet wired)

- **SMARD** (Bundesnetzagentur) — free, no token; cross-check DE/LU generation.
- **Leneda** (Creos) / data.public.lu — Luxembourg open data, domestic production.
- **electricityMap** — paid API; use only their free historical open dataset
  (GitHub) to validate our CO₂ numbers (see [methodology.md](methodology.md) §6).
- **EPEX SPOT** API is commercial — don't use; ENTSO-E carries the same DE-LU prices.

**Total data budget: 0 €.**
