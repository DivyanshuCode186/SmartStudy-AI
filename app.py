"""SmartStudy AI. Start with:  python -m streamlit run app.py

This file only sets things up and decides which page to show.
The pages live in the views_*.py files."""
import logging
from logging.handlers import RotatingFileHandler

import streamlit as st

import auth
import config
import database
import migrations
import ocr_processor
import topics
import ui_common
import views_account
import views_admin
import views_notes
import views_quiz
import views_study

_FAVICON = config.BASE_DIR / "assets" / "favicon.png"      # symbol-only logo (see assets/)
st.set_page_config(page_title=config.APP_NAME, page_icon=str(_FAVICON) if _FAVICON.exists() else None,
                   layout="wide")

# Errors are written to data/app.log (never shown raw to students, never containing the API key)
if not logging.getLogger().handlers:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(config.LOG_FILE, maxBytes=500_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])

migrations.init_all()          # creates / upgrades the database, keeping all existing data
topics.backfill()              # topics for questions made before Step 4
ui_common.init_theme()            # Light or Dark, remembered in a browser cookie
st.markdown(ui_common.theme_css(), unsafe_allow_html=True)
st.session_state.setdefault("view", "home")

# Nobody sees anything until they log in
user = auth.get_user(st.session_state.user_id) if "user_id" in st.session_state else None
if user is None:
    views_account.auth_page()
    st.stop()
st.session_state.current_user = user
is_admin = auth.is_admin(user)

# (view name, label, icon). Student pages first, administrator pages only for administrators.
# Icons are Material icons (one consistent set); no emoji in the navigation.
NAVIGATION = [
    ("Study", [("home", "Home", "home"), ("generate", "Generate Quiz", "auto_awesome"),
               ("quizzes", "Take Quiz", "quiz"), ("revision", "Revision Today", "event_repeat"),
               ("progress", "My Progress", "show_chart"), ("weak", "Weak Topics", "target")]),
    ("Notes", [("upload", "Upload Notes", "upload_file"), ("documents", "My Documents", "description")]),
]
if is_admin:
    NAVIGATION.append(("Administration", [("report", "Quality Report", "fact_check"),
                                          ("usage", "API Usage", "payments")]))
HIGHLIGHT = {"document": "documents", "quiz": "quizzes"}   # pages that belong to a menu item
ADMIN_VIEWS = {"report", "usage"}

VIEWS = {
    "home": views_notes.home_page, "upload": views_notes.upload_page, "documents": views_notes.documents_page,
    "document": views_notes.document_page, "generate": views_quiz.generate_page,
    "quizzes": views_quiz.quiz_list_page, "quiz": views_quiz.quiz_page,
    "revision": views_study.revision_page, "progress": views_study.progress_page,
    "weak": views_study.weak_topics_page, "report": views_admin.quality_page, "usage": views_admin.usage_page,
}

with st.sidebar:
    st.markdown(ui_common.brand_html("full", 34), unsafe_allow_html=True)
    current = HIGHLIGHT.get(st.session_state.view, st.session_state.view)
    for group, items in NAVIGATION:
        st.caption(group.upper())
        for view, label, icon in items:
            st.button(label, key=f"nav-{view}", width="stretch", on_click=ui_common.go_to, args=(view,),
                      type="primary" if view == current else "secondary", icon=f":material/{icon}:")
    st.divider()
    views_account.reminder_box(user["id"])
    st.divider()
    st.caption("APPEARANCE")
    ui_common.theme_toggle("theme")
    st.divider()
    initials = "".join(part[0] for part in user["name"].split()[:2]).upper() or "?"
    st.markdown(
        f'<div class="userchip"><div class="avatar">{ui_common.esc(initials)}</div>'
        f'<div class="who"><b>{ui_common.esc(user["name"])}</b>'
        f'<span>@{ui_common.esc(user["username"])}</span>'
        + ('<span class="rolepill">admin</span>' if is_admin else "") + '</div></div>',
        unsafe_allow_html=True)
    st.button("Log out", key="logout", width="stretch", on_click=views_account.log_out,
              icon=":material/logout:")
    problems = ocr_processor.check_ocr_setup()
    if problems:
        st.warning("**Scanned pages will not work yet**\n\n" + "\n\n".join(problems))

view = st.session_state.view
if view in ADMIN_VIEWS and not is_admin:      # a student can never open an administrator page
    st.error("This page is for the administrator only.")
else:
    VIEWS.get(view, views_notes.home_page)()
