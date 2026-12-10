"""
data fetchers for the TWRC risk assessment.

- kingston flow + richmond tide: Environment Agency (EA) flood-monitoring API
- wind, visibility, day/night: Open-Meteo forecast API (current conditions at TW1)

each public function returns the exact request URL(s) it called, for the
data transparency section of the site.
"""
from datetime import datetime, timedelta, timezone

import requests

EA_READINGS_URL = "https://environment.data.gov.uk/flood-monitoring/id/measures/{measure}/readings"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

KINGSTON_PRIMARY = "3400TH-flow-water-i-15_min-m3_s"
KINGSTON_BACKUP = "3399TH-flow-water-i-15_min-m3_s"
RICHMOND_TIDE = "0009-level-tidal_level-i-15_min-mAOD"

# human-readable pages showing the same data
THAMES_CONDITIONS_SENSOR_URL = "https://thamesconditions.live/sensor/{measure}"
BBC_TW1_URL = "https://www.bbc.co.uk/weather/tw1"

LICENCES = {
    "ea": {
        "name": "OGL v3.0",
        "url": "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/",
        "attribution": (
            "Contains Environment Agency flood and river level data from the real-time data API (Beta), "
            "licensed under the Open Government Licence v3.0."
        ),
    },
    "open_meteo": {
        "name": "CC BY 4.0",
        "url": "https://creativecommons.org/licenses/by/4.0/",
        "attribution": "Weather data by Open-Meteo.com, licensed under CC BY 4.0.",
    },
}

TW1_LAT = 51.4613
TW1_LON = -0.3037

MAX_READING_AGE = timedelta(hours=1)
REQUEST_TIMEOUT = 30  # seconds; EA api often takes 5-10s to respond

# richmond lock sluice gates are open ~2h either side of high water (PLA)
HW_WINDOW = timedelta(hours=2)
TIDE_PERIOD = timedelta(hours=12, minutes=25)
TIDE_HISTORY_READINGS = 96  # 24h of 15 min readings

# wind direction (degrees, direction wind comes from) treated as E/NE
E_NE_SECTOR = (22.5, 112.5)


def _get_ea_readings(measure, limit):
    """latest `limit` readings for an EA measure, oldest first, and the exact URL called."""
    response = requests.get(
        EA_READINGS_URL.format(measure=measure),
        params={"_sorted": "", "_limit": limit},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    readings = [
        {
            "value": item["value"],
            "timestamp": datetime.fromisoformat(item["dateTime"]),
            "measure": measure,
        }
        for item in response.json()["items"]
    ]
    return list(reversed(readings)), response.url


def _get_latest_ea_reading(measure):
    readings, url = _get_ea_readings(measure, limit=1)
    return (readings[-1] if readings else None), url


def _find_last_high_water(readings):
    """
    walk back from the newest reading: skip the rising stretch (if any),
    then the falling stretch; where the fall starts is the last high water.
    """
    i = len(readings) - 1
    while i > 0 and readings[i - 1]["value"] < readings[i]["value"]:
        i -= 1
    while i > 0 and readings[i - 1]["value"] > readings[i]["value"]:
        i -= 1
    if i == 0:
        return None  # no complete high water in the window
    return readings[i]["timestamp"]


def _tide_status(last_high_water, now):
    """RAT tide rows: ebb = up to 2h after HW, flood = up to 2h before HW, else lock closed."""
    if now - last_high_water <= HW_WINDOW:
        return "ebb"
    if (last_high_water + TIDE_PERIOD) - now <= HW_WINDOW:
        return "flood"
    return "richmond_lock_closed"


def _open_meteo_current(fields):
    response = requests.get(
        OPEN_METEO_URL,
        params={
            "latitude": TW1_LAT,
            "longitude": TW1_LON,
            "current": ",".join(fields),
            "wind_speed_unit": "kmh",
            "timezone": "UTC",
        },
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()
    current = response.json()["current"]
    current["time"] = datetime.fromisoformat(current["time"]).replace(tzinfo=timezone.utc)
    return current, response.url


def get_kingston_flowrate():
    primary, primary_url = _get_latest_ea_reading(KINGSTON_PRIMARY)
    reading, sensor, backup_url = primary, "primary", None
    now = datetime.now(timezone.utc)
    if primary is None or now - primary["timestamp"] > MAX_READING_AGE:
        reading, backup_url = _get_latest_ea_reading(KINGSTON_BACKUP)
        sensor = "backup"
    if reading is None:
        return None
    return {
        "flow_m3s": reading["value"],
        "timestamp": reading["timestamp"],
        "sensor": sensor,
        "primary_last_reading": primary["timestamp"] if primary else None,
        "primary_value": primary["value"] if primary else None,
        "primary_url": primary_url,
        "backup_url": backup_url,
    }


def get_richmond_tide_chart():
    readings, url = _get_ea_readings(RICHMOND_TIDE, limit=TIDE_HISTORY_READINGS)
    if len(readings) < 2:
        return None
    latest = readings[-1]
    last_high_water = _find_last_high_water(readings)
    if last_high_water is None:
        return None
    now = datetime.now(timezone.utc)
    return {
        "level_maod": latest["value"],
        "timestamp": latest["timestamp"],
        "tide_status": _tide_status(last_high_water, now),
        "last_high_water": last_high_water,
        "next_high_water": last_high_water + TIDE_PERIOD,  # estimate
        "reading_count": len(readings),
        "readings": readings,  # oldest first
        "request_url": url,
    }


def get_wind_conditions():
    current, url = _open_meteo_current(["wind_speed_10m", "wind_gusts_10m", "wind_direction_10m"])
    direction = current["wind_direction_10m"]
    low, high = E_NE_SECTOR
    return {
        "speed_kmh": current["wind_speed_10m"],
        "gust_kmh": current["wind_gusts_10m"],
        "direction_deg": direction,
        "sector": "E/NE" if low <= direction < high else "W/SW",
        "timestamp": current["time"],
        "request_url": url,
    }


def get_visibility_conditions():
    current, url = _open_meteo_current(["visibility", "is_day"])
    return {
        "visibility_m": current["visibility"],
        "is_day": bool(current["is_day"]),
        "timestamp": current["time"],
        "request_url": url,
    }


if __name__ == "__main__":
    print("kingston flow:", get_kingston_flowrate())
    print("richmond tide:", get_richmond_tide_chart())
    print("wind:", get_wind_conditions())
    print("visibility:", get_visibility_conditions())
