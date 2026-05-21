import streamlit as st
import plotly.graph_objects as go
import requests as req
import math

from strava_auth import get_auth_url, exchange_code_for_token, get_valid_token
from data import (
    fetch_activities, build_dataframe, get_weekly_time, get_weekly_hr,
    get_weekly_dist, get_pace_df, get_summary_stats, fmt_hrs,
)

st.set_page_config(page_title="Training Dashboard", page_icon="🏃", layout="wide", initial_sidebar_state="collapsed")

C_RUN  = "#e8621a"; C_RIDE = "#0e87c8"; C_GYM  = "#7c3aed"
C_PEAK = "#dc2626"; C_MUTED = "#88887a"; C_TEXT = "#1a1a1a"

PLOTLY_LAYOUT = dict(
    paper_bgcolor="#ffffff", plot_bgcolor="#ffffff",
    font=dict(family="monospace", size=11, color=C_MUTED),
    margin=dict(l=8, r=8, t=8, b=8), showlegend=False,
    xaxis=dict(showgrid=False, tickfont=dict(size=9)),
    yaxis=dict(gridcolor="rgba(0,0,0,0.05)", tickfont=dict(size=9)),
)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Syne:wght@400;600;800&display=swap');
html, body, [class*="css"] { font-family: 'Syne', sans-serif; }
.block-container { padding: 1.5rem 1.5rem 3rem; max-width: 1200px; }
#MainMenu, footer, header { visibility: hidden; }
.stat-card { background:#fff; border:1px solid #e2e0da; border-radius:12px; padding:18px 16px; position:relative; overflow:hidden; height:100%; }
.stat-card::before { content:''; position:absolute; top:0; left:0; right:0; height:3px; background:linear-gradient(90deg,#e8621a,#0e87c8,#7c3aed); }
.stat-label { font-family:'DM Mono',monospace; font-size:0.6rem; color:#88887a; text-transform:uppercase; letter-spacing:0.08em; margin-bottom:6px; }
.stat-value { font-family:'Syne',sans-serif; font-size:2rem; font-weight:800; letter-spacing:-0.04em; line-height:1; color:#1a1a1a; margin-bottom:4px; }
.stat-sub { font-family:'DM Mono',monospace; font-size:0.58rem; color:#88887a; }
.avg-card { background:#fff; border:1px solid #e2e0da; border-radius:12px; padding:18px 20px; position:relative; overflow:hidden; }
.avg-card::before { content:''; position:absolute; top:0; left:0; right:0; height:3px; background:linear-gradient(90deg,#e8621a,#0e87c8,#7c3aed); }
.avg-card-label { font-family:'DM Mono',monospace; font-size:0.6rem; color:#88887a; text-transform:uppercase; letter-spacing:0.08em; margin-bottom:14px; }
.avg-cols { display:grid; grid-template-columns:repeat(3,1fr); gap:0; }
.avg-col { padding:0 14px; border-left:1px solid #e2e0da; }
.avg-col:first-child { border-left:none; padding-left:0; }
.avg-col-period { font-family:'DM Mono',monospace; font-size:0.58rem; color:#88887a; text-transform:uppercase; letter-spacing:0.06em; margin-bottom:4px; }
.avg-col-value { font-family:'Syne',sans-serif; font-size:1.4rem; font-weight:800; letter-spacing:-0.04em; line-height:1; color:#1a1a1a; }
.avg-col-sub { font-family:'DM Mono',monospace; font-size:0.56rem; color:#88887a; margin-top:3px; }
.ai-card { background:#1a1a1a; border-radius:14px; padding:20px 24px; margin-bottom:1rem; position:relative; overflow:hidden; }
.ai-card::before { content:''; position:absolute; top:0; left:0; right:0; height:3px; background:linear-gradient(90deg,#e8621a,#0e87c8,#7c3aed); }
.ai-label { font-family:'DM Mono',monospace; font-size:0.58rem; text-transform:uppercase; letter-spacing:0.1em; color:#666; margin-bottom:8px; }
.ai-text { font-family:'Syne',sans-serif; font-size:0.92rem; line-height:1.65; color:#f0efeb; }
.chart-card { background:#fff; border:1px solid #e2e0da; border-radius:14px; padding:16px 16px 10px; }
.chart-title-sub { font-family:'DM Mono',monospace; font-size:0.62rem; color:#88887a; text-transform:uppercase; letter-spacing:0.1em; }
.chart-title-main { font-family:'Syne',sans-serif; font-size:1rem; font-weight:600; color:#1a1a1a; margin-top:2px; margin-bottom:8px; }
.connect-wrap { text-align:center; padding:80px 20px; }
.connect-wrap h1 { font-family:'Syne',sans-serif; font-size:2rem; font-weight:800; color:#1a1a1a; margin-bottom:8px; }
.connect-wrap p { font-family:'DM Mono',monospace; font-size:0.75rem; color:#88887a; margin-bottom:32px; }
.strava-btn { display:inline-block; background:#e8621a; color:#fff !important; font-family:'Syne',sans-serif; font-size:0.95rem; font-weight:600; padding:14px 32px; border-radius:8px; text-decoration:none !important; }
</style>
""", unsafe_allow_html=True)

def fmt_pace(val):
    if val is None: return ""
    m = int(val); s = round((val - m) * 60)
    return f"{m}:{s:02d}/km"

def get_redirect_uri():
    try: return st.secrets["strava"]["redirect_uri"]
    except: return "http://localhost:8501"

# OAuth: handle redirect
params = st.query_params
if "code" in params and "token" not in st.session_state:
    with st.spinner("Connecting to Strava…"):
        try:
            token = exchange_code_for_token(params["code"])
            st.session_state["token"] = token
            st.query_params.clear()
            st.rerun()
        except Exception as e:
            st.error(f"Authentication failed: {e}")
            st.stop()

if "error" in params:
    st.error("Strava authorisation was denied. Please try again.")
    st.stop()

access_token = get_valid_token()

if access_token is None:
    auth_url = get_auth_url(get_redirect_uri())
    st.markdown(f"""
    <div class="connect-wrap">
      <h1>My Training<br>Dashboard</h1>
      <p>Connect your Strava account to see your training data.</p>
      <a class="strava-btn" href="{auth_url}">Connect with Strava</a>
    </div>
    """, unsafe_allow_html=True)
    st.stop()

@st.cache_data(ttl=3600, show_spinner=False)
def load_data(token):
    activities = fetch_activities(token, max_pages=2)
    return build_dataframe(activities)

with st.spinner("Loading your activities…"):
    df = load_data(access_token)

if df.empty:
    st.warning("No activities found. Go for a run! 🏃")
    st.stop()

weekly_time = get_weekly_time(df)
weekly_hr   = get_weekly_hr(df)
weekly_dist = get_weekly_dist(df)
pace_df     = get_pace_df(df)
stats       = get_summary_stats(df)

hr_axis_min, hr_axis_max = 100, 200
if not weekly_hr.empty:
    hr_vals     = list(weekly_hr["avg_hr"]) + list(weekly_hr["peak_hr"])
    hr_axis_min = max(0, math.floor(min(hr_vals) / 10) * 10 - 10)
    hr_axis_max = math.ceil(max(hr_vals) / 10) * 10 + 10

pace_axis_min, pace_axis_max = 4.0, 8.0
if not pace_df.empty:
    pace_axis_min = math.floor(float(pace_df["pace_min_km"].min()) * 2) / 2
    pace_axis_max = math.ceil(float(pace_df["pace_min_km"].max()) * 2) / 2 + 0.5

@st.cache_data(ttl=3600, show_spinner=False)
def get_ai_summary(token, stats_str):
    try:
        resp = req.post(
            "https://api.anthropic.com/v1/messages",
            headers={"Content-Type": "application/json"},
            json={
                "model": "claude-sonnet-4-20250514",
                "max_tokens": 1000,
                "system": (
                    "You are a friendly, encouraging personal fitness coach. "
                    "Write a short punchy fitness summary (3-4 sentences). "
                    "Highlight one positive trend, one area to watch, end with motivation. "
                    "Use actual numbers. Flowing prose only. Warm and human. Don't mention any app."
                ),
                "messages": [{"role": "user", "content": stats_str}],
            },
        )
        return resp.json()["content"][0]["text"]
    except Exception:
        return "Could not generate AI summary — check your Anthropic API key in secrets."

run_s  = stats["per_sport"].get("Run",  {})
ride_s = stats["per_sport"].get("Ride", {})
gym_s  = stats["per_sport"].get("Gym",  {})
avg_hr_val = int(df[df["average_heartrate"].notna()]["average_heartrate"].mean()) if df["average_heartrate"].notna().any() else "n/a"

stats_str = f"""Activities since {stats['since_label']}:
- Total: {stats['total_acts']} activities, {stats['total_hours']} hours
- Avg hrs/week — all-time: {stats['fmt_alltime']}, last 30d: {stats['fmt_30d']}, last 10d: {stats['fmt_10d']}
- Running: {run_s.get('count',0)} sessions, {run_s.get('dist',0)}km
- Cycling: {ride_s.get('count',0)} sessions, {ride_s.get('dist',0)}km
- Gym: {gym_s.get('count',0)} sessions
- Avg HR: {avg_hr_val} bpm"""

ai_summary = get_ai_summary(access_token, stats_str)

# Header
col_title, col_meta = st.columns([3,1])
with col_title:
    st.markdown("""<div style="border-bottom:2px solid #1a1a1a;padding-bottom:12px;margin-bottom:4px;">
      <span style="font-family:'Syne',sans-serif;font-size:1.8rem;font-weight:800;letter-spacing:-0.03em;color:#1a1a1a;">
        My <span style="color:#e8621a">Training</span> Dashboard</span></div>""", unsafe_allow_html=True)
with col_meta:
    st.markdown(f"""<div style="font-family:'DM Mono',monospace;font-size:0.6rem;color:#88887a;text-align:right;padding-top:8px;line-height:1.8;">
      {stats['total_acts']} activities · {stats['total_hours']} hrs<br>since {stats['since_label']}</div>""", unsafe_allow_html=True)

# AI card
st.markdown(f"""<div class="ai-card"><div class="ai-label">✦ AI Fitness Summary</div>
  <div class="ai-text">{ai_summary}</div></div>""", unsafe_allow_html=True)

# Stat widgets
col_total, col_avg = st.columns([1,2])
with col_total:
    st.markdown(f"""<div class="stat-card">
      <div class="stat-label">Total hours trained</div>
      <div class="stat-value">{stats['total_hours']}</div>
      <div class="stat-sub">since {stats['since_label']} · {stats['total_acts']} activities</div>
    </div>""", unsafe_allow_html=True)
with col_avg:
    st.markdown(f"""<div class="avg-card">
      <div class="avg-card-label">Average Sports Time per Week</div>
      <div class="avg-cols">
        <div class="avg-col">
          <div class="avg-col-period">All time</div>
          <div class="avg-col-value">{stats['fmt_alltime']}</div>
          <div class="avg-col-sub">since {stats['since_label']}</div>
        </div>
        <div class="avg-col">
          <div class="avg-col-period">Last 30 days</div>
          <div class="avg-col-value">{stats['fmt_30d']}</div>
          <div class="avg-col-sub">avg sports per week</div>
        </div>
        <div class="avg-col">
          <div class="avg-col-period">Last 10 days</div>
          <div class="avg-col-value">{stats['fmt_10d']}</div>
          <div class="avg-col-sub">avg sports per week</div>
        </div>
      </div>
    </div>""", unsafe_allow_html=True)

st.markdown("<div style='margin-top:16px'></div>", unsafe_allow_html=True)

# Charts row 1
col1, col2 = st.columns(2)

with col1:
    st.markdown('<div class="chart-card"><div class="chart-title-sub">Weekly breakdown</div><div class="chart-title-main">Workout Time</div>', unsafe_allow_html=True)
    fig = go.Figure()
    for sport, colour in [("Run",C_RUN),("Ride",C_RIDE),("Gym",C_GYM)]:
        if sport in weekly_time.columns:
            fig.add_trace(go.Bar(name=sport, x=weekly_time.index, y=weekly_time[sport], marker_color=colour, opacity=0.85))
    fig.update_layout(**PLOTLY_LAYOUT, barmode="stack", height=240,
        yaxis=dict(tickformat=".0f", ticksuffix="m", gridcolor="rgba(0,0,0,0.05)"))
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    st.markdown("</div>", unsafe_allow_html=True)

with col2:
    st.markdown('<div class="chart-card"><div class="chart-title-sub">Weekly trends</div><div class="chart-title-main">Heart Rate</div>', unsafe_allow_html=True)
    fig = go.Figure()
    if not weekly_hr.empty:
        fig.add_trace(go.Scatter(name="Peak HR", x=weekly_hr["week_label"], y=weekly_hr["peak_hr"],
            mode="lines+markers", line=dict(color=C_PEAK, dash="dot", width=1.5),
            marker=dict(size=5, color=C_PEAK), fill="tozeroy", fillcolor="rgba(220,38,38,0.07)"))
        fig.add_trace(go.Scatter(name="Avg HR", x=weekly_hr["week_label"], y=weekly_hr["avg_hr"],
            mode="lines+markers", line=dict(color=C_RUN, width=2), marker=dict(size=5, color=C_RUN)))
    fig.update_layout(**PLOTLY_LAYOUT, height=240,
        yaxis=dict(range=[hr_axis_min, hr_axis_max], dtick=10, ticksuffix=" bpm", gridcolor="rgba(0,0,0,0.05)"))
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    st.markdown("</div>", unsafe_allow_html=True)

# Charts row 2
col3, col4 = st.columns(2)

with col3:
    st.markdown('<div class="chart-card"><div class="chart-title-sub">Weekly breakdown</div><div class="chart-title-main">Distance</div>', unsafe_allow_html=True)
    fig = go.Figure()
    if not weekly_dist.empty:
        for sport, colour, fill in [("Run",C_RUN,"rgba(232,98,26,0.08)"),("Ride",C_RIDE,"rgba(14,135,200,0.06)")]:
            if sport in weekly_dist.columns:
                fig.add_trace(go.Scatter(name=sport, x=weekly_dist.index, y=weekly_dist[sport],
                    mode="lines+markers", line=dict(color=colour, width=2),
                    marker=dict(size=4, color=colour), fill="tozeroy", fillcolor=fill))
    fig.update_layout(**PLOTLY_LAYOUT, height=240,
        yaxis=dict(ticksuffix=" km", gridcolor="rgba(0,0,0,0.05)"))
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    st.markdown("</div>", unsafe_allow_html=True)

with col4:
    st.markdown('<div class="chart-card"><div class="chart-title-sub">Per run · slower = higher</div><div class="chart-title-main">Running Pace</div>', unsafe_allow_html=True)
    fig = go.Figure()
    if not pace_df.empty:
        fig.add_trace(go.Scatter(name="Each run", x=pace_df["date_label"], y=pace_df["pace_min_km"],
            mode="markers", marker=dict(color=C_RUN, opacity=0.5, size=6)))
        fig.add_trace(go.Scatter(name="5-run avg", x=pace_df["date_label"], y=pace_df["pace_roll"],
            mode="lines", line=dict(color="#555", width=2.5)))
    tick_vals = [round(pace_axis_min + i * 0.5, 1) for i in range(int((pace_axis_max - pace_axis_min) / 0.5) + 1)]
    fig.update_layout(**PLOTLY_LAYOUT, height=240,
        yaxis=dict(range=[pace_axis_min, pace_axis_max],
            tickvals=tick_vals, ticktext=[fmt_pace(v) for v in tick_vals],
            gridcolor="rgba(0,0,0,0.05)"))
    st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})
    st.markdown("</div>", unsafe_allow_html=True)

# Footer
st.markdown("""<div style="text-align:center;margin-top:32px;font-family:'DM Mono',monospace;font-size:0.6rem;color:#88887a;">
  Built with Strava API · <span style="color:#e8621a">live data</span> &nbsp;·&nbsp;
  <a href="?logout=1" style="color:#88887a;">disconnect</a></div>""", unsafe_allow_html=True)

if "logout" in st.query_params:
    del st.session_state["token"]
    st.query_params.clear()
    st.rerun()import streamlit as st

st.title("🎈 My new app")
st.write(
    "Let's start building! For help and inspiration, head over to [docs.streamlit.io](https://docs.streamlit.io/)."
)
