"""Pieces shared by every screen: styling, navigation helper, the question card."""
import time

import streamlit as st

import config
import database
import quiz_database
import quiz_generator
import srs
import study_database

STYLE = """
<style>
:root {--card:#1A1727; --card2:#221E33; --line:#2E2945; --accent:#8B5CF6; --accent2:#A78BFA; --muted:#9A94B8;}
.hero {background: radial-gradient(120% 160% at 0% 0%, #4C2FA8 0%, #2A1B5E 45%, #171326 100%);
       color:white; padding:2rem 2.2rem; border-radius:20px; margin-bottom:1.2rem; border:1px solid var(--line);}
.hero h1 {color:white; margin:0; padding:0;}
.hero p {margin:.6rem 0 0; font-size:1.1rem; opacity:.9;}
.greet {font-size:2rem; font-weight:700; line-height:1.2; margin:.2rem 0 1rem;}
.greet span {color:var(--muted); font-weight:500;}
.card {background:var(--card); border:1px solid var(--line); border-radius:18px; padding:1.1rem 1.3rem; margin-bottom:1rem;}
.card .label {color:var(--muted); font-size:.9rem;}
.card .big {font-size:2.1rem; font-weight:700; margin:.15rem 0;}
.card .note {color:var(--accent2); font-size:.85rem;}
.heat {display:grid; grid-auto-flow:column; grid-auto-columns:14px; justify-content:start; grid-template-rows:repeat(7,14px); gap:4px; margin-top:.6rem; overflow-x:auto;}
.heat i {width:14px; height:14px; border-radius:4px; background:#2A2540; display:block;}
.heat i.l1 {background:#4B3A8F;} .heat i.l2 {background:#6D4FD6;} .heat i.l3 {background:#8B5CF6;} .heat i.l4 {background:#C4B5FD;}
.legend {color:var(--muted); font-size:.8rem; margin-top:.5rem;}
.level-pill {display:inline-block; padding:.1rem .6rem; border-radius:999px; font-size:.85rem; font-weight:600;}
h1, h2, h3 {letter-spacing:-.01em;}
[data-testid="stSidebar"] {border-right:1px solid var(--line);}
[data-testid="stSidebar"] .stButton button {text-align:left; border-radius:12px; border:1px solid transparent; background:transparent;}
[data-testid="stSidebar"] .stButton button:hover {background:var(--card2); border-color:var(--line);}
[data-testid="stSidebar"] .stButton button[kind="primary"] {background:var(--accent); color:white;}
.stButton button, [data-testid="stMetric"] {border-radius:12px;}
[data-testid="stMetric"] {background:var(--card); border-radius:16px;}
[data-testid="stVerticalBlockBorderWrapper"] {border-radius:16px;}
@media (max-width: 640px) {
  .hero {padding:1.2rem 1.1rem; border-radius:14px;}
  .hero h1 {font-size:1.6rem;}
  .hero p {font-size:1rem;}
  .greet {font-size:1.5rem;}
}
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

def show_source(source):
    """Show the cited lines. They are read from the database, not from the AI."""
    document = database.get_document(source["document_id"])
    lines = quiz_database.source_lines_from_database(source)
    span = (f"Line {source['line_start']}" if source["line_start"] == source["line_end"]
            else f"Lines {source['line_start']}–{source['line_end']}")
    with st.container(border=True):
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


def question_widget(q, context, user_id, source_open=False):
    """Shows one question for the logged-in student and handles the whole answer flow:
    answer -> feedback -> explanation -> source -> confidence -> next review date.
    Used by BOTH the quiz page and the revision page. Returns the saved state (or None)."""
    key = f"{context}-{q['id']}"
    states = st.session_state.setdefault("attempt_states", {})
    state = states.get(key)
    st.markdown(f"#### {plain(q['question_text'])}")

    if q["question_type"] == "short_answer":
        choice = st.text_area("Your answer", key=f"ans-{key}", disabled=state is not None)
    else:
        choice = st.radio("Choose one", [o["label"] for o in q["options"]], index=None,
                          key=f"ans-{key}", disabled=state is not None,
                          format_func=lambda label: f"{label}. " + plain(
                              next(o["text"] for o in q["options"] if o["label"] == label)),
                          label_visibility="collapsed")

    if state is None:
        started = st.session_state.setdefault("shown_at", {}).setdefault(key, time.time())
        if st.button("Submit Answer", key=f"submit-{key}", type="primary",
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

    with st.expander("🚩 Report a problem with this question"):
        kind = st.radio("What is wrong?", ["incorrect", "bad_source", "other"], key=f"kind-{key}",
                        format_func={"incorrect": "The question or answer is incorrect",
                                     "bad_source": "The page/line reference is wrong",
                                     "other": "Something else"}.get)
        comment = st.text_input("Details (optional)", key=f"comment-{key}", max_chars=300)
        if st.button("Send report", key=f"report-{key}"):
            quiz_database.add_feedback(q["id"], kind, comment)
            st.toast("Thanks! Your report was saved.")
    return states.get(key)
