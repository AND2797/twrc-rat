"""
TWRC risk assessment table (RAT), transcribed from rat.avif.

each row has bands: {"score", "text", "low", "high"}; low/high of None = open end.
a value on an edge shared by two bands goes to the higher-score band
(see risk_scoring.match_band).
"""


def _band(score, text, low, high):
    return {"score": score, "text": text, "low": low, "high": high}


river_flow_risk = {
    "title": "River flow conditions",
    "unit": "flow rate in m3/s at Kingston",
    "note": "the numbers in this table refer to the actual flow rate applicable for the duration of the outing",
    "rows": {
        "flood": {
            "label": "Flood (incoming) - 2 hrs before high tide",
            "bands": [
                _band(0, "< 180", None, 180),
                _band(1, "180-220", 180, 220),
                _band(2, "220-240", 220, 240),
                _band(3, "240-260", 240, 260),
                _band(4, "260-280", 260, 280),
                _band(5, "> 280", 280, None),
            ],
        },
        "richmond_lock_closed": {
            "label": "Richmond lock closed",
            "bands": [
                _band(0, "< 100", None, 100),
                _band(1, "100-140", 100, 140),
                _band(2, "140-160", 140, 160),
                _band(3, "160-180", 160, 180),
                _band(4, "180-200", 180, 200),
                _band(5, "> 200", 200, None),
            ],
        },
        "ebb": {
            "label": "Ebb (flowing out) - 2 hrs after high tide",
            "bands": [
                _band(0, "< 60", None, 60),
                _band(1, "60-100", 60, 100),
                _band(2, "100-120", 100, 120),
                _band(3, "120-140", 120, 140),
                _band(4, "140-160", 140, 160),
                _band(5, "> 160", 160, None),
            ],
        },
    },
}

wind_risk = {
    "title": "Wind conditions",
    "unit": "speed and direction - gusts in km/h",
    "rows": {
        "W/SW": {
            "label": "Wind direction: W/SW",
            "bands": [
                _band(0, "Light (< 50)", None, 50),
                _band(1, "Windy (50-60)", 50, 60),
                _band(2, "Strong (60-70)", 60, 70),
                _band(5, "Storm (> 70)", 70, None),
            ],
        },
        "E/NE": {
            "label": "E/NE (can cause rough water)",
            "bands": [
                _band(0, "Breeze (< 40)", None, 40),
                _band(1, "Light wind (40-50)", 40, 50),
                _band(2, "Windy (50-60)", 50, 60),
                _band(5, "Strong (> 60)", 60, None),
            ],
        },
    },
}

visibility_risk = {
    "title": "Visibility conditions",
    "unit": "",
    "rows": {
        "fog_mist_rain": {
            "label": "Fog/mist/rain visibility",
            "bands": [
                _band(0, "> 180 m", 180, None),
                _band(1, "100-180 m (lights required)", 100, 180),
                _band(5, "< 100 m - No Rowing", None, 100),
            ],
        },
        "lighting": {
            "label": "Lighting",
            # categorical: matched by "match" instead of low/high
            "bands": [
                {"score": 0, "text": "Day", "match": "day"},
                {"score": 1, "text": "Low light/Night", "match": "low light/night"},
            ],
        },
    },
}

# restriction tiers, as in the RAT key
restriction_key = {
    "none": "No special restrictions applied",
    "tier1": "Tier 1 restrictions apply. Experienced single scullers only. Turning at Glovers recommended.",
    "tier2": "Tier 2 restrictions apply. Larger boats only. Turning at Glovers mandatory.",
    "no_rowing": "No rowing",
}

# total risk score (column 0-5) -> (tier, text) per rower category
_NO = ("no_rowing", "")
restrictions = [
    {"category": "Novice Junior",
     "cells": [("none", ""), _NO, _NO, _NO, _NO, _NO]},
    {"category": "Experienced Junior",
     "cells": [("none", ""), ("tier1", "4 Blades"), _NO, _NO, _NO, _NO]},
    {"category": "L2R/Dev Improvers",
     "cells": [("none", ""), _NO, _NO, _NO, _NO, _NO]},
    {"category": "Development/Club Squad",
     "cells": [("none", ""), ("tier1", "4 Blades"), _NO, _NO, _NO, _NO]},
    {"category": "New Senior/Masters",
     "cells": [("none", ""), ("tier1", "4 Blades"), ("tier2", "4x/8+"), _NO, _NO, _NO]},
    {"category": "Experienced Senior/Masters",
     "cells": [("none", ""), ("tier1", "1x ok"), ("tier2", "4 Blades"), ("tier2", "4x/8+"),
               ("tier2", "8+"), _NO]},
    {"category": "Uncoached outings (experienced crews)",
     "cells": [("none", "Level 1 sign off"), ("tier1", "Level 2 sign off"), ("tier2", "4 Blades L2"),
               ("tier2", "8+ L2 Cox"), _NO, _NO]},
]
