"""Reusable 1080x1920 Instagram Reel renderer for KronixTV accounts.

Matches the dark navy gradient + golden-yellow accent broadcast style.
- 1–4 matches: balanced Featured Card layout grouped by league.
- 5–10 matches: single clean compact table grouped by league.
- 11+ matches: automatic multi-slide pagination (10 matches per slide) with
  smooth fade transitions, a crisp "1 / 2" badge, and seamlessly looped audio.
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

YELLOW = (255, 191, 0)
TOP_BAR_YELLOW = (250, 195, 0)
WHITE = (255, 255, 255)
SILVER = (214, 224, 240)
CARD_BG = (14, 22, 42)
CARD_BORDER_SUBTLE = (48, 66, 108)
TIME_BG = (24, 36, 66)
BLACK_TEXT = (10, 14, 26)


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

LOCALE_TEXT = {
    "ma": {
        "handle": "@kronixtv.ma",
        "filename": "kronixtv_ma.mp4",
        "lang": "fr",
        "tz": "Africa/Casablanca",
        "eyebrow_prefix": "AUJOURD'HUI",
        "title": "PROGRAMME",
        "subtitle": "LES MATCHS DU JOUR  •  MAROC",
        "featured_prefix": "★ À NE PAS MANQUER :",
        "matchday": lambda n: f"{n}E JOURNÉE" if n else "MATCH DU JOUR",
        "cta": "MATCHS EN DIRECT  •  HEURE DU MAROC",
        "caption_head": "Programme foot du jour (heure du Maroc)",
        "hashtags": "#football #matchdujour #maroc #premierleague #laliga #championsleague #kronixtv",
    },
    "fr": {
        "handle": "@kronixtv.fr",
        "filename": "kronixtv_fr.mp4",
        "lang": "fr",
        "tz": "Europe/Paris",
        "eyebrow_prefix": "AUJOURD'HUI",
        "title": "PROGRAMME",
        "subtitle": "LES MATCHS DU JOUR  •  FRANCE",
        "featured_prefix": "★ À NE PAS MANQUER :",
        "matchday": lambda n: f"{n}E JOURNÉE" if n else "MATCH DU JOUR",
        "cta": "MATCHS EN DIRECT  •  HEURE DE FRANCE",
        "caption_head": "Programme foot du jour (heure de France)",
        "hashtags": "#football #matchdujour #ligue1 #premierleague #laliga #championsleague #kronixtv",
    },
    "de": {
        "handle": "@kronixtv.de",
        "filename": "kronixtv_de.mp4",
        "lang": "de",
        "tz": "Europe/Berlin",
        "eyebrow_prefix": "HEUTE",
        "title": "SPIELPLAN",
        "subtitle": "DIE SPIELE DES TAGES",
        "featured_prefix": "★ NICHT VERPASSEN:",
        "matchday": lambda n: f"{n}. SPIELTAG" if n else "SPIELTAG",
        "cta": "ALLE SPIELE LIVE  •  CET/CEST",
        "caption_head": "Heutiger Fußball-Spielplan",
        "hashtags": "#fussball #spielplan #bundesliga #premierleague #laliga #championsleague #kronixtv",
    },
    "es": {
        "handle": "@kronixtv.es",
        "filename": "kronixtv_es.mp4",
        "lang": "es",
        "tz": "Europe/Madrid",
        "eyebrow_prefix": "HOY",
        "title": "PARTIDOS",
        "subtitle": "LOS PARTIDOS DE HOY",
        "featured_prefix": "★ NO TE PIERDAS:",
        "matchday": lambda n: f"JORNADA {n}" if n else "PARTIDO DEL DÍA",
        "cta": "TODOS LOS PARTIDOS EN DIRECTO",
        "caption_head": "Partidos de fútbol de hoy",
        "hashtags": "#futbol #laliga #partidosdehoy #premierleague #championsleague #kronixtv",
    },
    "uk": {
        "handle": "@kronixtv.uk",
        "filename": "kronixtv_uk.mp4",
        "lang": "en",
        "tz": "Europe/London",
        "eyebrow_prefix": "TODAY",
        "title": "FIXTURES",
        "subtitle": "TODAY'S MATCHES",
        "featured_prefix": "★ DON'T MISS:",
        "matchday": lambda n: f"MATCHDAY {n}" if n else "MATCHDAY",
        "cta": "ALL MATCHES LIVE  •  UK TIME",
        "caption_head": "Today's football fixtures (UK time)",
        "hashtags": "#football #premierleague #laliga #championsleague #fixtures #kronixtv",
    },
}


def ease_out_cubic(x):
    x = max(0.0, min(1.0, x))
    return 1.0 - (1.0 - x) ** 3


def prog(t, start, dur):
    return max(0.0, min(1.0, (t - start) / dur))


def make_bg():
    arr = np.zeros((H, W, 3), dtype=np.uint8)
    stops = [
        (0.00, np.array([6, 11, 21], dtype=np.float32)),
        (0.62, np.array([20, 29, 52], dtype=np.float32)),
        (1.00, np.array([15, 15, 52], dtype=np.float32)),
    ]
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)
    grad = np.zeros((H, 3), dtype=np.float32)
    for i in range(len(stops) - 1):
        p0, c0 = stops[i]
        p1, c1 = stops[i + 1]
        mask = (ys >= p0) & (ys <= p1)
        alpha = (ys[mask] - p0) / (p1 - p0)
        grad[mask] = c0[None, :] * (1.0 - alpha[:, None]) + c1[None, :] * alpha[:, None]
    arr[:, :, :] = np.clip(grad[:, None, :], 0, 255).astype(np.uint8)
    return Image.fromarray(arr, mode="RGB").convert("RGBA")


BG_BASE = make_bg()

f_eyebrow = ImageFont.truetype(FONT_BOLD, 30)
f_title = ImageFont.truetype(FONT_BLACK, 110)
f_subtitle = ImageFont.truetype(FONT_BOLD, 33)
f_featured = ImageFont.truetype(FONT_BOLD, 28)
f_league = ImageFont.truetype(FONT_BOLD, 27)
f_time_sm = ImageFont.truetype(FONT_BOLD, 25)
f_cta = ImageFont.truetype(FONT_BOLD, 24)
f_page = ImageFont.truetype(FONT_BOLD, 22)
f_handle = ImageFont.truetype(FONT_BLACK, 44)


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


def group_matches_by_league(matches):
    groups = []
    seen = {}
    for m in matches:
        key = (m["league"], m.get("matchday"))
        if key not in seen:
            seen[key] = len(groups)
            groups.append({"league": m["league"], "matchday": m.get("matchday"), "matches": []})
        groups[seen[key]]["matches"].append(m)
    return groups


def render_card_mode(overlay, matches, cfg, tz_obj, t):
    """Balanced card layout grouped by league for 1–4 matches."""
    groups = group_matches_by_league(matches)
    n_matches = len(matches)
    n_groups = len(groups)

    AREA_TOP, AREA_BOTTOM = 515, 1520
    pill_h, pill_gap, card_gap = 52, 14, 16
    group_gap = 34 if n_groups <= 3 else 28

    fixed_h = (
        n_groups * (pill_h + pill_gap)
        + max(0, n_groups - 1) * group_gap
        + sum(max(0, len(g["matches"]) - 1) * card_gap for g in groups)
    )
    card_h = max(140, min(250, (AREA_BOTTOM - AREA_TOP - fixed_h) / max(1, n_matches)))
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
            a = int(255 * min(1.0, p_pill * 1.4))
            draw.rounded_rectangle([x0, cur_y, x0 + (x1 - x0) * e_pill, cur_y + pill_h], radius=26,
                                   fill=(YELLOW[0], YELLOW[1], YELLOW[2], a))
            if p_pill > 0.25:
                ta = int(255 * ease_out_cubic((p_pill - 0.25) / 0.75))
                label = f"{g['league'].upper()}  •  {cfg['matchday'](g.get('matchday'))}"
                bbox = draw.textbbox((0, 0), label, font=f_league)
                draw.text((x0 + 28, cur_y + (pill_h - (bbox[3] - bbox[1])) / 2 - bbox[1]),
                          label, font=f_league, fill=(BLACK_TEXT[0], BLACK_TEXT[1], BLACK_TEXT[2], ta))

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
                    glow_a = int((26 + 34 * pulse) * min(1.0, (t - 1.7) / 0.6))
                    draw.rounded_rectangle([x0 - 7, cy - 7, x1 + 7, cy + card_h + 7], radius=28,
                                           outline=(YELLOW[0], YELLOW[1], YELLOW[2], glow_a), width=8)

                draw.rounded_rectangle([x0, cy, x1, cy + card_h], radius=20,
                                       fill=(CARD_BG[0], CARD_BG[1], CARD_BG[2], int(225 * min(1.0, p_card * 1.25))))
                bcol = (YELLOW[0], YELLOW[1], YELLOW[2], a) if featured else (CARD_BORDER_SUBTLE[0], CARD_BORDER_SUBTLE[1], CARD_BORDER_SUBTLE[2], a)
                draw.rounded_rectangle([x0, cy, x1, cy + card_h], radius=20, outline=bcol, width=4 if featured else 2)

                dt_loc = m["utc_dt"].astimezone(tz_obj)
                t_str, tz_str = dt_loc.strftime("%H:%M"), (dt_loc.tzname() or "")
                venue = m.get("venue", "")

                team_font_size = 44 if card_h >= 210 else (38 if card_h >= 170 else 34)
                vs_size = 32 if card_h >= 210 else 26
                badge_h = 52 if card_h >= 210 else 42
                badge_w = 216 if card_h >= 210 else 180
                f_t = ImageFont.truetype(FONT_BLACK, 38 if card_h >= 210 else 30)
                f_z = ImageFont.truetype(FONT_BOLD, 20 if card_h >= 210 else 18)
                f_v = ImageFont.truetype(FONT_SEMI, 24 if card_h >= 210 else 21)

                row_y = cy + card_h * 0.36
                draw_team_fit(draw, m["home"], 345, FONT_EXTRABOLD, team_font_size, WHITE, min(1.0, p_card * 1.25), W / 2 - 66, row_y, align="right")
                draw_team_fit(draw, "VS", 80, FONT_BLACK, vs_size, YELLOW, min(1.0, p_card * 1.25), W / 2, row_y, align="center")
                draw_team_fit(draw, m["away"], 345, FONT_EXTRABOLD, team_font_size, WHITE, min(1.0, p_card * 1.25), W / 2 + 66, row_y, align="left")

                div_y = cy + card_h * 0.61
                draw.line([(x0 + 40, div_y), (x1 - 40, div_y)], fill=(120, 145, 195, int(90 * min(1.0, p_card * 1.25))), width=2)

                pill_x0 = x0 + 40
                pill_y0 = div_y + (cy + card_h - div_y - badge_h) / 2
                badge_bg = (YELLOW[0], YELLOW[1], YELLOW[2], a) if featured else (TIME_BG[0], TIME_BG[1], TIME_BG[2], a)
                badge_fg = BLACK_TEXT if featured else WHITE
                tz_fg = (30, 30, 40) if featured else YELLOW
                draw.rounded_rectangle([pill_x0, pill_y0, pill_x0 + badge_w, pill_y0 + badge_h], radius=13, fill=badge_bg)
                tb = draw.textbbox((0, 0), t_str, font=f_t)
                zb = draw.textbbox((0, 0), tz_str, font=f_z)
                tw_tot = (tb[2] - tb[0]) + 8 + (zb[2] - zb[0])
                sx = pill_x0 + (badge_w - tw_tot) / 2
                draw.text((sx - tb[0], pill_y0 + (badge_h - (tb[3] - tb[1])) / 2 - tb[1]), t_str, font=f_t, fill=(badge_fg[0], badge_fg[1], badge_fg[2], a))
                draw.text((sx + (tb[2] - tb[0]) + 8 - zb[0], pill_y0 + (badge_h - (zb[3] - zb[1])) / 2 - zb[1] + 1), tz_str, font=f_z, fill=(tz_fg[0], tz_fg[1], tz_fg[2], a))

                if venue:
                    vb = draw.textbbox((0, 0), venue, font=f_v)
                    draw.text((x1 - 40 - (vb[2] - vb[0]) - vb[0], pill_y0 + (badge_h - (vb[3] - vb[1])) / 2 - vb[1]),
                              venue, font=f_v, fill=(SILVER[0], SILVER[1], SILVER[2], a))

            cur_y += card_h
            if m_i < len(g["matches"]) - 1:
                cur_y += card_gap

        cur_y += group_gap

    return cur_y - group_gap


def render_table_slide(overlay, slide_matches, cfg, tz_obj, slide_t, slide_dur, is_first_slide, is_multi_slide):
    """Spacious, aligned slide holding up to 10 matches grouped by league."""
    # Smooth fade-out on last 0.45s when transitioning to next slide
    fade_out = 1.0
    if is_multi_slide and slide_t > slide_dur - 0.45:
        fade_out = max(0.0, (slide_dur - slide_t) / 0.45)

    groups = group_matches_by_league(slide_matches)
    n_matches = len(slide_matches)
    n_groups = len(groups)

    AREA_TOP, AREA_BOTTOM = 515, 1495
    pill_h = 48
    pill_gap = 10
    group_gap = 20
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
            a = int(255 * min(1.0, p * 1.35) * fade_out)
            draw.rounded_rectangle([x0, cur_y, x0 + (x1 - x0) * e, cur_y + pill_h], radius=24,
                                   fill=(YELLOW[0], YELLOW[1], YELLOW[2], a))
            if p > 0.25:
                ta = int(255 * ease_out_cubic((p - 0.25) / 0.75) * fade_out)
                label = f"{g['league'].upper()}  •  {cfg['matchday'](g.get('matchday'))}"
                bb = draw.textbbox((0, 0), label, font=f_league)
                draw.text((x0 + 26, cur_y + (pill_h - (bb[3] - bb[1])) / 2 - bb[1]),
                          label, font=f_league, fill=(BLACK_TEXT[0], BLACK_TEXT[1], BLACK_TEXT[2], ta))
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
                                           fill=(14, 22, 42, int(215 * e)),
                                           outline=(YELLOW[0], YELLOW[1], YELLOW[2], a), width=3)
                else:
                    draw.line([(x0 + 10, ry + row_h - 2), (x1 - 10, ry + row_h - 2)],
                              fill=(110, 130, 175, int(65 * e)), width=1)

                dt_loc = m["utc_dt"].astimezone(tz_obj)
                t_str = dt_loc.strftime("%H:%M")
                t_size = 33 if row_h >= 68 else 30
                draw_team_fit(draw, m["home"], 325, FONT_EXTRABOLD, t_size, WHITE, e, W / 2 - 48, ry + row_h / 2, align="right")
                draw_team_fit(draw, "VS", 66, FONT_BLACK, 23, YELLOW, e, W / 2, ry + row_h / 2, align="center")
                draw_team_fit(draw, m["away"], 325, FONT_EXTRABOLD, t_size, WHITE, e, W / 2 + 48, ry + row_h / 2, align="left")
                tb = draw.textbbox((0, 0), t_str, font=f_time_sm)
                draw.text((x1 - 24 - (tb[2] - tb[0]) - tb[0], ry + (row_h - (tb[3] - tb[1])) / 2 - tb[1]),
                          t_str, font=f_time_sm, fill=(YELLOW[0], YELLOW[1], YELLOW[2], a))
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

        # Top accent bar + persistent handle
        bar_e = ease_out_cubic(prog(t, 0.0, 0.45))
        draw.rectangle([0, 0, int(W * bar_e), 14], fill=(TOP_BAR_YELLOW[0], TOP_BAR_YELLOW[1], TOP_BAR_YELLOW[2], 255))

        handle_a = 0.92 + 0.08 * math.sin(t * 2.0) if t > 1.0 else 1.0
        draw_centered_text(draw, 1712, cfg["handle"], f_handle, YELLOW, alpha=handle_a)
        line_a = int(120 * ease_out_cubic(prog(t, 0.0, 0.6)))
        draw.rounded_rectangle([W // 2 - 70, 1782, W // 2 + 70, 1787], radius=3,
                               fill=(YELLOW[0], YELLOW[1], YELLOW[2], line_a))

        # Persistent header
        p_eye = ease_out_cubic(prog(t, 0.05, 0.45))
        draw_centered_text(draw, 150 - (1 - p_eye) * 20, eyebrow, f_eyebrow, YELLOW, alpha=p_eye)
        p_tit = ease_out_cubic(prog(t, 0.15, 0.50))
        draw_centered_text(draw, 206 + (1 - p_tit) * 28, cfg["title"], f_title, WHITE, alpha=p_tit)
        p_sub = ease_out_cubic(prog(t, 0.35, 0.42))
        draw_centered_text(draw, 354 + (1 - p_sub) * 18, cfg["subtitle"], f_subtitle, SILVER, alpha=p_sub)
        p_ft = ease_out_cubic(prog(t, 0.50, 0.42))
        draw_centered_text(draw, 418 + (1 - p_ft) * 14, feat_label, f_featured, YELLOW, alpha=p_ft)

        # Slide / Card content
        if not use_table:
            bottom_y = render_card_mode(overlay, matches, cfg, tz_obj, t)
            slide_idx = 0
        else:
            if is_multi:
                rel_t = max(0.0, t - header_lead)
                slide_idx = min(num_slides - 1, int(rel_t // SLIDE_DURATION))
                slide_t = rel_t - slide_idx * SLIDE_DURATION
                if t >= header_lead:
                    bottom_y = render_table_slide(overlay, slides[slide_idx], cfg, tz_obj,
                                                  slide_t, SLIDE_DURATION, slide_idx == 0, True)
                else:
                    bottom_y = 1495
            else:
                slide_idx = 0
                slide_t = max(0.0, t - 0.60)
                if t >= 0.60:
                    bottom_y = render_table_slide(overlay, slides[0], cfg, tz_obj,
                                                  slide_t, SINGLE_DURATION, True, False)
                else:
                    bottom_y = 1495

        # CTA pill (+ crisp slide indicator when paginated)
        p_cta = prog(t, 1.4 if is_multi else 2.2, 0.45)
        if p_cta > 0.01:
            e_cta = ease_out_cubic(p_cta)
            draw = ImageDraw.Draw(overlay, "RGBA")
            cta_y = min(1585, max(bottom_y + 40, 1550)) + (1 - e_cta) * 16
            cta_text = cfg["cta"]
            cb = draw.textbbox((0, 0), cta_text, font=f_cta)
            pill_w = (cb[2] - cb[0]) + 90
            px0 = (W - pill_w) / 2
            pill_h = 52
            draw.rounded_rectangle([px0, cta_y, px0 + pill_w, cta_y + pill_h], radius=26,
                                   fill=(20, 30, 56, int(220 * e_cta)),
                                   outline=(YELLOW[0], YELLOW[1], YELLOW[2], int(150 * e_cta)), width=2)
            dot_pulse = 0.55 + 0.45 * math.sin(t * 4.5)
            dx, dy = px0 + 30, cta_y + pill_h / 2
            draw.ellipse([dx - 7, dy - 7, dx + 7, dy + 7],
                         fill=(255, 72, 72, int(255 * e_cta * dot_pulse)))
            draw.text((px0 + 52 - cb[0], cta_y + (pill_h - (cb[3] - cb[1])) / 2 - cb[1]),
                      cta_text, font=f_cta, fill=(WHITE[0], WHITE[1], WHITE[2], int(255 * e_cta)))

            if is_multi:
                badge_txt = f"{slide_idx + 1} / {num_slides}"
                pb = draw.textbbox((0, 0), badge_txt, font=f_page)
                bw = (pb[2] - pb[0]) + 34
                bx0 = px0 + pill_w + 18
                draw.rounded_rectangle([bx0, cta_y + 4, bx0 + bw, cta_y + pill_h - 4], radius=22,
                                       fill=(YELLOW[0], YELLOW[1], YELLOW[2], int(255 * e_cta)))
                draw.text((bx0 + 17 - pb[0], cta_y + (pill_h - (pb[3] - pb[1])) / 2 - pb[1]),
                          badge_txt, font=f_page, fill=(BLACK_TEXT[0], BLACK_TEXT[1], BLACK_TEXT[2], int(255 * e_cta)))

        return Image.alpha_composite(img, overlay).convert("RGB")

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
         cmd += ["-stream_loop", "-1", "-i", audio_path, "-map", "0:v:0", "-map", "1:a:0",
             "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "128k", "-shortest"]
    if audio_path and os.path.exists(audio_path):
        cmd += ["-stream_loop", "-1", "-i", audio_path, "-map", "0:v:0", "-map", "1:a:0",
              "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "128k", "-shortest"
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
        lines.append(f"⚽ {m['home']} vs {m['away']} — {dt_loc.strftime('%H:%M')} ({m['league']})")
    lines += ["", cfg["hashtags"]]
    return "\n".join(lines)
