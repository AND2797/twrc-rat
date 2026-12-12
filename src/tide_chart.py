"""
geometry for the tide level chart (inline SVG in the template).

pure functions: takes the dict from twrc_risk_calculator.get_richmond_tide_chart()
and returns positions / labels; no HTTP calls.
"""
import math
from datetime import timedelta

from twrc_risk_calculator import HW_WINDOW

WIDTH, HEIGHT = 720, 260
MARGIN = {"top": 26, "right": 16, "bottom": 26, "left": 40}
X_TICK_EVERY_HOURS = 6
FUTURE_PADDING = timedelta(minutes=30)
CHAR_WIDTH = 6.2  # rough px per character at the chart's 11px font, for label placement


def _scale(domain_low, domain_high, range_low, range_high):
    span = domain_high - domain_low

    def to_range(value):
        return range_low + (value - domain_low) / span * (range_high - range_low)

    return to_range


def _x_ticks(start, end, x):
    tick = start.replace(minute=0, second=0, microsecond=0)
    while tick < start or tick.hour % X_TICK_EVERY_HOURS:
        tick += timedelta(hours=1)
    ticks = []
    while tick <= end:
        label = tick.strftime("%d %b") if tick.hour == 0 else tick.strftime("%H:%M")
        ticks.append({"x": x(tick), "label": label, "iso": tick.isoformat()})
        tick += timedelta(hours=X_TICK_EVERY_HOURS)
    return ticks


def _label_x(anchor_x, text, left, right):
    """centre a label on anchor_x, shifted so it stays inside [left, right]."""
    half = len(text) * CHAR_WIDTH / 2
    return min(max(anchor_x, left + half), right - half)


def _avoid_line(label_x, text, line_x, gap=6):
    """move a centred label off a vertical line, to whichever side it is mostly on already."""
    half = len(text) * CHAR_WIDTH / 2
    if abs(label_x - line_x) >= half + gap:
        return label_x
    return line_x - half - gap if label_x < line_x else line_x + half + gap


def build_tide_chart(tide, now):
    readings = tide["readings"]
    last_hw, next_hw = tide["last_high_water"], tide["next_high_water"]

    start = readings[0]["timestamp"]
    end = max(next_hw, now) + FUTURE_PADDING
    values = [r["value"] for r in readings]
    y_low, y_high = math.floor(min(values)), math.ceil(max(values))
    if y_low == y_high:
        y_high += 1

    left, right = MARGIN["left"], WIDTH - MARGIN["right"]
    top, bottom = MARGIN["top"], HEIGHT - MARGIN["bottom"]
    x_num = _scale(0, (end - start).total_seconds(), left, right)

    def x(t):
        return round(x_num((t - start).total_seconds()), 1)

    y_num = _scale(y_low, y_high, bottom, top)

    def y(v):
        return round(y_num(v), 1)

    points = [
        {"x": x(r["timestamp"]), "y": y(r["value"]),
         "time": r["timestamp"].strftime("%H:%M UTC"), "iso": r["timestamp"].isoformat(), "value": r["value"]}
        for r in readings
    ]
    line_path = "M" + " L".join(f"{p['x']},{p['y']}" for p in points)

    # RAT tide windows: flood = 2h before HW, ebb = 2h after HW, lock closed in between
    windows = []
    for kind, w_start, w_end in [
        ("flood", last_hw - HW_WINDOW, last_hw),
        ("ebb", last_hw, last_hw + HW_WINDOW),
        ("flood", next_hw - HW_WINDOW, next_hw),
    ]:
        w_start, w_end = max(w_start, start), min(w_end, end)
        if w_end > w_start:
            windows.append({"kind": kind, "x": x(w_start), "width": round(x(w_end) - x(w_start), 1),
                            "label_x": round((x(w_start) + x(w_end)) / 2, 1)})
    now_x = x(now)
    lock_closed_label_x = _avoid_line(
        round((x(last_hw + HW_WINDOW) + x(next_hw - HW_WINDOW)) / 2, 1), "lock closed", now_x
    )

    hw_reading = next(r for r in readings if r["timestamp"] == last_hw)
    hw_label = f"HW {last_hw.strftime('%H:%M')}"
    next_hw_label = f"next HW ~{next_hw.strftime('%H:%M')} (est.)"

    return {
        "width": WIDTH, "height": HEIGHT,
        "left": left, "right": right, "top": top, "bottom": bottom,
        "line_path": line_path,
        "points": points,
        "x_ticks": _x_ticks(start, end, x),
        "y_ticks": [{"y": y(v), "label": str(v)} for v in range(y_low, y_high + 1)],
        "windows": windows,
        "lock_closed_label_x": lock_closed_label_x,
        "hw": {"x": x(last_hw), "y": y(hw_reading["value"]), "label": hw_label, "iso": last_hw.isoformat(),
               "label_x": _label_x(x(last_hw), hw_label, left, right)},
        "next_hw": {"x": x(next_hw), "label": next_hw_label, "iso": next_hw.isoformat(),
                    "label_x": _label_x(x(next_hw), next_hw_label, left, right)},
        "now": {"x": now_x, "anchor": "end" if now_x + 40 > right else "start",
                "label_x": now_x - 4 if now_x + 40 > right else now_x + 4},
        "rows": [{"timestamp": r["timestamp"], "value": r["value"]} for r in reversed(readings)],
    }
