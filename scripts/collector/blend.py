"""Derived metrics: per-country CO2 intensity, LU blended intensity, verdict, best hours.

Method: docs/methodology.md. Emission factors and thresholds are PLACEHOLDERS
(config/*.json) pending the open decisions in docs/decisions.md.

MVP simplifications (all documented as open decisions in docs/methodology.md):
  - imports are blended gross (exports are not netted out)
  - Vianden pumped storage counts with the hydro factor when generating
  - hours with missing components are flagged "partial" instead of dropped
"""

from datetime import timedelta

import store as store_mod
from store import fmt_ts, list_slugs, load_series, make_slug, slug_parts

SOURCE_AREAS = ("DE", "FR", "BE")  # import sources with their own intensity series


def _generation_mix(store, area, start, end):
    """-> {ts: {fuel: MW}} from the generation shards of one control area."""
    mix = {}
    for slug in list_slugs(store):
        parts = slug_parts(slug)
        if parts["metric"] == "generation" and parts["entity"] == area:
            for ts, v, _ in load_series(store, slug, start, end):
                mix.setdefault(ts, {})[parts["fuel"]] = v
    return mix


def _flows(store, start, end):
    """-> {ts: {direction: MW}}, direction e.g. 'DE>LU'."""
    flows = {}
    for slug in list_slugs(store):
        parts = slug_parts(slug)
        if parts["metric"] == "flow" and parts["direction"]:
            for ts, v, _ in load_series(store, slug, start, end):
                flows.setdefault(ts, {})[parts["direction"]] = v
    return flows


def _intensity(mix, factors):
    """Generation-weighted gCO2eq/kWh of one hour's mix."""
    total = sum(mix.values())
    if total <= 0:
        return None
    return sum(v * factors.get(fuel, factors["other"]) for fuel, v in mix.items()) / total


def _percentile(sorted_values, p):
    if not sorted_values:
        return None
    k = (len(sorted_values) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (k - lo)


def compute_derived_records(store, factors, start, end):
    """Recompute co2_intensity series over [start, end] (idempotent upsert).

    Returns records: list of (slug, ts, value[, flag]).
    """
    records = []

    # 1) per-source-country generation-mix intensity (also used as import intensity)
    intensities = {}
    for area in SOURCE_AREAS:
        mix = _generation_mix(store, area, start, end)
        intensities[area] = {}
        for ts, m in mix.items():
            i = _intensity(m, factors)
            if i is not None:
                intensities[area][ts] = i
                records.append((make_slug("co2_intensity", area), ts, round(i, 1)))

    # 2) LU blended intensity: domestic generation + imports weighted by source mix
    lu_mix = _generation_mix(store, "LU", start, end)
    flows = _flows(store, start, end)
    has_flow_data = any(slug_parts(s)["metric"] == "flow" for s in list_slugs(store))

    for ts in sorted(set(lu_mix) | set(flows)):
        domestic = lu_mix.get(ts, {})
        domestic_total = sum(domestic.values())
        domestic_i = _intensity(domestic, factors) if domestic_total > 0 else None
        num = domestic_total * domestic_i if domestic_i is not None else 0.0
        den = domestic_total
        flags = []
        if domestic_i is None:
            flags.append("no-domestic-data")
        for direction, mw in flows.get(ts, {}).items():
            if not direction.endswith(">LU") or mw <= 0:
                continue  # exports / zero flows not netted in this MVP
            src = direction.split(">")[0]
            src_i = intensities.get(src, {}).get(ts)
            if src_i is None:
                flags.append(f"no-{src}-data")
                continue
            num += mw * src_i
            den += mw
        if not has_flow_data:
            flags.append("no-flow-data")
        if den > 0 and num > 0:
            flag = "partial" if flags else None
            records.append(
                (make_slug("co2_intensity", "LU"), ts, round(num / den, 1), flag)
            )
    return records


def build_payloads(store, thresholds, now):
    """Read the store and build the now.json / history-48h.json payloads."""
    co2_th = thresholds["co2"]
    price_th = thresholds["price"]

    co2_points = load_series(
        store, make_slug("co2_intensity", "LU"), now - timedelta(days=30), now
    )
    latest_co2 = co2_points[-1] if co2_points else None  # (ts, value, flag)
    co2_value = latest_co2[1] if latest_co2 else None
    if co2_value is None:
        cleanliness = "unknown"
    elif co2_value <= co2_th["clean_max"]:
        cleanliness = "clean"
    elif co2_value <= co2_th["moderate_max"]:
        cleanliness = "moderate"
    else:
        cleanliness = "dirty"

    price_points = load_series(
        store,
        make_slug("day_ahead_price", "DE-LU"),
        now - timedelta(days=370),
        now + timedelta(days=2),
    )
    past_values = sorted(v for ts, v, _ in price_points if ts <= now)
    if len(past_values) >= 24 * price_th.get("min_history_days", 30):
        cheap_max = _percentile(past_values, price_th["cheap_percentile"])
        expensive_min = _percentile(past_values, price_th["expensive_percentile"])
        basis = (
            f"percentiles p{price_th['cheap_percentile']}/p{price_th['expensive_percentile']} "
            f"of the trailing {len(past_values)} hourly DE-LU day-ahead prices"
        )
    else:
        cheap_max = price_th["fallback_cheap_max"]
        expensive_min = price_th["fallback_expensive_min"]
        basis = "fallback absolute bands (insufficient price history)"

    past_points = [(ts, v) for ts, v, _ in price_points if ts <= now]
    latest_price = past_points[-1] if past_points else None
    if latest_price is None:
        price_level = "unknown"
    elif latest_price[1] <= cheap_max:
        price_level = "cheap"
    elif latest_price[1] >= expensive_min:
        price_level = "expensive"
    else:
        price_level = "moderate"

    best_hours = [
        {"ts": fmt_ts(ts), "price_eur_mwh": v}
        for ts, v, _ in price_points
        if now < ts <= now + timedelta(hours=24) and v <= cheap_max
    ][:6]

    latest_ts = max(
        [p[0] for p in (latest_co2, latest_price) if p is not None], default=None
    )

    return {
        "now": {
            "price": (
                {"ts": fmt_ts(latest_price[0]), "value": latest_price[1], "unit": "EUR/MWh"}
                if latest_price
                else None
            ),
            "co2_intensity": (
                {
                    "ts": fmt_ts(latest_co2[0]),
                    "value": round(latest_co2[1], 1),
                    "unit": "gCO2eq/kWh",
                    "flags": [latest_co2[2]] if latest_co2[2] else [],
                }
                if latest_co2
                else None
            ),
            "verdict": {"cleanliness": cleanliness, "price_level": price_level},
            "thresholds": {
                "co2_clean_max": co2_th["clean_max"],
                "co2_moderate_max": co2_th["moderate_max"],
                "price_basis": basis,
                "price_cheap_max": round(cheap_max, 2),
                "price_expensive_min": round(expensive_min, 2),
            },
            "best_hours": best_hours,
            "data_age_minutes": (
                int((now - latest_ts).total_seconds() // 60) if latest_ts else None
            ),
        },
        "history48h": {"series": _history_payload(store, now)},
    }


def _history_payload(store, now):
    """Last 48h of price + all co2_intensity series, for the dashboard charts."""
    start = now - timedelta(hours=48)
    out = {}
    for slug in list_slugs(store):
        if not slug.startswith(("day_ahead_price", "co2_intensity")):
            continue
        pts = load_series(store, slug, start, now + timedelta(days=2))
        if not pts:
            continue
        parts = slug_parts(slug)
        out[slug] = {
            "unit": store_mod.UNIT_BY_METRIC.get(parts["metric"]),
            "points": [{"ts": fmt_ts(ts), "v": v} for ts, v, _ in pts],
        }
    return out
