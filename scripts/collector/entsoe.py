"""Minimal ENTSO-E Transparency Platform client — Python standard library only.

Base URL: https://web-api.tp.entsoe.eu/api
Auth: securityToken query parameter (free token: https://transparency.entsoe.eu
  -> My Account -> Account settings -> Web API security token).

Query shapes verified 2026-12-21 against entsoe-py (EnergieID/entsoe-py),
which mirrors the official ENTSO-E Web API guide:
  - Day-ahead prices:       documentType=A44, in_Domain=out_Domain=<bidding zone>
  - Actual generation/type: documentType=A75, processType=A16, in_Domain=<control area>
  - Physical cross-border:  documentType=A11, in_Domain=<destination>, out_Domain=<origin>
periodStart/periodEnd are 'yyyyMMddHHmm' in UTC. Long ranges are split into
chunks (config/entsoe.json -> chunk_days) to respect API limits.
"""

import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import timedelta, timezone

from store import make_slug, parse_ts

BASE_URL = "https://web-api.tp.entsoe.eu/api"


class NoDataError(Exception):
    """ENTSO-E answered 'no matching data' for this query (not an error)."""


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _param_ts(dt):
    return dt.astimezone(timezone.utc).strftime("%Y%m%d%H%M")


def _parse_resolution(res):
    m = re.fullmatch(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?", res.strip())
    if not m:
        raise ValueError(f"unsupported resolution: {res!r}")
    days, hours, minutes = (int(x) if x else 0 for x in m.groups())
    return timedelta(days=days, hours=hours, minutes=minutes)


def _get(params, token, retries=3):
    query = urllib.parse.urlencode({**params, "securityToken": token})
    req = urllib.request.Request(
        f"{BASE_URL}?{query}", headers={"User-Agent": "stroumradar-collector/0.1"}
    )
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read()
        except urllib.error.HTTPError as e:
            body = e.read()[:300]
            if e.code in (429, 500, 502, 503) and attempt < retries - 1:
                time.sleep(5 * (attempt + 1))
                continue
            raise RuntimeError(f"ENTSO-E HTTP {e.code}: {body!r}") from e
        except urllib.error.URLError as e:
            if attempt < retries - 1:
                time.sleep(5 * (attempt + 1))
                continue
            raise RuntimeError(f"ENTSO-E request failed: {e}") from e


def parse_timeseries(xml_bytes):
    """Generic parser for ENTSO-E time series documents.

    -> list of {"psr_type": str|None, "ts": datetime, "value": float}
    Handles namespaced XML by matching local tag names; reads both
    <price.amount> (price documents) and <quantity> (generation/flows).
    """
    root = ET.fromstring(xml_bytes)
    if _local(root.tag) == "Acknowledgement_MarketDocument":
        reason = next(
            (e.text for e in root.iter() if _local(e.tag) == "text"), "unknown reason"
        )
        if "no matching data" in (reason or "").lower():
            raise NoDataError(reason)
        raise RuntimeError(f"ENTSO-E error: {reason}")
    points = []
    for ts_el in (e for e in root.iter() if _local(e.tag) == "TimeSeries"):
        psr = next((e.text for e in ts_el.iter() if _local(e.tag) == "psrType"), None)
        for period in (e for e in ts_el if _local(e.tag) == "Period"):
            start_el = next((e for e in period.iter() if _local(e.tag) == "start"), None)
            res_el = next((e for e in period.iter() if _local(e.tag) == "resolution"), None)
            if start_el is None or not start_el.text:
                continue
            t0 = parse_ts(start_el.text)
            step = (
                _parse_resolution(res_el.text)
                if res_el is not None and res_el.text
                else timedelta(hours=1)
            )
            for point in (e for e in period if _local(e.tag) == "Point"):
                pos_el = next((e for e in point if _local(e.tag) == "position"), None)
                val_el = next(
                    (e for e in point if _local(e.tag) in ("price.amount", "quantity")),
                    None,
                )
                if pos_el is None or val_el is None or not val_el.text:
                    continue
                points.append(
                    {
                        "psr_type": psr,
                        "ts": t0 + (int(pos_el.text) - 1) * step,
                        "value": float(val_el.text),
                    }
                )
    return points


def _chunks(start, end, days):
    cur = start
    while cur < end:
        nxt = min(cur + timedelta(days=days), end)
        yield cur, nxt
        cur = nxt


def _query(token, params, start, end, chunk_days, pause):
    records = []
    for c_start, c_end in _chunks(start, end, chunk_days):
        p = {
            **params,
            "periodStart": _param_ts(c_start),
            "periodEnd": _param_ts(c_end),
        }
        try:
            xml = _get(p, token)
        except NoDataError:
            time.sleep(pause)
            continue
        records.extend(parse_timeseries(xml))
        time.sleep(pause)
    return records


def collect_all(token, start, end, cfg):
    """Fetch all configured series.

    cfg needs keys: areas, entsoe, psr_map (see collect.py:load_config).
    Returns (records, warnings) — one failing query must not kill the run.
    records: list of (slug, ts, value).
    """
    areas = cfg["areas"]
    entsoe_cfg = cfg["entsoe"]
    psr_map = cfg["psr_map"]
    doc = entsoe_cfg["document_types"]
    chunk_days = entsoe_cfg.get("chunk_days", 7)
    pause = entsoe_cfg.get("pause_seconds_between_calls", 1.0)
    realised = entsoe_cfg["process_types"]["realised"]

    records, warnings = [], []

    def attempt(label, fn):
        try:
            records.extend(fn())
        except Exception as e:
            warnings.append(f"{label}: {e}")

    for zone, eic in areas.get("bidding_zones", {}).items():

        def fn(zone=zone, eic=eic):
            pts = _query(
                token,
                {"documentType": doc["day_ahead_price"], "in_Domain": eic, "out_Domain": eic},
                start,
                end,
                chunk_days,
                pause,
            )
            return [(make_slug("day_ahead_price", zone), p["ts"], p["value"]) for p in pts]

        attempt(f"price {zone}", fn)

    for area, eic in areas.get("control_areas", {}).items():

        def fn(area=area, eic=eic):
            pts = _query(
                token,
                {
                    "documentType": doc["actual_generation_per_type"],
                    "processType": realised,
                    "in_Domain": eic,
                },
                start,
                end,
                chunk_days,
                pause,
            )
            out = []
            for p in pts:
                fuel = psr_map.get(p["psr_type"], "other")
                out.append((make_slug("generation", area, fuel), p["ts"], p["value"]))
            return out

        attempt(f"generation {area}", fn)

    for direction, eics in areas.get("flows", {}).items():

        def fn(direction=direction, eics=eics):
            # ENTSO-E convention: in_Domain = destination, out_Domain = origin
            pts = _query(
                token,
                {
                    "documentType": doc["physical_cross_border_flow"],
                    "in_Domain": eics["to"],
                    "out_Domain": eics["from"],
                },
                start,
                end,
                chunk_days,
                pause,
            )
            return [
                (make_slug("flow", "LU", None, direction), p["ts"], p["value"]) for p in pts
            ]

        attempt(f"flow {direction}", fn)

    return records, warnings
