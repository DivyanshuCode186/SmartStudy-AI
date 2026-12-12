"""Login, registration and the reminder box."""
import streamlit as st

import auth
import study_database
from ui_common import go_to

def auth_page():
    st.markdown('<div class="hero"><h1>📚 SmartStudy AI</h1><p>Log in to see your own quizzes, '
                'progress and revision schedule.</p></div>', unsafe_allow_html=True)
    login_tab, register_tab = st.tabs(["Log in", "Create account"])
    if not auth.has_users():
        st.info("No accounts exist yet. The first account you create becomes the administrator.")
    with login_tab, st.form("login_form"):
        username = st.text_input("Username")
        password = st.text_input("Password", type="password")
        if st.form_submit_button("Log in", type="primary"):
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
        if st.form_submit_button("Create account", type="primary"):
            try:
                st.session_state.user_id = auth.register(name, new_username, email, new_password, confirm)
                st.rerun()
            except auth.AuthError as error:
                st.error(str(error))


def log_out():
    st.session_state.clear()


@st.fragment(run_every="60s")
def reminder_box(user_id):
    """Sidebar reminder. It checks again every minute, so '10 minutes' reminders appear by themselves."""
    summary = study_database.due_summary(user_id)
    if summary["due_now"]:
        st.warning(f"⏰ **{summary['due_now']}** question(s) due now"
                   + (f" · **{summary['overdue']}** overdue" if summary["overdue"] else ""))
        if st.button("Revise now", key="reminder_revise", type="primary", width="stretch"):
            go_to("revision")
            st.rerun()
    elif summary["later_today"]:
        st.info(f"📅 {summary['later_today']} more due later today")
    else:
        st.success("🎉 Nothing due right now")
