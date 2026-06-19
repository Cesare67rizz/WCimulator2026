"""
predictor.py — Elo-based match predictor + value-bet comparison.

Elo system:
- All teams start at 1500.
- K-factor: 30 for group stage, 40 for knockouts (higher stakes).
- Home advantage: +75 Elo points applied to the notional home team.
  (WC matches are on neutral ground, so this is set to 0 unless we
   want to model host-nation advantage.)
- Ratings are seeded by replaying all historical matches in date order.

Win probability:
- Uses the standard Elo logistic formula:
    E_A = 1 / (1 + 10^((R_B - R_A) / 400))
- For a draw, we use the Bradley-Terry extension where draw probability
  is estimated from the closeness of ratings.

Value bet detection:
- Convert bookmaker decimal odds to implied probability (1/odd).
- Remove the overround (margin) by normalising across all three outcomes.
- If model_prob > market_prob + threshold, flag as "model favours this".
"""

from __future__ import annotations

import math
from pathlib import Path
from db import get_all_matches, init_db, DB_PATH

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_ELO = 1500.0
K_GROUP = 30.0
K_KNOCKOUT = 40.0
HOME_ADVANTAGE = 0.0  # WC is on neutral ground; set >0 only for host-nation games
VALUE_THRESHOLD = 0.05  # 5 pp gap to flag as a value discrepancy

KNOCKOUT_STAGES = {
    "Round of 16", "Quarterfinal", "Quarterfinals",
    "Semifinal", "Semifinals", "Third Place", "Final",
}


# ---------------------------------------------------------------------------
# Elo engine
# ---------------------------------------------------------------------------

def _k_factor(stage: str) -> float:
    return K_KNOCKOUT if stage in KNOCKOUT_STAGES else K_GROUP


def _expected(rating_a: float, rating_b: float) -> float:
    """Expected score for team A against team B."""
    return 1.0 / (1.0 + 10.0 ** ((rating_b - rating_a) / 400.0))


def _update(rating: float, expected: float, actual: float, k: float) -> float:
    return rating + k * (actual - expected)


def build_elo_ratings(matches: list[dict] | None = None) -> dict[str, float]:
    """
    Replay historical matches in chronological order and return a
    dict of {team_name: elo_rating}.
    """
    if matches is None:
        matches = get_all_matches()

    # Sort by date (then id for ties)
    matches = sorted(matches, key=lambda m: (m["date"], m["id"]))

    ratings: dict[str, float] = {}

    for m in matches:
        home = m["home_team"]
        away = m["away_team"]
        hs = m["home_score"]
        as_ = m["away_score"]

        r_h = ratings.get(home, DEFAULT_ELO) + HOME_ADVANTAGE
        r_a = ratings.get(away, DEFAULT_ELO)

        e_h = _expected(r_h, r_a)
        e_a = 1.0 - e_h

        # Actual outcome: 1 = win, 0.5 = draw, 0 = loss
        if hs > as_:
            s_h, s_a = 1.0, 0.0
        elif hs < as_:
            s_h, s_a = 0.0, 1.0
        else:
            s_h, s_a = 0.5, 0.5

        k = _k_factor(m["stage"])
        new_r_h = _update(ratings.get(home, DEFAULT_ELO), e_h, s_h, k)
        new_r_a = _update(ratings.get(away, DEFAULT_ELO), e_a, s_a, k)

        ratings[home] = new_r_h
        ratings[away] = new_r_a

    return ratings


# ---------------------------------------------------------------------------
# Match probability
# ---------------------------------------------------------------------------

def _draw_prob(elo_diff: float) -> float:
    """
    Estimate draw probability from Elo difference.
    Empirically, ~25-30% of WC matches end in draws; this peaks near 0 diff.
    We use a Gaussian approximation.
    """
    max_draw = 0.28
    return max_draw * math.exp(-(elo_diff ** 2) / (2 * 200 ** 2))


def predict_match(
    home_team: str,
    away_team: str,
    ratings: dict[str, float] | None = None,
) -> dict:
    """
    Predict probabilities for home win / draw / away win.

    Returns:
        {
            "home_team": str,
            "away_team": str,
            "home_elo": float,
            "away_elo": float,
            "home_win_prob": float,
            "draw_prob": float,
            "away_win_prob": float,
        }
    """
    if ratings is None:
        ratings = build_elo_ratings()

    r_h = ratings.get(home_team, DEFAULT_ELO)
    r_a = ratings.get(away_team, DEFAULT_ELO)

    raw_home = _expected(r_h, r_a)  # prob home wins if no draws existed
    elo_diff = r_h - r_a

    draw = _draw_prob(elo_diff)

    # Scale home/away probs to leave room for draw
    remaining = 1.0 - draw
    home_win = raw_home * remaining
    away_win = (1.0 - raw_home) * remaining

    return {
        "home_team": home_team,
        "away_team": away_team,
        "home_elo": round(r_h, 1),
        "away_elo": round(r_a, 1),
        "home_win_prob": round(home_win, 4),
        "draw_prob": round(draw, 4),
        "away_win_prob": round(away_win, 4),
    }


# ---------------------------------------------------------------------------
# Bookmaker implied probability + value detection
# ---------------------------------------------------------------------------

def implied_probs(odds: dict | None) -> dict | None:
    """
    Convert decimal odds to normalised implied probabilities.

    Removes bookmaker overround so probabilities sum to 1.0.

    Input:  {"home_win": 2.5, "draw": 3.2, "away_win": 2.8}
    Output: {"home_win": 0.xx, "draw": 0.xx, "away_win": 0.xx}
    """
    if not odds:
        return None
    try:
        raw = {k: 1.0 / v for k, v in odds.items() if v > 0}
        total = sum(raw.values())
        return {k: round(v / total, 4) for k, v in raw.items()}
    except (ZeroDivisionError, TypeError):
        return None


def value_flags(model: dict, market: dict | None) -> dict:
    """
    Compare model probabilities against market implied probabilities.

    Returns a dict with flags:
        {
            "home_win": None | "model_higher" | "market_higher",
            "draw":     ...,
            "away_win": ...,
        }
    and gaps (model - market, positive = model thinks more likely).
    """
    if not market:
        return {
            "home_win_flag": None, "home_win_gap": None,
            "draw_flag": None, "draw_gap": None,
            "away_win_flag": None, "away_win_gap": None,
        }

    mapping = [
        ("home_win", model["home_win_prob"], market.get("home_win", 0)),
        ("draw",     model["draw_prob"],      market.get("draw", 0)),
        ("away_win", model["away_win_prob"],  market.get("away_win", 0)),
    ]

    result = {}
    for key, m_prob, mkt_prob in mapping:
        gap = round(m_prob - mkt_prob, 4)
        if abs(gap) < VALUE_THRESHOLD:
            flag = "aligned"
        elif gap > 0:
            flag = "model_higher"
        else:
            flag = "market_higher"
        result[f"{key}_flag"] = flag
        result[f"{key}_gap"] = gap

    return result


def analyze_fixture(
    home_team: str,
    away_team: str,
    odds: dict | None = None,
    ratings: dict[str, float] | None = None,
) -> dict:
    """
    Full analysis for a single fixture.

    Returns combined prediction + market comparison dict.
    """
    pred = predict_match(home_team, away_team, ratings)
    market = implied_probs(odds)
    flags = value_flags(pred, market)

    return {
        **pred,
        "market_home_win": market.get("home_win") if market else None,
        "market_draw": market.get("draw") if market else None,
        "market_away_win": market.get("away_win") if market else None,
        **flags,
        "odds_available": market is not None,
    }


# ---------------------------------------------------------------------------
# CLI smoke test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys

    # Use temp DB for sandbox testing
    if not DB_PATH.exists():
        import db as _db
        _db.DB_PATH = Path("/tmp/test_wc.db")
        import importlib
        import db
        importlib.reload(db)

    ratings = build_elo_ratings()
    print(f"Teams rated: {len(ratings)}")
    print("\nTop 10 Elo ratings after 2022 WC:")
    top10 = sorted(ratings.items(), key=lambda x: -x[1])[:10]
    for team, elo in top10:
        print(f"  {team:<25} {elo:.1f}")

    print("\n--- Sample prediction: Argentina vs France ---")
    pred = analyze_fixture(
        "Argentina", "France",
        odds={"home_win": 2.4, "draw": 3.3, "away_win": 2.9},
        ratings=ratings,
    )
    print(f"  Model  — Home: {pred['home_win_prob']:.1%}  Draw: {pred['draw_prob']:.1%}  Away: {pred['away_win_prob']:.1%}")
    if pred["odds_available"]:
        print(f"  Market — Home: {pred['market_home_win']:.1%}  Draw: {pred['market_draw']:.1%}  Away: {pred['market_away_win']:.1%}")
        print(f"  Flags  — Home: {pred['home_win_flag']} ({pred['home_win_gap']:+.1%})")
    total = pred["home_win_prob"] + pred["draw_prob"] + pred["away_win_prob"]
    print(f"\n  Probs sum to: {total:.4f} ✓" if abs(total - 1.0) < 0.001 else f"\n  WARNING: probs sum to {total}")
