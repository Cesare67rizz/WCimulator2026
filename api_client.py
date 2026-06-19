"""
api_client.py — API-Football (api-sports.io) wrapper with 15-minute caching.

Usage:
    from api_client import get_todays_fixtures, get_odds, get_league_info

Key design decisions:
- League ID is NOT hardcoded. Call get_league_info() first to resolve it.
- Odds are only fetched if the coverage object confirms availability.
- Responses are cached to a local JSON file with a 15-minute TTL.
"""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

load_dotenv()

API_KEY = os.getenv("API_FOOTBALL_KEY", "")
BASE_URL = "https://v3.football.api-sports.io"
CACHE_DIR = Path(__file__).parent / ".cache"
CACHE_TTL = 15 * 60  # 15 minutes in seconds

CACHE_DIR.mkdir(exist_ok=True)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _headers() -> dict:
    if not API_KEY:
        raise ValueError(
            "API_FOOTBALL_KEY not set. Add it to your .env file."
        )
    return {
        "x-apisports-key": API_KEY,
        "Accept": "application/json",
    }


def _cache_path(key: str) -> Path:
    safe = key.replace("/", "_").replace("?", "_").replace("&", "_").replace("=", "_")
    return CACHE_DIR / f"{safe}.json"


def _load_cache(key: str) -> dict | None:
    """Return cached response if it exists and is < 15 minutes old."""
    p = _cache_path(key)
    if not p.exists():
        return None
    try:
        with open(p) as f:
            cached = json.load(f)
        age = time.time() - cached.get("_cached_at", 0)
        if age < CACHE_TTL:
            return cached["data"]
    except (json.JSONDecodeError, KeyError):
        pass
    return None


def _save_cache(key: str, data: dict) -> None:
    p = _cache_path(key)
    with open(p, "w") as f:
        json.dump({"_cached_at": time.time(), "data": data}, f)


def _get(endpoint: str, params: dict | None = None) -> dict:
    """Make a GET request with caching. Returns the full API response dict."""
    cache_key = endpoint + (json.dumps(params, sort_keys=True) if params else "")
    cached = _load_cache(cache_key)
    if cached is not None:
        return cached

    url = f"{BASE_URL}/{endpoint.lstrip('/')}"
    resp = requests.get(url, headers=_headers(), params=params or {}, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    _save_cache(cache_key, data)
    return data


# ---------------------------------------------------------------------------
# League discovery
# ---------------------------------------------------------------------------

def get_league_info(season: int = 2026) -> dict | None:
    """
    Search for the FIFA World Cup league entry for the given season.

    Returns a dict with keys:
        id, name, season, coverage, odds_available
    or None if not found.
    """
    data = _get("leagues", {"search": "World Cup", "season": season})
    leagues = data.get("response", [])

    # Find the FIFA World Cup (not a regional cup)
    for entry in leagues:
        league = entry.get("league", {})
        country = entry.get("country", {})
        name = league.get("name", "")
        country_name = country.get("name", "")

        # FIFA World Cup is listed under "World" country
        if "World Cup" in name and country_name == "World":
            # Check seasons list for our target season
            seasons = entry.get("seasons", [])
            for s in seasons:
                if s.get("year") == season:
                    coverage = s.get("coverage", {})
                    fixtures_cov = coverage.get("fixtures", {})
                    odds_available = coverage.get("odds", False)
                    return {
                        "id": league.get("id"),
                        "name": name,
                        "season": season,
                        "coverage": coverage,
                        "odds_available": odds_available,
                        "live_available": fixtures_cov.get("live", False),
                        "scores_available": fixtures_cov.get("score", False),
                    }

    return None


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def get_todays_fixtures(league_id: int, season: int = 2026) -> list[dict]:
    """
    Fetch today's fixtures for the given league/season.

    Returns a list of fixture dicts, each containing:
        fixture_id, date, status, home_team, away_team,
        home_score, away_score, elapsed
    """
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    data = _get("fixtures", {
        "date": today,
        "league": league_id,
        "season": season,
    })

    fixtures = []
    for entry in data.get("response", []):
        fix = entry.get("fixture", {})
        teams = entry.get("teams", {})
        goals = entry.get("goals", {})
        status = fix.get("status", {})

        fixtures.append({
            "fixture_id": fix.get("id"),
            "date": fix.get("date"),
            "venue": fix.get("venue", {}).get("name", ""),
            "status_short": status.get("short", ""),
            "status_long": status.get("long", ""),
            "elapsed": status.get("elapsed"),
            "home_team": teams.get("home", {}).get("name", ""),
            "home_logo": teams.get("home", {}).get("logo", ""),
            "away_team": teams.get("away", {}).get("name", ""),
            "away_logo": teams.get("away", {}).get("logo", ""),
            "home_score": goals.get("home"),
            "away_score": goals.get("away"),
        })

    return fixtures


# ---------------------------------------------------------------------------
# Odds
# ---------------------------------------------------------------------------

def get_odds(fixture_id: int) -> dict | None:
    """
    Fetch Match Winner odds for a fixture.

    Returns a dict:
        {
            "home_win": float,   # decimal odds
            "draw":     float,
            "away_win": float,
        }
    or None if no odds are available.
    """
    data = _get("odds", {"fixture": fixture_id, "bet": 1})  # bet=1 = Match Winner
    responses = data.get("response", [])
    if not responses:
        return None

    for bookmaker_entry in responses[0].get("bookmakers", []):
        for bet in bookmaker_entry.get("bets", []):
            if bet.get("name") == "Match Winner":
                values = {v["value"]: float(v["odd"]) for v in bet.get("values", [])}
                home = values.get("Home")
                draw = values.get("Draw")
                away = values.get("Away")
                if home and draw and away:
                    return {"home_win": home, "draw": draw, "away_win": away}

    return None


# ---------------------------------------------------------------------------
# Convenience: load everything for today
# ---------------------------------------------------------------------------

def get_todays_data() -> dict:
    """
    Top-level function called by app.py.

    Returns:
        {
            "league": dict | None,
            "fixtures": list[dict],
            "odds": dict[fixture_id -> dict | None],   # keyed by fixture_id (str)
            "error": str | None,
        }
    """
    result = {"league": None, "fixtures": [], "odds": {}, "error": None}

    if not API_KEY:
        result["error"] = "API key not configured. Add API_FOOTBALL_KEY to your .env file."
        return result

    try:
        league = get_league_info(season=2026)
        result["league"] = league

        if league is None:
            result["error"] = (
                "Could not find FIFA World Cup 2026 in API-Football. "
                "The tournament may not be listed yet for this season."
            )
            return result

        fixtures = get_todays_fixtures(league["id"], season=2026)
        result["fixtures"] = fixtures

        if league.get("odds_available"):
            for fix in fixtures:
                fid = fix["fixture_id"]
                if fid:
                    result["odds"][str(fid)] = get_odds(fid)
        # If odds aren't in coverage, result["odds"] stays empty — app handles gracefully

    except requests.HTTPError as e:
        result["error"] = f"API error: {e.response.status_code} — {e.response.text[:200]}"
    except requests.ConnectionError:
        result["error"] = "Network error: could not reach api-sports.io"
    except ValueError as e:
        result["error"] = str(e)

    return result


if __name__ == "__main__":
    # Quick smoke test — prints league info without needing fixtures today
    if not API_KEY:
        print("No API key found. Set API_FOOTBALL_KEY in .env and re-run.")
    else:
        print("Looking up FIFA World Cup 2026 league info...")
        info = get_league_info(2026)
        if info:
            print(f"  League ID : {info['id']}")
            print(f"  Name      : {info['name']}")
            print(f"  Season    : {info['season']}")
            print(f"  Odds      : {'✓ available' if info['odds_available'] else '✗ not on free plan'}")
            print(f"  Live      : {'✓' if info['live_available'] else '✗'}")
        else:
            print("  Not found for 2026 season. Check if the tournament is listed yet.")
