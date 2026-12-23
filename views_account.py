"""Login, registration and the reminder box."""
import streamlit as st

import auth
import study_database
from ui_common import brand_html, go_to, theme_toggle


def auth_page():
    theme_toggle("auth" + "theme")
    st.markdown('<div class="auth-spacer"></div>', unsafe_allow_html=True)
    brand, form = st.columns([1.1, 1], gap="large")
    with brand:
        st.markdown(brand_html("full", 44), unsafe_allow_html=True)
        st.markdown(
            '<div class="auth-headline">Study from your own notes, <span>with proof.</span></div>'
            '<div class="auth-sub">Turn your PDF notes into quizzes where every question points to the exact '
            'page and line it came from, then revise at the right time.</div>'
            '<ul class="auth-points">'
            '<li><div><b>Sourced questions</b><br><span>Every answer can be checked against your notes.</span></div></li>'
            '<li><div><b>Spaced revision</b><br><span>A personal schedule tells you what to review today.</span></div></li>'
            '<li><div><b>Private by design</b><br><span>Your notes and progress are visible only to you.</span></div></li>'
            '</ul>', unsafe_allow_html=True)
    with form, st.container(border=True):
        st.markdown('<div class="auth-card-title">Welcome</div>'
                    '<div class="auth-card-sub">Log in, or create an account to get started.</div>',
                    unsafe_allow_html=True)
        login_tab, register_tab = st.tabs(["Log in", "Create account"])
        if not auth.has_users():
            st.info("No accounts exist yet. The first account you create becomes the administrator.")
        with login_tab, st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Log in", type="primary", width="stretch"):
                try:
                    user = auth.login(username, password)
                    st.session_state.user_id = user["id"]
                    st.rerun()
                except auth.AuthError as error:
                    st.error(str(error))
        with register_tab, st.form("register_form"):
            name = st.text_input("Your name")
            new_username = st.text_input("Choose a username", help="Letters, numbers, dot or underscore")
            email = st.text_input("Email (optional)")
            new_password = st.text_input("Password (at least 8 characters)", type="password")
            confirm = st.text_input("Repeat password", type="password")
            if st.form_submit_button("Create account", type="primary", width="stretch"):
                try:
                    st.session_state.user_id = auth.register(name, new_username, email, new_password, confirm)
                    st.rerun()
                except auth.AuthError as error:
                    st.error(str(error))


def log_out():
    theme = st.session_state.get("theme")  # the Light/Dark choice is not part of the login
    st.session_state.clear()
    if theme:
        st.session_state["theme"] = theme


@st.fragment(run_every="60s")
def reminder_box(user_id):
    """Sidebar reminder. It checks again every minute, so '10 minutes' reminders appear by themselves."""
    summary = study_database.due_summary(user_id)
    if summary["due_now"]:
        st.warning(f"**{summary['due_now']}** question(s) due now"
                   + (f" · **{summary['overdue']}** overdue" if summary["overdue"] else ""),
                   icon=":material/schedule:")
        if st.button("Revise now", key="reminder_revise", type="primary", width="stretch"):
            go_to("revision")
            st.rerun()
    elif summary["later_today"]:
        st.info(f"{summary['later_today']} more due later today", icon=":material/event:")
    else:
        st.success("Nothing due right now", icon=":material/check_circle:")
