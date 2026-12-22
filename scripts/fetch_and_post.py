"""Fetch today's top football fixtures (football-data.org + free ESPN public feeds),
smart-pick the marquee clash, render 5 localized Reels, and auto-post via Meta Graph API.

Upgrades included:
1. Clears yesterday's docs/reels/* before rendering -> NEVER re-posts stale videos on 0-match days.
2. Merges free ESPN public scoreboard feeds (Europa League, Conference League, Supercoppa Italiana,
   Supercopa de España, FA Cup, Carabao Cup, Copa del Rey, Coppa Italia, DFB-Pokal, Coupe de France, AFCON).
3. Automatic deduplication across sources (never lists the same fixture twice).
4. Smart marquee match scoring (big clubs + finals + top competitions get the golden border).
5. Dynamic hashtags matching ONLY today's actual competitions.
6. Sets thumb_offset="5500" so Instagram shows the settled 5.5s frame as the grid cover.
7. Automatic retries on transient Meta API errors + per-account publish summary report.
"""
import glob
import os
import re
import sys
import time
from datetime import datetime, timezone
import requests

from render_reels import LOCALE_TEXT, render_reel

ACCOUNTS = ["ma", "fr", "de", "es", "uk"]
GRAPH_API_VERSION = "v21.0"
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
        raise RuntimeError(f"Failed creating media container: {create_data}")
    creation_id = create_data["id"]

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
            print(f"  Publish retry {attempt}/3 in {wait_s}s after: {err_obj.get('message')}")
            time.sleep(wait_s)
    raise RuntimeError(f"Failed publishing Reel: {last_err}")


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
        print("PAGES_BASE_URL not set; skipping Instagram publishing.")
        return

    results = []
    for key in ACCOUNTS:
        cfg = LOCALE_TEXT[key]
        ig_user_id = os.environ.get(f"IG_USER_ID_{key.upper()}", "").strip()
        token = os.environ.get(f"IG_ACCESS_TOKEN_{key.upper()}", "").strip()
        if not ig_user_id or not token:
            results.append((cfg["handle"], "SKIPPED (missing secret)"))
            continue

        cap_path = os.path.join(REELS_DIR, cfg["filename"].replace(".mp4", "_caption.txt"))
        if not os.path.exists(cap_path):
            results.append((cfg["handle"], "SKIPPED (no matches today)"))
            continue

        with open(cap_path, "r", encoding="utf-8") as f:
            caption = f.read()

        video_url = f"{pages_base_url}/reels/{cfg['filename']}?t={int(time.time())}"
        print(f"Waiting for public URL for {cfg['handle']}: {video_url}")
        if not wait_for_public_url(video_url, timeout=180):
            results.append((cfg["handle"], "FAILED (URL timeout)"))
            continue

        try:
            post_id = publish_reel_to_instagram(ig_user_id, token, video_url, caption)
            results.append((cfg["handle"], f"PUBLISHED ({post_id})"))
        except Exception as exc:
            print(f"ERROR publishing {cfg['handle']}: {exc}")
            results.append((cfg["handle"], f"ERROR ({exc})"))

    print("\n=== PUBLISH SUMMARY ===")
    for handle, status in results:
        print(f"  {handle}: {status}")


if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "render"
    if action == "render":
        mode_render()
    elif action == "publish":
        mode_publish()
    else:
        raise ValueError(f"Unknown action: {action}")
