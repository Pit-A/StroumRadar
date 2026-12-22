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

SOURCE_AREAS = ("DE", "FR", "BE", "NL")  # import sources + map comparison countries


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


def _latest_generation_mix(store, now):
    """Latest LU generation by fuel -> mix payload for now.json (or None).

    Fuels may come from different sources/resolutions (ENTSO-E hourly,
    data.public.lu 15-min) under the same slugs; each fuel contributes its
    latest point within 1 h of the newest timestamp.
    """
    start = now - timedelta(hours=48)
    per_fuel = {}
    for slug in list_slugs(store):
        parts = slug_parts(slug)
        if parts["metric"] == "generation" and parts["entity"] == "LU" and parts["fuel"]:
            pts = load_series(store, slug, start, now)
            if pts:
                per_fuel[parts["fuel"]] = pts[-1]  # (ts, value, flag)
    if not per_fuel:
        return None
    ts = max(p[0] for p in per_fuel.values())
    sources, total = [], 0.0
    for fuel, (fts, v, _flag) in per_fuel.items():
        if abs((ts - fts).total_seconds()) <= 3600:
            sources.append({"fuel": fuel, "mw": round(v, 1)})
            total += v
    if not sources or total <= 0:
        return None
    for s in sources:
        s["share"] = round(s["mw"] / total * 100, 1)
    sources.sort(key=lambda s: -s["mw"])
    return {"ts": fmt_ts(ts), "total_mw": round(total, 1), "sources": sources}


def _latest_trade(store, now):
    """Latest cross-border flows -> trade payload with honest nulls.

    imports = sum of flows into LU ('X>LU'), exports = sum of flows out of LU
    ('LU>X'). If no export-direction series exists at all, exports/net are
    null (unknown, not zero) and flagged — e.g. ENTSO-E-only stores.
    """
    start = now - timedelta(hours=48)
    directions = {}
    for slug in list_slugs(store):
        parts = slug_parts(slug)
        if parts["metric"] == "flow" and parts["direction"]:
            pts = load_series(store, slug, start, now)
            if pts:
                directions[parts["direction"]] = pts[-1]  # (ts, value, flag)
    if not directions:
        return None
    ts = max(p[0] for p in directions.values())

    def age_hours(d):
        return abs((ts - directions[d][0]).total_seconds()) / 3600

    import_dirs = [d for d in directions if d.endswith(">LU")]
    export_dirs = [d for d in directions if d.startswith("LU>")]
    # Include points up to 24 h old (Creos publishes export points sparsely,
    # sometimes only zeros), but flag anything whose newest point is >1 h old
    # so the UI can show the caveat next to the number.
    recent_imports = [d for d in import_dirs if age_hours(d) <= 24]
    recent_exports = [d for d in export_dirs if age_hours(d) <= 24]
    flags = []
    if not import_dirs:
        flags.append("no-import-data")
    elif not any(age_hours(d) <= 1 for d in import_dirs):
        flags.append("stale-import-data")
    if not export_dirs:
        flags.append("no-export-data")
    elif not any(age_hours(d) <= 1 for d in export_dirs):
        flags.append("stale-export-data")
    imports = sum(directions[d][1] for d in recent_imports) if recent_imports else None
    exports = sum(directions[d][1] for d in recent_exports) if recent_exports else None
    net = round(imports - exports, 1) if imports is not None and exports is not None else None
    return {
        "ts": fmt_ts(ts),
        "imports_mw": round(imports, 1) if imports is not None else None,
        "exports_mw": round(exports, 1) if exports is not None else None,
        "net_mw": net,
        "flags": flags,
    }


COUNTRY_ZONES = {"LU": "DE-LU", "DE": "DE-LU", "FR": "FR", "BE": "BE", "NL": "NL"}
MAP_COUNTRIES = ("LU", "DE", "FR", "BE", "NL")


def _countries_payload(store, now):
    """Latest price + CO2 per map country, for the comparison map.

    LU and DE share the DE-LU bidding zone (same wholesale price by design).
    LU's CO2 is the blended consumption mix; neighbors' CO2 is their domestic
    generation mix — related but not identical metrics (see methodology.md).
    Missing values are simply absent from the entry (UI shows 'no data').
    """
    out = {}
    for country in MAP_COUNTRIES:
        entry = {}
        price_pts = load_series(
            store, make_slug("day_ahead_price", COUNTRY_ZONES[country]), now - timedelta(days=2), now
        )
        if price_pts:
            ts, v, _ = price_pts[-1]
            entry["price_eur_mwh"] = v
            entry["price_ts"] = fmt_ts(ts)
        co2_pts = load_series(store, make_slug("co2_intensity", country), now - timedelta(days=2), now)
        if co2_pts:
            ts, v, flag = co2_pts[-1]
            entry["co2_g_co2eq_kwh"] = round(v, 1)
            entry["co2_ts"] = fmt_ts(ts)
            if flag:
                entry["co2_flags"] = [flag]
        out[country] = entry
    return out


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
            "mix": _latest_generation_mix(store, now),
            "trade": _latest_trade(store, now),
            "countries": _countries_payload(store, now),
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
