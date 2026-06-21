"""
espn_client.py — Fetch today's World Cup fixtures from ESPN's free public API.
No API key required.
"""

from __future__ import annotations

import requests
from datetime import date

ESPN_SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/soccer/fifa.world/scoreboard"

_STATUS_MAP = {
    "STATUS_SCHEDULED":    "NS",
    "STATUS_IN_PROGRESS":  "1H",
    "STATUS_HALFTIME":     "HT",
    "STATUS_END_PERIOD":   "HT",
    "STATUS_FINAL":        "FT",
    "STATUS_FULL_TIME":    "FT",
    "STATUS_POSTPONED":    "PST",
    "STATUS_CANCELED":     "CANC",
    "STATUS_ABANDONED":    "CANC",
    "STATUS_DELAYED":      "PST",
    "STATUS_EXTRA_TIME":   "ET",
    "STATUS_PENALTY":      "P",
    "STATUS_FINAL_PEN":    "PEN",
    "STATUS_FINAL_AET":    "AET",
}

# Flag emojis by ESPN team abbreviation
FLAG = {
    "USA": "🇺🇸", "AUS": "🇦🇺", "MAR": "🇲🇦", "SCO": "🏴󠁧󠁢󠁳󠁣󠁴󠁿",
    "BRA": "🇧🇷", "HAI": "🇭🇹", "TUR": "🇹🇷", "PAR": "🇵🇾",
    "FRA": "🇫🇷", "SEN": "🇸🇳", "NOR": "🇳🇴", "IRQ": "🇮🇶",
    "ARG": "🇦🇷", "ALG": "🇩🇿", "ESP": "🇪🇸", "GER": "🇩🇪",
    "ENG": "🏴󠁧󠁢󠁥󠁮󠁧󠁿", "POR": "🇵🇹", "ITA": "🇮🇹", "NED": "🇳🇱",
    "BEL": "🇧🇪", "CRO": "🇭🇷", "MEX": "🇲🇽", "JPN": "🇯🇵",
    "KOR": "🇰🇷", "URU": "🇺🇾", "COL": "🇨🇴", "ECU": "🇪🇨",
    "CAN": "🇨🇦", "RSA": "🇿🇦", "GHA": "🇬🇭", "EGY": "🇪🇬",
    "TUN": "🇹🇳", "NGA": "🇳🇬", "POL": "🇵🇱", "SUI": "🇨🇭",
    "SWE": "🇸🇪", "DEN": "🇩🇰", "AUT": "🇦🇹", "UKR": "🇺🇦",
    "SRB": "🇷🇸", "SVK": "🇸🇰", "CZE": "🇨🇿", "HUN": "🇭🇺",
    "ROM": "🇷🇴", "GRE": "🇬🇷", "IRN": "🇮🇷", "SAU": "🇸🇦",
    "QAT": "🇶🇦", "UAE": "🇦🇪", "NZL": "🇳🇿", "CHN": "🇨🇳",
    "JOR": "🇯🇴", "BOL": "🇧🇴", "VEN": "🇻🇪", "CRC": "🇨🇷",
    "PAN": "🇵🇦", "HON": "🇭🇳", "GTM": "🇬🇹", "JAM": "🇯🇲",
    "TRI": "🇹🇹", "CUB": "🇨🇺", "SLV": "🇸🇻", "CMR": "🇨🇲",
    "MLI": "🇲🇱", "SLE": "🇸🇱", "GAB": "🇬🇦", "ZIM": "🇿🇼",
    "TAH": "🇵🇫", "FIJ": "🇫🇯", "PNG": "🇵🇬", "SOL": "🇸🇧",
    "PER": "🇵🇪", "CHI": "🇨🇱", "COD": "🇨🇩",
}


def _ml_to_prob(ml_str) -> float:
    ml = float(ml_str)
    return 100.0 / (ml + 100.0) if ml > 0 else abs(ml) / (abs(ml) + 100.0)


def _ml_to_decimal(ml_str) -> float:
    """American moneyline → European decimal odds."""
    ml = float(ml_str)
    if ml > 0:
        return round(ml / 100.0 + 1, 2)
    else:
        return round(100.0 / abs(ml) + 1, 2)


def _normalize(h: float, d: float, a: float) -> tuple[float, float, float]:
    total = h + d + a
    if total == 0:
        return 1 / 3, 1 / 3, 1 / 3
    return h / total, d / total, a / total


def get_todays_data() -> dict:
    today = date.today().strftime("%Y%m%d")

    try:
        resp = requests.get(ESPN_SCOREBOARD, params={"dates": today}, timeout=10)
        resp.raise_for_status()
        raw = resp.json()
    except Exception as exc:
        return {"error": f"ESPN API error: {exc}"}

    events = raw.get("events", [])
    fixtures: list[dict] = []
    espn_odds: dict[str, dict] = {}

    for event in events:
        comp = event.get("competitions", [{}])[0]

        # Status
        status_obj = comp.get("status", {})
        status_type = status_obj.get("type", {})
        status_name = status_type.get("name", "STATUS_SCHEDULED")
        state = status_type.get("state", "pre")
        status_short = _STATUS_MAP.get(status_name, "NS")

        elapsed: int | None = None
        display_clock = status_obj.get("displayClock", "")
        if "'" in display_clock:
            try:
                elapsed = int(display_clock.replace("'", "").strip())
                if status_short == "1H" and elapsed and elapsed > 45:
                    status_short = "2H"
            except ValueError:
                pass

        # Teams
        competitors = comp.get("competitors", [])
        home_comp = next((c for c in competitors if c.get("homeAway") == "home"), {})
        away_comp = next((c for c in competitors if c.get("homeAway") == "away"), {})

        home_team_data = home_comp.get("team", {})
        away_team_data = away_comp.get("team", {})

        home_team = home_team_data.get("displayName", "")
        away_team = away_team_data.get("displayName", "")
        home_abbr = home_team_data.get("abbreviation", "")
        away_abbr = away_team_data.get("abbreviation", "")
        home_logo = home_team_data.get("logo", "")
        away_logo = away_team_data.get("logo", "")

        home_score: int | None = None
        away_score: int | None = None
        if state in ("in", "post"):
            try:
                home_score = int(home_comp.get("score", 0))
                away_score = int(away_comp.get("score", 0))
            except (ValueError, TypeError):
                pass

        venue = (
            comp.get("venue", {}).get("fullName")
            or event.get("venue", {}).get("displayName", "")
        )

        fix_id = str(event.get("id", ""))

        # Broadcast info
        broadcasts = comp.get("broadcasts", [{}])
        tv = ", ".join(broadcasts[0].get("names", [])) if broadcasts else ""

        fixtures.append({
            "fixture_id":   fix_id,
            "home_team":    home_team,
            "away_team":    away_team,
            "home_abbr":    home_abbr,
            "away_abbr":    away_abbr,
            "home_logo":    home_logo,
            "away_logo":    away_logo,
            "date":         event.get("date", ""),
            "status_short": status_short,
            "elapsed":      elapsed,
            "venue":        venue,
            "tv":           tv,
            "home_score":   home_score,
            "away_score":   away_score,
        })

        # Odds
        odds_list = comp.get("odds", [])
        o = next((x for x in odds_list if x is not None), None) if odds_list else None
        if o is not None:
            ml = o.get("moneyline", {})
            home_ml = ml.get("home", {}).get("close", {}).get("odds")
            away_ml = ml.get("away", {}).get("close", {}).get("odds")
            draw_raw = o.get("drawOdds", {})
            draw_ml = draw_raw.get("moneyLine")

            if home_ml is not None and away_ml is not None and draw_ml is not None:
                try:
                    hp = _ml_to_prob(home_ml)
                    ap = _ml_to_prob(away_ml)
                    dp = _ml_to_prob(draw_ml)
                    hp, dp, ap = _normalize(hp, dp, ap)
                    home_dec = _ml_to_decimal(home_ml)
                    away_dec = _ml_to_decimal(away_ml)
                    # draw_ml from ESPN is an int like 295, meaning +295
                    draw_dec = _ml_to_decimal(draw_ml if float(draw_ml) < 0 else f"+{draw_ml}")
                    espn_odds[fix_id] = {
                        "home_team":     home_team,
                        "away_team":     away_team,
                        "home_abbr":     home_abbr,
                        "away_abbr":     away_abbr,
                        "home_win_prob": round(hp, 4),
                        "draw_prob":     round(dp, 4),
                        "away_win_prob": round(ap, 4),
                        "home_dec":      home_dec,
                        "draw_dec":      draw_dec,
                        "away_dec":      away_dec,
                    }
                except (ValueError, TypeError):
                    pass

    return {
        "league": {
            "name":           "FIFA World Cup 2026",
            "id":             606,
            "season":         2026,
            "odds_available": bool(espn_odds),
        },
        "fixtures":  fixtures,
        "odds":      {},
        "espn_odds": espn_odds,
        "error":     None,
        "flags":     FLAG,
    }
