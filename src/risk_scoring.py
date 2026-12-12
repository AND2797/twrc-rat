from datetime import datetime, timezone

from risk_score_table import (
    restriction_key,
    restrictions,
    river_flow_risk,
    visibility_risk,
    wind_risk,
)
from tide_chart import build_tide_chart
from twrc_risk_calculator import (
    BBC_TW1_URL,
    KINGSTON_BACKUP,
    KINGSTON_PRIMARY,
    LICENCES,
    RICHMOND_TIDE,
    THAMES_CONDITIONS_SENSOR_URL,
    get_kingston_flowrate,
    get_richmond_tide_chart,
    get_visibility_conditions,
    get_wind_conditions,
)

COMPASS_POINTS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
FLOW_SENSOR_USED_FMT = "%Y-%m-%d %H:%M UTC"


def match_band(bands, value):
    """band with low <= value <= high (None = open end); on a shared edge, the higher score wins."""
    matches = [
        band for band in bands
        if (band["low"] is None or value >= band["low"])
        and (band["high"] is None or value <= band["high"])
    ]
    return max(matches, key=lambda band: band["score"])


def _match_category(bands, value):
    return next(band for band in bands if band["match"] == value)


def _compass(degrees):
    """8-point compass direction, e.g. 222 -> SW."""
    return COMPASS_POINTS[round(degrees / 45) % 8]


def _time(dt, fmt="time"):
    """a time inside a why line; the template shows it in the viewer's local time. fmt: time | datetime."""
    return {"datetime": dt, "fmt": fmt}


def _finding(name, row, band, reading, why, timestamp):
    """why: list of parts, each a string or a _time()."""
    return {"name": name, "row": row, "band": band, "reading": reading, "why": why, "timestamp": timestamp}


def _source(name, request_url, used, timestamp, view_url, licence):
    """one row of the data transparency table."""
    return {"name": name, "request_url": request_url, "used": used, "timestamp": timestamp,
            "view_url": view_url, "licence": LICENCES[licence]}


def _section(table, findings, sources):
    """table + findings, laid out as a grid: one cell per score column (None where a row has no band)."""
    columns = sorted({band["score"] for row in table["rows"].values() for band in row["bands"]})
    hits = {f["row"]: f for f in findings}
    grid = []
    for key, row in table["rows"].items():
        by_score = {band["score"]: band for band in row["bands"]}
        hit = hits.get(key)
        grid.append({
            "label": row["label"],
            "hit": hit,
            "cells": [
                {"score": col, "band": by_score.get(col), "hit": hit is not None and hit["band"] is by_score.get(col)}
                for col in columns
            ],
        })
    for f in findings:
        f["label"] = table["rows"][f["row"]]["label"]
    return {"title": table["title"], "unit": table["unit"], "note": table.get("note"),
            "columns": columns, "grid": grid, "findings": findings, "sources": sources}


def _flow_section(now):
    flow = get_kingston_flowrate()
    tide = get_richmond_tide_chart()
    if flow is None:
        raise RuntimeError("no kingston flow reading from primary or backup sensor")
    if tide is None:
        raise RuntimeError("could not determine richmond tide status")

    row = tide["tide_status"]
    last_hw, next_hw = tide["last_high_water"], tide["next_high_water"]
    tide_why = {
        "ebb": ["ebb tide: within 2h after high water at ", _time(last_hw)],
        "flood": ["flood tide: within 2h before high water at ~", _time(next_hw)],
        "richmond_lock_closed": [
            "Richmond lock probably closed (estimate: more than 2h from high water, last ",
            _time(last_hw), ", next ~", _time(next_hw), ")",
        ],
    }[row]
    estimate_note = {"ebb": "ebb tide, est.", "flood": "flood tide, est.",
                     "richmond_lock_closed": "lock closed, est."}[row]
    stale = flow["primary_last_reading"]
    if flow["sensor"] == "backup":
        if stale:
            sensor_why = [". using the backup flow sensor, the main one has had no data since ",
                          _time(stale, "datetime")]
            primary_used = f"skipped: last reading {stale.strftime(FLOW_SENSOR_USED_FMT)} is over 1h old"
        else:
            sensor_why = [". using the backup flow sensor, the main one has no readings"]
            primary_used = "skipped: no readings"
    else:
        sensor_why = [". using the main Kingston flow sensor"]
        primary_used = f"{flow['primary_value']:.1f} m3/s"

    sources = [_source(
        "Kingston flow (primary sensor)", flow["primary_url"], primary_used, stale,
        THAMES_CONDITIONS_SENSOR_URL.format(measure=KINGSTON_PRIMARY), "ea",
    )]
    if flow["backup_url"]:
        sources.append(_source(
            "Kingston flow (backup sensor)", flow["backup_url"], f"{flow['flow_m3s']:.1f} m3/s",
            flow["timestamp"], THAMES_CONDITIONS_SENSOR_URL.format(measure=KINGSTON_BACKUP), "ea",
        ))
    sources.append(_source(
        "Richmond tide level",
        tide["request_url"],
        f"{tide['reading_count']} readings, latest {tide['level_maod']:.2f} mAOD, "
        f"last high water {last_hw.strftime('%H:%M UTC')}",
        tide["timestamp"],
        THAMES_CONDITIONS_SENSOR_URL.format(measure=RICHMOND_TIDE),
        "ea",
    ))

    finding = _finding(
        "river flow",
        row,
        match_band(river_flow_risk["rows"][row]["bands"], flow["flow_m3s"]),
        f"{flow['flow_m3s']:.1f} m3/s",
        [*tide_why, f". Kingston flow {flow['flow_m3s']:.1f} m3/s", *sensor_why],
        flow["timestamp"],
    )
    finding["estimate_note"] = estimate_note
    section = _section(river_flow_risk, [finding], sources)
    section["chart"] = build_tide_chart(tide, now)
    return section


def _wind_section():
    wind = get_wind_conditions()
    row = wind["sector"]
    finding = _finding(
        "wind",
        row,
        match_band(wind_risk["rows"][row]["bands"], wind["gust_kmh"]),
        f"gust {wind['gust_kmh']:.0f} km/h",
        [f"gusts {wind['gust_kmh']:.0f} km/h from the {_compass(wind['direction_deg'])} "
         f"(average {wind['speed_kmh']:.0f} km/h)"],
        wind["timestamp"],
    )
    source = _source(
        "Wind", wind["request_url"],
        f"gust {wind['gust_kmh']:.0f} km/h, mean {wind['speed_kmh']:.0f} km/h, {wind['direction_deg']:.0f}°",
        wind["timestamp"], BBC_TW1_URL, "open_meteo",
    )
    return _section(wind_risk, [finding], [source])


def _visibility_section():
    vis = get_visibility_conditions()
    light = "day" if vis["is_day"] else "low light/night"
    findings = [
        _finding(
            "visibility",
            "fog_mist_rain",
            match_band(visibility_risk["rows"]["fog_mist_rain"]["bands"], vis["visibility_m"]),
            f"{vis['visibility_m']:.0f} m",
            [f"visibility {vis['visibility_m']:.0f} m"],
            vis["timestamp"],
        ),
        _finding(
            "light",
            "lighting",
            _match_category(visibility_risk["rows"]["lighting"]["bands"], light),
            light,
            ["daylight" if vis["is_day"] else "dark"],
            vis["timestamp"],
        ),
    ]
    source = _source(
        "Visibility / daylight", vis["request_url"], f"{vis['visibility_m']:.0f} m, {light}",
        vis["timestamp"], BBC_TW1_URL, "open_meteo",
    )
    return _section(visibility_risk, findings, [source])


def assess():
    now = datetime.now(timezone.utc)
    sections = [_flow_section(now), _wind_section(), _visibility_section()]
    findings = [f for s in sections for f in s["findings"]]
    total = sum(f["band"]["score"] for f in findings)
    return {
        "sections": sections,
        "total": total,
        "breakdown": [{"name": f["name"], "score": f["band"]["score"], "note": f.get("estimate_note")}
                      for f in findings],
        "restriction_column": min(total, 5),
        "restrictions": restrictions,
        "restriction_key": restriction_key,
        "data_sources": [source for section in sections for source in section["sources"]],
        "licences": LICENCES,
        "generated": now,
    }


if __name__ == "__main__":
    result = assess()
    for section in result["sections"]:
        for f in section["findings"]:
            print(f"{section['title']} | {f['label']} | {f['band']['text']} -> {f['band']['score']}")
            why = "".join(p if isinstance(p, str) else p["datetime"].strftime("%Y-%m-%d %H:%M UTC")
                          for p in f["why"])
            print(f"    why: {why}")
    print(f"total: {result['total']}")
    for source in result["data_sources"]:
        print(f"source: {source['name']} | {source['used']} | {source['request_url']}")
