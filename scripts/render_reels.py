"""Reusable 1080x1920 Instagram Reel renderer for KronixTV accounts.

Matches the dark navy gradient + golden-yellow accent broadcast style.
Automatically switches between:
  - Featured Card mode (1–4 matches): bold, balanced cards with venue + time badge.
  - Compact Table mode (5–16 matches): stacked rows grouped by league pill headers.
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
DURATION = 9.7
TOTAL_FRAMES = int(round(FPS * DURATION))

YELLOW = (255, 191, 0)
TOP_BAR_YELLOW = (250, 195, 0)
WHITE = (255, 255, 255)
SILVER = (214, 224, 240)
CARD_BG = (14, 22, 42)
CARD_BORDER_SUBTLE = (48, 66, 108)
TIME_BG = (24, 36, 66)
BLACK_TEXT = (10, 14, 26)

# Fallback font lookup works on both Ubuntu (GitHub Actions) and Debian sandboxes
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
f_league = ImageFont.truetype(FONT_BOLD, 28)
f_vs = ImageFont.truetype(FONT_BLACK, 32)
f_vs_sm = ImageFont.truetype(FONT_BLACK, 24)
f_time = ImageFont.truetype(FONT_BLACK, 40)
f_time_sm = ImageFont.truetype(FONT_BOLD, 24)
f_tz = ImageFont.truetype(FONT_BOLD, 21)
f_venue = ImageFont.truetype(FONT_SEMI, 25)
f_cta = ImageFont.truetype(FONT_BOLD, 24)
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


def render_card_mode(overlay, matches, cfg, tz_obj, t):
    """Big featured card layout for 1–4 matches."""
    n = len(matches)
    if n == 1:
        start_y, card_h, gap_league = 690, 290, 120
    elif n == 2:
        start_y, card_h, gap_league = 610, 248, 86
    elif n == 3:
        start_y, card_h, gap_league = 550, 210, 56
    else:
        start_y, card_h, gap_league = 525, 178, 42

    cur_y = start_y
    for idx, m in enumerate(matches):
        base_t = 0.75 + idx * 0.55
        p_pill = prog(t, base_t, 0.45)
        e_pill = ease_out_cubic(p_pill)
        draw = ImageDraw.Draw(overlay, "RGBA")
        x0, x1 = 70, W - 70
        pill_h = 54
        if p_pill > 0.01:
            cur_x1 = x0 + (x1 - x0) * e_pill
            a = int(255 * min(1.0, p_pill * 1.4))
            draw.rounded_rectangle([x0, cur_y, cur_x1, cur_y + pill_h], radius=27, fill=(YELLOW[0], YELLOW[1], YELLOW[2], a))
            if p_pill > 0.25:
                ta = int(255 * ease_out_cubic((p_pill - 0.25) / 0.75))
                md_text = cfg["matchday"](m.get("matchday"))
                label = f"{m['league'].upper()}  •  {md_text}"
                bbox = draw.textbbox((0, 0), label, font=f_league)
                ty = cur_y + (pill_h - (bbox[3] - bbox[1])) / 2 - bbox[1]
                draw.text((x0 + 30, ty), label, font=f_league, fill=(BLACK_TEXT[0], BLACK_TEXT[1], BLACK_TEXT[2], ta))

        card_y = cur_y + pill_h + 18
        p_card = prog(t, base_t + 0.18, 0.50)
        if p_card > 0.01:
            e_card = ease_out_cubic(p_card)
            a = int(255 * min(1.0, p_card * 1.25))
            cy = card_y + (1.0 - e_card) * 36
            featured = (idx == 0)

            if featured and t > 1.7:
                pulse = 0.5 + 0.5 * math.sin((t - 1.7) * 2.4)
                glow_a = int((26 + 34 * pulse) * min(1.0, (t - 1.7) / 0.6))
                draw.rounded_rectangle([x0 - 7, cy - 7, x1 + 7, cy + card_h + 7], radius=30,
                                       outline=(YELLOW[0], YELLOW[1], YELLOW[2], glow_a), width=9)

            draw.rounded_rectangle([x0, cy, x1, cy + card_h], radius=22,
                                   fill=(CARD_BG[0], CARD_BG[1], CARD_BG[2], int(225 * min(1.0, p_card * 1.25))))
            bcol = (YELLOW[0], YELLOW[1], YELLOW[2], a) if featured else (CARD_BORDER_SUBTLE[0], CARD_BORDER_SUBTLE[1], CARD_BORDER_SUBTLE[2], a)
            draw.rounded_rectangle([x0, cy, x1, cy + card_h], radius=22, outline=bcol, width=4 if featured else 2)

            row_y = cy + card_h * 0.36
            draw_team_fit(draw, m["home"], 340, FONT_EXTRABOLD, 44, WHITE, min(1.0, p_card * 1.25), W / 2 - 70, row_y, align="right")
            draw_team_fit(draw, "VS", 90, FONT_BLACK, 32, YELLOW, min(1.0, p_card * 1.25), W / 2, row_y, align="center")
            draw_team_fit(draw, m["away"], 340, FONT_EXTRABOLD, 44, WHITE, min(1.0, p_card * 1.25), W / 2 + 70, row_y, align="left")

            div_y = cy + card_h * 0.62
            draw.line([(x0 + 44, div_y), (x1 - 44, div_y)], fill=(120, 145, 195, int(95 * min(1.0, p_card * 1.25))), width=2)

            dt_loc = m["utc_dt"].astimezone(tz_obj)
            t_str = dt_loc.strftime("%H:%M")
            tz_str = dt_loc.tzname() or ""
            pill_x0, pill_y0 = x0 + 44, div_y + (card_h * 0.38 - 52) / 2
            pill_w, pill_h_b = 225, 52
            badge_bg = (YELLOW[0], YELLOW[1], YELLOW[2], a) if featured else (TIME_BG[0], TIME_BG[1], TIME_BG[2], a)
            badge_fg = BLACK_TEXT if featured else WHITE
            tz_fg = (30, 30, 40) if featured else YELLOW
            draw.rounded_rectangle([pill_x0, pill_y0, pill_x0 + pill_w, pill_y0 + pill_h_b], radius=14, fill=badge_bg)
            tb = draw.textbbox((0, 0), t_str, font=f_time)
            zb = draw.textbbox((0, 0), tz_str, font=f_tz)
            gap = 9
            tw_tot = (tb[2] - tb[0]) + gap + (zb[2] - zb[0])
            sx = pill_x0 + (pill_w - tw_tot) / 2
            draw.text((sx - tb[0], pill_y0 + (pill_h_b - (tb[3] - tb[1])) / 2 - tb[1] - 1), t_str, font=f_time, fill=(badge_fg[0], badge_fg[1], badge_fg[2], a))
            draw.text((sx + (tb[2] - tb[0]) + gap - zb[0], pill_y0 + (pill_h_b - (zb[3] - zb[1])) / 2 - zb[1] + 2), tz_str, font=f_tz, fill=(tz_fg[0], tz_fg[1], tz_fg[2], a))

            venue = m.get("venue", "")
            if venue:
                vb = draw.textbbox((0, 0), venue, font=f_venue)
                vx = x1 - 44 - (vb[2] - vb[0]) - vb[0]
                vy = pill_y0 + (pill_h_b - (vb[3] - vb[1])) / 2 - vb[1]
                draw.text((vx, vy), venue, font=f_venue, fill=(SILVER[0], SILVER[1], SILVER[2], a))

        cur_y = card_y + card_h + gap_league


def render_table_mode(overlay, matches, cfg, tz_obj, t):
    """Compact stacked rows grouped by league for busy days (5–14 matches)."""
    shown = matches[:14]
    draw = ImageDraw.Draw(overlay, "RGBA")
    x0, x1 = 62, W - 62
    cur_y = 515
    row_h = 62
    last_league = None
    step_idx = 0

    for idx, m in enumerate(shown):
        if m["league"] != last_league:
            last_league = m["league"]
            p = prog(t, 0.70 + step_idx * 0.18, 0.35)
            step_idx += 1
            if p > 0.01:
                e = ease_out_cubic(p)
                a = int(255 * min(1.0, p * 1.4))
                ph = 46
                draw.rounded_rectangle([x0, cur_y, x0 + (x1 - x0) * e, cur_y + ph], radius=23,
                                       fill=(YELLOW[0], YELLOW[1], YELLOW[2], a))
                if p > 0.25:
                    ta = int(255 * ease_out_cubic((p - 0.25) / 0.75))
                    md_text = cfg["matchday"](m.get("matchday"))
                    label = f"{m['league'].upper()}  •  {md_text}"
                    bb = draw.textbbox((0, 0), label, font=f_league)
                    draw.text((x0 + 26, cur_y + (ph - (bb[3] - bb[1])) / 2 - bb[1]), label, font=f_league,
                              fill=(BLACK_TEXT[0], BLACK_TEXT[1], BLACK_TEXT[2], ta))
            cur_y += 54

        p = prog(t, 0.75 + step_idx * 0.16, 0.38)
        step_idx += 1
        if p > 0.01:
            e = ease_out_cubic(p)
            a = int(255 * min(1.0, p * 1.3))
            ry = cur_y + (1 - e) * 18
            featured = (idx == 0)
            if featured:
                draw.rounded_rectangle([x0, ry + 3, x1, ry + row_h - 3], radius=14,
                                       fill=(14, 22, 42, int(210 * e)),
                                       outline=(YELLOW[0], YELLOW[1], YELLOW[2], a), width=2)
            else:
                draw.line([(x0 + 10, ry + row_h - 2), (x1 - 10, ry + row_h - 2)],
                          fill=(110, 130, 175, int(65 * e)), width=1)

            dt_loc = m["utc_dt"].astimezone(tz_obj)
            t_str = dt_loc.strftime("%H:%M")
            draw_team_fit(draw, m["home"], 320, FONT_EXTRABOLD, 30, WHITE, e, W / 2 - 44, ry + row_h / 2, align="right")
            draw_team_fit(draw, "VS", 64, FONT_BLACK, 22, YELLOW, e, W / 2, ry + row_h / 2, align="center")
            draw_team_fit(draw, m["away"], 320, FONT_EXTRABOLD, 30, WHITE, e, W / 2 + 44, ry + row_h / 2, align="left")
            tb = draw.textbbox((0, 0), t_str, font=f_time_sm)
            draw.text((x1 - 24 - (tb[2] - tb[0]) - tb[0], ry + (row_h - (tb[3] - tb[1])) / 2 - tb[1]),
                      t_str, font=f_time_sm, fill=(YELLOW[0], YELLOW[1], YELLOW[2], a))
        cur_y += row_h
        if cur_y > 1620:
            break


def render_reel(account_key, matches, out_path, audio_path=None):
    cfg = LOCALE_TEXT[account_key]
    tz_obj = ZoneInfo(cfg["tz"])
    now_local = datetime.now(tz_obj)
    eyebrow = format_date_eyebrow(now_local, cfg["lang"], cfg["eyebrow_prefix"])
    feat = matches[0]
    feat_label = f"{cfg['featured_prefix']} {feat['home']} – {feat['away']}"
    use_table = len(matches) > 4

    def make_frame(t):
        img = BG_BASE.copy()
        overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay, "RGBA")

        bar_e = ease_out_cubic(prog(t, 0.0, 0.45))
        draw.rectangle([0, 0, int(W * bar_e), 14], fill=(TOP_BAR_YELLOW[0], TOP_BAR_YELLOW[1], TOP_BAR_YELLOW[2], 255))

        handle_a = 0.92 + 0.08 * math.sin(t * 2.0) if t > 1.0 else 1.0
        draw_centered_text(draw, 1712, cfg["handle"], f_handle, YELLOW, alpha=handle_a)
        line_a = int(120 * ease_out_cubic(prog(t, 0.0, 0.6)))
        draw.rounded_rectangle([W // 2 - 70, 1782, W // 2 + 70, 1787], radius=3,
                               fill=(YELLOW[0], YELLOW[1], YELLOW[2], line_a))

        p_eye = ease_out_cubic(prog(t, 0.05, 0.45))
        draw_centered_text(draw, 155 - (1 - p_eye) * 20, eyebrow, f_eyebrow, YELLOW, alpha=p_eye)
        p_tit = ease_out_cubic(prog(t, 0.15, 0.50))
        draw_centered_text(draw, 212 + (1 - p_tit) * 28, cfg["title"], f_title, WHITE, alpha=p_tit)
        p_sub = ease_out_cubic(prog(t, 0.35, 0.42))
        draw_centered_text(draw, 360 + (1 - p_sub) * 18, cfg["subtitle"], f_subtitle, SILVER, alpha=p_sub)
        p_ft = ease_out_cubic(prog(t, 0.50, 0.42))
        draw_centered_text(draw, 424 + (1 - p_ft) * 14, feat_label, f_featured, YELLOW, alpha=p_ft)

        if use_table:
            render_table_mode(overlay, matches, cfg, tz_obj, t)
        else:
            render_card_mode(overlay, matches, cfg, tz_obj, t)

        if not use_table:
            p_cta = prog(t, 2.35, 0.45)
            if p_cta > 0.01:
                e_cta = ease_out_cubic(p_cta)
                draw = ImageDraw.Draw(overlay, "RGBA")
                cta_y = 1480 + (1 - e_cta) * 20
                cta_text = cfg["cta"]
                cb = draw.textbbox((0, 0), cta_text, font=f_cta)
                pill_w = (cb[2] - cb[0]) + 90
                px0 = (W - pill_w) / 2
                pill_h = 54
                draw.rounded_rectangle([px0, cta_y, px0 + pill_w, cta_y + pill_h], radius=27,
                                       fill=(20, 30, 56, int(220 * e_cta)),
                                       outline=(YELLOW[0], YELLOW[1], YELLOW[2], int(150 * e_cta)), width=2)
                dot_pulse = 0.55 + 0.45 * math.sin(t * 4.5)
                dx, dy = px0 + 30, cta_y + pill_h / 2
                draw.ellipse([dx - 7, dy - 7, dx + 7, dy + 7],
                             fill=(255, 72, 72, int(255 * e_cta * dot_pulse)))
                draw.text((px0 + 52 - cb[0], cta_y + (pill_h - (cb[3] - cb[1])) / 2 - cb[1]),
                          cta_text, font=f_cta, fill=(WHITE[0], WHITE[1], WHITE[2], int(255 * e_cta)))

        return Image.alpha_composite(img, overlay).convert("RGB")

    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    cmd = ["ffmpeg", "-y", "-f", "rawvideo", "-vcodec", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-"]
    if audio_path and os.path.exists(audio_path):
        cmd += ["-i", audio_path, "-map", "0:v:0", "-map", "1:a:0", "-c:a", "aac", "-b:a", "128k", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "21", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", out_path]

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    for idx in range(TOTAL_FRAMES):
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
    for m in matches[:10]:
        dt_loc = m["utc_dt"].astimezone(tz_obj)
        lines.append(f"⚽ {m['home']} vs {m['away']} — {dt_loc.strftime('%H:%M')} ({m['league']})")
    lines += ["", cfg["hashtags"]]
    return "\n".join(lines)
