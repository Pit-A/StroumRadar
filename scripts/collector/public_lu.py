#!/usr/bin/env python3
"""Fetch Luxembourg data from data.public.lu (Creos open data) — no token needed.

Datasets (verified 2026-12-21 against the live API):
  - electricity-in-luxembourg-actual-generation-per-production-type
      Daily XML (ENTSO-E IEC schema, type A75 / process A16), 15-min resolution,
      one file per local day, published ~08:50 UTC the next morning.
  - electricity-in-luxembourg-cross-border-physical-flows
      Daily XML per border AND per direction (e.g. "Germany > Luxembourg",
      "Luxembourg > Germany"); a 2022-2025 archive dataset exists for backfill.

The files use the same IEC/ENTSO-E tag names as the transparency API, so
entsoe.parse_timeseries() parses them unchanged (the root element differs —
GL_MarketDocument vs Publication_MarketDocument — which the parser ignores).

Usage:
  python scripts/collector/public_lu.py --store PATH [--days 2]

Fetches all resources published within the last --days days, upserts them into
the shard store, then recomputes derived series and writes snapshots (same
tail as collect.py). Idempotent: re-fetching the same files changes nothing.

Caveats (see docs/data-sources.md):
  - daily cadence, not live: each file covers the previous local day
  - Vianden pumped storage (psrType B10) did not appear in the generation
    file checked on 2026-12-21
  - overlap with ENTSO-E LU series: last writer wins per timestamp today;
    source-preference rule is an open decision in docs/decisions.md
"""

import argparse
import json
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import blend
import entsoe
import store as store_mod
from collect import load_config

API = "https://data.public.lu/api/1/datasets/{slug}/"
DATASETS = {
    "generation": "electricity-in-luxembourg-actual-generation-per-production-type",
    "flows": "electricity-in-luxembourg-cross-border-physical-flows",
}
COUNTRY_CODES = {
    "germany": "DE",
    "belgium": "BE",
    "france": "FR",
    "netherlands": "NL",
    "luxembourg": "LU",
}


def _get(url, raw=False):
    req = urllib.request.Request(url, headers={"User-Agent": "stroumradar-collector/0.1"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    return data if raw else json.loads(data)


def _parse_dt(s):
    """udata timestamps, e.g. '2026-12-21T08:51:25.135000+00:00'."""
    return datetime.fromisoformat(s).astimezone(timezone.utc)


def _direction_from_title(title):
    """'Germany > Luxembourg - 20 December 2026' -> 'DE>LU'."""
    m = re.match(r"([A-Za-z]+)\s*>\s*([A-Za-z]+)", title)
    if not m:
        return None
    a, b = (COUNTRY_CODES.get(x.lower()) for x in m.groups())
    return f"{a}>{b}" if a and b else None


def fetch_records(days, cfg, now):
    """-> (records, warnings) from both datasets, files published within
    the last `days` days. records: list of (slug, ts, value)."""
    cutoff = now - timedelta(days=days)
    psr_map = cfg["psr_map"]
    records, warnings = [], []

    for kind, slug in DATASETS.items():
        try:
            meta = _get(API.format(slug=slug))
        except Exception as e:
            warnings.append(f"{kind}: dataset metadata failed: {e}")
            continue
        resources = [
            r
            for r in meta.get("resources", [])
            if r.get("last_modified") and _parse_dt(r["last_modified"]) >= cutoff
        ]
        resources.sort(key=lambda r: r["last_modified"])
        for res in resources:
            title = res.get("title", "?")
            try:
                xml = _get(res["url"], raw=True)
                points = entsoe.parse_timeseries(xml)
            except Exception as e:
                warnings.append(f"{kind} '{title}': {e}")
                continue
            if kind == "generation":
                for p in points:
                    fuel = psr_map.get(p["psr_type"], "other")
                    records.append(
                        (store_mod.make_slug("generation", "LU", fuel), p["ts"], p["value"])
                    )
            else:
                direction = _direction_from_title(title)
                if not direction:
                    warnings.append(f"flows: cannot parse direction from '{title}'")
                    continue
                for p in points:
                    records.append(
                        (store_mod.make_slug("flow", "LU", None, direction), p["ts"], p["value"])
                    )
            print(f"  {kind}: {title} -> {len(points)} points")
    return records, warnings


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--store", required=True, type=Path,
                    help="checkout of the data branch (created if missing)")
    ap.add_argument("--days", type=int, default=2,
                    help="fetch files published within the last N days (default 2)")
    args = ap.parse_args()

    root = Path(__file__).resolve().parents[2]
    cfg = load_config(root)
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    args.store.mkdir(parents=True, exist_ok=True)

    records, warnings = fetch_records(args.days, cfg, now)
    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)
    n = store_mod.upsert_records(args.store, records)
    print(f"upserted {n} measurements from data.public.lu")

    # Same derived + snapshot tail as collect.py (kept duplicated for now;
    # factor out into a shared module if a third source appears).
    derived = blend.compute_derived_records(args.store, cfg["factors"], now - timedelta(days=7), now)
    n2 = store_mod.upsert_records(args.store, derived)
    print(f"upserted {n2} derived measurements (co2_intensity)")
    payloads = blend.build_payloads(args.store, cfg["thresholds"], now)
    store_mod.write_snapshots(args.store, payloads, now, demo=False)
    print(f"snapshots written to {args.store / 'snapshots'}")
    print(f"done. series in store: {len(store_mod.list_slugs(args.store))}")


if __name__ == "__main__":
    main()
