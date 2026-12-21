"""Synthetic data generator for --demo mode (no token, no network).

Deterministic (seeded) so repeated runs over the same window are idempotent.
Values are rough shapes for pipeline testing only — NOT real measurements.

WARNING: never point a demo run at your real data-branch checkout; use a
throwaway --store directory. Demo runs in GitHub Actions never push (collect.yml).
"""

import math
import random
from datetime import timedelta

from store import make_slug

# (min, max) MW ranges per area/fuel — plausible shapes, not real data
PROFILES = {
    "LU": {
        "wind": (20, 250),
        "solar": (0, 350),
        "hydro": (40, 160),
        "hydro_pumped_storage": (0, 1100),
        "biomass": (20, 60),
    },
    "DE": {
        "coal": (3000, 12000),
        "lignite": (2000, 8000),
        "gas": (2000, 9000),
        "wind": (3000, 22000),
        "solar": (0, 18000),
        "nuclear": (0, 0),
        "biomass": (300, 800),
    },
    "FR": {
        "nuclear": (20000, 45000),
        "hydro": (1500, 8000),
        "gas": (800, 5000),
        "wind": (800, 8000),
        "solar": (0, 7000),
    },
    "BE": {
        "gas": (400, 3000),
        "wind": (300, 3500),
        "solar": (0, 2500),
        "nuclear": (0, 2500),
    },
}

FLOWS = {"DE>LU": (50, 900), "FR>LU": (0, 700), "BE>LU": (0, 500)}


def generate(start, end):
    """-> records: list of (slug, ts, value) at hourly resolution."""
    rng = random.Random(42)
    records = []
    ts = start.replace(minute=0, second=0, microsecond=0)
    while ts < end:
        h = ts.hour
        base = 90 + 35 * math.sin((h - 9) / 24 * 2 * math.pi)
        price = round(base + rng.uniform(-15, 15), 2)
        if 11 <= h <= 15 and rng.random() < 0.25:
            price = round(rng.uniform(-60, 10), 2)  # occasional negative midday prices
        records.append((make_slug("day_ahead_price", "DE-LU"), ts, price))

        for area, fuels in PROFILES.items():
            for fuel, (lo, hi) in fuels.items():
                if fuel == "solar":
                    v = (
                        hi * max(0.0, math.sin(math.pi * (h - 6) / 12)) * rng.uniform(0.6, 1.0)
                        if 6 <= h <= 18
                        else 0.0
                    )
                else:
                    v = rng.uniform(lo, hi) if hi > lo else 0.0
                records.append((make_slug("generation", area, fuel), ts, round(v, 1)))

        for direction, (lo, hi) in FLOWS.items():
            records.append(
                (make_slug("flow", "LU", None, direction), ts, round(rng.uniform(lo, hi), 1))
            )
        ts += timedelta(hours=1)
    return records
