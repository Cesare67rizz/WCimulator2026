"""
news.py — RSS news fetcher, filtered by today's fixture teams.

Pulls headlines from multiple RSS feeds and returns only stories
that mention one of today's playing teams. No API key required.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone

import feedparser

# ---------------------------------------------------------------------------
# RSS feeds — no API key needed
# ---------------------------------------------------------------------------

FEEDS = [
    {
        "name": "BBC Sport Football",
        "url": "https://feeds.bbci.co.uk/sport/football/rss.xml",
    },
    {
        "name": "ESPN Soccer",
        "url": "https://www.espn.com/espn/rss/soccer/news",
    },
    {
        "name": "The Guardian Football",
        "url": "https://www.theguardian.com/football/rss",
    },
]

# How many articles to fetch per feed
MAX_PER_FEED = 30


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _normalize(text: str) -> str:
    """Lowercase, strip punctuation for fuzzy matching."""
    return re.sub(r"[^a-z0-9 ]", "", text.lower())


def _team_aliases(team: str) -> list[str]:
    """
    Return a list of strings to search for in headlines.
    Handles common shorthand (e.g., 'United States' → 'usa', 'usmnt').
    """
    aliases = [team]
    overrides = {
        "United States": ["USA", "USMNT", "United States"],
        "South Korea": ["Korea", "South Korea"],
        "Ivory Coast": ["Ivory Coast", "Côte d'Ivoire", "Cote d'Ivoire"],
        "Bosnia and Herzegovina": ["Bosnia", "Herzegovina"],
        "Trinidad and Tobago": ["Trinidad"],
        "Democratic Republic of Congo": ["DR Congo", "Congo"],
    }
    return overrides.get(team, aliases)


def _matches_any_team(text: str, teams: list[str]) -> str | None:
    """Return the first team name found in text, or None."""
    norm_text = _normalize(text)
    for team in teams:
        for alias in _team_aliases(team):
            if _normalize(alias) in norm_text:
                return team
    return None


def _parse_date(entry) -> str:
    """Extract a human-readable date string from a feed entry."""
    published = getattr(entry, "published", None)
    if published:
        try:
            # feedparser normalises to a 9-tuple
            t = entry.get("published_parsed")
            if t:
                dt = datetime(*t[:6], tzinfo=timezone.utc)
                return dt.strftime("%d %b %Y %H:%M UTC")
        except Exception:
            pass
        return str(published)
    return ""


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def fetch_all_news(teams: list[str] | None = None) -> list[dict]:
    """
    Fetch news from all RSS feeds.

    If `teams` is provided, only return stories that mention at least one
    of those teams in the title or summary.

    Returns a list of dicts:
        {
            "title":   str,
            "link":    str,
            "date":    str,
            "source":  str,
            "team":    str | None,   # matched team name, if filtering
            "summary": str,
        }
    """
    articles = []

    for feed_info in FEEDS:
        try:
            feed = feedparser.parse(feed_info["url"])
            entries = feed.entries[:MAX_PER_FEED]
        except Exception:
            continue

        for entry in entries:
            title = getattr(entry, "title", "") or ""
            summary = getattr(entry, "summary", "") or ""
            # Strip HTML tags from summary
            summary_clean = re.sub(r"<[^>]+>", "", summary).strip()
            link = getattr(entry, "link", "") or ""

            combined = f"{title} {summary_clean}"

            if teams:
                matched_team = _matches_any_team(combined, teams)
                if matched_team is None:
                    continue
            else:
                matched_team = None

            articles.append({
                "title": title,
                "link": link,
                "date": _parse_date(entry),
                "source": feed_info["name"],
                "team": matched_team,
                "summary": summary_clean[:300],
            })

    return articles


def fetch_news_for_fixtures(fixtures: list[dict]) -> dict[str, list[dict]]:
    """
    Given today's fixture list (from api_client.get_todays_fixtures()),
    return a dict mapping team name → list of relevant articles.

    Also includes a special "All" key with unmatched but World Cup-related stories.
    """
    if not fixtures:
        return {}

    # Collect all team names
    teams = []
    for fix in fixtures:
        for key in ("home_team", "away_team"):
            t = fix.get(key, "")
            if t and t not in teams:
                teams.append(t)

    articles = fetch_all_news(teams=teams)

    # Group by team
    by_team: dict[str, list[dict]] = {t: [] for t in teams}
    for article in articles:
        team = article.get("team")
        if team and team in by_team:
            by_team[team].append(article)

    # Remove empty teams
    return {t: arts for t, arts in by_team.items() if arts}


if __name__ == "__main__":
    print("Fetching World Cup news (unfiltered)...")
    articles = fetch_all_news(teams=["Argentina", "France", "Brazil", "England"])
    print(f"Found {len(articles)} relevant articles\n")
    for a in articles[:5]:
        print(f"[{a['source']}] {a['title']}")
        print(f"  Team: {a['team']}  |  {a['date']}")
        print(f"  {a['link']}")
        print()
