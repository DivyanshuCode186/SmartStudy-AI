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

st.set_page_config(page_title=config.APP_NAME, page_icon="📚", layout="wide")

# Errors are written to data/app.log (never shown raw to students, never containing the API key)
if not logging.getLogger().handlers:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(config.LOG_FILE, maxBytes=500_000, backupCount=2, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])

migrations.init_all()          # creates / upgrades the database, keeping all existing data
topics.backfill()              # topics for questions made before Step 4
st.markdown(ui_common.STYLE, unsafe_allow_html=True)
st.session_state.setdefault("view", "home")

# Nobody sees anything until they log in
user = auth.get_user(st.session_state.user_id) if "user_id" in st.session_state else None
if user is None:
    views_account.auth_page()
    st.stop()
st.session_state.current_user = user
is_admin = auth.is_admin(user)

# (view name, label). Student pages first, administrator pages only for administrators.
NAVIGATION = [
    ("Study", [("home", "🏠 Home"), ("generate", "🧠 Generate Quiz"), ("quizzes", "📝 Take Quiz"),
               ("revision", "🔁 Revision Today"), ("progress", "📈 My Progress"), ("weak", "🎯 Weak Topics")]),
    ("Notes", [("upload", "⬆️ Upload Notes"), ("documents", "📄 My Documents")]),
]
if is_admin:
    NAVIGATION.append(("Administrator", [("report", "📊 Quality Report"), ("usage", "💰 API Usage")]))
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
    st.title("📚 " + config.APP_NAME)
    current = HIGHLIGHT.get(st.session_state.view, st.session_state.view)
    for group, items in NAVIGATION:
        st.caption(group.upper())
        for view, label in items:
            st.button(label, key=f"nav-{view}", width="stretch", on_click=ui_common.go_to, args=(view,),
                      type="primary" if view == current else "secondary")
    st.divider()
    views_account.reminder_box(user["id"])
    st.divider()
    st.caption(f"👤 {ui_common.plain(user['name'])} (@{user['username']})" + (" · admin" if is_admin else ""))
    st.button("Log out", key="logout", width="stretch", on_click=views_account.log_out)
    problems = ocr_processor.check_ocr_setup()
    if problems:
        st.warning("**Scanned pages will not work yet**\n\n" + "\n\n".join(problems))

view = st.session_state.view
if view in ADMIN_VIEWS and not is_admin:      # a student can never open an administrator page
    st.error("This page is for the administrator only.")
else:
    VIEWS.get(view, views_notes.home_page)()
