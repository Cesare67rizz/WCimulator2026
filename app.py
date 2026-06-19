"""
app.py — World Cup 2026 Predictor Dashboard
"""

from __future__ import annotations
import math
import streamlit as st
import pandas as pd
from datetime import datetime, timezone

import db
import espn_client
import predictor
import news as news_module

st.set_page_config(
    page_title="WC 2026 Predictor",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── CSS ───────────────────────────────────────────────────────────────────────
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800;900&display=swap');

* { font-family: 'Inter', sans-serif; }

/* App background */
.stApp {
    background: linear-gradient(160deg, #05080f 0%, #070c18 60%, #05080f 100%);
    color: #e8f0fe;
}
.block-container { padding-top: 1.2rem; max-width: 1000px; }

/* Sidebar */
[data-testid="stSidebar"] {
    background: linear-gradient(180deg, #070c18 0%, #0a1020 100%) !important;
    border-right: 1px solid rgba(100,180,255,0.12) !important;
}
[data-testid="stSidebar"] > div { padding-top: 1rem; }
[data-testid="stSidebarContent"] { padding: 0 12px; }

/* Radio nav */
[data-testid="stSidebar"] .stRadio > label { display: none; }
[data-testid="stSidebar"] .stRadio div[role="radiogroup"] { gap: 4px; }
[data-testid="stSidebar"] .stRadio div[role="radiogroup"] label {
    background: rgba(255,255,255,0.03);
    border-radius: 10px;
    padding: 10px 14px;
    color: #8899bb;
    font-weight: 600;
    font-size: 0.88em;
    border: 1px solid transparent;
    cursor: pointer;
    width: 100%;
    transition: all 0.15s;
}
[data-testid="stSidebar"] .stRadio div[role="radiogroup"] label:hover {
    background: rgba(100,180,255,0.08);
    color: #e8f0fe;
}
[data-testid="stSidebar"] .stRadio div[role="radiogroup"] label[data-checked="true"] {
    background: rgba(100,180,255,0.12) !important;
    border-color: rgba(100,180,255,0.3) !important;
    color: #7ec8ff !important;
}

/* Metrics */
[data-testid="stMetricValue"] { color: #7ec8ff !important; font-weight: 800 !important; }
[data-testid="stMetricLabel"] { color: #5a6a88 !important; font-size: 0.8em !important; }

/* Headings */
h1, h2, h3 { color: #e8f0fe !important; letter-spacing: -0.02em; }

/* Expander */
.streamlit-expanderHeader {
    background: rgba(100,180,255,0.05) !important;
    border-radius: 10px !important;
    color: #c0d4f0 !important;
    font-weight: 600 !important;
    border: 1px solid rgba(100,180,255,0.1) !important;
}

/* Dataframe */
.stDataFrame { border-radius: 12px; overflow: hidden; }

/* Divider */
hr { border-color: rgba(100,180,255,0.08) !important; margin: 16px 0; }
.stCaption { color: #5a6a88 !important; }
.stAlert { border-radius: 12px !important; }
</style>
""", unsafe_allow_html=True)

# ── Bootstrap DB ──────────────────────────────────────────────────────────────
@st.cache_resource
def _init():
    db.init_db()
    return True
_init()

# ── Data loaders ──────────────────────────────────────────────────────────────
@st.cache_data(ttl=900)
def load_todays_data():
    return espn_client.get_todays_data()

@st.cache_resource
def load_elo_ratings():
    return predictor.build_elo_ratings(db.get_all_matches())

@st.cache_data(ttl=900)
def load_news(teams: tuple):
    return news_module.fetch_news_for_fixtures([{"home_team": t, "away_team": ""} for t in teams])

@st.cache_data
def load_all_matches():
    return db.get_all_matches()

# ── Helpers ───────────────────────────────────────────────────────────────────
FLAGS = espn_client.FLAG

def flag(abbr):
    return FLAGS.get(abbr, "🏳️")

def kickoff_local(date_str):
    try:
        dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
        return dt.strftime("%H:%M UTC")
    except Exception:
        return date_str

def get_team_form(team, matches, n=5):
    games = [m for m in matches if m["home_team"] == team or m["away_team"] == team]
    games.sort(key=lambda m: m.get("date", ""), reverse=True)
    results = []
    for m in games[:n]:
        if m["home_team"] == team:
            r = "W" if m["home_score"] > m["away_score"] else "D" if m["home_score"] == m["away_score"] else "L"
        else:
            r = "W" if m["away_score"] > m["home_score"] else "D" if m["away_score"] == m["home_score"] else "L"
        results.append(r)
    return results

def form_score(results):
    if not results: return 50.0
    pts = sum(3 if r=="W" else 1 if r=="D" else 0 for r in results)
    return round(pts / (len(results)*3) * 100)

def form_label(score):
    if score >= 70: return "EXCELLENT FORM"
    if score >= 50: return "GOOD SHAPE"
    if score >= 30: return "AVERAGE SHAPE"
    return "POOR SHAPE"

def form_dots_html(results):
    icons = {"W": "🟢", "D": "🟡", "L": "🔴"}
    return " ".join(icons.get(r, "⬜") for r in results)

def confidence_bar_html(confidence):
    pct = min(max(confidence * 100, 2), 98)
    if confidence > 0.65:
        label, lc = "HIGH", "#7ec8ff"
    elif confidence > 0.45:
        label, lc = "MEDIUM", "#93c5fd"
    else:
        label, lc = "LOW", "#60a5fa"
    return (f'<div style="margin:14px 0 10px;">'
            f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:7px;">'
            f'<div style="font-size:0.68em;color:#5a6a88;letter-spacing:0.1em;font-weight:600;">🤖 AI CONFIDENCE</div>'
            f'<div style="color:{lc};font-size:0.7em;font-weight:800;letter-spacing:0.08em;">{label}</div>'
            f'</div>'
            f'<div style="background:linear-gradient(to right,#ef4444 0%,#facc15 45%,#7ec8ff 80%,#38bdf8 100%);border-radius:6px;height:7px;position:relative;">'
            f'<div style="position:absolute;left:{pct:.0f}%;transform:translateX(-50%);top:-5px;width:17px;height:17px;background:#fff;border-radius:50%;border:2.5px solid #05080f;box-shadow:0 0 8px rgba(126,200,255,0.6);"></div>'
            f'</div></div>')

def status_badge(status_short, elapsed=None):
    live = {"1H","2H","ET","P"}
    badges = {
        "NS":   ("🕐","Scheduled","#1e3a5f","#7ec8ff"),
        "1H":   ("🔴","1st Half","#7f1d1d","#fca5a5"),
        "HT":   ("⏸","Half Time","#78350f","#fcd34d"),
        "2H":   ("🔴","2nd Half","#7f1d1d","#fca5a5"),
        "ET":   ("🔴","Extra Time","#7f1d1d","#fca5a5"),
        "P":    ("🔴","Penalties","#7f1d1d","#fca5a5"),
        "FT":   ("✅","Full Time","#14532d","#86efac"),
        "AET":  ("✅","AET","#14532d","#86efac"),
        "PEN":  ("✅","Penalties","#14532d","#86efac"),
        "CANC": ("❌","Cancelled","#1f1f1f","#888"),
        "PST":  ("📅","Postponed","#1f1f1f","#888"),
    }
    icon, label, bg, fg = badges.get(status_short, ("","","#1f1f1f","#aaa"))
    if elapsed and status_short in live:
        label = f"{elapsed}'"
    return f'<span style="background:{bg};color:{fg};padding:3px 12px;border-radius:20px;font-size:0.75em;font-weight:700;">{icon} {label}</span>'

def match_card_html(fix, analysis, match_odds, h_form, a_form):
    home      = fix["home_team"]
    away      = fix["away_team"]
    hf        = flag(fix.get("home_abbr",""))
    af        = flag(fix.get("away_abbr",""))
    home_logo = fix.get("home_logo","")
    away_logo = fix.get("away_logo","")
    venue     = fix.get("venue","")
    tv        = fix.get("tv","")
    badge     = status_badge(fix.get("status_short","NS"), fix.get("elapsed"))

    hp = analysis.get("home_win_prob",0) or 0
    dp = analysis.get("draw_prob",0) or 0
    ap = analysis.get("away_win_prob",0) or 0
    conf = max(hp, dp, ap)

    # Score or kickoff
    if fix.get("home_score") is not None:
        center_html = f'<div style="font-size:2.2em;font-weight:900;color:#7ec8ff;text-align:center;background:rgba(126,200,255,0.08);border-radius:12px;padding:8px 22px;">{fix["home_score"]} – {fix["away_score"]}</div>'
    else:
        ko = kickoff_local(fix.get("date",""))
        center_html = f'<div style="font-size:1em;font-weight:700;color:#7ec8ff;text-align:center;">{ko}</div>'

    # Logo or flag
    def team_img(logo, fallback_flag):
        if logo:
            return f'<img src="{logo}" style="width:52px;height:52px;object-fit:contain;margin-bottom:6px;">'
        return f'<div style="font-size:2.4em;margin-bottom:6px;">{fallback_flag}</div>'

    # Prob bars
    def pbar(p, color="#7ec8ff"):
        return (f'<div style="background:rgba(255,255,255,0.06);border-radius:4px;height:5px;margin-top:6px;overflow:hidden;">'
                f'<div style="background:{color};width:{p*100:.1f}%;height:100%;border-radius:4px;"></div></div>'
                f'<div style="font-size:0.72em;color:#5a6a88;margin-top:2px;">{p:.0%}</div>')

    # Odds pills
    odds_html = ""
    if match_odds:
        hd = match_odds.get("home_dec","—")
        dd = match_odds.get("draw_dec","—")
        ad = match_odds.get("away_dec","—")
        def pill(label, val):
            return (f'<div style="background:rgba(126,200,255,0.07);border:1px solid rgba(126,200,255,0.15);'
                    f'border-radius:8px;padding:6px 14px;text-align:center;">'
                    f'<div style="font-size:0.65em;color:#5a6a88;font-weight:600;letter-spacing:0.06em;">{label}</div>'
                    f'<div style="font-size:1em;font-weight:800;color:#7ec8ff;">{val}</div></div>')
        odds_html = (f'<div style="display:flex;gap:8px;margin-top:14px;flex-wrap:wrap;">'
                     f'{pill("HOME",hd)}{pill("DRAW",dd)}{pill("AWAY",ad)}</div>')

    # Form
    h_form_html = form_dots_html(h_form) if h_form else ""
    a_form_html = form_dots_html(a_form) if a_form else ""

    info = "  ·  ".join(p for p in [venue, tv] if p)

    return (
        f'<div style="background:linear-gradient(145deg,#0a1322,#0d1830);border-radius:20px;padding:22px 26px;margin:12px 0;border:1px solid rgba(126,200,255,0.1);box-shadow:0 6px 30px rgba(0,0,0,0.4);">'
        f'<div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;">'
        f'<div style="font-size:0.72em;color:#5a6a88;letter-spacing:0.04em;">📍 {info}</div>'
        f'<div>{badge}</div>'
        f'</div>'
        f'<div style="display:grid;grid-template-columns:1fr auto 1fr;gap:14px;align-items:center;">'
        f'<div style="text-align:right;">'
        f'{team_img(home_logo, hf)}'
        f'<div style="font-size:1.1em;font-weight:800;color:#fff;">{home}</div>'
        f'{pbar(hp)}'
        f'<div style="font-size:0.8em;margin-top:4px;">{h_form_html}</div>'
        f'</div>'
        f'<div style="text-align:center;padding:0 10px;">'
        f'{center_html}'
        f'<div style="margin-top:8px;font-size:0.72em;color:#5a6a88;">DRAW {dp:.0%}</div>'
        f'</div>'
        f'<div style="text-align:left;">'
        f'{team_img(away_logo, af)}'
        f'<div style="font-size:1.1em;font-weight:800;color:#fff;">{away}</div>'
        f'{pbar(ap, "#38bdf8")}'
        f'<div style="font-size:0.8em;margin-top:4px;">{a_form_html}</div>'
        f'</div>'
        f'</div>'
        f'{confidence_bar_html(conf)}'
        f'{odds_html}'
        f'</div>'
    )


# ── Scoring model ─────────────────────────────────────────────────────────────
def _poisson_leq(lam, k):
    return sum(math.exp(-lam)*(lam**i)/math.factorial(i) for i in range(k+1))
def _over25_prob(lam): return max(0.01, 1.0-_poisson_leq(lam,2))
def _btts_prob(lh, la): return (1-math.exp(-lh))*(1-math.exp(-la))

def _team_wc_stats(team, matches):
    hg = [m for m in matches if m["home_team"]==team]
    ag = [m for m in matches if m["away_team"]==team]
    total = len(hg)+len(ag)
    if total==0: return {}
    scored   = sum(m["home_score"] for m in hg)+sum(m["away_score"] for m in ag)
    conceded = sum(m["away_score"] for m in hg)+sum(m["home_score"] for m in ag)
    wins     = sum(1 for m in hg if m["home_score"]>m["away_score"])+sum(1 for m in ag if m["away_score"]>m["home_score"])
    return {"games":total,"wins":wins,"avg_scored":scored/total,"avg_conceded":conceded/total}

def _match_totals(home, away, matches):
    hs  = _team_wc_stats(home, matches)
    aws = _team_wc_stats(away, matches)
    WC  = 1.32
    lh = (hs.get("avg_scored",WC)/WC)*(aws.get("avg_conceded",WC)/WC)*WC
    la = (aws.get("avg_scored",WC)/WC)*(hs.get("avg_conceded",WC)/WC)*WC
    lt = lh+la
    return {"lam_h":round(lh,2),"lam_a":round(la,2),"lam_t":round(lt,2),
            "over25":round(_over25_prob(lt),3),"under25":round(1-_over25_prob(lt),3),
            "btts":round(_btts_prob(lh,la),3),
            "h_games":hs.get("games",0),"a_games":aws.get("games",0)}


# ── SIDEBAR ───────────────────────────────────────────────────────────────────
with st.sidebar:
    st.markdown("""
<div style="text-align:center;padding:16px 0 24px;">
  <div style="font-size:2em;">⚽</div>
  <div style="font-size:1.1em;font-weight:900;color:#fff;letter-spacing:-0.02em;">WC 2026</div>
  <div style="font-size:0.7em;color:#5a6a88;letter-spacing:0.06em;margin-top:2px;">PREDICTOR</div>
</div>
""", unsafe_allow_html=True)

    page = st.radio("nav", [
        "🗓  Today's Matches",
        "🎯  Best Bets",
        "📰  Team News",
        "📊  Historical",
    ], label_visibility="collapsed")

    st.markdown("""
<div style="margin-top:30px;padding-top:20px;border-top:1px solid rgba(126,200,255,0.08);">
  <div style="font-size:0.65em;color:#5a6a88;letter-spacing:0.08em;margin-bottom:10px;">TODAY'S MATCHES</div>
</div>
""", unsafe_allow_html=True)

    data_sidebar = load_todays_data()
    for fix in data_sidebar.get("fixtures", []):
        hf = flag(fix.get("home_abbr",""))
        af = flag(fix.get("away_abbr",""))
        ko = kickoff_local(fix.get("date",""))
        st.markdown(f"""
<div style="padding:8px 10px;border-radius:8px;margin-bottom:4px;background:rgba(255,255,255,0.02);
            border:1px solid rgba(126,200,255,0.06);">
  <div style="font-size:0.72em;color:#7ec8ff;margin-bottom:3px;">{ko}</div>
  <div style="font-size:0.78em;font-weight:700;color:#c0d4f0;">{hf} {fix['home_team'][:10]}</div>
  <div style="font-size:0.72em;color:#5a6a88;">vs {af} {fix['away_team'][:10]}</div>
</div>""", unsafe_allow_html=True)

    st.markdown("""
<div style="margin-top:24px;font-size:0.62em;color:#3a4a5a;text-align:center;line-height:1.5;">
  ⚠️ Informational only<br>Not betting advice
</div>
""", unsafe_allow_html=True)


# ── PAGE HEADER ───────────────────────────────────────────────────────────────
st.markdown(f"""
<div style="margin-bottom:20px;">
  <div style="font-size:1.8em;font-weight:900;color:#fff;letter-spacing:-0.03em;">
    {page.split("  ")[1] if "  " in page else page}
  </div>
  <div style="font-size:0.8em;color:#5a6a88;margin-top:2px;">
    World Cup 2026 · Live data via ESPN · Elo + Poisson model
  </div>
</div>
""", unsafe_allow_html=True)


# ── TODAY'S MATCHES ───────────────────────────────────────────────────────────
if "Today" in page:
    data    = load_todays_data()
    ratings = load_elo_ratings()
    matches = load_all_matches()

    if data.get("error"):
        st.error(data["error"])
    else:
        fixtures  = data.get("fixtures", [])
        espn_odds = data.get("espn_odds", {})

        if not fixtures:
            st.info("No matches today. Check back tomorrow!")
        else:
            st.caption(f"📅 {len(fixtures)} matches today  ·  Odds via ESPN/DraftKings  ·  Model: Elo ratings")
            for fix in fixtures:
                fid        = str(fix.get("fixture_id",""))
                home       = fix["home_team"]
                away       = fix["away_team"]
                match_odds = espn_odds.get(fid)
                analysis   = predictor.analyze_fixture(home, away, None, ratings)
                h_form     = get_team_form(home, matches)
                a_form     = get_team_form(away, matches)
                st.markdown(match_card_html(fix, analysis, match_odds, h_form, a_form), unsafe_allow_html=True)


# ── BEST BETS ─────────────────────────────────────────────────────────────────
elif "Best" in page:
    data    = load_todays_data()
    ratings = load_elo_ratings()
    matches = load_all_matches()
    fixtures  = data.get("fixtures", [])
    espn_odds = data.get("espn_odds", {})

    if data.get("error"):
        st.error(data["error"])
    elif not fixtures:
        st.info("No matches today.")
    else:
        smart_picks = []
        value_spots = []
        score_picks = []

        for fix in fixtures:
            fid        = str(fix.get("fixture_id",""))
            match_odds = espn_odds.get(fid)
            home       = fix["home_team"]
            away       = fix["away_team"]
            hf         = flag(fix.get("home_abbr",""))
            af         = flag(fix.get("away_abbr",""))
            match_str  = f"{hf} {home} vs {af} {away}"
            analysis   = predictor.analyze_fixture(home, away, None, ratings)
            h_stats    = _team_wc_stats(home, matches)
            a_stats    = _team_wc_stats(away, matches)
            totals     = _match_totals(home, away, matches)
            h_form     = get_team_form(home, matches)
            a_form     = get_team_form(away, matches)

            if match_odds:
                candidates = []
                for label, bt, mk, mktk, dk in [
                    (f"{hf} {home} Win","home","home_win_prob","home_win_prob","home_dec"),
                    ("🤝 Draw",         "draw","draw_prob",    "draw_prob",   "draw_dec"),
                    (f"{af} {away} Win","away","away_win_prob","away_win_prob","away_dec"),
                ]:
                    mp  = analysis.get(mk) or 0
                    mkt = match_odds.get(mktk) or 0
                    dec = match_odds.get(dk)
                    if dec:
                        candidates.append({"label":label,"bt":bt,"mp":mp,"mkt":mkt,
                                          "blended":0.4*mp+0.6*mkt,"edge":mp-mkt,"dec":dec})

                if candidates:
                    candidates.sort(key=lambda x: x["blended"], reverse=True)
                    top = candidates[0]
                    bl  = top["blended"]
                    team = home if top["bt"]=="home" else away if top["bt"]=="away" else None
                    st_x = h_stats if top["bt"]=="home" else a_stats
                    eg   = f"+{top['edge']:.0%}" if top["edge"]>=0 else f"{top['edge']:.0%}"

                    if bl>0.58:   tier,tc,tl = "LOCK",  "#7ec8ff","🔒 LOCK"
                    elif bl>0.46: tier,tc,tl = "LEAN",  "#93c5fd","⭐ LEAN"
                    else:         tier,tc,tl = "SLIGHT","#60a5fa","💡 SLIGHT"

                    if top["bt"]=="draw":
                        reason = (f"Very even match — model gives {top['mp']:.0%} draw probability. "
                                  f"Market agrees at {top['mkt']:.0%} implied. Blended signal: {bl:.0%}.")
                    elif bl>0.60:
                        reason = (f"{team} are the clear favourite. Market: {top['mkt']:.0%}, "
                                  f"Elo: {top['mp']:.0%}. WC history: {st_x.get('wins','?')}W in "
                                  f"{st_x.get('games','?')} games, {st_x.get('avg_scored',0):.1f} goals/game.")
                    else:
                        reason = (f"Market leans {team} at {top['mkt']:.0%}. Elo rates them {top['mp']:.0%}. "
                                  f"Edge vs market: {eg}. WC avg: {st_x.get('avg_scored',0):.1f} goals/game.")

                    smart_picks.append({
                        "match":match_str,"home":home,"away":away,"hf":hf,"af":af,
                        "fixture_id":fid,"outcome":top["label"],"bt":top["bt"],
                        "blended":bl,"mp":top["mp"],"mkt":top["mkt"],"edge":top["edge"],
                        "dec":top["dec"],"tier":tier,"tc":tc,"tl":tl,
                        "reason":reason,"venue":fix.get("venue",""),
                        "h_form":h_form,"a_form":a_form,
                    })

                    for c in candidates:
                        if c["edge"]>0.08 and c["bt"]!=top["bt"] and c["dec"]:
                            ct = home if c["bt"]=="home" else away if c["bt"]=="away" else None
                            cs = h_stats if c["bt"]=="home" else a_stats
                            value_spots.append({
                                "match":match_str,"home":home,"away":away,"fixture_id":fid,
                                "outcome":c["label"],"bt":c["bt"],"mp":c["mp"],"mkt":c["mkt"],
                                "edge":c["edge"],"dec":c["dec"],
                                "reason":(f"Model gives {ct or 'Draw'} {c['mp']:.0%} vs market's {c['mkt']:.0%}. "
                                          f"{c['edge']:.0%} gap — genuine edge, higher risk. "
                                          f"WC avg: {cs.get('avg_scored',0):.1f} goals/game."),
                            })

            if totals:
                lh,la,lt = totals["lam_h"],totals["lam_a"],totals["lam_t"]
                hg_n,ag_n = h_stats.get("games",0), a_stats.get("games",0)
                note = f"{home} {lh:.1f} xG · {away} {la:.1f} xG · {hg_n}+{ag_n} WC games"
                for bl,prob,bk,ic in [
                    ("Over 2.5 Goals",totals["over25"],"over25","⬆️"),
                    ("Under 2.5 Goals",totals["under25"],"under25","⬇️"),
                    ("Both Teams to Score",totals["btts"],"btts","🎯"),
                ]:
                    if prob<0.52: continue
                    fd = round(1.0/prob,2)
                    if bk=="btts":   txt=f"Both sides project to score. {note}. BTTS prob: {prob:.0%}."
                    elif bk=="over25": txt=f"Total xG: {lt:.1f}. Over 2.5 prob: {prob:.0%}. {note}."
                    else:            txt=f"Low-scoring matchup. xG: {lt:.1f}. Under 2.5 prob: {prob:.0%}. {note}."
                    score_picks.append({
                        "match":match_str,"home":home,"away":away,"fixture_id":fid,
                        "outcome":f"{ic} {bl}","bk":bk,"mp":prob,"fd":fd,
                        "lh":lh,"la":la,"lt":lt,"reason":txt,"rank":prob,
                    })

        smart_picks.sort(key=lambda x: x["blended"], reverse=True)
        value_spots.sort(key=lambda x: x["edge"], reverse=True)
        score_picks.sort(key=lambda x: x["rank"], reverse=True)

        # ── Smart Picks ──────────────────────────────────────────────────────
        st.markdown('<div style="font-size:0.72em;color:#5a6a88;letter-spacing:0.1em;font-weight:700;margin-bottom:10px;">🧠 SMART PICKS — ONE PER MATCH</div>', unsafe_allow_html=True)
        st.caption("Best outcome per match, weighted 40% Elo + 60% market. Favorites included when justified.")

        for p in smart_picks:
            eg = f"+{p['edge']:.0%}" if p["edge"]>=0 else f"{p['edge']:.0%}"
            mkt_note = "✅ Market agrees" if p["edge"]>=-0.05 else "⚠️ Model lower than mkt"
            h_fd = form_dots_html(p["h_form"])
            a_fd = form_dots_html(p["a_form"])

            st.markdown(f'''
<div style="background:linear-gradient(145deg,#0a1322,#0c1728);border-radius:18px;padding:20px 24px;
            margin:8px 0;border:1px solid rgba(126,200,255,0.14);box-shadow:0 4px 24px rgba(0,0,0,0.35);">
  <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:10px;">
    <div style="flex:1;min-width:220px;">
      <div style="font-size:0.7em;color:#5a6a88;letter-spacing:0.04em;margin-bottom:4px;">{p["match"]} · {p["venue"]}</div>
      <div style="font-size:1.15em;font-weight:800;color:#fff;margin-bottom:6px;">{p["outcome"]}</div>
      <div style="font-size:0.76em;color:#8899bb;line-height:1.6;">{p["reason"]}</div>
      <div style="margin-top:10px;">
        <span style="font-size:0.62em;color:#5a6a88;letter-spacing:0.06em;">{p["home"][:12].upper()}:</span> {h_fd} &nbsp;
        <span style="font-size:0.62em;color:#5a6a88;letter-spacing:0.06em;">{p["away"][:12].upper()}:</span> {a_fd}
      </div>
      <div style="margin-top:8px;font-size:0.7em;color:#3a4a5a;">{mkt_note} · Elo {p["mp"]:.0%} · Market {p["mkt"]:.0%}</div>
    </div>
    <div style="text-align:right;flex-shrink:0;">
      <div style="background:rgba({("126,200,255" if p["tier"]=="LOCK" else "147,197,253" if p["tier"]=="LEAN" else "96,165,250")},0.12);
                  border:1px solid rgba({("126,200,255" if p["tier"]=="LOCK" else "147,197,253" if p["tier"]=="LEAN" else "96,165,250")},0.35);
                  color:{p["tc"]};padding:4px 14px;border-radius:20px;font-size:0.72em;font-weight:800;
                  display:inline-block;margin-bottom:8px;letter-spacing:0.05em;">{p["tl"]}</div>
      <div style="font-size:2.2em;font-weight:900;color:#7ec8ff;">{p["dec"]:.2f}</div>
      <div style="font-size:0.68em;color:#5a6a88;">decimal odds</div>
      <div style="font-size:0.7em;color:#5a6a88;margin-top:2px;">Blended {p["blended"]:.0%} · Edge {eg}</div>
    </div>
  </div>
</div>''', unsafe_allow_html=True)

        # ── Value Spots ──────────────────────────────────────────────────────
        if value_spots:
            st.markdown('<div style="font-size:0.72em;color:#5a6a88;letter-spacing:0.1em;font-weight:700;margin:24px 0 8px;">💰 VALUE SPOTS — MODEL VS MARKET GAP</div>', unsafe_allow_html=True)
            for b in value_spots[:3]:
                st.markdown(f'''
<div style="background:linear-gradient(145deg,#0f1a0d,#131e10);border-radius:14px;padding:16px 20px;
            margin:6px 0;border:1px solid rgba(34,197,94,0.2);">
  <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
    <div style="flex:1;">
      <div style="font-size:0.68em;color:#5a6a88;margin-bottom:3px;">{b["match"]}</div>
      <div style="font-size:1em;font-weight:800;color:#86efac;margin-bottom:5px;">{b["outcome"]}</div>
      <div style="font-size:0.74em;color:#8899bb;line-height:1.5;">{b["reason"]}</div>
    </div>
    <div style="text-align:right;flex-shrink:0;">
      <div style="color:#22c55e;font-size:0.75em;font-weight:800;margin-bottom:4px;">Edge +{b["edge"]:.0%}</div>
      <div style="font-size:1.8em;font-weight:900;color:#22c55e;">{b["dec"]:.2f}</div>
      <div style="font-size:0.68em;color:#5a6a88;">Elo {b["mp"]:.0%} vs mkt {b["mkt"]:.0%}</div>
    </div>
  </div>
</div>''', unsafe_allow_html=True)

        # ── Score Picks ──────────────────────────────────────────────────────
        if score_picks:
            st.markdown('<div style="font-size:0.72em;color:#5a6a88;letter-spacing:0.1em;font-weight:700;margin:24px 0 8px;">📊 SCORE & GOALS PICKS</div>', unsafe_allow_html=True)
            st.caption("Poisson xG model using 2014–2022 WC data. Odds are model-implied fair value.")
            for b in score_picks[:4]:
                st.markdown(f'''
<div style="background:linear-gradient(145deg,#0d1128,#101530);border-radius:14px;padding:16px 20px;
            margin:6px 0;border:1px solid rgba(96,165,250,0.2);">
  <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
    <div style="flex:1;">
      <div style="font-size:0.68em;color:#5a6a88;margin-bottom:3px;">{b["match"]}</div>
      <div style="font-size:1em;font-weight:800;color:#bfdbfe;margin-bottom:5px;">{b["outcome"]}</div>
      <div style="font-size:0.74em;color:#8899bb;line-height:1.5;">{b["reason"]}</div>
    </div>
    <div style="text-align:right;flex-shrink:0;">
      <div style="color:#60a5fa;font-size:0.7em;font-weight:700;margin-bottom:4px;">Model Implied</div>
      <div style="font-size:1.8em;font-weight:900;color:#60a5fa;">{b["fd"]:.2f}</div>
      <div style="font-size:0.68em;color:#5a6a88;">{b["mp"]:.0%} prob</div>
    </div>
  </div>
</div>''', unsafe_allow_html=True)

        # ── Parlays ──────────────────────────────────────────────────────────
        st.markdown('<div style="font-size:0.72em;color:#5a6a88;letter-spacing:0.1em;font-weight:700;margin:28px 0 12px;">🔗 PARLAY BUILDER</div>', unsafe_allow_html=True)

        parlays = []

        smart_legs = [p for p in smart_picks if p["tier"] in ("LOCK","LEAN")][:4]
        if len(smart_legs)>=2:
            sd,sp = 1.0,1.0
            for l in smart_legs: sd*=l["dec"]; sp*=l["blended"]
            parlays.append({
                "title":"🧠 Smart Parlay","sub":f"{len(smart_legs)}-leg · consensus picks",
                "legs":[{"m":l["match"],"o":l["outcome"],"d":l["dec"],"c":"#7ec8ff"} for l in smart_legs],
                "cd":round(sd,2),"cp":sp,"clr":"#7ec8ff",
                "bg":"linear-gradient(145deg,#091828,#0c1f32)","br":"rgba(126,200,255,0.3)",
            })

        vl = [v for v in value_spots if v["bt"]!="draw"][:3]
        if len(vl)>=2:
            vd,vp = 1.0,1.0
            for l in vl: vd*=l["dec"]; vp*=l["mp"]
            parlays.append({
                "title":"💰 Value Parlay","sub":f"{len(vl)}-leg · highest edge",
                "legs":[{"m":l["match"],"o":l["outcome"],"d":l["dec"],"c":"#22c55e"} for l in vl],
                "cd":round(vd,2),"cp":vp,"clr":"#22c55e",
                "bg":"linear-gradient(145deg,#0a1a0a,#0e2010)","br":"rgba(34,197,94,0.3)",
            })

        if len(score_picks)>=2:
            sl = score_picks[:2]
            cd2 = round(sl[0]["fd"]*sl[1]["fd"],2)
            cp2 = sl[0]["mp"]*sl[1]["mp"]
            parlays.append({
                "title":"📊 Goals Parlay","sub":"2-leg · Poisson score picks",
                "legs":[{"m":l["match"],"o":l["outcome"],"d":l["fd"],"c":"#60a5fa"} for l in sl],
                "cd":cd2,"cp":cp2,"clr":"#60a5fa",
                "bg":"linear-gradient(145deg,#09112a,#0c163a)","br":"rgba(96,165,250,0.3)",
            })

        if smart_picks and score_picks:
            sp0 = smart_picks[0]
            sc0 = next((s for s in score_picks if s["fixture_id"]!=sp0["fixture_id"]),score_picks[0])
            mx_d = round(sp0["dec"]*sc0["fd"],2)
            mx_p = sp0["blended"]*sc0["mp"]
            parlays.append({
                "title":"🎲 Mixed Parlay","sub":"Result + goals pick",
                "legs":[
                    {"m":sp0["match"],"o":sp0["outcome"],"d":sp0["dec"],"c":sp0["tc"]},
                    {"m":sc0["match"],"o":sc0["outcome"],"d":sc0["fd"],"c":"#60a5fa"},
                ],
                "cd":mx_d,"cp":mx_p,"clr":"#93c5fd",
                "bg":"linear-gradient(145deg,#0a1322,#0e1a30)","br":"rgba(147,197,253,0.25)",
            })

        cols = st.columns(min(len(parlays),2))
        for i,par in enumerate(parlays):
            with cols[i%2]:
                lhtml = "".join([
                    f'<div style="padding:8px 0;border-bottom:1px solid rgba(255,255,255,0.05);">'
                    f'<div style="font-size:0.65em;color:#5a6a88;">{l["m"]}</div>'
                    f'<div style="font-weight:700;color:#fff;font-size:0.84em;">{l["o"]}</div>'
                    f'<div style="color:{l["c"]};font-size:0.8em;font-weight:700;">{l["d"]:.2f}</div>'
                    f'</div>' for l in par["legs"]
                ])
                st.markdown(f'''
<div style="background:{par["bg"]};border-radius:16px;padding:18px;border:1px solid {par["br"]};margin-bottom:12px;">
  <div style="font-size:0.95em;font-weight:900;color:{par["clr"]};margin-bottom:2px;">{par["title"]}</div>
  <div style="font-size:0.68em;color:#5a6a88;margin-bottom:12px;">{par["sub"]}</div>
  {lhtml}
  <div style="margin-top:14px;text-align:center;">
    <div style="font-size:2.2em;font-weight:900;color:#fff;">{par["cd"]:.2f}</div>
    <div style="font-size:0.68em;color:#5a6a88;">combined odds</div>
    <div style="font-size:0.75em;color:{par["clr"]};margin-top:3px;">Win prob: {par["cp"]:.1%}</div>
  </div>
</div>''', unsafe_allow_html=True)

        # ── News ─────────────────────────────────────────────────────────────
        st.markdown('<div style="font-size:0.72em;color:#5a6a88;letter-spacing:0.1em;font-weight:700;margin:28px 0 8px;">📰 TEAM NEWS</div>', unsafe_allow_html=True)
        teams = tuple(sorted({p["home"] for p in smart_picks[:4]}|{p["away"] for p in smart_picks[:4]}))
        with st.spinner("Loading news..."):
            news_data = load_news(teams)
        if news_data:
            for team, arts in list(news_data.items())[:6]:
                with st.expander(f"**{team}** — {len(arts)} article(s)"):
                    for a in arts[:3]:
                        st.markdown(f"**[{a['title']}]({a['link']})**")
                        st.caption(f"{a['source']} · {a['date']}")
                        if a.get("summary"): st.markdown(a["summary"])
        else:
            st.caption("No news found right now.")

        st.markdown('<div style="color:#2a3a4a;font-size:0.72em;margin-top:20px;">⚠️ Statistical model only — not financial or betting advice.</div>', unsafe_allow_html=True)


# ── TEAM NEWS ─────────────────────────────────────────────────────────────────
elif "News" in page:
    data     = load_todays_data()
    fixtures = data.get("fixtures", [])
    if not fixtures:
        all_teams = sorted({m["home_team"] for m in db.get_all_matches()}|{m["away_team"] for m in db.get_all_matches()})
        selected  = st.multiselect("Select teams", all_teams, default=["Brazil","France"])
        teams_t   = tuple(sorted(selected)) if selected else ()
    else:
        teams_t = tuple(sorted({f["home_team"] for f in fixtures}|{f["away_team"] for f in fixtures}))
        st.caption(f"Showing news for today's {len(teams_t)} teams")

    if teams_t:
        news_by_team = load_news(teams_t)
        if not news_by_team:
            st.info("No news articles found.")
        else:
            c1, c2 = st.columns(2)
            for i,(team,arts) in enumerate(news_by_team.items()):
                with (c1 if i%2==0 else c2):
                    with st.expander(f"**{team}** — {len(arts)} article(s)", expanded=i<2):
                        for a in arts[:5]:
                            st.markdown(f"**[{a['title']}]({a['link']})**")
                            st.caption(f"{a['source']} · {a['date']}")
                            if a.get("summary"): st.markdown(a["summary"])
                            st.markdown("")


# ── HISTORICAL ────────────────────────────────────────────────────────────────
elif "Historical" in page:
    matches = load_all_matches()
    df = pd.DataFrame(matches).drop(columns=["id"],errors="ignore")
    df["result"] = df.apply(lambda r:
        f"{r['home_team']} win" if r["home_score"]>r["away_score"]
        else ("Draw" if r["home_score"]==r["away_score"] else f"{r['away_team']} win"), axis=1)

    c1,c2,c3 = st.columns(3)
    with c1: sel_year  = st.selectbox("Year",  ["All"]+sorted(df["year"].unique().tolist()))
    with c2: sel_stage = st.selectbox("Stage", ["All"]+sorted(df["stage"].unique().tolist()))
    with c3:
        all_t   = sorted(set(df["home_team"].unique())|set(df["away_team"].unique()))
        sel_team = st.selectbox("Team", ["All"]+all_t)

    f = df.copy()
    if sel_year  !="All": f=f[f["year"]==int(sel_year)]
    if sel_stage !="All": f=f[f["stage"]==sel_stage]
    if sel_team  !="All": f=f[(f["home_team"]==sel_team)|(f["away_team"]==sel_team)]

    st.markdown(f"**{len(f)} matches**")
    st.dataframe(f[["date","year","stage","home_team","home_score","away_score","away_team","result"]].reset_index(drop=True),
        use_container_width=True, hide_index=True,
        column_config={
            "date":st.column_config.DateColumn("Date"),
            "year":st.column_config.NumberColumn("Year",format="%d"),
            "home_score":st.column_config.NumberColumn("H",format="%d"),
            "away_score":st.column_config.NumberColumn("A",format="%d"),
        })

    st.markdown("---")
    tot = len(f)
    if tot:
        s1,s2,s3,s4 = st.columns(4)
        hw = (f["home_score"]>f["away_score"]).sum()
        dr = (f["home_score"]==f["away_score"]).sum()
        ag = (f["home_score"]+f["away_score"]).mean()
        with s1: st.metric("Matches", tot)
        with s2: st.metric("Home wins", f"{hw} ({hw/tot:.0%})")
        with s3: st.metric("Draws", f"{dr} ({dr/tot:.0%})")
        with s4: st.metric("Avg goals", f"{ag:.1f}")
