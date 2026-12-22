"""Shard storage on the `data` branch (see docs/architecture.md).

Layout inside the store directory (a checkout of the data branch):
  history/<series-slug>/<YYYY-MM>.jsonl   one JSON object per line:
                                          {"ts": "...Z", "v": 123.4, "f": "flag"?}
  snapshots/now.json, snapshots/history-48h.json, snapshots/series/<slug>.json

Series slug: "<metric>__<entity>__<fuel>__<direction>", "-" means not applicable.
Directions are written with ">" in config (e.g. "DE>LU"); slugs sanitise it to
"-to-" so they are valid filenames and URLs on every OS (">" is illegal in
Windows filenames). slug_parts() converts back.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

UNIT_BY_METRIC = {
    "day_ahead_price": "EUR/MWh",
    "generation": "MW",
    "flow": "MW",
    "co2_intensity": "gCO2eq/kWh",
}

# Series that get a rolling 30-day snapshot file for the web app.
SNAPSHOT_SERIES_PREFIXES = ("day_ahead_price", "co2_intensity", "flow", "generation")


def fmt_ts(dt):
    """UTC datetime -> 'YYYY-MM-DDTHH:MM:SSZ'."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_ts(s):
    """ISO 8601 string ('Z' or numeric offset) -> UTC datetime."""
    s = s.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def make_slug(metric, entity=None, fuel=None, direction=None):
    def part(x):
        return str(x).replace(">", "-to-") if x else "-"

    return "__".join([metric, part(entity), part(fuel), part(direction)])


def slug_parts(slug):
    parts = slug.split("__")
    while len(parts) < 4:
        parts.append("-")
    metric, entity, fuel, direction = parts[:4]
    return {
        "metric": metric,
        "entity": None if entity == "-" else entity,
        "fuel": None if fuel == "-" else fuel,
        "direction": None if direction == "-" else direction.replace("-to-", ">"),
    }


def _month(ts):
    return ts.strftime("%Y-%m")


def _months_between(start, end):
    cur = start.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    while cur <= end:
        yield cur.strftime("%Y-%m")
        if cur.month == 12:
            cur = cur.replace(year=cur.year + 1, month=1)
        else:
            cur = cur.replace(month=cur.month + 1)


def upsert_records(store, records):
    """records: iterable of (slug, ts datetime, value[, flag]).

    Upserts by (slug, ts) — late-arriving or revised data overwrites the same
    slot instead of duplicating it. Only affected month shards are rewritten.
    Returns the number of measurements written.
    """
    grouped = {}
    for rec in records:
        slug, ts, value = rec[0], rec[1], rec[2]
        flag = rec[3] if len(rec) > 3 else None
        grouped.setdefault((slug, _month(ts)), {})[fmt_ts(ts)] = (value, flag)

    written = 0
    for (slug, month), updates in grouped.items():
        path = Path(store) / "history" / slug / f"{month}.jsonl"
        data = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    obj = json.loads(line)
                    data[obj["ts"]] = (obj["v"], obj.get("f"))
        data.update(updates)
        path.parent.mkdir(parents=True, exist_ok=True)
        lines = []
        for ts in sorted(data):
            value, flag = data[ts]
            obj = {"ts": ts, "v": value}
            if flag:
                obj["f"] = flag
            lines.append(json.dumps(obj, separators=(",", ":")))
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written += len(updates)
    return written


def load_series(store, slug, start=None, end=None):
    """-> sorted list of (ts datetime, value, flag|None) for one series.

    With both start and end, only the overlapping month shards are read.
    With either bound missing, all shards are read and filtered by timestamp.
    """
    series_dir = Path(store) / "history" / slug
    if not series_dir.is_dir():
        return []
    if start is not None and end is not None:
        months = list(_months_between(start, end))
    else:
        months = sorted(p.stem for p in series_dir.glob("*.jsonl"))
    out = []
    for month in months:
        path = series_dir / f"{month}.jsonl"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            obj = json.loads(line)
            ts = parse_ts(obj["ts"])
            if start is not None and ts < start:
                continue
            if end is not None and ts > end:
                continue
            out.append((ts, obj["v"], obj.get("f")))
    out.sort(key=lambda r: r[0])
    return out


def list_slugs(store):
    history = Path(store) / "history"
    if not history.is_dir():
        return []
    return sorted(p.name for p in history.iterdir() if p.is_dir())


def write_snapshots(store, payloads, now, demo=False):
    """Writes snapshots/now.json, snapshots/history-48h.json and rolling
    30-day snapshots/series/<slug>.json for the public series prefixes."""
    store = Path(store)
    snap = store / "snapshots"
    (snap / "series").mkdir(parents=True, exist_ok=True)
    generated = fmt_ts(now)

    now_doc = dict(payloads["now"])
    now_doc["generated_at"] = generated
    now_doc["demo"] = demo
    (snap / "now.json").write_text(json.dumps(now_doc, indent=2) + "\n", encoding="utf-8")

    hist_doc = dict(payloads["history48h"])
    hist_doc["generated_at"] = generated
    hist_doc["demo"] = demo
    (snap / "history-48h.json").write_text(
        json.dumps(hist_doc, indent=2) + "\n", encoding="utf-8"
    )

    for slug in list_slugs(store):
        if not slug.startswith(SNAPSHOT_SERIES_PREFIXES):
            continue
        points = load_series(store, slug, now - timedelta(days=30), now + timedelta(days=2))
        if not points:
            continue
        parts = slug_parts(slug)
        doc = {
            "slug": slug,
            "metric": parts["metric"],
            "unit": UNIT_BY_METRIC.get(parts["metric"]),
            "generated_at": generated,
            "points": [
                {"ts": fmt_ts(ts), "v": v, **({"f": f} if f else {})}
                for ts, v, f in points
            ],
        }
        (snap / "series" / f"{slug}.json").write_text(
            json.dumps(doc, indent=2) + "\n", encoding="utf-8"
        )
