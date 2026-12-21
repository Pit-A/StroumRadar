#!/usr/bin/env python3
"""Build a queryable SQLite database from a data-branch checkout.

Usage:
  python scripts/build_db.py --store PATH [--out stroumradar.db]

Reads every history/<slug>/<YYYY-MM>.jsonl shard and produces a database with
the schema from docs/PROJECT-NOTES.md section 6 (series + measurements) plus a
meta table and a timestamp index. Query it with sqlite3, DB Browser for SQLite,
DuckDB, Python, ... — examples in docs/queries.md.
"""

import argparse
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "collector"))
import store as store_mod

SCHEMA = """
CREATE TABLE IF NOT EXISTS series (
  series_id INTEGER PRIMARY KEY,
  metric TEXT,
  entity TEXT,
  fuel TEXT,
  direction TEXT,
  unit TEXT
);
-- SQLite treats NULLs as distinct in UNIQUE indexes, so the index wraps the
-- nullable columns in ifnull() to make (metric, entity, fuel, direction) unique.
CREATE UNIQUE INDEX IF NOT EXISTS idx_series
  ON series(metric, entity, ifnull(fuel, ''), ifnull(direction, ''));
CREATE TABLE IF NOT EXISTS measurements (
  series_id INTEGER NOT NULL REFERENCES series,
  ts_utc TEXT NOT NULL,
  value REAL,
  PRIMARY KEY (series_id, ts_utc)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS idx_measurements_ts ON measurements(ts_utc);
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);
"""


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--store", required=True, type=Path,
                    help="checkout of the data branch")
    ap.add_argument("--out", type=Path, default=Path("stroumradar.db"))
    args = ap.parse_args()

    slugs = store_mod.list_slugs(args.store)
    if not slugs:
        sys.exit(f"no history shards found in {args.store} — run the collector first")

    if args.out.exists():
        args.out.unlink()
    conn = sqlite3.connect(args.out)
    conn.executescript(SCHEMA)

    total = 0
    per_metric = {}
    for slug in slugs:
        parts = store_mod.slug_parts(slug)
        unit = store_mod.UNIT_BY_METRIC.get(parts["metric"])
        conn.execute(
            "INSERT OR IGNORE INTO series(metric, entity, fuel, direction, unit)"
            " VALUES (?,?,?,?,?)",
            (parts["metric"], parts["entity"], parts["fuel"], parts["direction"], unit),
        )
        row = conn.execute(
            "SELECT series_id FROM series WHERE metric = ?"
            " AND ifnull(entity, '') = ifnull(?, '')"
            " AND ifnull(fuel, '') = ifnull(?, '')"
            " AND ifnull(direction, '') = ifnull(?, '')",
            (parts["metric"], parts["entity"], parts["fuel"], parts["direction"]),
        ).fetchone()
        series_id = row[0]
        rows = [
            (series_id, store_mod.fmt_ts(ts), v)
            for ts, v, _ in store_mod.load_series(args.store, slug)
        ]
        conn.executemany(
            "INSERT OR REPLACE INTO measurements(series_id, ts_utc, value) VALUES (?,?,?)",
            rows,
        )
        total += len(rows)
        per_metric[parts["metric"]] = per_metric.get(parts["metric"], 0) + len(rows)

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    for key, value in (
        ("built_at", now),
        ("source_store", str(args.store)),
        ("series_count", str(len(slugs))),
        ("measurement_count", str(total)),
    ):
        conn.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (key, value))
    conn.commit()

    size_mb = args.out.stat().st_size / 1e6
    print(f"built {args.out} ({size_mb:.1f} MB)")
    print(f"series: {len(slugs)}, measurements: {total}")
    for metric, count in sorted(per_metric.items()):
        print(f"  {metric}: {count} measurements")
    conn.close()


if __name__ == "__main__":
    main()
