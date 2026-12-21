"""Fetch today's football fixtures, render 5 localized Reels, and post via Meta Graph API."""
import os
import sys
import time
from datetime import datetime, timezone
import requests
import socket
import urllib3.util.connection as urllib3_cn
urllib3_cn.allowed_gai_family = lambda: socket.AF_INET


from render_reels import LOCALE_TEXT, render_reel

# Priority order for competitions (football-data.org free tier codes)
COMP_PRIORITY = {
    "CL": 1,   # UEFA Champions League
    "PL": 2,   # Premier League
    "PD": 3,   # LaLiga
    "SA": 4,   # Serie A
    "BL1": 5,  # Bundesliga
    "FL1": 6,  # Ligue 1
    "ELC": 7,  # Championship
    "PPL": 8,  # Primeira Liga
    "DED": 9,  # Eredivisie
    "WC": 0,   # World Cup
    "EC": 0,   # Euros
}

COMP_SHORT = {
    "CL": "Champions League",
    "PL": "Premier League",
    "PD": "LaLiga",
    "SA": "Serie A",
    "BL1": "Bundesliga",
    "FL1": "Ligue 1",
    "ELC": "Championship",
    "PPL": "Primeira Liga",
    "DED": "Eredivisie",
    "WC": "World Cup",
    "EC": "UEFA Euro",
}

ACCOUNTS = ["ma", "fr", "de", "es", "uk"]
GRAPH_API_VERSION = "v21.0"


def fetch_todays_matches():
    api_key = os.environ.get("FOOTBALL_DATA_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Missing FOOTBALL_DATA_API_KEY environment variable.")

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    url = "https://api.football-data.org/v4/matches"
    headers = {"X-Auth-Token": api_key}
    params = {}

    resp = requests.get(url, headers=headers, params=params, timeout=30)
    resp.raise_for_status()
    data = resp.json()

    matches = []
    for m in data.get("matches", []):
        code = m.get("competition", {}).get("code", "")
        if code not in COMP_PRIORITY:
            continue
        utc_str = m.get("utcDate", "")
        if not utc_str:
            continue
        utc_dt = datetime.fromisoformat(utc_str.replace("Z", "+00:00"))
        home = m.get("homeTeam", {}).get("shortName") or m.get("homeTeam", {}).get("name", "Home")
        away = m.get("awayTeam", {}).get("shortName") or m.get("awayTeam", {}).get("name", "Away")
        matches.append({
            "priority": COMP_PRIORITY[code],
            "league": COMP_SHORT.get(code, m.get("competition", {}).get("name", code)),
            "matchday": m.get("matchday"),
            "home": home,
            "away": away,
            "utc_dt": utc_dt,
            "venue": "",
        })

    matches.sort(key=lambda x: (x["priority"], x["utc_dt"]))
    return matches


def wait_for_public_url(video_url, timeout=180):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            r = requests.head(video_url, timeout=10, allow_redirects=True)
            if r.status_code == 200:
                print(f"Video live at {video_url}")
                return True
        except Exception:
            pass
        time.sleep(10)
    return False


def publish_reel_to_instagram(ig_user_id, access_token, video_url, caption):
    base = f"https://graph.facebook.com/{GRAPH_API_VERSION}"

    # 1. Create media container for REELS
    create_resp = requests.post(
        f"{base}/{ig_user_id}/media",
        data={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": "true",
            "access_token": access_token,
        },
        timeout=30,
    )
    create_data = create_resp.json()
    if "id" not in create_data:
        raise RuntimeError(f"Failed creating media container: {create_data}")
    creation_id = create_data["id"]

    # 2. Poll container status until FINISHED
    for _ in range(30):
        time.sleep(6)
        status_resp = requests.get(
            f"{base}/{creation_id}",
            params={"fields": "status_code,status", "access_token": access_token},
            timeout=20,
        )
        status_data = status_resp.json()
        code = status_data.get("status_code")
        print(f"  Container {creation_id} status: {code}")
        if code == "FINISHED":
            break
        if code == "ERROR":
            raise RuntimeError(f"Instagram processing failed: {status_data}")
    else:
        raise TimeoutError(f"Instagram container {creation_id} did not finish in time.")

    # 3. Publish the Reel
    pub_resp = requests.post(
        f"{base}/{ig_user_id}/media_publish",
        data={"creation_id": creation_id, "access_token": access_token},
        timeout=30,
    )
    pub_data = pub_resp.json()
    if "id" not in pub_data:
        raise RuntimeError(f"Failed publishing Reel: {pub_data}")
    return pub_data["id"]


def mode_render():
    matches = fetch_todays_matches()
    if not matches:
        print("No tracked matches today. Skipping reel generation.")
        return

    print(f"Found {len(matches)} tracked matches today.")
    audio_path = os.path.join("assets", "audio.m4a")
    out_dir = os.path.join("docs", "reels")
    os.makedirs(out_dir, exist_ok=True)

    for key in ACCOUNTS:
        cfg = LOCALE_TEXT[key]
        out_path = os.path.join(out_dir, cfg["filename"])
        caption = render_reel(key, matches, out_path, audio_path=audio_path)
        with open(out_path.replace(".mp4", "_caption.txt"), "w", encoding="utf-8") as f:
            f.write(caption)
        print(f"Rendered {out_path}")


def mode_publish():
    pages_base_url = os.environ.get("PAGES_BASE_URL", "").rstrip("/")
    if not pages_base_url:
        print("PAGES_BASE_URL not set; skipping Instagram publishing.")
        return

    for key in ACCOUNTS:
        cfg = LOCALE_TEXT[key]
        ig_user_id = os.environ.get(f"IG_USER_ID_{key.upper()}", "").strip()
        token = os.environ.get(f"IG_ACCESS_TOKEN_{key.upper()}", "").strip()
        if not ig_user_id or not token:
            print(f"Skipping {cfg['handle']} (no IG_USER_ID_{key.upper()} / IG_ACCESS_TOKEN_{key.upper()} secret).")
            continue

        cap_path = os.path.join("docs", "reels", cfg["filename"].replace(".mp4", "_caption.txt"))
        if not os.path.exists(cap_path):
            print(f"No reel generated today for {cfg['handle']}; skipping.")
            continue

        with open(cap_path, "r", encoding="utf-8") as f:
            caption = f.read()

        video_url = f"{pages_base_url}/reels/{cfg['filename']}?t={int(time.time())}"
        print(f"Waiting for public URL for {cfg['handle']}: {video_url}")
        if not wait_for_public_url(video_url, timeout=180):
            print(f"WARNING: Timed out waiting for {video_url}")
            continue

        try:
            post_id = publish_reel_to_instagram(ig_user_id, token, video_url, caption)
            print(f"Published {cfg['handle']} -> post id {post_id}")
        except Exception as exc:
            print(f"ERROR publishing {cfg['handle']}: {exc}")


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "render"
    if action == "render":
        mode_render()
    elif action == "publish":
        mode_publish()
    else:
        raise ValueError(f"Unknown action: {action}")
