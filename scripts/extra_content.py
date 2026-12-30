"""KronixTV Automated Organic Content Engine (100% Free, Ban-Safe)

Generates and publishes 3 high-engagement organic formats using your existing
GitHub Secrets and football-data.org API (zero extra cost, zero new secrets):

Modes:
  python3 scripts/extra_content.py render_recap      -> Yesterday's results + Top 5 standings cards
  python3 scripts/extra_content.py publish_recap     -> Post recap cards to IG + FB + Threads
  python3 scripts/extra_content.py render_poll       -> Today's marquee "Who wins?" poll card
  python3 scripts/extra_content.py publish_poll      -> Post poll cards to IG + FB + Threads
  python3 scripts/extra_content.py threads_text      -> Native text-first Threads matchday hook
"""
import glob
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import requests
from PIL import Image, ImageDraw, ImageFont

ACCOUNTS = ["ma", "fr", "de", "es", "uk"]
GRAPH_API_VERSION = "v21.0"
THREADS_API_VERSION = "v1.0"
THREADS_BASE = f"https://graph.threads.net/{THREADS_API_VERSION}"
EXTRAS_DIR = os.path.join("docs", "extras")
FD_BASE = "https://api.football-data.org/v4"

# KronixTV 2027 electric-blue / cyan palette
BG_TOP = (4, 8, 18)
BG_MID = (7, 22, 48)
BG_BOT = (3, 10, 24)
BLUE = (10, 102, 255)
CYAN = (0, 180, 255)
GOLD = (255, 191, 0)
WHITE = (244, 248, 255)
MUTED = (148, 175, 214)
CARD_BG = (11, 26, 54)
CARD_BORDER = (28, 72, 138)
ROW_ALT = (15, 34, 68)
GREEN_WIN = (46, 213, 115)

LOCALES = {
    "ma": {
        "handle": "@kronixtv.ma",
        "tz": "Africa/Casablanca",
        "league_code": "PL",
        "league_name": "PREMIER LEAGUE",
        "recap_title": "RÉSULTATS & CLASSEMENT",
        "results_hdr": "RÉSULTATS D'HIER",
        "table_hdr": "TOP 5",
        "pts": "PTS",
        "played": "MJ",
        "poll_badge": "SONDAGE DU JOUR",
        "poll_title": "QUI GAGNE CE SOIR ?",
        "poll_draw": "Match nul",
        "poll_cta": "Commente A, B ou C !",
        "recap_caption": "Les résultats d'hier + le Top 5 {league}. Quelle est la plus grosse surprise selon toi ?\n\nProgramme complet en bio.",
        "poll_caption": "Gros choc ce soir : {home} vs {away} ({time}).\n\nA) {home}\nB) Match nul\nC) {away}\n\nDonne ton pronostic en commentaire !",
        "threads_hdr": "Les matchs à suivre aujourd'hui :",
        "threads_q": "Ton pronostic pour le choc de ce soir ?",
        "tags": "#Football #Maroc #MatchDay #Pronostic #Foot",
    },
    "fr": {
        "handle": "@kronixtv.fr",
        "tz": "Europe/Paris",
        "league_code": "FL1",
        "league_name": "LIGUE 1",
        "recap_title": "RÉSULTATS & CLASSEMENT",
        "results_hdr": "RÉSULTATS D'HIER",
        "table_hdr": "TOP 5",
        "pts": "PTS",
        "played": "MJ",
        "poll_badge": "SONDAGE DU JOUR",
        "poll_title": "QUI GAGNE CE SOIR ?",
        "poll_draw": "Match nul",
        "poll_cta": "Commente A, B ou C !",
        "recap_caption": "Les résultats d'hier + le Top 5 {league}. Ton top ou flop de la journée ?\n\nProgramme complet en bio.",
        "poll_caption": "Affiche du jour : {home} vs {away} ({time}).\n\nA) {home}\nB) Match nul\nC) {away}\n\nBalance ton pronostic en commentaire !",
        "threads_hdr": "Les 3 affiches du jour :",
        "threads_q": "Qui s'impose ce soir selon toi ?",
        "tags": "#Football #Ligue1 #MatchDay #Foot #Pronostic",
    },
    "de": {
        "handle": "@kronixtv.de",
        "tz": "Europe/Berlin",
        "league_code": "BL1",
        "league_name": "BUNDESLIGA",
        "recap_title": "ERGEBNISSE & TABELLE",
        "results_hdr": "GESTERN GESPIELT",
        "table_hdr": "TOP 5",
        "pts": "PKT",
        "played": "SP",
        "poll_badge": "SPIELTAG-UMFRAGE",
        "poll_title": "WER GEWINNT HEUTE?",
        "poll_draw": "Unentschieden",
        "poll_cta": "Kommentiere A, B oder C!",
        "recap_caption": "Die Ergebnisse von gestern + Top 5 {league}. Was war die größte Überraschung?\n\nKompletter Spielplan in der Bio.",
        "poll_caption": "Topspiel heute Abend: {home} vs {away} ({time}).\n\nA) {home}\nB) Unentschieden\nC) {away}\n\nTipp A, B oder C in die Kommentare!",
        "threads_hdr": "Die Top-Spiele heute:",
        "threads_q": "Wie geht das Topspiel heute aus?",
        "tags": "#Fussball #Bundesliga #Spieltag #Tippspiel",
    },
    "es": {
        "handle": "@kronixtv.es",
        "tz": "Europe/Madrid",
        "league_code": "PD",
        "league_name": "LALIGA",
        "recap_title": "RESULTADOS Y TABLA",
        "results_hdr": "RESULTADOS DE AYER",
        "table_hdr": "TOP 5",
        "pts": "PTS",
        "played": "PJ",
        "poll_badge": "ENCUESTA DEL DÍA",
        "poll_title": "¿QUIÉN GANA HOY?",
        "poll_draw": "Empate",
        "poll_cta": "¡Comenta A, B o C!",
        "recap_caption": "Resultados de ayer + Top 5 de {league}. ¿Cuál fue la mayor sorpresa?\n\nCalendario completo en la bio.",
        "poll_caption": "Partidazo de hoy: {home} vs {away} ({time}).\n\nA) {home}\nB) Empate\nC) {away}\n\nDeja tu pronóstico en comentarios.",
        "threads_hdr": "Los partidazos de hoy:",
        "threads_q": "¿Cuál es tu resultado para hoy?",
        "tags": "#Futbol #LaLiga #Partido #Pronostico",
    },
    "uk": {
        "handle": "@kronixtv.uk",
        "tz": "Europe/London",
        "league_code": "PL",
        "league_name": "PREMIER LEAGUE",
        "recap_title": "RESULTS & STANDINGS",
        "results_hdr": "YESTERDAY'S RESULTS",
        "table_hdr": "TOP 5",
        "pts": "PTS",
        "played": "MP",
        "poll_badge": "MATCHDAY POLL",
        "poll_title": "WHO WINS TONIGHT?",
        "poll_draw": "Draw",
        "poll_cta": "Comment A, B or C!",
        "recap_caption": "Yesterday's scores + the {league} Top 5. Biggest surprise of the day?\n\nFull match guide in bio.",
        "poll_caption": "Big one today: {home} vs {away} ({time}).\n\nA) {home}\nB) Draw\nC) {away}\n\nDrop your prediction below!",
        "threads_hdr": "Today's must-watch fixtures:",
        "threads_q": "Who's taking all 3 points today?",
        "tags": "#Football #PremierLeague #Matchday #Soccer",
    },
}

TRACKED_COMPS = ["WC", "EC", "CL", "PL", "PD", "SA", "BL1", "FL1", "PPL", "DED", "ELC"]
COMP_NAMES = {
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
BIG_CLUBS = {
    "real madrid", "barcelona", "atletico", "atlético", "man city", "manchester city",
    "man united", "manchester united", "liverpool", "arsenal", "chelsea", "tottenham",
    "bayern", "dortmund", "leverkusen", "psg", "paris", "marseille", "lyon",
    "inter", "milan", "juventus", "napoli", "roma", "lazio", "atalanta",
}


def _load_font(size, bold=True):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def _shorten_team(name, max_len=20):
    s = re.sub(r"\b(FC|CF|SC|AC|AS|AFC|SV|TSG|VfB|VfL|RCD|RC|UD|CD|SS|US|SL)\b", "", name).strip()
    s = re.sub(r"\s+", " ", s)
    if len(s) > max_len:
        s = s[: max_len - 1].rstrip() + "…"
    return s


def _make_base_canvas(w=1080, h=1350):
    img = Image.new("RGB", (w, h), BG_TOP)
    draw = ImageDraw.Draw(img)
    for y in range(h):
        t = y / max(1, h - 1)
        if t < 0.5:
            u = t * 2
            c = tuple(int(BG_TOP[i] + (BG_MID[i] - BG_TOP[i]) * u) for i in range(3))
        else:
            u = (t - 0.5) * 2
            c = tuple(int(BG_MID[i] + (BG_BOT[i] - BG_MID[i]) * u) for i in range(3))
        draw.line([(0, y), (w, y)], fill=c)

    # Subtle radial top glow
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for r, alpha in [(420, 26), (300, 32), (180, 38)]:
        gd.ellipse((w // 2 - r, -r // 2, w // 2 + r, int(r * 1.4)), fill=(0, 140, 255, alpha))
    return Image.alpha_composite(img.convert("RGBA"), glow).convert("RGB")


def _draw_brand_header(draw, badge_text, title_text, w=1080):
    # [K] logo mark
    draw.rounded_rectangle([64, 52, 128, 116], radius=16, fill=BLUE, outline=CYAN, width=3)
    draw.text((96, 84), "K", font=_load_font(40, True), fill=WHITE, anchor="mm")
    draw.text((146, 72), "KRONIX", font=_load_font(30, True), fill=WHITE, anchor="lm")
    draw.text((284, 72), "TV", font=_load_font(30, True), fill=CYAN, anchor="lm")
    draw.text((146, 102), "4K LIVE SPORTS", font=_load_font(16, True), fill=MUTED, anchor="lm")

    # Right pill badge
    bf = _load_font(19, True)
    bw = int(draw.textlength(badge_text, font=bf)) + 36
    draw.rounded_rectangle([w - 64 - bw, 62, w - 64, 106], radius=22, fill=(14, 42, 86), outline=CYAN, width=2)
    draw.text((w - 64 - bw // 2, 84), badge_text, font=bf, fill=CYAN, anchor="mm")

    # Main title
    draw.text((64, 178), title_text, font=_load_font(50, True), fill=WHITE, anchor="lm")
    draw.rounded_rectangle([64, 214, 240, 221], radius=4, fill=CYAN)


def _draw_footer(draw, handle, w=1080, h=1350):
    draw.line([(64, h - 92), (w - 64, h - 92)], fill=CARD_BORDER, width=2)
    draw.text((64, h - 52), handle, font=_load_font(24, True), fill=CYAN, anchor="lm")
    draw.text((w - 64, h - 52), "kronixtv.com", font=_load_font(24, True), fill=MUTED, anchor="rm")


def render_recap_card(locale_key, results_list, standings_list, out_path):
    cfg = LOCALES[locale_key]
    img = _make_base_canvas(1080, 1350)
    draw = ImageDraw.Draw(img)

    today_str = datetime.now(ZoneInfo(cfg["tz"])).strftime("%d.%m.%Y")
    _draw_brand_header(draw, today_str, cfg["recap_title"])

    # Section 1: Yesterday's results
    y = 262
    draw.text((64, y), cfg["results_hdr"], font=_load_font(24, True), fill=GOLD, anchor="lm")
    y += 28

    if results_list:
        for idx, m in enumerate(results_list[:5]):
            bg = CARD_BG if idx % 2 == 0 else ROW_ALT
            draw.rounded_rectangle([64, y, 1016, y + 84], radius=16, fill=bg, outline=CARD_BORDER, width=2)
            draw.text((88, y + 20), m["league"].upper(), font=_load_font(15, True), fill=CYAN, anchor="lm")
            home_txt = _shorten_team(m["home"], 18)
            away_txt = _shorten_team(m["away"], 18)
            draw.text((435, y + 52), home_txt, font=_load_font(26, True), fill=WHITE, anchor="rm")
            draw.rounded_rectangle([460, y + 26, 620, y + 74], radius=12, fill=(6, 16, 36), outline=GOLD, width=2)
            score_txt = f"{m['home_score']} - {m['away_score']}"
            draw.text((540, y + 50), score_txt, font=_load_font(30, True), fill=GOLD, anchor="mm")
            draw.text((645, y + 52), away_txt, font=_load_font(26, True), fill=WHITE, anchor="lm")
            y += 96
    else:
        draw.rounded_rectangle([64, y, 1016, y + 90], radius=16, fill=CARD_BG, outline=CARD_BORDER, width=2)
        draw.text((540, y + 45), cfg["league_name"], font=_load_font(26, True), fill=MUTED, anchor="mm")
        y += 110

    # Section 2: Top 5 Standings
    y = max(y + 24, 790)
    draw.text((64, y), f"{cfg['table_hdr']} • {cfg['league_name']}", font=_load_font(24, True), fill=CYAN, anchor="lm")
    y += 28

    draw.rounded_rectangle([64, y, 1016, y + 48], radius=10, fill=(14, 42, 86))
    draw.text((100, y + 24), "#", font=_load_font(20, True), fill=MUTED, anchor="mm")
    draw.text((146, y + 24), "TEAM", font=_load_font(20, True), fill=MUTED, anchor="lm")
    draw.text((800, y + 24), cfg["played"], font=_load_font(20, True), fill=MUTED, anchor="mm")
    draw.text((926, y + 24), cfg["pts"], font=_load_font(20, True), fill=GOLD, anchor="mm")
    y += 56

    for row in standings_list[:5]:
        bg = CARD_BG if row["pos"] % 2 == 1 else ROW_ALT
        outline = GOLD if row["pos"] == 1 else CARD_BORDER
        draw.rounded_rectangle([64, y, 1016, y + 66], radius=12, fill=bg, outline=outline, width=2)
        pos_color = GOLD if row["pos"] == 1 else CYAN
        draw.text((100, y + 33), str(row["pos"]), font=_load_font(26, True), fill=pos_color, anchor="mm")
        draw.text((146, y + 33), _shorten_team(row["team"], 22), font=_load_font(26, True), fill=WHITE, anchor="lm")
        draw.text((800, y + 33), str(row["played"]), font=_load_font(24, False), fill=MUTED, anchor="mm")
        draw.text((926, y + 33), str(row["points"]), font=_load_font(28, True), fill=GREEN_WIN if row["pos"] == 1 else WHITE, anchor="mm")
        y += 76

    _draw_footer(draw, cfg["handle"])
    img.save(out_path, "PNG", optimize=True)


def render_poll_card(locale_key, match, out_path):
    cfg = LOCALES[locale_key]
    img = _make_base_canvas(1080, 1350)
    draw = ImageDraw.Draw(img)

    local_dt = match["utc_dt"].astimezone(ZoneInfo(cfg["tz"]))
    time_str = local_dt.strftime("%H:%M")

    _draw_brand_header(draw, cfg["poll_badge"], cfg["poll_title"])

    # League + time chip
    info_txt = f"{match['league'].upper()}  •  {time_str}"
    inf_f = _load_font(24, True)
    iw = int(draw.textlength(info_txt, font=inf_f)) + 56
    draw.rounded_rectangle([540 - iw // 2, 290, 540 + iw // 2, 344], radius=27, fill=(14, 42, 86), outline=GOLD, width=2)
    draw.text((540, 317), info_txt, font=inf_f, fill=GOLD, anchor="mm")

    # VS Showcase card
    draw.rounded_rectangle([64, 392, 1016, 650], radius=26, fill=CARD_BG, outline=CYAN, width=3)
    home_short = _shorten_team(match["home"], 18)
    away_short = _shorten_team(match["away"], 18)
    draw.text((540, 464), home_short, font=_load_font(54, True), fill=WHITE, anchor="mm")
    draw.rounded_rectangle([476, 502, 604, 546], radius=22, fill=BLUE, outline=CYAN, width=2)
    draw.text((540, 524), "VS", font=_load_font(26, True), fill=WHITE, anchor="mm")
    draw.text((540, 588), away_short, font=_load_font(54, True), fill=WHITE, anchor="mm")

    # Poll Options A / B / C
    options = [
        ("A", home_short, BLUE),
        ("B", cfg["poll_draw"], (54, 78, 118)),
        ("C", away_short, (0, 130, 210)),
    ]
    y = 708
    for letter, label, badge_col in options:
        draw.rounded_rectangle([64, y, 1016, y + 114], radius=20, fill=CARD_BG, outline=CARD_BORDER, width=2)
        draw.rounded_rectangle([88, y + 20, 162, y + 94], radius=16, fill=badge_col, outline=CYAN, width=2)
        draw.text((125, y + 57), letter, font=_load_font(38, True), fill=WHITE, anchor="mm")
        draw.text((196, y + 57), label, font=_load_font(36, True), fill=WHITE, anchor="lm")
        y += 136

    # CTA button
    draw.rounded_rectangle([180, 1140, 900, 1218], radius=39, fill=GOLD)
    draw.text((540, 1179), cfg["poll_cta"], font=_load_font(32, True), fill=(10, 16, 30), anchor="mm")

    _draw_footer(draw, cfg["handle"])
    img.save(out_path, "PNG", optimize=True)


def _fd_headers():
    api_key = os.environ.get("FOOTBALL_DATA_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("FOOTBALL_DATA_API_KEY is not set.")
    return {"X-Auth-Token": api_key}


def fetch_yesterdays_results():
    yday = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
    r = requests.get(
        f"{FD_BASE}/matches",
        headers=_fd_headers(),
        params={"dateFrom": yday, "dateTo": yday, "status": "FINISHED"},
        timeout=25,
    )
    r.raise_for_status()
    out = []
    for m in r.json().get("matches", []):
        code = m.get("competition", {}).get("code", "")
        if code not in TRACKED_COMPS:
            continue
        score = m.get("score", {}).get("fullTime", {})
        if score.get("home") is None or score.get("away") is None:
            continue
        home = m["homeTeam"].get("shortName") or m["homeTeam"]["name"]
        away = m["awayTeam"].get("shortName") or m["awayTeam"]["name"]
        combined = f"{home} {away}".lower()
        big_bonus = sum(15 for c in BIG_CLUBS if c in combined)
        out.append({
            "league": COMP_NAMES.get(code, code),
            "code": code,
            "home": home,
            "away": away,
            "home_score": score["home"],
            "away_score": score["away"],
            "rank": TRACKED_COMPS.index(code) * -10 + big_bonus,
        })
    out.sort(key=lambda x: x["rank"], reverse=True)
    return out


def fetch_standings(comp_code):
    r = requests.get(f"{FD_BASE}/competitions/{comp_code}/standings", headers=_fd_headers(), timeout=25)
    if r.status_code != 200:
        return []
    for st in r.json().get("standings", []):
        if st.get("type") == "TOTAL":
            rows = []
            for row in st.get("table", [])[:5]:
                rows.append({
                    "pos": row["position"],
                    "team": row["team"].get("shortName") or row["team"]["name"],
                    "played": row["playedGames"],
                    "points": row["points"],
                })
            return rows
    return []


def fetch_todays_matches():
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    r = requests.get(
        f"{FD_BASE}/matches",
        headers=_fd_headers(),
        params={"dateFrom": today, "dateTo": today},
        timeout=25,
    )
    r.raise_for_status()
    out = []
    for m in r.json().get("matches", []):
        code = m.get("competition", {}).get("code", "")
        if code not in TRACKED_COMPS:
            continue
        home = m["homeTeam"].get("shortName") or m["homeTeam"]["name"]
        away = m["awayTeam"].get("shortName") or m["awayTeam"]["name"]
        utc_dt = datetime.fromisoformat(m["utcDate"].replace("Z", "+00:00"))
        combined = f"{home} {away}".lower()
        score = (15 - TRACKED_COMPS.index(code)) * 10 + sum(22 for c in BIG_CLUBS if c in combined)
        out.append({
            "league": COMP_NAMES.get(code, code),
            "code": code,
            "home": home,
            "away": away,
            "utc_dt": utc_dt,
            "score": score,
        })
    out.sort(key=lambda x: x["score"], reverse=True)
    return out


def _clean_prefix(prefix):
    os.makedirs(EXTRAS_DIR, exist_ok=True)
    for fp in glob.glob(os.path.join(EXTRAS_DIR, f"{prefix}_*")):
        os.remove(fp)


def _trim_utf8_bytes(text, max_bytes=490):
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    return encoded[: max_bytes - 3].decode("utf-8", errors="ignore").rstrip() + "..."


def _wait_for_url(url, timeout=150):
    start = time.time()
    while time.time() - start < timeout:
        try:
            r = requests.head(url, timeout=10, allow_redirects=True)
            if r.status_code == 200:
                return True
        except Exception:
            pass
        time.sleep(8)
    return False


def _get_page_token(page_id, system_token):
    r = requests.get(
        f"https://graph.facebook.com/{GRAPH_API_VERSION}/{page_id}",
        params={"fields": "access_token", "access_token": system_token},
        timeout=20,
    )
    data = r.json()
    return data.get("access_token") or system_token


def publish_ig_photo(ig_user_id, token, image_url, caption):
    r = requests.post(
        f"https://graph.facebook.com/{GRAPH_API_VERSION}/{ig_user_id}/media",
        data={"image_url": image_url, "caption": caption, "access_token": token},
        timeout=30,
    )
    cid = r.json().get("id")
    if not cid:
        raise RuntimeError(f"IG photo container failed: {r.text[:250]}")
    time.sleep(6)
    pub = requests.post(
        f"https://graph.facebook.com/{GRAPH_API_VERSION}/{ig_user_id}/media_publish",
        data={"creation_id": cid, "access_token": token},
        timeout=30,
    )
    pid = pub.json().get("id")
    if not pid:
        raise RuntimeError(f"IG photo publish failed: {pub.text[:250]}")
    return pid


def publish_fb_photo(page_id, system_token, image_url, caption):
    page_token = _get_page_token(page_id, system_token)
    r = requests.post(
        f"https://graph.facebook.com/{GRAPH_API_VERSION}/{page_id}/photos",
        data={"url": image_url, "caption": caption, "access_token": page_token},
        timeout=30,
    )
    pid = r.json().get("post_id") or r.json().get("id")
    if not pid:
        raise RuntimeError(f"FB photo publish failed: {r.text[:250]}")
    return pid


def _get_threads_uid(token):
    r = requests.get(f"{THREADS_BASE}/me", params={"fields": "id", "access_token": token}, timeout=20)
    uid = r.json().get("id")
    if not uid:
        raise RuntimeError(f"Threads /me failed: {r.text[:250]}")
    return uid


def publish_threads_image(token, image_url, caption):
    uid = _get_threads_uid(token)
    text = _trim_utf8_bytes(caption, 490)
    r = requests.post(
        f"{THREADS_BASE}/{uid}/threads",
        data={"media_type": "IMAGE", "image_url": image_url, "text": text, "access_token": token},
        timeout=30,
    )
    cid = r.json().get("id")
    if not cid:
        raise RuntimeError(f"Threads image container failed: {r.text[:250]}")
    time.sleep(8)
    pub = requests.post(
        f"{THREADS_BASE}/{uid}/threads_publish",
        data={"creation_id": cid, "access_token": token},
        timeout=30,
    )
    pid = pub.json().get("id")
    if not pid:
        raise RuntimeError(f"Threads image publish failed: {pub.text[:250]}")
    return pid


def publish_threads_text(token, text):
    uid = _get_threads_uid(token)
    body = _trim_utf8_bytes(text, 490)
    r = requests.post(
        f"{THREADS_BASE}/{uid}/threads",
        data={"media_type": "TEXT", "text": body, "access_token": token},
        timeout=30,
    )
    cid = r.json().get("id")
    if not cid:
        raise RuntimeError(f"Threads text container failed: {r.text[:250]}")
    time.sleep(5)
    pub = requests.post(
        f"{THREADS_BASE}/{uid}/threads_publish",
        data={"creation_id": cid, "access_token": token},
        timeout=30,
    )
    pid = pub.json().get("id")
    if not pid:
        raise RuntimeError(f"Threads text publish failed: {pub.text[:250]}")
    return pid


def mode_render_recap():
    _clean_prefix("recap")
    results = fetch_yesterdays_results()
    if not results:
        print("No finished tracked matches yesterday. Skipping recap cards (avoids repeating frozen league tables).")
        return
    standings_cache = {}
    for key in ACCOUNTS:
        cfg = LOCALES[key]
        code = cfg["league_code"]
        if code not in standings_cache:
            standings_cache[code] = fetch_standings(code)
            time.sleep(1.5)
        st = standings_cache[code]
        if not st:
            print(f"Skipping recap for {key}: no standings available.")
            continue
        out_png = os.path.join(EXTRAS_DIR, f"recap_{key}.png")
        render_recap_card(key, results, st, out_png)
        cap = f"{cfg['recap_caption'].format(league=cfg['league_name'].title())}\n\n{cfg['tags']}"
        with open(os.path.join(EXTRAS_DIR, f"recap_{key}_caption.txt"), "w", encoding="utf-8") as f:
            f.write(cap)
        print(f"Rendered {out_png}")


def mode_render_poll():
    _clean_prefix("poll")
    matches = fetch_todays_matches()
    if not matches:
        print("No tracked matches today. Skipping poll cards.")
        return
    top = matches[0]
    print(f"Marquee poll match: {top['home']} vs {top['away']} ({top['league']})")
    for key in ACCOUNTS:
        cfg = LOCALES[key]
        local_time = top["utc_dt"].astimezone(ZoneInfo(cfg["tz"])).strftime("%H:%M")
        out_png = os.path.join(EXTRAS_DIR, f"poll_{key}.png")
        render_poll_card(key, top, out_png)
        cap = (
            cfg["poll_caption"].format(
                home=_shorten_team(top["home"], 20),
                away=_shorten_team(top["away"], 20),
                time=local_time,
            )
            + f"\n\n{cfg['tags']}"
        )
        with open(os.path.join(EXTRAS_DIR, f"poll_{key}_caption.txt"), "w", encoding="utf-8") as f:
            f.write(cap)
        print(f"Rendered {out_png}")


def mode_publish_cards(prefix):
    pages_base_url = os.environ.get("PAGES_BASE_URL", "").rstrip("/")
    if not pages_base_url:
        print("PAGES_BASE_URL not set; skipping publish.")
        return
    meta_token = os.environ.get("META_ACCESS_TOKEN", "").strip()
    summary = []
    for key in ACCOUNTS:
        cfg = LOCALES[key]
        ku = key.upper()
        cap_path = os.path.join(EXTRAS_DIR, f"{prefix}_{key}_caption.txt")
        if not os.path.exists(cap_path):
            summary.append((f"{cfg['handle']} [{prefix}]", "SKIPPED (no card today)"))
            continue
        with open(cap_path, "r", encoding="utf-8") as f:
            caption = f.read()

        img_url = f"{pages_base_url}/extras/{prefix}_{key}.png?t={int(time.time())}"
        if not _wait_for_url(img_url):
            summary.append((f"{cfg['handle']} [{prefix}]", "FAILED (URL timeout)"))
            continue

        ig_id = os.environ.get(f"IG_USER_ID_{ku}", "").strip()
        fb_id = os.environ.get(f"FB_PAGE_ID_{ku}", "").strip()
        th_tok = os.environ.get(f"THREADS_ACCESS_TOKEN_{ku}", "").strip()

        if ig_id and meta_token:
            try:
                summary.append((f"{cfg['handle']} [IG]", f"PUBLISHED ({publish_ig_photo(ig_id, meta_token, img_url, caption)})"))
            except Exception as e:
                summary.append((f"{cfg['handle']} [IG]", f"ERROR ({e})"))
        if fb_id and meta_token:
            try:
                summary.append((f"{cfg['handle']} [FB]", f"PUBLISHED ({publish_fb_photo(fb_id, meta_token, img_url, caption)})"))
            except Exception as e:
                summary.append((f"{cfg['handle']} [FB]", f"ERROR ({e})"))
        if th_tok:
            try:
                summary.append((f"{cfg['handle']} [TH]", f"PUBLISHED ({publish_threads_image(th_tok, img_url, caption)})"))
            except Exception as e:
                summary.append((f"{cfg['handle']} [TH]", f"ERROR ({e})"))

    print(f"\n=== EXTRA PUBLISH SUMMARY ({prefix}) ===")
    for label, status in summary:
        print(f"  {label}: {status}")


def mode_threads_text():
    matches = fetch_todays_matches()
    if not matches:
        print("No tracked matches today. Skipping text-first Threads posts.")
        return
    top3 = matches[:3]
    summary = []
    for key in ACCOUNTS:
        cfg = LOCALES[key]
        th_tok = os.environ.get(f"THREADS_ACCESS_TOKEN_{key.upper()}", "").strip()
        if not th_tok:
            summary.append((f"{cfg['handle']} [TH-TEXT]", "SKIPPED (missing token)"))
            continue
        lines = [cfg["threads_hdr"], ""]
        for m in top3:
            lt = m["utc_dt"].astimezone(ZoneInfo(cfg["tz"])).strftime("%H:%M")
            lines.append(f"• {lt} — {_shorten_team(m['home'], 16)} vs {_shorten_team(m['away'], 16)} ({m['league']})")
        lines.extend(["", cfg["threads_q"]])
        text = "\n".join(lines)
        try:
            pid = publish_threads_text(th_tok, text)
            summary.append((f"{cfg['handle']} [TH-TEXT]", f"PUBLISHED ({pid})"))
        except Exception as e:
            summary.append((f"{cfg['handle']} [TH-TEXT]", f"ERROR ({e})"))
    print("\n=== THREADS TEXT SUMMARY ===")
    for label, status in summary:
        print(f"  {label}: {status}")


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "render_recap":
        mode_render_recap()
    elif mode == "publish_recap":
        mode_publish_cards("recap")
    elif mode == "render_poll":
        mode_render_poll()
    elif mode == "publish_poll":
        mode_publish_cards("poll")
    elif mode == "threads_text":
        mode_threads_text()
    else:
        print("Usage: python3 scripts/extra_content.py [render_recap|publish_recap|render_poll|publish_poll|threads_text]")
        sys.exit(1)


if __name__ == "__main__":
    main()
