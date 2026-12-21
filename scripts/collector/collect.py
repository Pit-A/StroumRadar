#!/usr/bin/env python3
"""StroumRadar collector — fetches free energy data, updates the store, writes snapshots.

Usage:
  python scripts/collector/collect.py --store PATH [--demo] [--lookback-hours 48]
  python scripts/collector/collect.py --store PATH --start 2026-01-01 --end 2026-02-01 [--demo]

The store is a checkout of the `data` branch (see docs/architecture.md); it is
created if missing. The ENTSO-E token is read from the ENTSOE_TOKEN environment
variable (GitHub Actions secret, or a local .env — never committed).

Demo mode generates synthetic data and needs no token or network.
WARNING: never point a demo run at your real data-branch checkout.
"""

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import blend
import demo as demo_mod
import entsoe
import store as store_mod


def load_config(root):
    cfg = {}
    for name in ("areas", "entsoe", "emission_factors", "thresholds", "psr_types"):
        cfg[name] = json.loads(
            (root / "config" / f"{name}.json").read_text(encoding="utf-8")
        )
    cfg["psr_map"] = cfg.pop("psr_types")
    cfg["factors"] = cfg["emission_factors"]["factors"]
    return cfg


def main():
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--store", required=True, type=Path,
                    help="checkout of the data branch (created if missing)")
    ap.add_argument("--demo", action="store_true",
                    help="synthetic data, no token/network")
    ap.add_argument("--lookback-hours", type=int, default=48,
                    help="re-poll window ending now (catches late data); default 48")
    ap.add_argument("--start", help="backfill start, ISO date/time UTC (overrides lookback)")
    ap.add_argument("--end", help="backfill end, ISO date/time UTC")
    args = ap.parse_args()

    root = Path(__file__).resolve().parents[2]
    cfg = load_config(root)

    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    end = store_mod.parse_ts(args.end) if args.end else now
    start = (
        store_mod.parse_ts(args.start)
        if args.start
        else end - timedelta(hours=args.lookback_hours)
    )

    args.store.mkdir(parents=True, exist_ok=True)

    if args.demo:
        print(
            "DEMO MODE: synthetic data — use a throwaway --store, never the real data branch.",
            file=sys.stderr,
        )
        records = demo_mod.generate(start, end)
        warnings = []
    else:
        token = os.environ.get("ENTSOE_TOKEN", "").strip()
        if not token:
            sys.exit(
                "ENTSOE_TOKEN environment variable is missing. Set it (GitHub Actions "
                "secret / local .env) or use --demo."
            )
        records, warnings = entsoe.collect_all(token, start, end, cfg)

    for w in warnings:
        print(f"warning: {w}", file=sys.stderr)

    n = store_mod.upsert_records(args.store, records)
    print(f"upserted {n} raw measurements ({store_mod.fmt_ts(start)} -> {store_mod.fmt_ts(end)})")

    # Derived series: last 7 days on normal runs, the full window on backfills.
    derive_start = start if args.start else now - timedelta(days=7)
    derive_end = end if args.start else now
    derived = blend.compute_derived_records(args.store, cfg["factors"], derive_start, derive_end)
    n2 = store_mod.upsert_records(args.store, derived)
    print(f"upserted {n2} derived measurements (co2_intensity)")

    payloads = blend.build_payloads(args.store, cfg["thresholds"], now)
    store_mod.write_snapshots(args.store, payloads, now, demo=args.demo)
    print(f"snapshots written to {args.store / 'snapshots'}")
    print(f"done. series in store: {len(store_mod.list_slugs(args.store))}")


if __name__ == "__main__":
    main()
