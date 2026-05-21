import math
import requests
import pandas as pd
from datetime import datetime, timedelta

STRAVA_API = "https://www.strava.com/api/v3"


def fetch_activities(access_token: str, max_pages: int = 2) -> list:
    activities = []
    headers = {"Authorization": f"Bearer {access_token}"}
    for page in range(1, max_pages + 1):
        resp = requests.get(
            f"{STRAVA_API}/athlete/activities",
            headers=headers,
            params={"per_page": 50, "page": page},
        )
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        activities.extend(batch)
    return activities


def bucket_sport(sport: str) -> str:
    s = str(sport).lower()
    if "run" in s or "trail" in s:
        return "Run"
    elif "ride" in s or "cycl" in s or "virtual" in s:
        return "Ride"
    elif s in ["weighttraining","workout","crossfit","yoga","elliptical","strength"]:
        return "Gym"
    return "Other"


def build_dataframe(activities: list) -> pd.DataFrame:
    df = pd.DataFrame(activities)
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["start_date_local"]).dt.tz_localize(None)
    df["week"] = df["date"].dt.to_period("W").apply(lambda r: r.start_time)
    df["sport"] = df["sport_type"].apply(bucket_sport)
    df["distance_km"] = df["distance"] / 1000
    df["moving_time_min"] = df["moving_time"] / 60
    df["pace_min_km"] = df.apply(
        lambda r: r["moving_time"] / 60 / r["distance_km"]
        if r["distance_km"] > 0.1 else None, axis=1)
    df = df[df["sport"].isin(["Run","Ride","Gym"])].copy()
    return df


def get_weekly_time(df: pd.DataFrame) -> pd.DataFrame:
    weekly = df.groupby(["week","sport"])["moving_time_min"].sum().reset_index()
    pivot = (weekly.pivot(index="week", columns="sport", values="moving_time_min")
             .fillna(0).sort_index().tail(20))
    pivot.index = pivot.index.strftime("%d %b")
    for col in ["Run","Ride","Gym"]:
        if col not in pivot.columns:
            pivot[col] = 0
    return pivot


def get_weekly_hr(df: pd.DataFrame) -> pd.DataFrame:
    hr_df = df[df["average_heartrate"].notna()].copy()
    if hr_df.empty:
        return pd.DataFrame(columns=["week_label","avg_hr","peak_hr"])
    weekly_hr = (hr_df.groupby("week")
                 .agg(avg_hr=("average_heartrate","mean"), peak_hr=("max_heartrate","max"))
                 .reset_index().sort_values("week").tail(20))
    weekly_hr["week_label"] = weekly_hr["week"].dt.strftime("%d %b")
    weekly_hr["avg_hr"]  = weekly_hr["avg_hr"].round(0).astype(float).astype(int)
    weekly_hr["peak_hr"] = weekly_hr["peak_hr"].fillna(0).astype(float).astype(int)
    return weekly_hr


def get_weekly_dist(df: pd.DataFrame) -> pd.DataFrame:
    dist_df = df[df["sport"].isin(["Run","Ride"]) & (df["distance_km"] > 0.5)].copy()
    if dist_df.empty:
        return pd.DataFrame()
    weekly_dist = dist_df.groupby(["week","sport"])["distance_km"].sum().reset_index()
    pivot = (weekly_dist.pivot(index="week", columns="sport", values="distance_km")
             .fillna(0).sort_index().tail(20))
    pivot.index = pivot.index.strftime("%d %b")
    for col in ["Run","Ride"]:
        if col not in pivot.columns:
            pivot[col] = 0
    return pivot


def get_pace_df(df: pd.DataFrame) -> pd.DataFrame:
    pace_df = df[
        (df["sport"] == "Run") &
        (df["pace_min_km"].notna()) &
        (df["pace_min_km"] < 12) &
        (df["pace_min_km"] > 3)
    ].copy().sort_values("date")
    if pace_df.empty:
        return pace_df
    pace_df["date_label"] = pace_df["date"].dt.strftime("%d %b '%y")
    pace_df["pace_roll"]  = pace_df["pace_min_km"].rolling(5, min_periods=1).mean()
    return pace_df


def fmt_hrs(h: float) -> str:
    hrs  = int(h)
    mins = round((h - hrs) * 60)
    if hrs == 0:
        return f"{mins}m"
    return f"{hrs}h {mins:02d}m"


def get_summary_stats(df: pd.DataFrame) -> dict:
    now = pd.Timestamp.now()
    total_hours = round(df["moving_time_min"].sum() / 60, 1)
    total_acts  = len(df)
    oldest_date = df["date"].min()
    newest_date = df["date"].max()
    since_label = oldest_date.strftime("%-d %b %Y")
    days_alltime = max((newest_date - oldest_date).days, 1)
    avg_alltime  = round((df["moving_time_min"].sum() / 60) / (days_alltime / 7), 1)
    df_30   = df[df["date"] >= now - timedelta(days=30)]
    avg_30d = round((df_30["moving_time_min"].sum() / 60) / (30 / 7), 1)
    df_10   = df[df["date"] >= now - timedelta(days=10)]
    avg_10d = round((df_10["moving_time_min"].sum() / 60) / (10 / 7), 1)
    per_sport = {}
    for sport, g in df.groupby("sport"):
        per_sport[sport] = {
            "count": len(g),
            "hours": round(g["moving_time_min"].sum() / 60, 1),
            "dist":  round(g["distance_km"].sum(), 1),
            "avg_hr": int(round(g["average_heartrate"].mean(), 0))
                      if g["average_heartrate"].notna().any() else None,
        }
    return {
        "total_hours": total_hours,
        "total_acts":  total_acts,
        "since_label": since_label,
        "avg_alltime": avg_alltime,
        "avg_30d":     avg_30d,
        "avg_10d":     avg_10d,
        "fmt_alltime": fmt_hrs(avg_alltime),
        "fmt_30d":     fmt_hrs(avg_30d),
        "fmt_10d":     fmt_hrs(avg_10d),
        "per_sport":   per_sport,
    }