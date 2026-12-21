# Querying the data

## Build a SQLite DB (full history) from a data-branch checkout

```bash
git clone --branch data <repo-url> store
python scripts/build_db.py --store store --out stroumradar.db
```

Schema = [PROJECT-NOTES.md](PROJECT-NOTES.md) §6 (`series` + `measurements`
`WITHOUT ROWID`) + a `meta` table + an index on `measurements(ts_utc)`.
Then query with `sqlite3`, DB Browser for SQLite, DuckDB, Python, …

```sql
-- latest DE-LU price
SELECT m.ts_utc, m.value FROM measurements m
JOIN series s ON m.series_id = s.series_id
WHERE s.metric = 'day_ahead_price' ORDER BY m.ts_utc DESC LIMIT 1;

-- LU blended intensity, last 48 h
SELECT m.ts_utc, m.value FROM measurements m
JOIN series s ON m.series_id = s.series_id
WHERE s.metric = 'co2_intensity' AND s.entity = 'LU'
  AND m.ts_utc > datetime('now', '-48 hours') ORDER BY m.ts_utc;

-- negative-price hours per month
SELECT substr(m.ts_utc, 1, 7) AS month, COUNT(*) FROM measurements m
JOIN series s ON m.series_id = s.series_id
WHERE s.metric = 'day_ahead_price' AND m.value < 0 GROUP BY month;

-- cleanest hour of day (average LU intensity by hour of day)
SELECT substr(m.ts_utc, 12, 2) AS hour, ROUND(AVG(m.value), 1) AS avg_g
FROM measurements m JOIN series s ON m.series_id = s.series_id
WHERE s.metric = 'co2_intensity' AND s.entity = 'LU'
GROUP BY hour ORDER BY avg_g;

-- LU wind generation vs imports, one day
SELECT s.metric, s.entity, s.fuel, s.direction, m.ts_utc, m.value
FROM measurements m JOIN series s ON m.series_id = s.series_id
WHERE m.ts_utc LIKE '2026-12-01%' AND s.entity = 'LU' ORDER BY m.ts_utc;
```

## DuckDB directly over the shards (no DB build needed)

DuckDB reads JSONL natively (json extension auto-installs):

```sql
SELECT ts, v FROM read_json_auto(
  'store/history/day_ahead_price__DE-LU__-__-/*.jsonl',
  format = 'newline_delimited'
)
WHERE ts > '2026-01-01' ORDER BY ts;
```

## Python

```python
import sqlite3
conn = sqlite3.connect('stroumradar.db')
rows = conn.execute(
    "SELECT m.ts_utc, m.value FROM measurements m "
    "JOIN series s ON m.series_id = s.series_id "
    "WHERE s.metric='co2_intensity' AND s.entity='LU' ORDER BY m.ts_utc DESC LIMIT 24"
).fetchall()
```
