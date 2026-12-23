"""Pieces shared by every screen: styling, navigation helper, the question card."""
import base64
import functools
import html
import time

import streamlit as st

import config
import database
import quiz_database
import quiz_generator
import srs
import study_database

# ---------------------------------------------------------------------------------------------
# Brand: the logo files are in assets/. brand_html() is the ONLY place that draws the logo, so the
# sidebar, the login page and anything added later all show the same thing.
# ---------------------------------------------------------------------------------------------
@functools.lru_cache(maxsize=1)
def _symbol_data_uri():
    try:
        svg = (config.BASE_DIR / "assets" / "logo_symbol.svg").read_bytes()
    except OSError:
        return ""                      # missing file: the name is still shown, nothing breaks
    return "data:image/svg+xml;base64," + base64.b64encode(svg).decode("ascii")


def brand_html(variant="full", size=36):
    """Logo as HTML. variant: "full" (symbol + SmartStudy AI) or "symbol" (symbol only).
    size: height of the symbol in pixels. Use inside st.markdown(..., unsafe_allow_html=True)."""
    uri = _symbol_data_uri()
    mark = (f'<img class="brand-mark" src="{uri}" width="{size}" height="{size}" alt="SmartStudy AI logo">'
            if uri else "")
    if variant == "symbol":
        return f'<div class="brand">{mark}</div>'
    return (f'<div class="brand">{mark}<span class="brand-word" style="font-size:{round(size * 0.56)}px">'
            f'SmartStudy <b>AI</b></span></div>')


def esc(text):
    """Make user-typed text safe inside an HTML block (plain() only protects markdown)."""
    return html.escape(str(text), quote=True)


_ICON_PATHS = {      # simple 24px line icons, drawn in one style so the dashboard looks consistent
    "document": '<path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5"/><path d="M10 13h6M10 17h6"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.2"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="M8 12.5l3 3 5-6"/>',
    "warn": '<path d="M12 3l10 18H2z"/><path d="M12 10v5"/><path d="M12 18v.5"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><path d="M12 7.5v.5"/>',
    "error": '<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>',
    "upload": '<path d="M12 16V4"/><path d="M7 9l5-5 5 5"/><path d="M5 15v4h14v-4"/>',
}


DARK_ICON = {"#4263EB": "#8BA6FF", "#667085": "#AAB1C2", "#1F6E31": "#7FD39A", "#B42318": "#FF9C94",
             "#2B8A3E": "#7FD39A", "#8A5A00": "#F2C879"}


@functools.lru_cache(maxsize=None)
def _icon_uri(name, color, size):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="%s" stroke-width="1.8" '
           'stroke-linecap="round" stroke-linejoin="round">%s</svg>' % (color, _ICON_PATHS[name]))
    uri = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode("ascii")
    return f'<img src="{uri}" width="{size}" height="{size}" alt="">'


def icon_html(name, color="#4263EB", size=20):
    """A small line icon as an <img>, for use inside our own HTML blocks. Follows the Light/Dark theme."""
    if current_theme() == "dark":
        color = DARK_ICON.get(color, color)
    return _icon_uri(name, color, size)


NOTICE_STYLE = {"success": ("check", "#2B8A3E"), "warning": ("warn", "#8A5A00"),
                "info": ("info", "#4263EB"), "error": ("error", "#B42318")}


def notice(kind, title, body=""):
    """A polished alert block (success / warning / info / error). Text is HTML-escaped."""
    icon, color = NOTICE_STYLE[kind]
    text = f"<span>{esc(body)}</span>" if body else ""
    st.markdown(f'<div class="notice {kind}"><span class="notice-ic">{icon_html(icon, color, 20)}</span>'
                f'<div><b>{esc(title)}</b>{text}</div></div>', unsafe_allow_html=True)


LEVEL_CLASS = {"Weak": "lv-weak", "Needs Improvement": "lv-needs", "Good": "lv-good", "Strong": "lv-strong",
               "Insufficient data": "lv-none"}


def stat_cards(cards, columns=4):
    """Statistic cards. cards = [(label, value, note, icon_name), ...]; text is escaped."""
    css = "stats" if columns == 4 else f"stats n{columns}"
    st.markdown(f'<div class="{css}">' + "".join(
        f'<div class="stat"><div class="stat-top"><span class="stat-label">{esc(label)}</span>'
        f'<span class="stat-ic">{icon_html(icon)}</span></div>'
        f'<div class="stat-value">{esc(str(value))}</div><div class="stat-note">{esc(note)}</div></div>'
        for label, value, note, icon in cards) + "</div>", unsafe_allow_html=True)


def page_head(title, subtitle):
    st.markdown(f'<div class="page-head"><h1 class="page-title">{esc(title)}</h1>'
                f'<p class="page-sub">{esc(subtitle)}</p></div>', unsafe_allow_html=True)


def html_table(headers, rows, number_columns=(), empty="Nothing to show yet."):
    """A themed table (Light and Dark). Every cell is escaped. number_columns = indexes to right-align."""
    if not rows:
        st.markdown(f'<div class="empty">{esc(empty)}</div>', unsafe_allow_html=True)
        return
    right = set(number_columns)
    head = "".join(f'<th class="{"num" if i in right else ""}">{esc(h)}</th>' for i, h in enumerate(headers))
    body = "".join("<tr>" + "".join(f'<td class="{"num" if i in right else ""}">{esc(c)}</td>'
                                    for i, c in enumerate(row)) + "</tr>" for row in rows)
    st.markdown(f'<div class="tbl-wrap"><table class="tbl"><thead><tr>{head}</tr></thead><tbody>{body}</tbody>'
                '</table></div>', unsafe_allow_html=True)


def card_title(title, subtitle=""):
    sub = f'<p class="card-sub">{esc(subtitle)}</p>' if subtitle else ""
    st.markdown(f'<div class="card-title">{esc(title)}</div>{sub}', unsafe_allow_html=True)

# ------------------------------------------------------------------ Light / Dark theme
THEME_COOKIE = "smartstudy_theme"


def current_theme():
    return "dark" if st.session_state.get("theme") == "dark" else "light"


def init_theme():
    """First run of a session: restore the choice saved in the browser cookie (Light if there is none)."""
    if "theme" in st.session_state:
        return
    try:
        saved = st.context.cookies.get(THEME_COOKIE)
    except Exception:
        saved = None
    st.session_state.theme = "dark" if saved == "dark" else "light"


def set_theme(mode):
    st.session_state.theme = "dark" if mode == "dark" else "light"


def theme_toggle(prefix="theme"):
    """Sun / moon switch. Also writes the choice into a cookie so it survives logout and browser restarts."""
    mode = current_theme()
    with st.container(key=f"{prefix}-toggle"):
        light, dark = st.columns(2)
        light.button("Light", key=f"{prefix}-light", icon=":material/light_mode:", width="stretch",
                     type="primary" if mode == "light" else "secondary", on_click=set_theme, args=("light",))
        dark.button("Dark", key=f"{prefix}-dark", icon=":material/dark_mode:", width="stretch",
                    type="primary" if mode == "dark" else "secondary", on_click=set_theme, args=("dark",))
        st.html(f"<script>document.cookie='{THEME_COOKIE}={mode}; max-age=31536000; path=/; SameSite=Lax';"
                f"</script>", unsafe_allow_javascript=True)


def chart_colors():
    """Colours for the Altair charts, matching the current theme."""
    if current_theme() == "dark":
        return {"text": "#AAB1C2", "text2": "#D0D5E2", "grid": "#3A4152", "axis": "#3A4152",
                "correct": "#8BA6FF", "incorrect": "#E8837B",
                "levels": {"Weak": "#FF6B6B", "Needs Improvement": "#FFA94D", "Good": "#8BA6FF",
                           "Strong": "#69DB7C", "Insufficient data": "#868E96"}}
    return {"text": "#667085", "text2": "#344054", "grid": "#EEF0F4", "axis": "#E5E7EB",
            "correct": "#4263EB", "incorrect": "#F1A7A1",
            "levels": {"Weak": "#E03131", "Needs Improvement": "#F08C00", "Good": "#4C6EF5",
                       "Strong": "#2F9E44", "Insufficient data": "#98A2B3"}}


def style_chart(chart):
    """One look for every Altair chart, in either theme."""
    c = chart_colors()
    font = "Inter, Segoe UI, sans-serif"
    return (chart.configure(background="transparent").configure_view(stroke=None)
            .configure_axis(labelFont=font, titleFont=font, labelColor=c["text"], titleColor=c["text"],
                            gridColor=c["grid"], domainColor=c["axis"], tickColor=c["axis"], labelFontSize=11)
            .configure_legend(labelFont=font, titleFont=font, labelColor=c["text2"], labelFontSize=12,
                              orient="top", symbolType="circle"))


def theme_css():
    """All styling: the Light design, plus the Dark variables and widget fixes when Dark is chosen."""
    return STYLE + (DARK_STYLE if current_theme() == "dark" else "")


STYLE = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=Manrope:wght@600;700;800&display=swap');

/* ---- colour system: MINIMAL LIGHT ---- */
:root {
  --bg:#FFFFFF; --bg2:#F5F6F8; --text:#171923; --text2:#667085;
  --accent:#4263EB; --accent-hover:#3B5BDB; --accent-bg:#EEF2FF; --border:#E5E7EB;
  --ok:#2B8A3E; --ok-bg:#EBFBEE; --warn:#8A5A00; --warn-bg:#FFF4D6; --err:#B42318; --err-bg:#FDECEC;
  --card:#FFFFFF; --on-accent:#FFFFFF; --text3:#344054; --border-strong:#D0D5DD; --accent-line:#DBE4FF; --track:#EEF0F4;
  --heat1:#DBE4FF; --heat2:#A5B8FF; --heat3:#4C6EF5; --heat4:#3050D8;
  --drop-bg:#F7F9FF; --drop-line:#B4C2F8; --opt-hover-line:#9FB3F5; --hero-from:#EEF2FF;
  --okx:#1F6E31; --ok-soft:#F6FDF8; --ok-line:#B2E2BD; --ok-opt:#F3FCF5; --ok-line2:#69C27E; --ok-tag:#DDF5E3; --ok-solid:#2B8A3E;
  --warn-soft:#FFF9E8; --warn-line:#F5DFA0; --info-soft:#F5F8FF; --info-line:#D5DEFB;
  --err-soft:#FEF3F2; --err-line:#F6C6C2; --err-line2:#F1A7A1; --err-tag:#FCDAD7; --err-solid:#D92D20;
  --verdict-ok:#EBFBEE; --verdict-bad:#FDECEC; --shadow:rgba(16,24,40,.03);
  --lv-weak:#E03131; --lv-needs:#F08C00; --lv-good:#4C6EF5; --lv-strong:#2F9E44; --lv-none:#98A2B3;
  --font-body:'Inter','Segoe UI',system-ui,-apple-system,Arial,sans-serif;
  --font-head:'Manrope','Inter','Segoe UI',system-ui,sans-serif;
}

/* ---- typography: Inter for text, Manrope for headings ---- */
.stApp, .stApp p, .stApp li, .stApp label, .stApp input, .stApp textarea, .stApp button,
.stApp [data-baseweb="select"], .stApp [data-testid="stMarkdownContainer"], .stApp [data-testid="stCaptionContainer"],
.stApp table, .stApp [data-testid="stMetricLabel"] {font-family:var(--font-body);}
.stApp h1, .stApp h2, .stApp h3, .stApp h4, .brand-word, .hero-title, .page-title, .stat-value, .rev-big, .panel-title,
.stApp [data-testid="stMetricValue"] {font-family:var(--font-head); color:var(--text);}
.stApp h1 {font-size:1.75rem; font-weight:700; letter-spacing:-.02em; line-height:1.25;}
.stApp h2 {font-size:1.4rem;  font-weight:700; letter-spacing:-.015em;}
.stApp h3 {font-size:1.1rem;  font-weight:700; letter-spacing:-.01em;}
.stApp p, .stApp li {color:var(--text); line-height:1.55;}
.stApp [data-testid="stCaptionContainer"], .stApp small {color:var(--text2);}
.block-container {padding-top:2.2rem; max-width:1180px;}

/* ---- brand ---- */
.brand {display:flex; align-items:center; gap:10px;}
.brand-mark {display:block; flex:none;}
.brand-word {font-weight:800; letter-spacing:-.02em; color:var(--text); line-height:1; white-space:nowrap;}
.brand-word b {color:var(--accent); font-weight:800;}

/* ---- buttons ---- */
.stApp [data-testid="stBaseButton-secondary"], .stApp [data-testid="stBaseButton-secondaryFormSubmit"] {
  background:var(--bg); color:var(--text); border:1px solid var(--border); border-radius:8px;
  font-weight:500; box-shadow:0 1px 0 var(--shadow); transition:background .12s, border-color .12s;}
.stApp [data-testid="stBaseButton-secondary"]:hover, .stApp [data-testid="stBaseButton-secondaryFormSubmit"]:hover {
  background:var(--bg2); border-color:var(--border-strong); color:var(--text);}
.stApp [data-testid="stBaseButton-primary"], .stApp [data-testid="stBaseButton-primaryFormSubmit"] {
  background:var(--accent); color:var(--on-accent); border:1px solid var(--accent); border-radius:8px; font-weight:600;
  box-shadow:0 1px 2px rgba(66,99,235,.25); transition:background .12s;}
.stApp [data-testid="stBaseButton-primary"]:hover, .stApp [data-testid="stBaseButton-primaryFormSubmit"]:hover {
  background:var(--accent-hover); border-color:var(--accent-hover); color:var(--on-accent);}
.stApp [data-testid="stBaseButton-primary"] p, .stApp [data-testid="stBaseButton-primaryFormSubmit"] p,
.stApp [data-testid="stBaseButton-primary"] span, .stApp [data-testid="stBaseButton-primaryFormSubmit"] span {color:var(--on-accent);}
.stApp button:focus-visible {outline:2px solid var(--accent); outline-offset:2px;}

/* ---- inputs ---- */
.stApp [data-baseweb="input"], .stApp [data-baseweb="select"] > div, .stApp [data-baseweb="textarea"] {
  background:var(--bg); border:1px solid var(--border); border-radius:8px;}
.stApp [data-baseweb="input"]:focus-within, .stApp [data-baseweb="select"] > div:focus-within,
.stApp [data-baseweb="textarea"]:focus-within {border-color:var(--accent); box-shadow:0 0 0 3px var(--accent-bg);}
.stApp [data-baseweb="base-input"], .stApp [data-baseweb="input"] input, .stApp [data-baseweb="textarea"] textarea {background:var(--bg);}
.stApp label, .stApp [data-testid="stWidgetLabel"] p {font-weight:500; color:var(--text); font-size:.9rem;}

/* ---- tabs ---- */
.stApp [data-baseweb="tab-list"] {gap:4px; border-bottom:1px solid var(--border);}
.stApp [data-baseweb="tab"] {font-weight:500; color:var(--text2);}
.stApp [data-baseweb="tab"][aria-selected="true"] {color:var(--accent);}
.stApp [data-baseweb="tab-highlight"] {background:var(--accent);}

/* ---- metrics, bordered containers, alerts, expanders, tables ---- */
.stApp [data-testid="stMetric"] {background:var(--card); border:1px solid var(--border); border-radius:12px; padding:14px 16px;}
.stApp [data-testid="stMetricLabel"] p {color:var(--text2); font-weight:500;}
.stApp [data-testid="stVerticalBlockBorderWrapper"] {border-radius:12px;}
.stApp [data-testid="stAlert"] {border-radius:10px; border:1px solid transparent;}
.stApp [data-testid="stExpander"] {border:1px solid var(--border); border-radius:10px; background:var(--card);}
.stApp [data-testid="stForm"] {border:none; padding:0;}
.stApp [data-testid="stProgress"] > div > div > div {background:var(--accent);}
.stApp hr {border-color:var(--border);}

/* ---- Home dashboard ---- */
.st-key-home-hero {background:linear-gradient(135deg,var(--hero-from) 0%,var(--card) 75%); border:1px solid var(--border);
  border-radius:16px; padding:1.6rem 1.8rem; margin-bottom:1rem;}
.hero-label {font-size:.75rem; font-weight:600; letter-spacing:.08em; text-transform:uppercase; color:var(--accent);}
.hero-title {font-size:2.1rem; font-weight:800; letter-spacing:-.025em; line-height:1.15; margin:.2rem 0 .45rem; color:var(--text);}
.hero-sub {color:var(--text2); font-size:1rem; max-width:34rem; margin-bottom:.9rem;}
.stats {display:grid; grid-template-columns:repeat(4,1fr); gap:14px; margin:0 0 1rem;}
.stat {background:var(--card); border:1px solid var(--border); border-radius:14px; padding:1rem 1.1rem;}
.stat-top {display:flex; justify-content:space-between; align-items:center;}
.stat-label {color:var(--text2); font-size:.85rem; font-weight:500;}
.stat-ic {width:34px; height:34px; border-radius:10px; background:var(--accent-bg); display:flex; align-items:center; justify-content:center;}
.stat-value {font-size:2rem; font-weight:800; letter-spacing:-.025em; line-height:1.1; margin:.55rem 0 .15rem; color:var(--text);}
.stat-note {color:var(--text2); font-size:.82rem;}
.panel-title {font-size:1.05rem; font-weight:700; letter-spacing:-.01em; margin:0 0 .15rem; color:var(--text);}
.panel-sub {color:var(--text2); font-size:.85rem; margin:0 0 .5rem;}
.st-key-home-revision {background:var(--accent-bg); border-color:var(--accent-line) !important;}
.rev-big {font-size:2.4rem; font-weight:800; letter-spacing:-.03em; line-height:1.1; color:var(--text);}
.rev-big span {font-size:1rem; font-weight:600; color:var(--text2); margin-left:.45rem; letter-spacing:0;}
.rev-sub {color:var(--text2); font-size:.92rem; margin:.3rem 0 .8rem;}
.doc {display:flex; align-items:center; gap:12px; min-width:0;}
.doc-ic {flex:none; width:38px; height:38px; border-radius:10px; background:var(--accent-bg); display:flex; align-items:center; justify-content:center;}
.doc-meta {min-width:0; flex:1; line-height:1.3;}
.doc-meta b {display:block; font-size:.93rem; font-weight:600; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;}
.doc-meta span {font-size:.8rem; color:var(--text2);}
.pill {flex:none; padding:.1rem .55rem; border-radius:999px; font-size:.72rem; font-weight:600;}
.pill.ok {background:var(--ok-bg); color:var(--ok);} .pill.warn {background:var(--warn-bg); color:var(--warn);}
.empty {text-align:center; padding:1.2rem .5rem .6rem; color:var(--text2); font-size:.92rem;}
.empty b {display:block; color:var(--text); font-size:1rem; margin-bottom:.2rem;}
.heat {display:grid; grid-auto-flow:column; grid-template-columns:repeat(12,1fr); grid-template-rows:repeat(7,auto);
       gap:4px; margin-top:.7rem;}
.heat i {display:block; height:18px; border-radius:5px; background:var(--track);}
.heat i.l1, .heat-legend i.l1 {background:var(--heat1);} .heat i.l2, .heat-legend i.l2 {background:var(--heat2);}
.heat i.l3, .heat-legend i.l3 {background:var(--heat3);} .heat i.l4, .heat-legend i.l4 {background:var(--heat4);}
.heat-legend {display:flex; align-items:center; gap:4px; color:var(--text2); font-size:.78rem; margin-top:.7rem;}
.heat-legend i {width:14px; height:14px; border-radius:4px; background:var(--track); display:inline-block;}
.heat-legend em {font-style:normal; margin:0 .3rem;}
.level-pill {display:inline-block; padding:.1rem .6rem; border-radius:999px; font-size:.85rem; font-weight:600;}

/* ---- Upload Notes / My Documents / Document viewer (Phase 3) ---- */
.page-head {margin:0 0 1.1rem;}
.page-title {font-size:1.9rem; font-weight:800; margin:.2rem 0 .2rem; color:var(--text); line-height:1.2;}
.stApp .page-sub {color:var(--text2); margin:0; font-size:.98rem;}
.chips .pill {align-self:center;}
.drop-hint {color:var(--text2); font-size:.92rem; margin:0 0 .6rem;}
.drop-hint b {color:var(--text);}
.pill.info {background:var(--accent-bg); color:var(--accent);}
.pill.err {background:var(--err-bg); color:var(--err);}
.chips {display:flex; flex-wrap:wrap; gap:.45rem; margin:.7rem 0 0;}
.chip {display:inline-flex; align-items:center; gap:.4rem; padding:.22rem .7rem; border-radius:999px;
  background:var(--bg2); border:1px solid var(--border); color:var(--text3); font-size:.82rem; font-weight:500;}
.chip b {color:var(--text); font-weight:600;}
.steps {display:grid; grid-template-columns:repeat(3,1fr); gap:.8rem; margin:.2rem 0 1rem;}
.step {display:flex; gap:.6rem; align-items:flex-start; color:var(--text2); font-size:.88rem; line-height:1.4;}
.step b {color:var(--text); display:block; font-size:.92rem;}
.step i {flex:none; width:24px; height:24px; border-radius:50%; background:var(--accent-bg); color:var(--accent);
  font-style:normal; font-weight:700; font-size:.8rem; display:flex; align-items:center; justify-content:center;}
.st-key-upload-drop [data-testid="stFileUploaderDropzone"] {
  border:2px dashed var(--drop-line); background:var(--drop-bg); border-radius:14px; padding:2rem 1.2rem; transition:background .15s, border-color .15s;}
.st-key-upload-drop [data-testid="stFileUploaderDropzone"]:hover {background:var(--accent-bg); border-color:var(--accent);}
.st-key-upload-drop [data-testid="stFileUploaderDropzoneInstructions"] span {color:var(--text); font-weight:600;}
.st-key-upload-drop [data-testid="stFileUploaderDropzoneInstructions"] small {color:var(--text2);}
.filecard {display:flex; align-items:center; gap:.9rem; padding:.9rem 1rem; border:1px solid var(--border);
  border-radius:12px; background:var(--card); margin:.4rem 0 .6rem;}
.filecard .doc-ic {flex:none;}
.filecard .fc-meta {flex:1; min-width:0; line-height:1.3;}
.filecard .fc-meta b {display:block; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; color:var(--text);}
.filecard .fc-meta span {color:var(--text2); font-size:.85rem;}
.filecard.done {border-color:var(--ok-line); background:var(--ok-soft);}
.st-key-viewer-reading {border:1px solid var(--border); border-radius:12px; padding:.9rem 1rem; background:var(--card);}
.st-key-viewer-reading [data-testid="stCode"] pre {padding:.9rem 1rem; font-size:.88rem; line-height:1.65;}
.st-key-doc-list [data-testid="stVerticalBlockBorderWrapper"] {border-radius:12px;}

/* ---- Generate Quiz / Take Quiz (Phase 4) ---- */
.notice {display:flex; gap:.7rem; align-items:flex-start; padding:.8rem 1rem; border-radius:12px; margin:.5rem 0;
  border:1px solid var(--border); font-size:.93rem; line-height:1.45;}
.notice b {display:block; color:var(--text);} .notice span {color:var(--text3);}
.notice .notice-ic {flex:none; margin-top:1px; display:flex;}
.notice.success {background:var(--ok-soft); border-color:var(--ok-line);} .notice.warning {background:var(--warn-soft); border-color:var(--warn-line);}
.notice.info {background:var(--info-soft); border-color:var(--info-line);} .notice.error {background:var(--err-soft); border-color:var(--err-line);}
.meter {height:8px; border-radius:99px; background:var(--track); overflow:hidden; margin:.4rem 0 .3rem;}
.meter i {display:block; height:100%; background:var(--accent); border-radius:99px;}
.meter.high i {background:var(--lv-needs);} .meter.full i {background:var(--lv-weak);}
.meter-label {display:flex; justify-content:space-between; color:var(--text2); font-size:.85rem;}
.meter-label b {color:var(--text);}
.card-title {font-family:var(--font-head); font-weight:700; font-size:1.02rem; color:var(--text); margin:0 0 .1rem;}
.stApp .card-sub {color:var(--text2); font-size:.88rem; margin:0 0 .6rem;}
.quiz-head {display:flex; justify-content:space-between; align-items:flex-start; gap:1rem; flex-wrap:wrap;}
.quiz-head .qt {font-family:var(--font-head); font-weight:800; font-size:1.35rem; color:var(--text); line-height:1.25; word-break:break-word;}
.stApp .qcount {color:var(--accent); font-weight:700; font-size:.82rem; letter-spacing:.06em; text-transform:uppercase; margin:0 0 .2rem;}
.st-key-quiz-question {border:1px solid var(--border); border-radius:14px; padding:1.1rem 1.2rem; background:var(--card);}
.st-key-quiz-question h4 {font-size:1.12rem; line-height:1.45; margin:0 0 .6rem; font-weight:600;}
.st-key-quiz-question [data-testid="stRadio"] [role="radiogroup"] {gap:.5rem; width:100%;}
.st-key-quiz-question [data-testid="stRadioOption"] {
  display:flex; width:100%; border:1.5px solid var(--border); border-radius:12px; padding:.7rem .9rem;
  background:var(--card); cursor:pointer; transition:border-color .12s, background .12s; margin:0;}
.st-key-quiz-question [data-testid="stRadioOption"]:hover {border-color:var(--opt-hover-line); background:var(--drop-bg);}
.st-key-quiz-question [data-testid="stRadioOption"]:has(input:checked) {border-color:var(--accent); background:var(--accent-bg);}
[class*="st-key-optsdone-"], [data-testid="stLayoutWrapper"]:has(> [class*="st-key-optsdone-"]) {display:none;}
.opts {display:flex; flex-direction:column; gap:.5rem; margin:.2rem 0 .8rem;}
.opt {display:flex; gap:.7rem; align-items:center; border:1.5px solid var(--border); border-radius:12px;
  padding:.65rem .9rem; color:var(--text); font-size:.95rem;}
.opt .lbl {flex:none; width:26px; height:26px; border-radius:50%; background:var(--bg2); color:var(--text3); font-weight:700;
  font-size:.8rem; display:flex; align-items:center; justify-content:center;}
.opt .tx {flex:1; min-width:0;}
.opt .tag {flex:none; font-size:.72rem; font-weight:700; padding:.12rem .55rem; border-radius:999px; white-space:nowrap;}
.opt.correct {border-color:var(--ok-line2); background:var(--ok-opt);} .opt.correct .lbl {background:var(--ok-solid); color:#fff;}
.opt.correct .tag {background:var(--ok-tag); color:var(--okx);}
.opt.wrong {border-color:var(--err-line2); background:var(--err-soft);} .opt.wrong .lbl {background:var(--err-solid); color:#fff;}
.opt.wrong .tag {background:var(--err-tag); color:var(--err);}
.verdict {display:flex; align-items:center; gap:.5rem; font-weight:700; font-size:1rem; padding:.55rem .9rem;
  border-radius:10px; margin:.3rem 0 .7rem;}
.verdict.ok {background:var(--verdict-ok); color:var(--okx);} .verdict.bad {background:var(--verdict-bad); color:var(--err);}
.explain {background:var(--bg2); border-radius:12px; padding:.8rem 1rem; margin:.4rem 0 .8rem; color:var(--text3); font-size:.93rem; line-height:1.55;}
.explain b {display:block; color:var(--text); margin-bottom:.15rem;}
.answer-box {border:1.5px solid var(--ok-line2); background:var(--ok-opt); border-radius:12px; padding:.65rem .9rem; margin:.2rem 0 .6rem; font-size:.93rem;}
.answer-box b {display:block; font-size:.78rem; text-transform:uppercase; letter-spacing:.05em; color:var(--okx);}
.result {border:1px solid var(--border); border-radius:16px; padding:1.3rem 1.4rem; background:linear-gradient(135deg,var(--hero-from),var(--card)); margin:1rem 0 .6rem;}
.result .big {font-family:var(--font-head); font-weight:800; font-size:2.6rem; color:var(--text); line-height:1.1;}
.result .sub {color:var(--text2); margin:.2rem 0 .9rem;}
.result .rs {display:grid; grid-template-columns:repeat(3,1fr); gap:.7rem;}
.result .rs div {background:var(--card); border:1px solid var(--border); border-radius:12px; padding:.6rem .8rem; color:var(--text2); font-size:.82rem;}
.result .rs b {display:block; color:var(--text); font-family:var(--font-head); font-size:1.4rem;}
.chip.ok {background:var(--ok-bg); color:var(--ok); border-color:var(--ok-line);}

/* ---- Revision / Progress / Weak Topics (Phase 5) ---- */
.stats.n5 {grid-template-columns:repeat(5,1fr);}
.stats.n3 {grid-template-columns:repeat(3,1fr);}
.dot {width:9px; height:9px; border-radius:50%; display:inline-block; background:var(--lv-none); margin-right:.4rem;}
.dot.lv-weak, .lvpill.lv-weak i {background:var(--lv-weak);} .dot.lv-needs, .lvpill.lv-needs i {background:var(--lv-needs);}
.dot.lv-good, .lvpill.lv-good i {background:var(--lv-good);} .dot.lv-strong, .lvpill.lv-strong i {background:var(--lv-strong);}
.dot.lv-none, .lvpill.lv-none i {background:var(--lv-none);}
.lvpill {display:inline-flex; align-items:center; gap:.35rem; padding:.12rem .6rem; border-radius:999px; font-size:.76rem; font-weight:600;
  background:var(--bg2); color:var(--text3); white-space:nowrap; flex:none;}
.lvpill i {width:8px; height:8px; border-radius:50%; display:inline-block;}
.meter.lv-weak i {background:var(--lv-weak);} .meter.lv-needs i {background:var(--lv-needs);} .meter.lv-good i {background:var(--lv-good);}
.meter.lv-strong i {background:var(--lv-strong);} .meter.lv-none i {background:var(--lv-none);}
.tgrid {display:grid; grid-template-columns:repeat(2,1fr); gap:14px; margin:.2rem 0 1rem;}
.tcard {border:1px solid var(--border); border-radius:14px; padding:.9rem 1rem; background:var(--card);}
.tcard .tc-top {display:flex; justify-content:space-between; gap:.7rem; align-items:flex-start;}
.tcard .tc-top b {display:block; color:var(--text); font-size:.98rem; line-height:1.3; word-break:break-word;}
.tcard .tc-top span.sub {color:var(--text2); font-size:.82rem;}
.tcard .acc {display:flex; justify-content:space-between; align-items:baseline; margin-top:.7rem; color:var(--text2); font-size:.82rem;}
.tcard .acc b {font-family:var(--font-head); font-size:1.35rem; color:var(--text);}
.tcard .chips {margin-top:.5rem;}
.rec {display:flex; gap:.7rem; align-items:flex-start; padding:.7rem .9rem; border:1px solid var(--border); border-radius:12px; margin:.45rem 0;}
.rec .rn {flex:none; width:24px; height:24px; border-radius:50%; background:var(--accent-bg); color:var(--accent); font-weight:700;
  font-size:.8rem; display:flex; align-items:center; justify-content:center;}
.rec b {display:block; color:var(--text); font-weight:600; font-size:.93rem; line-height:1.4;}
.rec span.sub {color:var(--text2); font-size:.82rem;}
.big-pct {font-family:var(--font-head); font-weight:800; font-size:2.2rem; color:var(--text); line-height:1.1;}
.big-pct small {font-size:.9rem; font-weight:500; color:var(--text2); margin-left:.4rem; font-family:var(--font-body);}
@media (max-width:640px) {
  .stats.n5, .stats.n3 {grid-template-columns:repeat(2,1fr); gap:10px;}
  .tgrid {grid-template-columns:1fr;}
  .big-pct {font-size:1.8rem;}
}
@media (max-width:640px) {
  .st-key-quiz-question {padding:.9rem .9rem;}
  .result .big {font-size:2.1rem;} .result .rs b {font-size:1.2rem;}
  .quiz-head .qt {font-size:1.15rem;}
}
@media (max-width:640px) {
  .page-title {font-size:1.5rem;}
  .steps {grid-template-columns:1fr; gap:.5rem;}
  .filecard {flex-wrap:wrap;}
  .st-key-upload-drop [data-testid="stFileUploaderDropzone"] {padding:1.4rem .8rem;}
}

/* ---- Admin pages and tables (Phase 6) ---- */
.tbl-wrap {border:1px solid var(--border); border-radius:12px; overflow-x:auto; background:var(--card); margin:.3rem 0 1rem;}
.tbl {width:100%; border-collapse:collapse; font-size:.88rem;}
.tbl th {text-align:left; font-weight:600; color:var(--text2); background:var(--bg2); padding:.55rem .8rem; white-space:nowrap;
  border-bottom:1px solid var(--border); font-size:.8rem;}
.tbl td {padding:.55rem .8rem; color:var(--text); border-bottom:1px solid var(--border); vertical-align:top;}
.tbl tr:last-child td {border-bottom:none;}
.tbl tbody tr:hover td {background:var(--bg2);}
.stApp .tbl, .stApp .tbl th, .stApp .tbl td {border-left:0 !important; border-right:0 !important; border-top:0 !important;}
.stApp .tbl {border:0 !important; margin:0;}
.stApp .tbl th {border-bottom:1px solid var(--border) !important;} .stApp .tbl td {border-bottom:1px solid var(--border) !important;}
.stApp .tbl tr:last-child td {border-bottom:0 !important;}
.tbl .num {text-align:right; font-variant-numeric:tabular-nums; white-space:nowrap;}
.vrow {display:grid; grid-template-columns:11rem 1fr auto; gap:.8rem; align-items:center; margin:.55rem 0;}
.vrow .meter {margin:0;} .vrow .vnum {color:var(--text); font-weight:700; font-variant-numeric:tabular-nums; white-space:nowrap;}
.vrow .vnum span {color:var(--text2); font-weight:500; font-size:.82rem; margin-left:.3rem;}
.meter.ok i {background:var(--lv-strong);} .meter.err i {background:var(--lv-weak);} .meter.warn i {background:var(--lv-needs);}
.pq {border:1px solid var(--border); border-radius:12px; padding:.75rem .95rem; margin:.5rem 0; background:var(--card);}
.pq .pq-top {display:flex; flex-wrap:wrap; gap:.5rem; align-items:center; margin-bottom:.35rem;}
.pq .pq-top .sub {color:var(--text2); font-size:.8rem; min-width:0; overflow-wrap:anywhere;}
.pq .pq-q {color:var(--text); font-size:.93rem; line-height:1.45; word-break:break-word;}
.pq .pq-why {margin-top:.4rem; color:var(--text2); font-size:.84rem; word-break:break-word;}
.pq .pq-why b {color:var(--text); font-weight:600;}
.limit {margin:.2rem 0 1rem;}
.limit .lt {display:flex; justify-content:space-between; align-items:center; gap:.6rem; flex-wrap:wrap;}
.limit .lt b {color:var(--text); font-weight:600; font-size:.95rem;}
.limit .ld {color:var(--text2); font-size:.83rem; margin-top:.15rem;}
.limit .meter {height:10px;}
@media (max-width:640px) {
  .vrow {grid-template-columns:1fr auto; gap:.3rem .6rem;} .vrow .meter {grid-column:1 / -1; order:3;}
}

/* ---- sidebar ---- */
[data-testid="stSidebar"] {background:var(--bg); border-right:1px solid var(--border);}
[data-testid="stSidebar"] [data-testid="stSidebarHeader"] {display:none;}
[data-testid="stSidebar"] .block-container, [data-testid="stSidebarUserContent"] {padding-top:1.1rem;}
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p {
  font-size:.7rem; font-weight:600; letter-spacing:.08em; text-transform:uppercase; color:var(--text2);
  margin:.9rem 0 .15rem .35rem;}
[data-testid="stSidebar"] .stButton button {
  justify-content:flex-start; text-align:left; gap:.6rem; padding:.45rem .7rem; min-height:2.3rem;
  background:transparent; border:1px solid transparent; box-shadow:none; color:var(--text3); font-weight:500; border-radius:8px;}
[data-testid="stSidebar"] .stButton button:hover {background:var(--bg2); border-color:transparent; color:var(--text);}
[data-testid="stSidebar"] .stButton button > div, [data-testid="stSidebar"] .stButton button > div > span {
  justify-content:flex-start; width:100%; gap:.6rem;}
[data-testid="stSidebar"] .stButton button > div > span > span:first-child {flex:none; width:auto;}
[data-testid="stSidebar"] .stButton button p {font-size:.92rem; margin:0; color:inherit;}
[data-testid="stSidebar"] .stButton button span[data-testid="stIconMaterial"] {font-size:1.25rem; color:var(--text2);}
[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-primary"] {
  background:var(--accent-bg); color:var(--accent); font-weight:600; border-color:transparent;
  box-shadow:inset 3px 0 0 var(--accent);}
[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-primary"] span[data-testid="stIconMaterial"],
[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-primary"] p,
[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-primary"] span {color:var(--accent);}
[data-testid="stSidebar"] hr {margin:.8rem 0;}
[data-testid="stSidebar"] .brand {margin:.1rem 0 .5rem .2rem;}
[data-testid="stSidebar"] [data-testid="stAlert"] {padding:.6rem .8rem;}
.userchip {display:flex; align-items:center; gap:10px; padding:.2rem .35rem;}
.userchip .avatar {width:32px; height:32px; border-radius:50%; background:var(--accent-bg); color:var(--accent);
  display:flex; align-items:center; justify-content:center; font-weight:700; font-size:.85rem; flex:none;}
.userchip .who {line-height:1.25; min-width:0;}
.userchip .who b {display:block; font-size:.88rem; color:var(--text); overflow:hidden; text-overflow:ellipsis; white-space:nowrap;}
.userchip .who span {font-size:.78rem; color:var(--text2);}
.rolepill {display:inline-block; margin-left:6px; padding:0 .45rem; border-radius:999px; background:var(--accent-bg);
  color:var(--accent); font-size:.7rem; font-weight:600;}

/* ---- login page ---- */
.auth-spacer {height:7vh;}
.auth-headline {font-family:var(--font-head); font-size:2.1rem; font-weight:800; letter-spacing:-.025em; line-height:1.15;
  color:var(--text); margin:2rem 0 .8rem;}
.auth-headline span {color:var(--accent);}
.auth-sub {color:var(--text2); font-size:1.02rem; line-height:1.55; max-width:30rem; margin-bottom:1.4rem;}
.auth-points {list-style:none; padding:0; margin:0;}
.auth-points li {display:flex; gap:.7rem; align-items:flex-start; margin:0 0 .85rem; color:var(--text); font-size:.95rem;}
.auth-points li::before {content:""; flex:none; width:20px; height:20px; border-radius:6px; margin-top:1px;
  background:var(--accent-bg) url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 20 20'><path d='M5.5 10.5l3 3 6-6.5' fill='none' stroke='%234263EB' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/></svg>") center/20px no-repeat;}
.auth-points b {font-weight:600;}
.auth-points span {color:var(--text2);}
.auth-card-title {font-family:var(--font-head); font-size:1.3rem; font-weight:700; letter-spacing:-.015em; margin:0 0 .2rem;}
.auth-card-sub {color:var(--text2); font-size:.9rem; margin:0 0 .6rem;}

/* ---- phones ---- */
@media (max-width: 640px) {
  .block-container {padding-top:1.2rem;}
  .st-key-home-hero {padding:1.2rem 1.2rem;}
  .hero-title {font-size:1.6rem;}
  .stats {grid-template-columns:repeat(2,1fr); gap:10px;}
  .stat {padding:.8rem .9rem;} .stat-value {font-size:1.6rem;}
  .rev-big {font-size:2rem;}
  .st-key-home-actions [data-testid="stHorizontalBlock"] {flex-wrap:nowrap; gap:.5rem;}
  .st-key-home-actions [data-testid="stColumn"] {min-width:0 !important; flex:1 1 0 !important; width:auto !important;}
  .auth-spacer {height:1vh;}
  .auth-headline {font-size:1.55rem; margin-top:1.2rem;}
  .auth-points {display:none;}
  .stApp h1 {font-size:1.45rem;}
}

/* ---- Light / Dark switch ---- */
[class*="theme-toggle"] {margin:.1rem 0 .4rem;}
[class*="theme-toggle"] [data-testid="stHorizontalBlock"] {gap:.4rem;}
[class*="theme-toggle"] .stButton button {justify-content:center;}
[data-testid="stSidebar"] [class*="theme-toggle"] .stButton button {
  justify-content:center; background:var(--bg2); border:1px solid var(--border); box-shadow:none; padding:.35rem .4rem;}
[data-testid="stSidebar"] [class*="theme-toggle"] .stButton button > div, [data-testid="stSidebar"] [class*="theme-toggle"] .stButton button > div > span
  {justify-content:center; width:auto; gap:.35rem;}
[data-testid="stSidebar"] [class*="theme-toggle"] .stButton button[data-testid="stBaseButton-primary"] {
  background:var(--accent); border-color:var(--accent); box-shadow:none;}
[data-testid="stSidebar"] [class*="theme-toggle"] .stButton button[data-testid="stBaseButton-primary"] p,
[data-testid="stSidebar"] [class*="theme-toggle"] .stButton button[data-testid="stBaseButton-primary"] span,
[data-testid="stSidebar"] [class*="theme-toggle"] .stButton button[data-testid="stBaseButton-primary"] span[data-testid="stIconMaterial"] {color:var(--on-accent);}
[data-testid="stSidebar"] [class*="theme-toggle"] [data-testid="stElementContainer"]:has([data-testid="stHtml"]) {display:none;}
.st-key-auththeme-toggle {max-width:16rem; margin-left:auto;}
</style>
"""

DARK_STYLE = """
<style>
/* ---- DARK: the same design with the Dark palette ---- */
:root {
  color-scheme:dark;
  --bg:#171923; --bg2:#222635; --text:#F4F5F8; --text2:#AAB1C2;
  --accent:#8BA6FF; --accent-hover:#A3B8FF; --accent-bg:#262D4D; --border:#3A4152;
  --ok:#7FD39A; --ok-bg:#1D3A2A; --warn:#F2C879; --warn-bg:#3A3220; --err:#FF9C94; --err-bg:#3F2327;
  --card:#292F40; --on-accent:#171923; --text3:#D0D5E2; --border-strong:#4A5268; --accent-line:#3A4670; --track:#394057;
  --heat1:#2D3A6B; --heat2:#4A5FB5; --heat3:#6B86F0; --heat4:#A9BCFF;
  --drop-bg:#20253A; --drop-line:#4A5A9A; --opt-hover-line:#5C6FB8; --hero-from:#262D4D;
  --okx:#7FD39A; --ok-soft:#1B2B24; --ok-line:#2F5B40; --ok-opt:#1D3328; --ok-line2:#3F8F5C; --ok-tag:#214632; --ok-solid:#2F9E44;
  --warn-soft:#2C2718; --warn-line:#5C4A1E; --info-soft:#1F2640; --info-line:#34407A;
  --err-soft:#2D1D20; --err-line:#6A2F34; --err-line2:#8C4046; --err-tag:#4A2428; --err-solid:#D92D20;
  --verdict-ok:#1D3A2A; --verdict-bad:#3F2327; --shadow:rgba(0,0,0,.25);
  --lv-weak:#FF6B6B; --lv-needs:#FFA94D; --lv-good:#8BA6FF; --lv-strong:#69DB7C; --lv-none:#868E96;
}
.stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stHeader"], [data-testid="stBottom"] > div
  {background:var(--bg) !important; color:var(--text);}
[data-testid="stSidebar"], [data-testid="stSidebar"] > div, [data-testid="stSidebarContent"] {background:var(--bg) !important;}
.stApp [data-testid="stMarkdownContainer"], .stApp [data-testid="stMarkdownContainer"] p, .stApp [data-testid="stText"],
.stApp [data-testid="stWidgetLabel"], .stApp [data-testid="stWidgetLabel"] p, .stApp label, .stApp label p,
.stApp [data-testid="stRadio"] p, .stApp [data-testid="stCheckbox"] p, .stApp [data-testid="stMetricValue"],
.stApp [data-testid="stSelectbox"] p {color:var(--text);}
.stApp [data-testid="stCaptionContainer"], .stApp [data-testid="stCaptionContainer"] p, .stApp small,
.stApp [data-testid="stMetricLabel"] p {color:var(--text2);}
.stApp a {color:var(--accent);}
.stApp hr {border-color:var(--border);}
/* containers and cards */
.stApp [data-testid="stVerticalBlock"] {border-color:var(--border);}
/* Bordered containers read as the same cards as the HTML tiles; tiles inside them sit one step darker. */
.stApp [data-testid="stMain"] :is([data-testid="stLayoutWrapper"] > [data-testid="stVerticalBlock"]:not([class*="st-key-"]), .st-key-home-actions, .st-key-home-docs, .st-key-home-activity, .st-key-gen-notes, .st-key-gen-options, .st-key-gen-usage, .st-key-quality-review) {background:var(--card);}
.stApp [data-testid="stMain"] :is([data-testid="stLayoutWrapper"] > [data-testid="stVerticalBlock"]:not([class*="st-key-"]), .st-key-home-actions, .st-key-home-docs, .st-key-home-activity, .st-key-gen-notes, .st-key-gen-options, .st-key-gen-usage, .st-key-quality-review) :is(.stat, .tbl-wrap, .pq, .tcard, .opt:not(.correct):not(.wrong), .rec, .chip) {background:var(--bg2);}

.st-key-home-revision {background:var(--accent-bg) !important;}
.st-key-home-hero, .st-key-quiz-question, .st-key-viewer-reading {background:var(--card);}
.st-key-home-hero {background:linear-gradient(135deg,var(--hero-from) 0%,var(--card) 75%);}
.stApp [data-testid="stExpander"], .stApp [data-testid="stExpander"] details {background:var(--card); border-color:var(--border);}
.stApp [data-testid="stExpander"] summary, .stApp [data-testid="stExpander"] summary p, .stApp [data-testid="stExpander"] summary span {color:var(--text); background:transparent !important;}
.stApp [data-testid="stExpander"] summary:hover {background:var(--bg2) !important;}
.stApp [data-testid="stExpander"] summary svg {fill:var(--text2); color:var(--text2);}
.stApp [data-testid="stMetric"] {background:var(--card);}
/* buttons */
.stApp [data-testid="stBaseButton-secondary"], .stApp [data-testid="stBaseButton-secondaryFormSubmit"] {background:var(--card); color:var(--text); border-color:var(--border);}
.stApp [data-testid="stBaseButton-secondary"]:hover, .stApp [data-testid="stBaseButton-secondaryFormSubmit"]:hover {background:var(--bg2); border-color:var(--border-strong);}
.stApp [data-testid="stBaseButton-secondary"] p, .stApp [data-testid="stBaseButton-secondary"] span {color:inherit;}
.stApp [data-testid="stBaseButton-primary"] {box-shadow:none;}
.stApp [data-testid="stBaseButton-primary"] [data-testid="stMarkdownContainer"] p, .stApp [data-testid="stBaseButton-primaryFormSubmit"] [data-testid="stMarkdownContainer"] p,
.stApp [data-testid="stBaseButton-primary"] span, .stApp [data-testid="stBaseButton-primaryFormSubmit"] span {color:var(--on-accent);}
.stApp [data-testid="stBaseButton-secondary"] [data-testid="stMarkdownContainer"] p {color:var(--text);}
[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-primary"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-primary"] span {color:var(--accent);}
[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-secondary"] [data-testid="stMarkdownContainer"] p {color:var(--text3);}
[data-testid="stSidebar"] [class*="theme-toggle"] .stButton button[data-testid="stBaseButton-primary"] [data-testid="stMarkdownContainer"] p,
[data-testid="stSidebar"] [class*="theme-toggle"] .stButton button[data-testid="stBaseButton-primary"] span {color:var(--on-accent);}
.stApp [data-testid="stBaseButton-tertiary"], .stApp [data-testid="stBaseButton-tertiary"] p {color:var(--accent);}
.stApp button:disabled, .stApp [data-testid^="stBaseButton"]:disabled {opacity:.45;}
[data-testid="stSidebar"] .stButton button {color:var(--text3);}
[data-testid="stSidebar"] .stButton button:hover {background:var(--bg2); color:var(--text);}
[data-testid="stSidebar"] .stButton button[data-testid="stBaseButton-primary"] {background:var(--accent-bg); box-shadow:inset 3px 0 0 var(--accent);}
/* inputs */
.stApp [data-baseweb="input"], .stApp [data-baseweb="select"] > div, .stApp [data-baseweb="textarea"],
.stApp [data-baseweb="base-input"], .stApp [data-baseweb="input"] input, .stApp [data-baseweb="textarea"] textarea,
.stApp [data-testid$="RootElement"], .stApp [data-testid="stNumberInputContainer"]
  {background:var(--bg2) !important; color:var(--text) !important; border-color:var(--border);}
.stApp [data-baseweb="input"] input::placeholder, .stApp textarea::placeholder {color:var(--text2) !important; opacity:1;}
.stApp [data-baseweb="select"] svg, .stApp [data-testid="stSelectbox"] svg {fill:var(--text2); color:var(--text2);}
.stApp [data-baseweb="select"] input, .stApp [data-baseweb="select"] div[value], .stApp [data-baseweb="select"] span {color:var(--text);}
.stApp [data-testid="stTextInput"] button svg, .stApp [data-testid="stNumberInput"] button svg {fill:var(--text2);}
.stApp [data-testid="stNumberInput"] button {background:var(--bg2); color:var(--text);}
.stApp [data-baseweb="select"], .stApp [data-baseweb="select"] > div, .stApp [data-baseweb="select"] > div > div {background:var(--bg2) !important; color:var(--text);}
.stApp [data-testid="stCheckbox"] label > span:first-child {background:var(--bg2) !important; border-color:var(--border-strong) !important;}
.stApp [data-testid="stCheckbox"] label:has(input:checked) > span:first-child {background:var(--accent) !important; border-color:var(--accent) !important;}
.stApp [data-testid="stPopover"] button, .stApp [data-testid="stPopoverButton"] {background:var(--card) !important; color:var(--text) !important; border:1px solid var(--border) !important;}
.stApp [data-testid="stPopover"] button p, .stApp [data-testid="stPopover"] button span, .stApp [data-testid="stPopover"] button svg {color:var(--text) !important; fill:var(--text);}
.stApp [data-testid="stMarkdownContainer"] p.page-sub, .stApp [data-testid="stMarkdownContainer"] p.card-sub {color:var(--text2);}
.stApp [data-testid="stMarkdownContainer"] p.qcount {color:var(--accent);}
html, body {background:var(--bg) !important;}
.stApp [data-testid="stSelectbox"] [role="group"], .stApp [data-testid="stMultiSelect"] [role="group"] {background:var(--bg2) !important; border-color:var(--border); color:var(--text);}
.stApp [data-testid="stSelectbox"] [role="group"] *, .stApp [data-testid="stSelectbox"] input {color:var(--text); background-color:transparent;}
[data-testid="stSelectboxVirtualDropdown"], [data-testid="stSelectboxVirtualDropdown"] [role="listbox"] {background:var(--card) !important; color:var(--text);}
[data-testid="stSelectboxVirtualDropdown"] [role="option"] {background:transparent; color:var(--text);}
[data-testid="stSelectboxVirtualDropdown"] [role="option"]:hover, [data-testid="stSelectboxVirtualDropdown"] [role="option"][aria-selected="true"] {background:var(--bg2) !important;}
[data-testid="stPopoverBody"] button {background:var(--bg2) !important; color:var(--text) !important; border:1px solid var(--border) !important;}
[data-testid="stPopoverBody"] button p, [data-testid="stPopoverBody"] button span {color:var(--text) !important;}
/* dropdown / popover menus (rendered outside .stApp) */
[data-baseweb="popover"], [data-baseweb="popover"] > div, [data-baseweb="menu"], ul[role="listbox"], [data-baseweb="popover"] [role="listbox"]
  {background:var(--card) !important; color:var(--text) !important; border-color:var(--border);}
[data-baseweb="popover"] li, [data-baseweb="menu"] li, li[role="option"] {background:var(--card) !important; color:var(--text) !important;}
[data-baseweb="popover"] li:hover, li[role="option"]:hover, li[role="option"][aria-selected="true"] {background:var(--bg2) !important;}
[data-testid="stPopoverBody"], [data-testid="stPopoverBody"] > div {background:var(--card) !important; color:var(--text);}
[data-testid="stPopoverBody"] {border:1px solid var(--border);}
[data-testid="stTooltipContent"], [data-baseweb="tooltip"] div {background:var(--card); color:var(--text);}
/* radio, checkbox, slider */
.stApp [data-baseweb="radio"] > div:first-child, .stApp [data-baseweb="checkbox"] > span:first-child {background:var(--bg2); border-color:var(--border-strong);}
.stApp [data-baseweb="checkbox"] [role="checkbox"][aria-checked="true"], .stApp [data-baseweb="radio"] [aria-checked="true"] > div:first-child
  {background:var(--accent) !important; border-color:var(--accent) !important;}
.stApp [data-testid="stSlider"] [data-testid="stSliderTickBarMin"], .stApp [data-testid="stSlider"] [data-testid="stSliderTickBarMax"],
.stApp [data-testid="stSlider"] [data-testid="stSliderThumbValue"] {color:var(--text2);}
.stApp [data-testid="stSlider"] [data-baseweb="slider"] > div > div:first-child {background:var(--track) !important;}
/* tabs */
.stApp [data-baseweb="tab"] {color:var(--text2); background:transparent;}
.stApp [data-baseweb="tab"][aria-selected="true"] {color:var(--accent);}
.stApp [data-baseweb="tab-border"] {background:var(--border);}
/* alerts */
.stApp [data-testid="stAlert"] {border-color:var(--border);}
.stApp [data-testid="stAlert"] p, .stApp [data-testid="stAlert"] div {color:var(--text);}
.stApp [data-testid="stAlertContainer"] {background:transparent !important;}
.stApp [data-testid="stAlert"]:has([data-testid="stAlertContentInfo"]) {background:var(--info-soft); border-color:var(--info-line);}
.stApp [data-testid="stAlert"]:has([data-testid="stAlertContentSuccess"]) {background:var(--ok-soft); border-color:var(--ok-line);}
.stApp [data-testid="stAlert"]:has([data-testid="stAlertContentWarning"]) {background:var(--warn-soft); border-color:var(--warn-line);}
.stApp [data-testid="stAlert"]:has([data-testid="stAlertContentError"]) {background:var(--err-soft); border-color:var(--err-line);}
/* progress, status, file uploader, tables, code */
.stApp [data-testid="stProgress"] [role="progressbar"] {background:var(--track) !important;}
.stApp [data-testid="stProgress"] [role="progressbar"] > div {background:var(--accent) !important;}
.stApp [data-testid="stStatus"], .stApp [data-testid="stStatusWidget"], .stApp [data-testid="stStatus"] details {background:var(--card) !important; border-color:var(--border) !important; color:var(--text);}
.stApp [data-testid="stStatus"] details > div, .stApp [data-testid="stStatus"] hr {border-color:var(--border) !important;}
.stApp [data-testid="stStatus"] summary, .stApp [data-testid="stStatus"] summary * {background:transparent !important; color:var(--text) !important;}
.stApp [data-testid="stFileUploaderDropzone"] {background:var(--drop-bg); border-color:var(--drop-line); color:var(--text);}
.stApp [data-testid="stFileUploaderDropzone"] small, .stApp [data-testid="stFileUploaderDropzone"] span {color:var(--text2);}
.stApp [data-testid="stFileUploaderFile"], .stApp [data-testid="stFileUploaderFileName"] {color:var(--text);}
.stApp [data-testid="stCode"], .stApp [data-testid="stCode"] pre, .stApp [data-testid="stCode"] code, .stApp pre, .stApp code
  {background:var(--bg2) !important; color:var(--text) !important;}
.stApp [data-testid="stCode"] span {color:var(--text) !important;}
.stApp [data-testid="stDataFrame"], .stApp [data-testid="stDataFrame"] > div {border-color:var(--border);}
.stApp [data-testid="stDataFrame"] canvas, .stApp [data-testid="stDataFrame"] iframe {filter:invert(.88) hue-rotate(180deg);}
.stApp [data-testid="stTable"] table, .stApp [data-testid="stTable"] th, .stApp [data-testid="stTable"] td {background:var(--card); color:var(--text); border-color:var(--border);}
/* charts */
.stApp .vega-embed, .stApp [data-testid="stVegaLiteChart"], .stApp [data-testid="stArrowVegaLiteChart"] {background:transparent;}
#vg-tooltip-element {background:var(--card) !important; color:var(--text) !important; border:1px solid var(--border) !important; box-shadow:0 4px 14px rgba(0,0,0,.45) !important;}
#vg-tooltip-element td.key {color:var(--text2) !important;} #vg-tooltip-element td.value {color:var(--text) !important;}
/* scrollbars */
.stApp *::-webkit-scrollbar-thumb {background:#3A4152; border-radius:8px;}
/* Light / Dark switch is on every page */
[data-testid="stSidebar"] .st-key-theme-toggle button[data-testid="stBaseButton-primary"] {background:var(--accent); box-shadow:none;}
</style>
"""


def activity_heatmap(daily):
    """HTML grid of the last days: one square per day, brighter = more answers."""
    top = max([d["correct"] + d["incorrect"] for d in daily] + [1])
    cells = []
    for d in daily:
        n = d["correct"] + d["incorrect"]
        level = 0 if n == 0 else min(4, 1 + int(3 * (n - 1) / max(top - 1, 1)) + (1 if top == 1 else 0))
        cells.append(f'<i class="l{level}" title="{d["day"]}: {n} answer(s)"></i>')
    return '<div class="heat">' + "".join(cells) + "</div>"


ICONS = {"ok": "✅", "warning": "⚠️", "unreadable": "❌"}
LEVEL_ICONS = {"Weak": "🔴", "Needs Improvement": "🟠", "Good": "🟡", "Strong": "🟢",
               "Insufficient data": "⚪"}


def go_to(view, document_id=None):
    st.session_state.view = view
    st.session_state.document_id = document_id


def plain(text):
    """Stop characters in a filename from being treated as formatting."""
    return "".join("\\" + c if c in "\\`*_[]<>#$~:|" else c for c in text)


def show_numbered(numbered):
    """Show text with line numbers in a box."""
    if numbered:
        st.code("\n".join(f"{n:>4} | {text}" for n, text in numbered),
                language=None, wrap_lines=True)
    else:
        st.info("No text on this page.")

def show_source(source, style="classic"):
    """Show the cited lines. They are read from the database, not from the AI."""
    document = database.get_document(source["document_id"])
    lines = quiz_database.source_lines_from_database(source)
    span = (f"Line {source['line_start']}" if source["line_start"] == source["line_end"]
            else f"Lines {source['line_start']}–{source['line_end']}")
    with st.container(border=True):
        if style == "clean":
            st.markdown(f'<div class="doc"><span class="doc-ic">{icon_html("document")}</span><div class="doc-meta">'
                        f'<b>{esc(document["filename"])}</b><span>Document ID {source["document_id"]} · '
                        f'Page {source["page_number"]}, {span}</span></div></div>', unsafe_allow_html=True)
        else:
            st.markdown(f"**📄 {plain(document['filename'])}**  \nDocument ID {source['document_id']} · "
                        f"Page {source['page_number']}, {span}")
        if lines:
            show_numbered(lines)
            st.markdown("**Original note**")
            st.markdown("> " + plain(" ".join(text for _, text in lines)))
        else:
            st.error("These lines are no longer in the database.")


def toggle_source(key):
    shown = st.session_state.setdefault("shown_sources", set())
    shown.symmetric_difference_update({key})

CONFIDENCE_CHOICES = [("difficult", "😰 Difficult", "I guessed or struggled"),
                      ("hesitant", "🤔 Some hesitation", "I got there, but wasn't sure"),
                      ("confident", "😎 Confident", "I knew it")]


def schedule_text(schedule):
    return (f"📅 Next review in **{srs.describe_interval(schedule['interval_minutes'])}** "
            f"({schedule['next_review'][:16]})")


def question_widget(q, context, user_id, source_open=False, style="classic"):
    """Shows one question for the logged-in student and handles the whole answer flow:
    answer -> feedback -> explanation -> source -> confidence -> next review date.
    Used by BOTH the quiz page and the revision page. Returns the saved state (or None)."""
    key = f"{context}-{q['id']}"
    states = st.session_state.setdefault("attempt_states", {})
    state = states.get(key)
    clean = style == "clean"                  # only the Take Quiz page asks for the clean look
    st.markdown(f"#### {plain(q['question_text'])}")

    if q["question_type"] == "short_answer":
        choice = st.text_area("Your answer", key=f"ans-{key}", disabled=state is not None)
    else:
        # in the clean style the finished question is shown as a marked list, so the radio is hidden
        holder = st.container(key=(f"optsdone-{key}" if clean and state is not None else f"opts-{key}"))
        with holder:
            choice = st.radio("Choose one", [o["label"] for o in q["options"]], index=None,
                              key=f"ans-{key}", disabled=state is not None,
                              format_func=lambda label: f"{label}. " + plain(
                                  next(o["text"] for o in q["options"] if o["label"] == label)),
                              label_visibility="collapsed")

    if state is None:
        started = st.session_state.setdefault("shown_at", {}).setdefault(key, time.time())
        if st.button("Submit Answer", key=f"submit-{key}", type="primary",
                     icon=":material/check:" if clean else None,
                     disabled=not (choice and choice.strip())):
            if q["question_type"] == "short_answer":
                right = quiz_generator.short_answer_looks_right(choice, q["correct_answer"])
            else:
                right = choice == q["correct_label"]
            attempt_id, schedule = study_database.submit_answer(
                user_id, q["id"], choice, right, time.time() - started,
                context="revision" if context.startswith("rev") else "quiz")
            states[key] = {"attempt_id": attempt_id, "right": right, "schedule": schedule}
            st.rerun()
    elif clean:
        _clean_feedback(q, key, state, choice, user_id, source_open)
    else:
        if state["right"]:
            st.success("✅ Correct!")
        else:
            st.error("❌ Incorrect")
        correct_text = (q["correct_answer"] if q["question_type"] == "short_answer"
                        else f"{q['correct_label']}. {q['correct_answer']}")
        if q["question_type"] == "short_answer":
            st.caption("Short answers are checked by matching key words. Compare with the model answer.")
        st.markdown(f"**Correct answer:** {plain(correct_text)}")
        st.markdown(f"**Explanation:** {plain(q['explanation'])}")

        shown = source_open or key in st.session_state.get("shown_sources", set())
        if not source_open:
            st.button("🙈 Hide Source" if shown else "📍 Show Source", key=f"src-{key}",
                      on_click=toggle_source, args=(key,))
        if shown and q["source"]:
            show_source(q["source"])

        if state["schedule"] is None:  # correct answer: ask how it felt, then schedule
            st.markdown("**How confident were you?**")
            for column, (level, label, hint) in zip(st.columns(3), CONFIDENCE_CHOICES):
                if column.button(label, key=f"conf-{level}-{key}", help=hint, width="stretch"):
                    state["schedule"] = study_database.apply_review(user_id, state["attempt_id"], level)
                    st.rerun()
        else:
            st.info(schedule_text(state["schedule"]))

    with st.expander("Report a problem with this question" if clean else "🚩 Report a problem with this question",
                     icon=":material/flag:" if clean else None):
        kind = st.radio("What is wrong?", ["incorrect", "bad_source", "other"], key=f"kind-{key}",
                        format_func={"incorrect": "The question or answer is incorrect",
                                     "bad_source": "The page/line reference is wrong",
                                     "other": "Something else"}.get)
        comment = st.text_input("Details (optional)", key=f"comment-{key}", max_chars=300)
        if st.button("Send report", key=f"report-{key}"):
            quiz_database.add_feedback(q["id"], kind, comment)
            st.toast("Thanks! Your report was saved.")
    return states.get(key)


def _clean_feedback(q, key, state, choice, user_id, source_open):
    """The answered state of a question in the clean style (no emojis, marked answer list)."""
    if state["right"]:
        st.markdown(f'<div class="verdict ok">{icon_html("check", "#1F6E31", 20)} Correct</div>',
                    unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="verdict bad">{icon_html("error", "#B42318", 20)} Incorrect</div>',
                    unsafe_allow_html=True)
    if q["question_type"] == "short_answer":
        st.caption("Short answers are checked by matching key words. Compare with the model answer.")
        st.markdown(f'<div class="answer-box"><b>Model answer</b>{esc(q["correct_answer"])}</div>',
                    unsafe_allow_html=True)
    else:
        rows = []
        for option in q["options"]:
            label = option["label"]
            css, tag = "opt", ""
            if label == q["correct_label"]:
                css += " correct"
                tag = '<span class="tag">Correct answer</span>'
            elif label == choice:
                css += " wrong"
                tag = '<span class="tag">Your answer</span>'
            if label == q["correct_label"] and label == choice:
                tag = '<span class="tag">Your answer - correct</span>'
            rows.append(f'<div class="{css}"><span class="lbl">{esc(label)}</span>'
                        f'<span class="tx">{esc(option["text"])}</span>{tag}</div>')
        st.markdown('<div class="opts">' + "".join(rows) + "</div>", unsafe_allow_html=True)
    st.markdown(f'<div class="explain"><b>Explanation</b>{esc(q["explanation"])}</div>', unsafe_allow_html=True)

    shown = source_open or key in st.session_state.get("shown_sources", set())
    if not source_open:
        st.button("Hide source" if shown else "Show source", key=f"src-{key}",
                  icon=":material/visibility_off:" if shown else ":material/visibility:",
                  on_click=toggle_source, args=(key,))
    if shown and q["source"]:
        show_source(q["source"], style="clean")

    if state["schedule"] is None:  # correct answer: ask how it felt, then schedule
        st.markdown("**How confident were you?**")
        icons = {"difficult": "sentiment_dissatisfied", "hesitant": "sentiment_neutral",
                 "confident": "sentiment_satisfied"}
        plain_labels = {"difficult": "Difficult", "hesitant": "Some hesitation", "confident": "Confident"}
        for column, (level, label, hint) in zip(st.columns(3), CONFIDENCE_CHOICES):
            if column.button(plain_labels[level], key=f"conf-{level}-{key}", help=hint, width="stretch",
                             icon=f":material/{icons[level]}:"):
                state["schedule"] = study_database.apply_review(user_id, state["attempt_id"], level)
                st.rerun()
    else:
        st.info(f"Next review in **{srs.describe_interval(state['schedule']['interval_minutes'])}** "
                f"({state['schedule']['next_review'][:16]})", icon=":material/event:")


def heat_legend():
    return ('<div class="heat-legend">Less <i></i><i class="l1"></i><i class="l2"></i><i class="l3"></i>'
            '<i class="l4"></i> More <em>·</em> each square is one day</div>')
