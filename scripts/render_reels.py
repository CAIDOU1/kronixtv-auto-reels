"""KronixTV Branded Instagram Reel Renderer (1080x1920, 30fps, H.264 + 48kHz stereo AAC).

Inspired by the upcoming KronixTV 2027 theme (kronixtv.com):
- Deep midnight obsidian-navy gradient with subtle electric-blue stadium glow
- Custom vector [K] KRONIX TV logo lockup at top
- Electric blue-to-cyan gradient league headers + sleek eyebrow pill
- Smart league header labels (numbered matchday, localized Final/Semifinal, or clean league name)
- Golden-yellow accent reserved for the marquee match & featured badge
- @kronixtv.* handle + kronixtv.com footer
- Automatic layouts:
  * 1-4 matches: Spacious featured match cards grouped by league
  * 5-10 matches: Single clean league-grouped match table
  * 11+ matches: Multi-slide pagination (10 matches/slide) with smooth fade transitions
    and a crisp "1 / 2" badge + seamlessly looped audio
"""
import math
import os
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
FPS = 30
PAGE_SIZE = 10
SINGLE_DURATION = 9.7
SLIDE_DURATION = 6.8

# KronixTV 2027 Brand Palette
BG_TOP = (4, 8, 18)        # #040812
BG_MID = (7, 22, 48)       # #071630
BG_BOT = (3, 10, 24)       # #030A18

BLUE_PRIMARY = (10, 102, 255)   # #0A66FF
CYAN_GLOW = (0, 180, 255)       # #00B4FF
GOLD = (255, 191, 0)            # #FFBF00 (used for marquee highlight)
WHITE = (255, 255, 255)
ICE = (176, 200, 232)           # Soft cool secondary text
CARD_BG = (8, 18, 38)           # Dark glass card
CARD_BORDER = (28, 62, 118)     # Subtle royal-blue rim
TIME_BG = (12, 34, 72)
DARK_TEXT = (6, 12, 26)
LIVE_RED = (255, 68, 88)


def find_font(candidates):
    for p in candidates:
        if os.path.exists(p):
            return p
    raise FileNotFoundError(f"No font found in {candidates}")


FONT_BLACK = find_font([
    "/usr/share/fonts/opentype/inter/InterDisplay-Black.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
])
FONT_EXTRABOLD = find_font([
    "/usr/share/fonts/opentype/inter/InterDisplay-ExtraBold.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
])
FONT_BOLD = find_font([
    "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
])
FONT_SEMI = find_font([
    "/usr/share/fonts/opentype/inter/Inter-SemiBold.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
])

WEEKDAYS = {
    "fr": ["LUNDI", "MARDI", "MERCREDI", "JEUDI", "VENDREDI", "SAMEDI", "DIMANCHE"],
    "de": ["MONTAG", "DIENSTAG", "MITTWOCH", "DONNERSTAG", "FREITAG", "SAMSTAG", "SONNTAG"],
    "es": ["LUNES", "MARTES", "MIÉRCOLES", "JUEVES", "VIERNES", "SÁBADO", "DOMINGO"],
    "en": ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY"],
}

MONTHS = {
    "fr": ["", "JANVIER", "FÉVRIER", "MARS", "AVRIL", "MAI", "JUIN", "JUILLET", "AOÛT", "SEPTEMBRE", "OCTOBRE", "NOVEMBRE", "DÉCEMBRE"],
    "de": ["", "JANUAR", "FEBRUAR", "MÄRZ", "APRIL", "MAI", "JUNI", "JULI", "AUGUST", "SEPTEMBER", "OKTOBER", "NOVEMBER", "DEZEMBER"],
    "es": ["", "ENERO", "FEBRERO", "MARZO", "ABRIL", "MAYO", "JUNIO", "JULIO", "AGOSTO", "SEPTIEMBRE", "OCTUBRE", "NOVIEMBRE", "DICIEMBRE"],
    "en": ["", "JANUARY", "FEBRUARY", "MARCH", "APRIL", "MAY", "JUNE", "JULY", "AUGUST", "SEPTEMBER", "OCTOBER", "NOVEMBER", "DECEMBER"],
}

ROUND_TRANSLATIONS = {
    "fr": {"semi": "DEMI-FINALE", "quarter": "QUART DE FINALE", "r16": "HUITIÈMES", "final": "FINALE"},
    "de": {"semi": "HALBFINALE", "quarter": "VIERTELFINALE", "r16": "ACHTELFINALE", "final": "FINALE"},
    "es": {"semi": "SEMIFINAL", "quarter": "CUARTOS", "r16": "OCTAVOS", "final": "FINAL"},
    "en": {"semi": "SEMIFINAL", "quarter": "QUARTERFINAL", "r16": "ROUND OF 16", "final": "FINAL"},
}

LOCALE_TEXT = {
    "ma": {
        "handle": "@kronixtv.ma",
        "filename": "kronixtv_ma.mp4",
        "lang": "fr",
        "tz": "Africa/Casablanca",
        "chip": "4K ULTRA HD  •  LIVE SPORTS",
        "eyebrow_prefix": "AUJOURD'HUI",
        "title": "PROGRAMME",
        "subtitle": "LES MATCHS DU JOUR  •  MAROC",
        "featured_prefix": "AFFICHE DU JOUR :",
        "matchday": lambda n: f"{n}E JOURNÉE" if n else "",
        "cta": "EN DIRECT  •  HEURE DU MAROC",
        "caption_head": "Programme foot du jour (heure du Maroc)",
        "hashtags": "#KronixTV #Football #MatchsDuJour #MarocFoot",
    },
    "fr": {
        "handle": "@kronixtv.fr",
        "filename": "kronixtv_fr.mp4",
        "lang": "fr",
        "tz": "Europe/Paris",
        "chip": "4K ULTRA HD  •  LIVE SPORTS",
        "eyebrow_prefix": "AUJOURD'HUI",
        "title": "PROGRAMME",
        "subtitle": "LES MATCHS DU JOUR  •  FRANCE",
        "featured_prefix": "AFFICHE DU JOUR :",
        "matchday": lambda n: f"{n}E JOURNÉE" if n else "",
        "cta": "EN DIRECT  •  HEURE DE FRANCE",
        "caption_head": "Programme foot du jour (heure de France)",
        "hashtags": "#KronixTV #Foot #MatchsDuJour #ProgrammeTVFoot",
    },
    "de": {
        "handle": "@kronixtv.de",
        "filename": "kronixtv_de.mp4",
        "lang": "de",
        "tz": "Europe/Berlin",
        "chip": "4K ULTRA HD  •  LIVE SPORT",
        "eyebrow_prefix": "HEUTE",
        "title": "SPIELPLAN",
        "subtitle": "DIE SPIELE DES TAGES",
        "featured_prefix": "TOPSPIEL:",
        "matchday": lambda n: f"{n}. SPIELTAG" if n else "",
        "cta": "ALLE SPIELE LIVE  •  CET/CEST",
        "caption_head": "Heutiger Fußball-Spielplan",
        "hashtags": "#KronixTV #Fussball #SpieleDesTages #FussballHeute",
    },
    "es": {
        "handle": "@kronixtv.es",
        "filename": "kronixtv_es.mp4",
        "lang": "es",
        "tz": "Europe/Madrid",
        "chip": "4K ULTRA HD  •  EN DIRECTO",
        "eyebrow_prefix": "HOY",
        "title": "PARTIDOS",
        "subtitle": "LOS PARTIDOS DE HOY",
        "featured_prefix": "PARTIDAZO:",
        "matchday": lambda n: f"JORNADA {n}" if n else "",
        "cta": "EN DIRECTO  •  HORA DE ESPAÑA",
        "caption_head": "Partidos de fútbol de hoy",
        "hashtags": "#KronixTV #Futbol #PartidosDeHoy #AgendaFutbol",
    },
    "uk": {
        "handle": "@kronixtv.uk",
        "filename": "kronixtv_uk.mp4",
        "lang": "en",
        "tz": "Europe/London",
        "chip": "4K ULTRA HD  •  LIVE SPORTS",
        "eyebrow_prefix": "TODAY",
        "title": "FIXTURES",
        "subtitle": "TODAY'S MATCHES",
        "featured_prefix": "BIG MATCH:",
        "matchday": lambda n: f"MATCHDAY {n}" if n else "",
        "cta": "ALL MATCHES LIVE  •  UK TIME",
        "caption_head": "Today's football fixtures (UK time)",
        "hashtags": "#KronixTV #Football #TodaysFixtures #FootballToday",
    },
}


def format_round_suffix(matchday, round_label, cfg):
    """Return a clean localized matchday/round string, or empty string if none applies."""
    if matchday:
        return cfg["matchday"](matchday)
    if round_label:
        rl = round_label.lower()
        tr = ROUND_TRANSLATIONS[cfg["lang"]]
        if "semi" in rl:
            return tr["semi"]
        if "quarter" in rl:
            return tr["quarter"]
        if "round of 16" in rl:
            return tr["r16"]
        if "final" in rl:
            return tr["final"]
    return ""


def format_league_header(league, matchday, round_label, cfg):
    suffix = format_round_suffix(matchday, round_label, cfg)
    return f"{league.upper()}  •  {suffix}" if suffix else league.upper()


def ease_out_cubic(x):
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def prog(t, start, dur):
    return max(0.0, min(1.0, (t - start) / dur))


def make_bg():
    """Midnight obsidian-navy vertical gradient with subtle electric-blue stadium glow."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    ys = yy / float(H - 1)

    grad = np.zeros((H, W, 3), dtype=np.float32)
    c_top = np.array(BG_TOP, dtype=np.float32)
    c_mid = np.array(BG_MID, dtype=np.float32)
    c_bot = np.array(BG_BOT, dtype=np.float32)

    m1 = ys <= 0.45
    a1 = (ys[m1] / 0.45)[..., None]
    grad[m1] = c_top * (1.0 - a1) + c_mid * a1

    m2 = ~m1
    a2 = ((ys[m2] - 0.45) / 0.55)[..., None]
    grad[m2] = c_mid * (1.0 - a2) + c_bot * a2

    # Soft radial electric-blue ambient glow behind header & bottom footer
    d_top = np.sqrt(((xx - W * 0.5) / 560.0) ** 2 + ((yy - 260.0) / 380.0) ** 2)
    g_top = np.exp(-d_top * d_top * 1.3)[..., None]
    grad += g_top * np.array([10.0, 72.0, 185.0], dtype=np.float32) * 0.38

    d_bot = np.sqrt(((xx - W * 0.5) / 540.0) ** 2 + ((yy - 1780.0) / 260.0) ** 2)
    g_bot = np.exp(-d_bot * d_bot * 1.5)[..., None]
    grad += g_bot * np.array([0.0, 115.0, 210.0], dtype=np.float32) * 0.28

    return Image.fromarray(np.clip(grad, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")


BG_BASE = make_bg()

f_logo_k = ImageFont.truetype(FONT_BLACK, 34)
f_brand = ImageFont.truetype(FONT_BLACK, 36)
f_chip = ImageFont.truetype(FONT_BOLD, 21)
f_eyebrow = ImageFont.truetype(FONT_BOLD, 28)
f_title = ImageFont.truetype(FONT_BLACK, 108)
f_subtitle = ImageFont.truetype(FONT_BOLD, 32)
f_featured = ImageFont.truetype(FONT_BOLD, 27)
f_league = ImageFont.truetype(FONT_BOLD, 26)
f_time_sm = ImageFont.truetype(FONT_BOLD, 25)
f_cta = ImageFont.truetype(FONT_BOLD, 23)
f_page = ImageFont.truetype(FONT_BOLD, 22)
f_handle = ImageFont.truetype(FONT_BLACK, 44)
f_site = ImageFont.truetype(FONT_SEMI, 23)


def format_date_eyebrow(dt_local, lang, prefix):
    wd = WEEKDAYS[lang][dt_local.weekday()]
    mo = MONTHS[lang][dt_local.month]
    if lang == "de":
        return f"{prefix}  •  {wd}, {dt_local.day}. {mo}"
    elif lang == "es":
        return f"{prefix}  •  {wd}, {dt_local.day} DE {mo}"
    elif lang == "fr":
        return f"{prefix}  •  {wd} {dt_local.day} {mo}"
    return f"{prefix}  •  {wd}, {dt_local.day} {mo}"


def draw_centered_text(draw, y, text, font, fill, alpha=1.0):
    if alpha <= 0.01:
        return
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    x = (W - tw) / 2
    a = int(max(0, min(255, round(alpha * 255))))
    draw.text((x, y), text, font=font, fill=(fill[0], fill[1], fill[2], a))


def draw_team_fit(draw, text, max_w, font_path, base_size, color, alpha, x_ref, y_center, align="center"):
    size = base_size
    font = ImageFont.truetype(font_path, size)
    bbox = draw.textbbox((0, 0), text, font=font)
    while (bbox[2] - bbox[0]) > max_w and size > 20:
        size -= 2
        font = ImageFont.truetype(font_path, size)
        bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    if align == "center":
        x = x_ref - tw / 2 - bbox[0]
    elif align == "right":
        x = x_ref - tw - bbox[0]
    else:
        x = x_ref - bbox[0]
    y = y_center - th / 2 - bbox[1]
    a = int(max(0, min(255, round(alpha * 255))))
    draw.text((x, y), text, font=font, fill=(color[0], color[1], color[2], a))


def draw_gradient_bar(overlay, x0, y0, x1, y1, radius, c_left, c_right, alpha=1.0):
    """Crisp horizontal gradient pill (used for top bar & league header pills)."""
    w = int(max(1, x1 - x0))
    h = int(max(1, y1 - y0))
    grad = np.zeros((h, w, 4), dtype=np.uint8)
    xs = np.linspace(0.0, 1.0, w, dtype=np.float32)
    for ch in range(3):
        grad[:, :, ch] = np.clip(c_left[ch] * (1.0 - xs) + c_right[ch] * xs, 0, 255).astype(np.uint8)
    grad[:, :, 3] = int(max(0, min(255, round(alpha * 255))))
    pill_img = Image.fromarray(grad, mode="RGBA")
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w, h], radius=radius, fill=255)
    overlay.paste(pill_img, (int(x0), int(y0)), mask=mask)


def draw_brand_lockup(overlay, y_center, alpha=1.0):
    """Draws the sleek [K] KRONIX TV logo lockup centered at y_center."""
    if alpha <= 0.01:
        return
    draw = ImageDraw.Draw(overlay, "RGBA")
    a = int(255 * alpha)
    b1 = draw.textbbox((0, 0), "KRONIX ", font=f_brand)
    b2 = draw.textbbox((0, 0), "TV", font=f_brand)
    icon_s = 54
    gap = 16
    total_w = icon_s + gap + (b1[2] - b1[0]) + (b2[2] - b2[0])
    sx = (W - total_w) / 2
    iy = y_center - icon_s / 2

    # Glowing rounded square [K] icon
    draw.rounded_rectangle([sx - 3, iy - 3, sx + icon_s + 3, iy + icon_s + 3], radius=16,
                           outline=(CYAN_GLOW[0], CYAN_GLOW[1], CYAN_GLOW[2], int(110 * alpha)), width=4)
    draw.rounded_rectangle([sx, iy, sx + icon_s, iy + icon_s], radius=13,
                           fill=(6, 20, 44, int(245 * alpha)),
                           outline=(CYAN_GLOW[0], CYAN_GLOW[1], CYAN_GLOW[2], a), width=3)
    kb = draw.textbbox((0, 0), "K", font=f_logo_k)
    kx = sx + (icon_s - (kb[2] - kb[0])) / 2 - kb[0]
    ky = iy + (icon_s - (kb[3] - kb[1])) / 2 - kb[1]
    draw.text((kx, ky), "K", font=f_logo_k, fill=(CYAN_GLOW[0], CYAN_GLOW[1], CYAN_GLOW[2], a))

    # KRONIX (white) + TV (cyan)
    tx = sx + icon_s + gap
    ty = y_center - (b1[3] - b1[1]) / 2 - b1[1]
    draw.text((tx, ty), "KRONIX ", font=f_brand, fill=(WHITE[0], WHITE[1], WHITE[2], a))
    draw.text((tx + (b1[2] - b1[0]), ty), "TV", font=f_brand, fill=(CYAN_GLOW[0], CYAN_GLOW[1], CYAN_GLOW[2], a))


def group_matches_by_league(matches):
    groups = []
    seen = {}
    for m in matches:
        key = (m["league"], m.get("matchday"), m.get("round_label", ""))
        if key not in seen:
            seen[key] = len(groups)
            groups.append({
                "league": m["league"],
                "matchday": m.get("matchday"),
                "round_label": m.get("round_label", ""),
                "matches": [],
            })
        groups[seen[key]]["matches"].append(m)
    return groups


def render_card_mode(overlay, matches, cfg, tz_obj, t):
    """Balanced card layout grouped by league for 1-4 matches."""
    groups = group_matches_by_league(matches)
    n_matches = len(matches)
    n_groups = len(groups)

    AREA_TOP, AREA_BOTTOM = 540, 1520
    pill_h, pill_gap, card_gap = 52, 14, 16
    group_gap = 34 if n_groups <= 3 else 26

    fixed_h = (
        n_groups * (pill_h + pill_gap)
        + max(0, n_groups - 1) * group_gap
        + sum(max(0, len(g["matches"]) - 1) * card_gap for g in groups)
    )
    card_h = max(140, min(244, (AREA_BOTTOM - AREA_TOP - fixed_h) / max(1, n_matches)))
    total_block_h = fixed_h + n_matches * card_h
    cur_y = AREA_TOP + max(0, (AREA_BOTTOM - AREA_TOP - total_block_h) / 2)

    draw = ImageDraw.Draw(overlay, "RGBA")
    x0, x1 = 70, W - 70
    step_idx = 0
    global_match_idx = 0

    for g in groups:
        p_pill = prog(t, 0.72 + step_idx * 0.28, 0.42)
        step_idx += 1
        if p_pill > 0.01:
            e_pill = ease_out_cubic(p_pill)
            pill_alpha = min(1.0, p_pill * 1.4)
            draw_gradient_bar(overlay, x0, cur_y, x0 + (x1 - x0) * e_pill, cur_y + pill_h,
                              26, BLUE_PRIMARY, CYAN_GLOW, alpha=pill_alpha)
            draw = ImageDraw.Draw(overlay, "RGBA")
            if p_pill > 0.25:
                ta = int(255 * ease_out_cubic((p_pill - 0.25) / 0.75))
                label = format_league_header(g["league"], g.get("matchday"), g.get("round_label", ""), cfg)
                bbox = draw.textbbox((0, 0), label, font=f_league)
                draw.text((x0 + 28, cur_y + (pill_h - (bbox[3] - bbox[1])) / 2 - bbox[1]),
                          label, font=f_league, fill=(WHITE[0], WHITE[1], WHITE[2], ta))

        cur_y += pill_h + pill_gap

        for m_i, m in enumerate(g["matches"]):
            p_card = prog(t, 0.78 + step_idx * 0.28, 0.48)
            step_idx += 1
            featured = (global_match_idx == 0)
            global_match_idx += 1

            if p_card > 0.01:
                e_card = ease_out_cubic(p_card)
                a = int(255 * min(1.0, p_card * 1.25))
                cy = cur_y + (1.0 - e_card) * 28

                if featured and t > 1.7:
                    pulse = 0.5 + 0.5 * math.sin((t - 1.7) * 2.4)
                    glow_a = int((28 + 38 * pulse) * min(1.0, (t - 1.7) / 0.6))
                    draw.rounded_rectangle([x0 - 7, cy - 7, x1 + 7, cy + card_h + 7], radius=28,
                                           outline=(GOLD[0], GOLD[1], GOLD[2], glow_a), width=8)

                draw.rounded_rectangle([x0, cy, x1, cy + card_h], radius=20,
                                       fill=(CARD_BG[0], CARD_BG[1], CARD_BG[2], int(230 * min(1.0, p_card * 1.25))))
                bcol = (GOLD[0], GOLD[1], GOLD[2], a) if featured else (CARD_BORDER[0], CARD_BORDER[1], CARD_BORDER[2], a)
                draw.rounded_rectangle([x0, cy, x1, cy + card_h], radius=20, outline=bcol, width=4 if featured else 2)

                dt_loc = m["utc_dt"].astimezone(tz_obj)
                t_str, tz_str = dt_loc.strftime("%H:%M"), (dt_loc.tzname() or "")
                venue = m.get("venue", "")

                team_font_size = 43 if card_h >= 210 else (38 if card_h >= 170 else 34)
                vs_size = 30 if card_h >= 210 else 25
                badge_h = 52 if card_h >= 210 else 42
                badge_w = 218 if card_h >= 210 else 184
                f_t = ImageFont.truetype(FONT_BLACK, 37 if card_h >= 210 else 30)
                f_z = ImageFont.truetype(FONT_BOLD, 20 if card_h >= 210 else 18)
                f_v = ImageFont.truetype(FONT_SEMI, 23 if card_h >= 210 else 20)

                row_y = cy + card_h * 0.36
                draw_team_fit(draw, m["home"], 345, FONT_EXTRABOLD, team_font_size, WHITE, min(1.0, p_card * 1.25), W / 2 - 66, row_y, align="right")
                draw_team_fit(draw, "VS", 80, FONT_BLACK, vs_size, GOLD if featured else CYAN_GLOW, min(1.0, p_card * 1.25), W / 2, row_y, align="center")
                draw_team_fit(draw, m["away"], 345, FONT_EXTRABOLD, team_font_size, WHITE, min(1.0, p_card * 1.25), W / 2 + 66, row_y, align="left")

                div_y = cy + card_h * 0.61
                draw.line([(x0 + 40, div_y), (x1 - 40, div_y)], fill=(45, 90, 160, int(110 * min(1.0, p_card * 1.25))), width=2)

                pill_x0 = x0 + 40
                pill_y0 = div_y + (cy + card_h - div_y - badge_h) / 2
                badge_bg = (GOLD[0], GOLD[1], GOLD[2], a) if featured else (TIME_BG[0], TIME_BG[1], TIME_BG[2], a)
                badge_fg = DARK_TEXT if featured else WHITE
                tz_fg = (30, 30, 40) if featured else CYAN_GLOW
                draw.rounded_rectangle([pill_x0, pill_y0, pill_x0 + badge_w, pill_y0 + badge_h], radius=13, fill=badge_bg,
                                       outline=None if featured else (CYAN_GLOW[0], CYAN_GLOW[1], CYAN_GLOW[2], int(120 * min(1.0, p_card * 1.25))), width=2)
                tb = draw.textbbox((0, 0), t_str, font=f_t)
                zb = draw.textbbox((0, 0), tz_str, font=f_z)
                tw_tot = (tb[2] - tb[0]) + 8 + (zb[2] - zb[0])
                sx = pill_x0 + (badge_w - tw_tot) / 2
                draw.text((sx - tb[0], pill_y0 + (badge_h - (tb[3] - tb[1])) / 2 - tb[1]), t_str, font=f_t, fill=(badge_fg[0], badge_fg[1], badge_fg[2], a))
                draw.text((sx + (tb[2] - tb[0]) + 8 - zb[0], pill_y0 + (badge_h - (zb[3] - zb[1])) / 2 - zb[1] + 1), tz_str, font=f_z, fill=(tz_fg[0], tz_fg[1], tz_fg[2], a))

                if venue:
                    vb = draw.textbbox((0, 0), venue, font=f_v)
                    draw.text((x1 - 40 - (vb[2] - vb[0]) - vb[0], pill_y0 + (badge_h - (vb[3] - vb[1])) / 2 - vb[1]),
                              venue, font=f_v, fill=(ICE[0], ICE[1], ICE[2], a))

            cur_y += card_h
            if m_i < len(g["matches"]) - 1:
                cur_y += card_gap

        cur_y += group_gap

    return cur_y - group_gap


def render_table_slide(overlay, slide_matches, cfg, tz_obj, slide_t, slide_dur, is_first_slide, is_multi_slide):
    """Spacious, aligned slide holding up to 10 matches grouped by league."""
    fade_out = 1.0
    if is_multi_slide and slide_t > slide_dur - 0.45:
        fade_out = max(0.0, (slide_dur - slide_t) / 0.45)

    groups = group_matches_by_league(slide_matches)
    n_matches = len(slide_matches)
    n_groups = len(groups)

    AREA_TOP, AREA_BOTTOM = 535, 1495
    pill_h, pill_gap, group_gap = 48, 10, 20
    fixed_h = n_groups * (pill_h + pill_gap) + max(0, n_groups - 1) * group_gap
    row_h = max(58, min(78, (AREA_BOTTOM - AREA_TOP - fixed_h) / max(1, n_matches)))
    total_block_h = fixed_h + n_matches * row_h
    cur_y = AREA_TOP + max(0, (AREA_BOTTOM - AREA_TOP - total_block_h) / 2)

    draw = ImageDraw.Draw(overlay, "RGBA")
    x0, x1 = 62, W - 62
    step_idx = 0
    global_idx = 0

    for g in groups:
        p = prog(slide_t, 0.08 + step_idx * 0.14, 0.34)
        step_idx += 1
        if p > 0.01:
            e = ease_out_cubic(p)
            pill_alpha = min(1.0, p * 1.35) * fade_out
            draw_gradient_bar(overlay, x0, cur_y, x0 + (x1 - x0) * e, cur_y + pill_h,
                              24, BLUE_PRIMARY, CYAN_GLOW, alpha=pill_alpha)
            draw = ImageDraw.Draw(overlay, "RGBA")
            if p > 0.25:
                ta = int(255 * ease_out_cubic((p - 0.25) / 0.75) * fade_out)
                label = format_league_header(g["league"], g.get("matchday"), g.get("round_label", ""), cfg)
                bb = draw.textbbox((0, 0), label, font=f_league)
                draw.text((x0 + 26, cur_y + (pill_h - (bb[3] - bb[1])) / 2 - bb[1]),
                          label, font=f_league, fill=(WHITE[0], WHITE[1], WHITE[2], ta))
        cur_y += pill_h + pill_gap

        for m in g["matches"]:
            p = prog(slide_t, 0.12 + step_idx * 0.13, 0.36)
            step_idx += 1
            featured = (is_first_slide and global_idx == 0)
            global_idx += 1
            if p > 0.01:
                e = ease_out_cubic(p) * fade_out
                a = int(255 * min(1.0, p * 1.3) * fade_out)
                ry = cur_y + (1 - ease_out_cubic(p)) * 16
                if featured:
                    draw.rounded_rectangle([x0, ry + 3, x1, ry + row_h - 3], radius=14,
                                           fill=(CARD_BG[0], CARD_BG[1], CARD_BG[2], int(230 * e)),
                                           outline=(GOLD[0], GOLD[1], GOLD[2], a), width=3)
                else:
                    draw.line([(x0 + 10, ry + row_h - 2), (x1 - 10, ry + row_h - 2)],
                              fill=(45, 90, 160, int(90 * e)), width=1)

                dt_loc = m["utc_dt"].astimezone(tz_obj)
                t_str = dt_loc.strftime("%H:%M")
                t_size = 33 if row_h >= 68 else 30
                draw_team_fit(draw, m["home"], 325, FONT_EXTRABOLD, t_size, WHITE, e, W / 2 - 48, ry + row_h / 2, align="right")
                draw_team_fit(draw, "VS", 66, FONT_BLACK, 23, GOLD if featured else CYAN_GLOW, e, W / 2, ry + row_h / 2, align="center")
                draw_team_fit(draw, m["away"], 325, FONT_EXTRABOLD, t_size, WHITE, e, W / 2 + 48, ry + row_h / 2, align="left")
                tb = draw.textbbox((0, 0), t_str, font=f_time_sm)
                draw.text((x1 - 24 - (tb[2] - tb[0]) - tb[0], ry + (row_h - (tb[3] - tb[1])) / 2 - tb[1]),
                          t_str, font=f_time_sm, fill=(GOLD[0], GOLD[1], GOLD[2], a) if featured else (CYAN_GLOW[0], CYAN_GLOW[1], CYAN_GLOW[2], a))
            cur_y += row_h
        cur_y += group_gap

    return cur_y - group_gap


def render_reel(account_key, matches, out_path, audio_path=None):
    cfg = LOCALE_TEXT[account_key]
    tz_obj = ZoneInfo(cfg["tz"])
    now_local = datetime.now(tz_obj)
    eyebrow = format_date_eyebrow(now_local, cfg["lang"], cfg["eyebrow_prefix"])
    feat = matches[0]
    feat_label = f"{cfg['featured_prefix']} {feat['home']} – {feat['away']}"

    use_table = len(matches) > 4
    slides = [matches[i:i + PAGE_SIZE] for i in range(0, len(matches), PAGE_SIZE)] if use_table else [matches]
    num_slides = len(slides)
    is_multi = num_slides > 1
    header_lead = 0.65 if is_multi else 0.0
    total_duration = (header_lead + num_slides * SLIDE_DURATION) if is_multi else SINGLE_DURATION
    total_frames = int(round(FPS * total_duration))

    def make_frame(t):
        img = BG_BASE.copy()
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay, "RGBA")

        # Top electric blue -> cyan accent bar
        bar_e = ease_out_cubic(prog(t, 0.0, 0.45))
        draw_gradient_bar(overlay, 0, 0, int(W * bar_e), 14, 0, BLUE_PRIMARY, CYAN_GLOW, alpha=1.0)
        draw = ImageDraw.Draw(overlay, "RGBA")

        # Brand lockup [K] KRONIX TV
        draw_brand_lockup(overlay, 96, alpha=ease_out_cubic(prog(t, 0.0, 0.45)))
        draw = ImageDraw.Draw(overlay, "RGBA")

        # Eyebrow chip ("4K ULTRA HD • LIVE SPORTS")
        p_chip = ease_out_cubic(prog(t, 0.08, 0.42))
        if p_chip > 0.01:
            cb = draw.textbbox((0, 0), cfg["chip"], font=f_chip)
            cw = (cb[2] - cb[0]) + 46
            cx0 = (W - cw) / 2
            cy0 = 152 - (1 - p_chip) * 14
            draw.rounded_rectangle([cx0, cy0, cx0 + cw, cy0 + 40], radius=20,
                                   fill=(10, 42, 92, int(190 * p_chip)),
                                   outline=(CYAN_GLOW[0], CYAN_GLOW[1], CYAN_GLOW[2], int(170 * p_chip)), width=2)
            draw.text((cx0 + 23 - cb[0], cy0 + (40 - (cb[3] - cb[1])) / 2 - cb[1]),
                      cfg["chip"], font=f_chip, fill=(CYAN_GLOW[0], CYAN_GLOW[1], CYAN_GLOW[2], int(255 * p_chip)))

        # Header text
        p_eye = ease_out_cubic(prog(t, 0.12, 0.42))
        draw_centered_text(draw, 214 - (1 - p_eye) * 16, eyebrow, f_eyebrow, CYAN_GLOW, alpha=p_eye)
        p_tit = ease_out_cubic(prog(t, 0.18, 0.48))
        draw_centered_text(draw, 256 + (1 - p_tit) * 26, cfg["title"], f_title, WHITE, alpha=p_tit)
        p_sub = ease_out_cubic(prog(t, 0.34, 0.40))
        draw_centered_text(draw, 398 + (1 - p_sub) * 16, cfg["subtitle"], f_subtitle, ICE, alpha=p_sub)
        p_ft = ease_out_cubic(prog(t, 0.48, 0.40))
        draw_centered_text(draw, 456 + (1 - p_ft) * 14, feat_label, f_featured, GOLD, alpha=p_ft)

        # Persistent footer: Instagram handle + kronixtv.com
        handle_a = 0.92 + 0.08 * math.sin(t * 2.0) if t > 1.0 else 1.0
        draw_centered_text(draw, 1694, cfg["handle"], f_handle, WHITE, alpha=handle_a)
        draw_centered_text(draw, 1756, "kronixtv.com", f_site, CYAN_GLOW, alpha=0.88 * handle_a)
        line_a = int(160 * ease_out_cubic(prog(t, 0.0, 0.6)))
        draw_gradient_bar(overlay, W // 2 - 76, 1796, W // 2 + 76, 1801, 3, BLUE_PRIMARY, CYAN_GLOW, alpha=line_a / 255.0)
        draw = ImageDraw.Draw(overlay, "RGBA")

        # Main matches block
        if not use_table:
            bottom_y = render_card_mode(overlay, matches, cfg, tz_obj, t)
            slide_idx = 0
        else:
            if is_multi:
                rel_t = max(0.0, t - header_lead)
                slide_idx = min(num_slides - 1, int(rel_t // SLIDE_DURATION))
                slide_t = rel_t - slide_idx * SLIDE_DURATION
                bottom_y = render_table_slide(overlay, slides[slide_idx], cfg, tz_obj,
                                              slide_t, SLIDE_DURATION, slide_idx == 0, True) if t >= header_lead else 1495
            else:
                slide_idx = 0
                slide_t = max(0.0, t - 0.60)
                bottom_y = render_table_slide(overlay, slides[0], cfg, tz_obj,
                                              slide_t, SINGLE_DURATION, True, False) if t >= 0.60 else 1495

        # Live CTA pill (+ page badge if multi-slide)
        p_cta = prog(t, 1.4 if is_multi else 2.2, 0.45)
        if p_cta > 0.01:
            e_cta = ease_out_cubic(p_cta)
            draw = ImageDraw.Draw(overlay, "RGBA")
            cta_y = min(1575, max(bottom_y + 38, 1545)) + (1 - e_cta) * 16
            cta_text = cfg["cta"]
            cb = draw.textbbox((0, 0), cta_text, font=f_cta)
            pill_w = (cb[2] - cb[0]) + 88
            px0 = (W - pill_w) / 2
            pill_h = 52
            draw.rounded_rectangle([px0, cta_y, px0 + pill_w, cta_y + pill_h], radius=26,
                                   fill=(10, 32, 70, int(230 * e_cta)),
                                   outline=(CYAN_GLOW[0], CYAN_GLOW[1], CYAN_GLOW[2], int(165 * e_cta)), width=2)
            dot_pulse = 0.55 + 0.45 * math.sin(t * 4.5)
            dx, dy = px0 + 30, cta_y + pill_h / 2
            draw.ellipse([dx - 7, dy - 7, dx + 7, dy + 7],
                         fill=(LIVE_RED[0], LIVE_RED[1], LIVE_RED[2], int(255 * e_cta * dot_pulse)))
            draw.text((px0 + 52 - cb[0], cta_y + (pill_h - (cb[3] - cb[1])) / 2 - cb[1]),
                      cta_text, font=f_cta, fill=(WHITE[0], WHITE[1], WHITE[2], int(255 * e_cta)))

            if is_multi:
                badge_txt = f"{slide_idx + 1} / {num_slides}"
                pb = draw.textbbox((0, 0), badge_txt, font=f_page)
                bw = (pb[2] - pb[0]) + 34
                bx0 = px0 + pill_w + 16
                draw.rounded_rectangle([bx0, cta_y + 4, bx0 + bw, cta_y + pill_h - 4], radius=22,
                                       fill=(GOLD[0], GOLD[1], GOLD[2], int(255 * e_cta)))
                draw.text((bx0 + 17 - pb[0], cta_y + (pill_h - (pb[3] - pb[1])) / 2 - pb[1]),
                          badge_txt, font=f_page, fill=(DARK_TEXT[0], DARK_TEXT[1], DARK_TEXT[2], int(255 * e_cta)))

        return Image.alpha_composite(img, overlay).convert("RGB")

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    cmd = ["ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    if audio_path and os.path.exists(audio_path):
        cmd += ["-stream_loop", "-1", "-i", audio_path, "-map", "0:v:0", "-map", "1:a:0",
                "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "128k", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", out_path]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    for idx in range(total_frames):
        proc.stdin.write(make_frame(idx / FPS).tobytes())
    proc.stdin.close()
    err = proc.stderr.read().decode("utf-8", errors="ignore")
    proc.wait()
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg failed for {account_key}: {err[-400:]}")
    return build_caption(account_key, matches, tz_obj)


def build_caption(account_key, matches, tz_obj):
    cfg = LOCALE_TEXT[account_key]
    lines = [cfg["caption_head"], ""]
    for m in matches[:15]:
        dt_loc = m["utc_dt"].astimezone(tz_obj)
        suffix = format_round_suffix(m.get("matchday"), m.get("round_label", ""), cfg)
        comp_txt = f"{m['league']} • {suffix.title()}" if suffix and not m.get("matchday") else m["league"]
        lines.append(f"⚽ {m['home']} vs {m['away']} — {dt_loc.strftime('%H:%M')} ({comp_txt})")
    lines += ["", cfg["hashtags"]]
    return "\n".join(lines)
