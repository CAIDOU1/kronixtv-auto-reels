"""Fetch today's top football fixtures (football-data.org + free ESPN public feeds),
smart-pick the marquee clash, render 5 localized Reels, and auto-post across ALL 25 accounts:
- 5 Instagram accounts (Reels, with settled 5.5s cover thumbnail)
- 5 Facebook Pages (Reels, auto-fetching Page token from System User token)
- 5 Threads profiles (Video posts, auto-fetching Threads User ID + 500-byte safe caption)
- 5 YouTube channels (Shorts, pure requests resumable upload)
- 5 TikTok accounts (Content Posting API FILE_UPLOAD: Drafts mode or Direct Post mode!)

Upgrades included:
1. Clears yesterday's docs/reels/* before rendering -> NEVER re-posts stale videos on 0-match days.
2. Merges free ESPN public scoreboard feeds (Europa League, Conference League, Supercoppa Italiana,
   Supercopa de España, Trophée des Champions, FA Cup, Carabao Cup, Copa del Rey, Coppa Italia,
   DFB-Pokal, Coupe de France, AFCON).
3. Automatic deduplication across sources (never lists the same fixture twice).
4. Smart marquee match scoring (big clubs + finals + top competitions get the golden border).
5. Dynamic hashtags matching ONLY today's actual competitions.
6. Sets thumb_offset="5500" on Instagram so the grid shows the settled 5.5s frame as the cover.
7. Auto-posts to Facebook Pages Reels + Threads + YouTube Shorts + TikTok.
8. Automatic retries on transient API errors + per-account 25-line publish summary report.
"""
import glob
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
import requests

from render_reels import LOCALE_TEXT, render_reel

ACCOUNTS = ["ma", "fr", "de", "es", "uk"]
GRAPH_API_VERSION = "v21.0"
THREADS_API_VERSION = "v1.0"
THREADS_BASE = f"https://graph.threads.net/{THREADS_API_VERSION}"
TIKTOK_BASE = "https://open.tiktokapis.com/v2"
REELS_DIR = os.path.join("docs", "reels")
AUDIO_PATH = os.path.join("assets", "audio.m4a")

COMP_PRIORITY = {
    "WC": 0,
    "EC": 0,
    "CL": 1,
    "EL": 2,
    "UECL": 3,
    "SUPER": 2,
    "PL": 3,
    "PD": 4,
    "SA": 5,
    "BL1": 6,
    "FL1": 7,
    "CUP": 8,
    "PPL": 9,
    "DED": 10,
    "ELC": 11,
}

FD_COMP_SHORT = {
    "WC": "World Cup",
    "EC": "UEFA Euro",
    "CL": "Champions League",
    "PL": "Premier League",
    "PD": "LaLiga",
    "SA": "Serie A",
    "BL1": "Bundesliga",
    "FL1": "Ligue 1",
    "PPL": "Primeira Liga",
    "DED": "Eredivisie",
    "ELC": "Championship",
}

ESPN_FEEDS = [
    ("uefa.europa", "Europa League", "EL"),
    ("uefa.europa.conf", "Conference League", "UECL"),
    ("ita.super_cup", "Supercoppa Italiana", "SUPER"),
    ("esp.super_cup", "Supercopa de España", "SUPER"),
    ("fra.super_cup", "Trophée des Champions", "SUPER"),
    ("eng.fa", "FA Cup", "CUP"),
    ("eng.league_cup", "Carabao Cup", "CUP"),
    ("esp.copa_del_rey", "Copa del Rey", "CUP"),
    ("ita.coppa_italia", "Coppa Italia", "CUP"),
    ("ger.dfb_pokal", "DFB-Pokal", "CUP"),
    ("fra.coupe_de_france", "Coupe de France", "CUP"),
    ("caf.nations", "AFCON", "EC"),
]

BIG_CLUBS = {
    "real madrid", "barcelona", "atletico", "atlético", "man city", "manchester city",
    "man united", "manchester united", "liverpool", "arsenal", "chelsea", "tottenham",
    "bayern", "dortmund", "leverkusen", "psg", "paris", "marseille", "lyon",
    "inter", "milan", "juventus", "napoli", "roma", "lazio", "atalanta",
    "benfica", "porto", "sporting", "ajax", "feyenoord", "psv", "galatasaray",
    "fenerbahce", "fenerbahçe", "morocco", "france", "spain", "germany", "england",
}

MAX_FIXTURES_TOTAL = 30  # Up to 3 clean 10-match slides


def _norm_team(name):
    s = name.lower()
    s = re.sub(r"\b(fc|cf|sc|ac|as|afc|ss|us|cd|ud|rc|cp|sl|sporting|club|de|la)\b", "", s)
    return re.sub(r"[^a-z0-9]", "", s)


def _match_key(home, away, utc_dt):
    return (_norm_team(home)[:6], _norm_team(away)[:6], utc_dt.strftime("%Y-%m-%d"))


def _marquee_score(m):
    score = (15 - m["priority"]) * 10
    combined = f"{m['home']} {m['away']}".lower()
    for club in BIG_CLUBS:
        if club in combined:
            score += 22
    league_l = m["league"].lower()
    if "super" in league_l or "champions" in league_l:
        score += 20
    if m.get("round_label") and any(w in m["round_label"].lower() for w in ("final", "semi")):
        score += 35
    return score


def _clean_reels_dir():
    os.makedirs(REELS_DIR, exist_ok=True)
    for pattern in ("*.mp4", "*_caption.txt"):
        for path in glob.glob(os.path.join(REELS_DIR, pattern)):
            try:
                os.remove(path)
            except OSError:
                pass


def _trim_threads_caption(text, max_bytes=490):
    """Threads counts emojis as UTF-8 bytes with a 500-byte limit."""
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    lines = text.splitlines()
    while lines and len("\n".join(lines).encode("utf-8")) > max_bytes:
        if len(lines) > 3:
            lines.pop(-2)
        else:
            break
    out = "\n".join(lines)
    if len(out.encode("utf-8")) <= max_bytes:
        return out
    return out.encode("utf-8")[: max_bytes - 1].decode("utf-8", errors="ignore").rstrip() + "…"


def _build_youtube_title(caption):
    first_line = (caption.splitlines()[0] if caption else "Today's Football Matches").strip()
    suffix = " #Shorts"
    max_base = 100 - len(suffix)
    if len(first_line) > max_base:
        first_line = first_line[: max_base - 1].rstrip() + "…"
    return f"{first_line}{suffix}"


def fetch_football_data_matches():
    api_key = os.environ.get("FOOTBALL_DATA_API_KEY", "").strip()
    if not api_key:
        print("INFO: FOOTBALL_DATA_API_KEY missing; relying on free ESPN feeds only.")
        return []

    url = "https://api.football-data.org/v4/matches"
    headers = {"X-Auth-Token": api_key}
    try:
        resp = requests.get(url, headers=headers, timeout=30)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:
        print(f"WARNING: football-data.org fetch failed: {exc}")
        return []

    out = []
    for m in data.get("matches", []):
        code = m.get("competition", {}).get("code", "")
        if code not in FD_COMP_SHORT:
            continue
        utc_str = m.get("utcDate", "")
        if not utc_str:
            continue
        utc_dt = datetime.fromisoformat(utc_str.replace("Z", "+00:00"))
        home = m.get("homeTeam", {}).get("shortName") or m.get("homeTeam", {}).get("name", "Home")
        away = m.get("awayTeam", {}).get("shortName") or m.get("awayTeam", {}).get("name", "Away")
        out.append({
            "priority": COMP_PRIORITY.get(code, 10),
            "league": FD_COMP_SHORT[code],
            "matchday": m.get("matchday"),
            "round_label": "",
            "home": home,
            "away": away,
            "utc_dt": utc_dt,
            "venue": "",
        })
    return out


def fetch_espn_matches():
    today_espn = datetime.now(timezone.utc).strftime("%Y%m%d")
    out = []
    for slug, label, p_code in ESPN_FEEDS:
        url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard"
        try:
            resp = requests.get(url, params={"dates": today_espn}, timeout=12)
            if resp.status_code != 200:
                continue
            data = resp.json()
        except Exception:
            continue

        for ev in data.get("events", []):
            date_str = ev.get("date", "")
            if not date_str:
                continue
            try:
                utc_dt = datetime.fromisoformat(date_str.replace("Z", "+00:00"))
            except ValueError:
                continue
            if utc_dt.strftime("%Y%m%d") != today_espn:
                continue

            comps = ev.get("competitions", [])
            if not comps:
                continue
            competitors = comps[0].get("competitors", [])
            if len(competitors) < 2:
                continue
            home_c = next((c for c in competitors if c.get("homeAway") == "home"), competitors[0])
            away_c = next((c for c in competitors if c.get("homeAway") == "away"), competitors[1])
            home = home_c.get("team", {}).get("shortDisplayName") or home_c.get("team", {}).get("name", "Home")
            away = away_c.get("team", {}).get("shortDisplayName") or away_c.get("team", {}).get("name", "Away")

            notes = comps[0].get("notes", [])
            round_label = notes[0].get("headline", "") if notes else ""

            out.append({
                "priority": COMP_PRIORITY.get(p_code, 8),
                "league": label,
                "matchday": None,
                "round_label": round_label,
                "home": home,
                "away": away,
                "utc_dt": utc_dt,
                "venue": "",
            })
    return out


def fetch_todays_matches():
    combined = fetch_football_data_matches() + fetch_espn_matches()
    seen = set()
    deduped = []
    for m in combined:
        k = _match_key(m["home"], m["away"], m["utc_dt"])
        if k in seen:
            continue
        seen.add(k)
        deduped.append(m)

    if not deduped:
        return []

    marquee = max(deduped, key=_marquee_score)
    rest = [m for m in deduped if m is not marquee]
    rest.sort(key=lambda x: (x["priority"], x["utc_dt"]))
    return ([marquee] + rest)[:MAX_FIXTURES_TOTAL]


def build_dynamic_caption(account_key, base_caption, matches):
    lines = base_caption.rstrip().splitlines()
    if lines and lines[-1].strip().startswith("#"):
        lines = lines[:-1]
    while lines and not lines[-1].strip():
        lines.pop()

    base_tags = {
        "ma": ["#KronixTV", "#Football", "#MatchsDuJour", "#MarocFoot"],
        "fr": ["#KronixTV", "#Foot", "#MatchsDuJour", "#ProgrammeTVFoot"],
        "de": ["#KronixTV", "#Fussball", "#SpieleDesTages", "#FussballHeute"],
        "es": ["#KronixTV", "#Futbol", "#PartidosDeHoy", "#AgendaFutbol"],
        "uk": ["#KronixTV", "#Football", "#TodaysFixtures", "#FootballToday"],
    }[account_key]

    league_tags = []
    seen = set(t.lower() for t in base_tags)
    for m in matches:
        tag = "#" + re.sub(r"[^A-Za-z0-9]", "", m["league"])
        if tag.lower() not in seen and len(tag) > 2:
            seen.add(tag.lower())
            league_tags.append(tag)

    lines.append("")
    lines.append(" ".join(base_tags + league_tags[:5]))
    return "\n".join(lines)


def wait_for_public_url(video_url, expected_size=None, timeout=240):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            probe_url = f"{video_url}&chk={int(time.time())}" if "?" in video_url else f"{video_url}?chk={int(time.time())}"
            r = requests.head(probe_url, timeout=10, allow_redirects=True)
            if r.status_code == 200:
                cl = r.headers.get("Content-Length")
                if expected_size is None or (cl and int(cl) == expected_size):
                    print(f"Fresh video live at {video_url} ({cl or 'unknown'} bytes)")
                    return True
                print(f"Waiting for GitHub Pages deploy (remote={cl} vs local={expected_size} bytes)...")
        except Exception:
            pass
        time.sleep(12)
    return False


def publish_reel_to_instagram(ig_user_id, access_token, video_url, caption):
    base = f"https://graph.facebook.com/{GRAPH_API_VERSION}"

    create_resp = requests.post(
        f"{base}/{ig_user_id}/media",
        data={
            "media_type": "REELS",
            "video_url": video_url,
            "caption": caption,
            "share_to_feed": "true",
            "thumb_offset": "5500",
            "access_token": access_token,
        },
        timeout=30,
    )
    create_data = create_resp.json()
    if "id" not in create_data:
        raise RuntimeError(f"Failed creating IG media container: {create_data}")
    creation_id = create_data["id"]

    for _ in range(30):
        time.sleep(8)
        status_resp = requests.get(
            f"{base}/{creation_id}",
            params={"fields": "status_code,status", "access_token": access_token},
            timeout=20,
        )
        status_data = status_resp.json()
        code = status_data.get("status_code")
        print(f"  IG container {creation_id} status: {code}")
        if code == "FINISHED":
            break
        if code == "ERROR":
            raise RuntimeError(f"Instagram processing failed: {status_data}")
    else:
        raise TimeoutError(f"Instagram container {creation_id} did not finish in time.")

    last_err = None
    for attempt in range(1, 4):
        pub_resp = requests.post(
            f"{base}/{ig_user_id}/media_publish",
            data={"creation_id": creation_id, "access_token": access_token},
            timeout=30,
        )
        pub_data = pub_resp.json()
        if "id" in pub_data:
            return pub_data["id"]
        last_err = pub_data
        err_obj = pub_data.get("error", {})
        if err_obj.get("is_transient") or attempt < 3:
            wait_s = attempt * 8
            print(f"  IG publish retry {attempt}/3 in {wait_s}s after: {err_obj.get('message')}")
            time.sleep(wait_s)
    raise RuntimeError(f"Failed publishing IG Reel: {last_err}")


def get_page_access_token(page_id, system_token):
    base = f"https://graph.facebook.com/{GRAPH_API_VERSION}"
    resp = requests.get(
        f"{base}/{page_id}",
        params={"fields": "access_token", "access_token": system_token},
        timeout=20,
    )
    data = resp.json()
    if "access_token" not in data:
        raise RuntimeError(f"Could not fetch Page token for {page_id}: {data}")
    return data["access_token"]


def publish_reel_to_facebook_page(page_id, system_token, video_url, caption):
    base = f"https://graph.facebook.com/{GRAPH_API_VERSION}"
    page_token = get_page_access_token(page_id, system_token)

    start_resp = requests.post(
        f"{base}/{page_id}/video_reels",
        json={"upload_phase": "start", "access_token": page_token},
        timeout=30,
    )
    start_data = start_resp.json()
    if "video_id" not in start_data:
        raise RuntimeError(f"FB start failed: {start_data}")
    video_id = start_data["video_id"]

    upload_url = f"https://rupload.facebook.com/video-upload/{GRAPH_API_VERSION}/{video_id}"
    up_resp = requests.post(
        upload_url,
        headers={
            "Authorization": f"OAuth {page_token}",
            "file_url": video_url,
        },
        timeout=60,
    )
    up_data = up_resp.json()
    if not up_data.get("success"):
        raise RuntimeError(f"FB upload failed: {up_data}")

    last_err = None
    for attempt in range(1, 4):
        fin_resp = requests.post(
            f"{base}/{page_id}/video_reels",
            data={
                "access_token": page_token,
                "video_id": video_id,
                "upload_phase": "finish",
                "video_state": "PUBLISHED",
                "description": caption,
            },
            timeout=30,
        )
        fin_data = fin_resp.json()
        if fin_data.get("success"):
            return video_id
        last_err = fin_data
        if attempt < 3:
            wait_s = attempt * 8
            print(f"  FB publish retry {attempt}/3 in {wait_s}s after: {fin_data}")
            time.sleep(wait_s)
    raise RuntimeError(f"FB finish failed: {last_err}")


def publish_video_to_threads(threads_token, video_url, caption):
    me_resp = requests.get(
        f"{THREADS_BASE}/me",
        params={"fields": "id", "access_token": threads_token},
        timeout=20,
    )
    me_data = me_resp.json()
    if "id" not in me_data:
        raise RuntimeError(f"Threads /me failed: {me_data}")
    user_id = me_data["id"]

    text = _trim_threads_caption(caption)
    create_resp = requests.post(
        f"{THREADS_BASE}/{user_id}/threads",
        data={
            "media_type": "VIDEO",
            "video_url": video_url,
            "text": text,
            "access_token": threads_token,
        },
        timeout=30,
    )
    create_data = create_resp.json()
    if "id" not in create_data:
        raise RuntimeError(f"Threads container create failed: {create_data}")
    creation_id = create_data["id"]

    for _ in range(18):
        time.sleep(10)
        st_resp = requests.get(
            f"{THREADS_BASE}/{creation_id}",
            params={"fields": "status,error_message", "access_token": threads_token},
            timeout=20,
        )
        st_data = st_resp.json()
        status = st_data.get("status")
        print(f"  TH container {creation_id} status: {status}")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Threads processing failed: {st_data}")
    else:
        raise TimeoutError(f"Threads container {creation_id} did not finish in time.")

    last_err = None
    for attempt in range(1, 4):
        pub_resp = requests.post(
            f"{THREADS_BASE}/{user_id}/threads_publish",
            data={"creation_id": creation_id, "access_token": threads_token},
            timeout=30,
        )
        pub_data = pub_resp.json()
        if "id" in pub_data:
            return pub_data["id"]
        last_err = pub_data
        if attempt < 3:
            wait_s = attempt * 8
            print(f"  TH publish retry {attempt}/3 in {wait_s}s after: {pub_data}")
            time.sleep(wait_s)
    raise RuntimeError(f"Threads publish failed: {last_err}")


def publish_short_to_youtube(client_id, client_secret, refresh_token, mp4_path, caption, privacy_status="private"):
    tok_resp = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "refresh_token": refresh_token,
            "grant_type": "refresh_token",
        },
        timeout=20,
    )
    tok_data = tok_resp.json()
    if "access_token" not in tok_data:
        raise RuntimeError(f"YouTube token refresh failed: {tok_data}")
    access_token = tok_data["access_token"]

    title = _build_youtube_title(caption)
    description = f"{caption}\n\n#Shorts" if "#shorts" not in caption.lower() else caption
    metadata = {
        "snippet": {
            "title": title,
            "description": description[:5000],
            "categoryId": "17",
        },
        "status": {
            "privacyStatus": privacy_status,
            "selfDeclaredMadeForKids": False,
        },
    }

    file_size = os.path.getsize(mp4_path)
    init_resp = requests.post(
        "https://www.googleapis.com/upload/youtube/v3/videos",
        params={"uploadType": "resumable", "part": "snippet,status"},
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
            "X-Upload-Content-Length": str(file_size),
            "X-Upload-Content-Type": "video/mp4",
        },
        json=metadata,
        timeout=30,
    )
    if init_resp.status_code not in (200, 201) or "Location" not in init_resp.headers:
        raise RuntimeError(f"YouTube upload init failed ({init_resp.status_code}): {init_resp.text[:300]}")

    upload_url = init_resp.headers["Location"]
    with open(mp4_path, "rb") as vf:
        up_resp = requests.put(
            upload_url,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "video/mp4",
                "Content-Length": str(file_size),
            },
            data=vf,
            timeout=180,
        )
    if up_resp.status_code not in (200, 201):
        raise RuntimeError(f"YouTube upload PUT failed ({up_resp.status_code}): {up_resp.text[:300]}")
    return up_resp.json().get("id", "uploaded")


def publish_video_to_tiktok(client_key, client_secret, refresh_token, mp4_path, caption, mode="draft", privacy="SELF_ONLY", secret_name=None):
    """Refresh TikTok access token and upload local MP4 via FILE_UPLOAD (no domain verification needed)."""
    tok_resp = requests.post(
        f"{TIKTOK_BASE}/oauth/token/",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        data={
            "client_key": client_key,
            "client_secret": client_secret,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
        },
        timeout=20,
    )
    tok_data = tok_resp.json()
    access_token = tok_data.get("access_token")
    if not access_token:
        raise RuntimeError(f"TikTok token refresh failed: {tok_data}")

    # TikTok rotates refresh tokens on every refresh — persist the new one automatically!
    new_refresh = tok_data.get("refresh_token")
    gh_repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    gh_token = os.environ.get("GH_TOKEN", "").strip()
    if secret_name and new_refresh and new_refresh != refresh_token and gh_repo and gh_token:
        try:
            env = os.environ.copy()
            env["GH_TOKEN"] = gh_token
            subprocess.run(
                ["gh", "secret", "set", secret_name, "--repo", gh_repo],
                input=new_refresh,
                text=True,
                check=True,
                env=env,
            )
            print(f"  Auto-saved rotated TikTok refresh token to {secret_name}")
        except Exception as save_exc:
            print(f"  WARNING: Could not auto-save rotated {secret_name}: {save_exc}")

    file_size = os.path.getsize(mp4_path)
    source_info = {
        "source": "FILE_UPLOAD",
        "video_size": file_size,
        "chunk_size": file_size,
        "total_chunk_count": 1,
    }

    if mode.lower() == "direct":
        endpoint = f"{TIKTOK_BASE}/post/publish/video/init/"
        body = {
            "post_info": {
                "title": caption[:2200],
                "privacy_level": privacy,
                "disable_duet": False,
                "disable_comment": False,
                "disable_stitch": False,
            },
            "source_info": source_info,
        }
    else:
        endpoint = f"{TIKTOK_BASE}/post/publish/inbox/video/init/"
        body = {"source_info": source_info}

    init_resp = requests.post(
        endpoint,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json; charset=UTF-8",
        },
        json=body,
        timeout=30,
    )
    init_data = init_resp.json()
    data_obj = init_data.get("data") or {}
    upload_url = data_obj.get("upload_url")
    publish_id = data_obj.get("publish_id")
    if not upload_url:
        raise RuntimeError(f"TikTok init failed: {init_data}")

    with open(mp4_path, "rb") as vf:
        up_resp = requests.put(
            upload_url,
            headers={
                "Content-Type": "video/mp4",
                "Content-Length": str(file_size),
                "Content-Range": f"bytes 0-{file_size - 1}/{file_size}",
            },
            data=vf,
            timeout=180,
        )
    if up_resp.status_code not in (200, 201):
        raise RuntimeError(f"TikTok upload PUT failed ({up_resp.status_code}): {up_resp.text[:300]}")
    return publish_id or "uploaded"


def mode_render():
    _clean_reels_dir()
    matches = fetch_todays_matches()
    if not matches:
        print("No tracked matches today. Cleared stale files and skipping reel generation.")
        return

    print(f"Found {len(matches)} unique top matches today. Marquee: {matches[0]['home']} vs {matches[0]['away']} ({matches[0]['league']})")
    for key in ACCOUNTS:
        cfg = LOCALE_TEXT[key]
        out_path = os.path.join(REELS_DIR, cfg["filename"])
        raw_caption = render_reel(key, matches, out_path, audio_path=AUDIO_PATH)
        caption = build_dynamic_caption(key, raw_caption, matches)
        with open(out_path.replace(".mp4", "_caption.txt"), "w", encoding="utf-8") as f:
            f.write(caption)
        print(f"Rendered {out_path}")


def mode_publish():
    pages_base_url = os.environ.get("PAGES_BASE_URL", "").rstrip("/")
    if not pages_base_url:
        print("PAGES_BASE_URL not set; skipping publishing.")
        return

    shared_meta_token = os.environ.get("META_ACCESS_TOKEN", "").strip()
    yt_client_id = os.environ.get("YT_CLIENT_ID", "").strip()
    yt_client_secret = os.environ.get("YT_CLIENT_SECRET", "").strip()
    yt_privacy = os.environ.get("YT_PRIVACY", "private").strip() or "private"
    tt_client_key = os.environ.get("TIKTOK_CLIENT_KEY", "").strip()
    tt_client_secret = os.environ.get("TIKTOK_CLIENT_SECRET", "").strip()
    tt_mode = os.environ.get("TIKTOK_MODE", "draft").strip() or "draft"
    tt_privacy = os.environ.get("TIKTOK_PRIVACY", "SELF_ONLY").strip() or "SELF_ONLY"

    results = []

    for key in ACCOUNTS:
        cfg = LOCALE_TEXT[key]
        key_u = key.upper()
        ig_user_id = os.environ.get(f"IG_USER_ID_{key_u}", "").strip()
        fb_page_id = os.environ.get(f"FB_PAGE_ID_{key_u}", "").strip()
        meta_token = shared_meta_token or os.environ.get(f"IG_ACCESS_TOKEN_{key_u}", "").strip()
        threads_token = os.environ.get(f"THREADS_ACCESS_TOKEN_{key_u}", "").strip()
        yt_refresh = os.environ.get(f"YT_REFRESH_TOKEN_{key_u}", "").strip()
        tt_refresh = os.environ.get(f"TIKTOK_REFRESH_TOKEN_{key_u}", "").strip()

        mp4_path = os.path.join(REELS_DIR, cfg["filename"])
        cap_path = mp4_path.replace(".mp4", "_caption.txt")
        if not os.path.exists(cap_path):
            for plat in ("IG", "FB", "TH", "YT", "TT"):
                results.append((f"{cfg['handle']} [{plat}]", "SKIPPED (no matches today)"))
            continue

        with open(cap_path, "r", encoding="utf-8") as f:
            caption = f.read()

        # YouTube Shorts (direct local MP4 upload)
        if yt_client_id and yt_client_secret and yt_refresh and os.path.exists(mp4_path):
            try:
                yt_id = publish_short_to_youtube(yt_client_id, yt_client_secret, yt_refresh, mp4_path, caption, yt_privacy)
                results.append((f"{cfg['handle']} [YT]", f"PUBLISHED ({yt_id}, {yt_privacy})"))
            except Exception as exc:
                print(f"ERROR publishing YT {cfg['handle']}: {exc}")
                results.append((f"{cfg['handle']} [YT]", f"ERROR ({exc})"))
        else:
            results.append((f"{cfg['handle']} [YT]", "SKIPPED (missing secret)"))

        # TikTok (direct local MP4 FILE_UPLOAD)
        if tt_client_key and tt_client_secret and tt_refresh and os.path.exists(mp4_path):
            try:
                tt_id = publish_video_to_tiktok(tt_client_key, tt_client_secret, tt_refresh, mp4_path, caption, tt_mode, tt_privacy, secret_name=f"TIKTOK_REFRESH_TOKEN_{key_u}")
                results.append((f"{cfg['handle']} [TT]", f"UPLOADED ({tt_id}, {tt_mode})"))
            except Exception as exc:
                print(f"ERROR publishing TT {cfg['handle']}: {exc}")
                results.append((f"{cfg['handle']} [TT]", f"ERROR ({exc})"))
        else:
            results.append((f"{cfg['handle']} [TT]", "SKIPPED (missing secret)"))

        # Meta platforms fetch from public GitHub Pages URL
        video_url = f"{pages_base_url}/reels/{cfg['filename']}?t={int(time.time())}"
        print(f"Waiting for public URL for {cfg['handle']}: {video_url}")
        expected_size = os.path.getsize(mp4_path) if os.path.exists(mp4_path) else None
        if not wait_for_public_url(video_url, expected_size=expected_size, timeout=240):
            for plat in ("IG", "FB", "TH"):
                results.append((f"{cfg['handle']} [{plat}]", "FAILED (URL timeout)"))
            continue

        # Instagram Reel
        if ig_user_id and meta_token:
            try:
                post_id = publish_reel_to_instagram(ig_user_id, meta_token, video_url, caption)
                results.append((f"{cfg['handle']} [IG]", f"PUBLISHED ({post_id})"))
            except Exception as exc:
                print(f"ERROR publishing IG {cfg['handle']}: {exc}")
                results.append((f"{cfg['handle']} [IG]", f"ERROR ({exc})"))
        else:
            results.append((f"{cfg['handle']} [IG]", "SKIPPED (missing secret)"))

        # Facebook Page Reel
        if fb_page_id and meta_token:
            try:
                fb_id = publish_reel_to_facebook_page(fb_page_id, meta_token, video_url, caption)
                results.append((f"{cfg['handle']} [FB]", f"PUBLISHED ({fb_id})"))
            except Exception as exc:
                print(f"ERROR publishing FB {cfg['handle']}: {exc}")
                results.append((f"{cfg['handle']} [FB]", f"ERROR ({exc})"))
        else:
            results.append((f"{cfg['handle']} [FB]", "SKIPPED (missing secret)"))

        # Threads Video Post
        if threads_token:
            try:
                th_id = publish_video_to_threads(threads_token, video_url, caption)
                results.append((f"{cfg['handle']} [TH]", f"PUBLISHED ({th_id})"))
            except Exception as exc:
                print(f"ERROR publishing TH {cfg['handle']}: {exc}")
                results.append((f"{cfg['handle']} [TH]", f"ERROR ({exc})"))
        else:
            results.append((f"{cfg['handle']} [TH]", "SKIPPED (missing secret)"))

    print("\n=== PUBLISH SUMMARY ===")
    for label, status in results:
        print(f"  {label}: {status}")


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "render"
    if action == "render":
        mode_render()
    elif action == "publish":
        mode_publish()
    else:
        raise ValueError(f"Unknown action: {action}")
