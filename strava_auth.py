import requests
import streamlit as st
from urllib.parse import urlencode

STRAVA_AUTH_URL  = "https://www.strava.com/oauth/authorize"
STRAVA_TOKEN_URL = "https://www.strava.com/oauth/token"
SCOPES           = "read,activity:read_all"


def get_auth_url(redirect_uri: str) -> str:
    params = {
        "client_id":       st.secrets["strava"]["client_id"],
        "redirect_uri":    redirect_uri,
        "response_type":   "code",
        "approval_prompt": "auto",
        "scope":           SCOPES,
    }
    return f"{STRAVA_AUTH_URL}?{urlencode(params)}"


def exchange_code_for_token(code: str) -> dict:
    resp = requests.post(STRAVA_TOKEN_URL, data={
        "client_id":     st.secrets["strava"]["client_id"],
        "client_secret": st.secrets["strava"]["client_secret"],
        "code":          code,
        "grant_type":    "authorization_code",
    })
    resp.raise_for_status()
    return resp.json()


def refresh_access_token(refresh_token: str) -> dict:
    resp = requests.post(STRAVA_TOKEN_URL, data={
        "client_id":     st.secrets["strava"]["client_id"],
        "client_secret": st.secrets["strava"]["client_secret"],
        "refresh_token": refresh_token,
        "grant_type":    "refresh_token",
    })
    resp.raise_for_status()
    return resp.json()


def get_valid_token():
    import time
    if "token" not in st.session_state:
        return None
    token = st.session_state["token"]
    if token["expires_at"] < time.time() + 60:
        try:
            new_token =