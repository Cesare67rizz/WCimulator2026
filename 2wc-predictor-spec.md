# World Cup Predictor — Build Spec

**Goal:** A personal Streamlit dashboard showing (1) historical World Cup data, (2) today's live fixtures/news, (3) a simple predictor that compares your model's win probability to bookmaker odds to flag value bets.

This is a personal, informational tool — not financial/betting advice. Keep all "best bet" output framed as probability comparison, not as a recommendation to stake money.

---

## Stack
- Python 3.11+
- Streamlit (UI)
- SQLite (storage)
- `requests` (API calls)
- `feedparser` (RSS news, no API key needed)
- API-Football (api-sports.io) — free tier, ~100 requests/day

## Setup
1. Create free account at https://www.api-football.com/ → get API key
2. `pip install streamlit requests feedparser pandas python-dotenv`
3. Store key in `.env` as `API_FOOTBALL_KEY=...` (never commit this file)

## File structure
```
wc-predictor/
├── app.py              # Streamlit UI — entry point
├── api_client.py        # wraps API-Football calls, with caching
├── predictor.py          # Elo-based model + value-bet comparison
├── news.py                  # RSS fetch + parse per team
├── db.py                       # SQLite setup + historical data loader
├── data/
│   └── historical_matches.csv   # 2014/2018/2022 WC results (seed data)
├── .env
└── requirements.txt
```

## Components

### 1. Historical data (`db.py`)
- Load a CSV of 2014/2018/2022 World Cup match results (date, teams, score, stage) into SQLite once on first run.
- Prefer pulling a ready-made CSV dataset from a public GitHub repo (search GitHub for "FIFA World Cup matches dataset csv") and downloading directly from its raw.githubusercontent.com link — avoid scraping Wikipedia tables, their formatting is inconsistent across years.
- If no suitable dataset is found, ask me before scraping anything manually.
- Table: `matches(year, stage, home_team, away_team, home_score, away_score, date)`

### 2. Live layer (`api_client.py`)
- **Do not hardcode the World Cup league ID.** League IDs vary by provider and competition edition. First call `/leagues?search=World Cup` (or check the API-Football dashboard) to confirm the correct `league` and `season` (2026) values before writing any fixture-fetching code.
- Once confirmed, check the `coverage` object returned by the leagues endpoint to verify odds are actually included on the free plan for this competition — if not, skip the odds call gracefully and show model probability only (no market comparison) until/unless upgrading.
- Function `get_todays_fixtures()` → `/fixtures?date=YYYY-MM-DD&league={confirmed_id}&season=2026`
- Function `get_odds(fixture_id)` → `/odds?fixture=...` (only if coverage confirms availability)
- **Cache responses for 15 min** (free tier rate limit) — use `functools.lru_cache` with a time-bucketed key, or just write to a local JSON cache file with a timestamp check.

### 3. News (`news.py`)
- Pull from 2-3 RSS feeds (BBC Sport football, ESPN soccer)
- Filter headlines by matching team name substrings against today's fixture list
- No API key needed — `feedparser.parse(url)`

### 4. Predictor (`predictor.py`)
- Build a simple **Elo rating system** seeded from historical results (each team starts ~1500, adjust after each historical match using standard Elo K-factor ~20-30, with a home-advantage bonus ~50-100 points)
- For today's fixture: Elo difference → win probability via standard logistic formula
- Convert bookmaker decimal odds → implied probability (`1/odds`, normalized to remove the bookmaker margin across the three outcomes)
- **Value flag**: if your model's probability for an outcome is meaningfully higher than the market's implied probability, flag it as "model favors this more than the market does" — frame as a probability gap, not a tip.

### 5. UI (`app.py`)
- Tab 1: Today's matches — fixture cards with kickoff time, live score if in progress, odds, model probability side-by-side
- Tab 2: Team news — headlines grouped by team
- Tab 3: Historical — searchable table/filter of past 3 World Cups by team or stage

## Build order (recommended for Claude Code session)
1. `db.py` + seed historical data — verify it loads
2. `api_client.py` — test against real API key, confirm today's fixtures return
3. `predictor.py` — build Elo from historical data, sanity check probabilities sum to ~1
4. `news.py` — test RSS parsing
5. `app.py` — wire it all together
6. Run locally: `streamlit run app.py`

## Notes
- Free tier API-Football caps requests/day — cache aggressively, don't poll in a tight loop.
- Keep the language around odds informational/probabilistic, not prescriptive.
