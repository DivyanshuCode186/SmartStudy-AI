"""Revision Today, My Progress and Weak Topics."""
import altair as alt
import pandas as pd
import streamlit as st

import analytics
import config
import quiz_database
import study_database
from ui_common import LEVEL_ICONS, go_to, plain, question_widget, show_source

def start_revision(queue):
    st.session_state.rev_queue = queue
    st.session_state.rev_index = 0
    st.session_state.rev_run = st.session_state.get("rev_run", 0) + 1


def end_revision():
    st.session_state.pop("rev_queue", None)


def next_revision():
    st.session_state.rev_index += 1


def schedule_table(rows, empty_text):
    if not rows:
        st.caption(empty_text)
        return
    frame = pd.DataFrame([{
        "Question": row["question_text"], "Notes": row["filename"],
        "Due": row["next_review"][:16], "Level": row["mastery_status"].title(),
    } for row in rows])
    st.dataframe(frame, hide_index=True, width="stretch")


def revision_page():
    user_id = st.session_state.user_id
    st.button("← Home", on_click=go_to, args=("home",))
    st.header("🔁 Revision Today")
    queue = st.session_state.get("rev_queue")
    if queue is not None:
        run_revision_session(user_id, queue)
        return

    summary = study_database.due_summary(user_id)
    first, second, third, fourth = st.columns(4)
    first.metric("Due now", summary["due_now"], border=True)
    second.metric("Overdue", summary["overdue"], border=True,
                  help="Were due before today began")
    third.metric("Later today", summary["later_today"], border=True)
    fourth.metric("Total to review today", summary["total_today"], border=True)

    due_ids = study_database.due_question_ids(user_id)
    if due_ids:
        st.button(f"▶️ Start revision ({len(due_ids)} question{'s' if len(due_ids) != 1 else ''})",
                  type="primary", on_click=start_revision, args=(due_ids,))
    else:
        st.success("Nothing is due right now. Attempt a quiz to add questions to your schedule.")
    st.subheader("Due now")
    schedule_table(study_database.list_schedule(user_id, "due"), "No questions are due.")
    st.subheader("Later today")
    schedule_table(study_database.list_schedule(user_id, "later_today"), "Nothing else today.")
    st.subheader("Upcoming")
    schedule_table(study_database.list_schedule(user_id, "upcoming"), "Nothing scheduled yet.")


def run_revision_session(user_id, queue):
    index = st.session_state.rev_index
    context = f"rev{st.session_state.rev_run}"
    states = st.session_state.get("attempt_states", {})
    st.button("Stop session", on_click=end_revision)

    if index >= len(queue):
        results = [states[f"{context}-{qid}"] for qid in queue if f"{context}-{qid}" in states]
        st.success(f"🎉 Session complete! {sum(r['right'] for r in results)} of {len(queue)} correct.")
        st.caption("Wrong answers come back in 10 minutes; the others at the dates you saw.")
        st.button("Finish", type="primary", on_click=end_revision)
        return

    q = quiz_database.get_question(queue[index])
    if q is None:  # the document was deleted during the session
        next_revision()
        st.rerun()
    st.progress(index / len(queue), text=f"Question {index + 1} of {len(queue)}")
    state = question_widget(q, context, user_id, source_open=True)
    finished = state is not None and state["schedule"] is not None
    if finished:
        st.button("Next →" if index + 1 < len(queue) else "Finish session →", type="primary",
                  on_click=next_revision)
    elif state is not None:
        st.caption("Rate your confidence to continue.")


# ---------------------------------------------------- Step 3: progress dashboard
def progress_page():
    user_id = st.session_state.user_id
    st.button("← Home", on_click=go_to, args=("home",))
    st.header("📈 My Progress")
    stats = study_database.user_stats(user_id)
    if not stats["attempts"]:
        st.info("No attempts yet. Take a quiz and your progress will appear here.")
        return
    columns = st.columns(5)
    columns[0].metric("Questions attempted", stats["questions"], border=True)
    columns[1].metric("Correct answers", stats["correct"], border=True)
    columns[2].metric("Incorrect answers", stats["incorrect"], border=True)
    columns[3].metric("Mastered", stats["mastered"], border=True)
    columns[4].metric("Pending revision", stats["pending"], border=True)

    st.markdown(f"**Accuracy: {stats['accuracy']}%**  ({stats['attempts']} attempts in total)")
    st.progress(stats["accuracy"] / 100)
    st.markdown(f"**Mastery: {stats['mastered']} of {stats['questions']} questions**")
    st.progress(stats["mastered"] / stats["questions"])

    st.subheader("Daily study activity (last 14 days)")
    frame = pd.DataFrame(stats["daily"]).set_index("day")
    frame.columns = ["Correct", "Incorrect"]
    st.bar_chart(frame, color=["#16a34a", "#dc2626"])


# ------------------------------------------------------------- Weak Topics
def start_topic_revision(queue):
    start_revision(queue)
    go_to("revision")


def label_for(topic):
    return f"{topic['topic']} ({topic['subject']})"


def answer_text(question, chosen):
    """Turn a saved answer ('B') into 'B. the option text'."""
    for option in question["options"]:
        if option["label"] == chosen:
            return f"{chosen}. {option['text']}"
    return chosen


def weak_topics_page():
    user_id = st.session_state.user_id
    st.header("🎯 Weak Topics")
    stats = analytics.topic_stats(user_id)
    if not stats:
        st.info("Attempt some quiz questions first. Your weak topics are worked out from your own answers.")
        return
    st.caption(f"A topic gets a level after at least {config.MIN_TOPIC_ATTEMPTS} attempts; until then it is "
               "marked **Insufficient data**. Levels: Weak 0-49%, Needs Improvement 50-69%, Good 70-84%, "
               "Strong 85-100%. Topics come from the headings in your notes.")

    by_level = {name: [t for t in stats if t["level"] == name]
                for name in ["Weak", "Needs Improvement", "Good", "Strong", "Insufficient data"]}
    for column, (name, items) in zip(st.columns(5), by_level.items()):
        column.metric(f"{LEVEL_ICONS[name]} {name}", len(items), border=True)

    def table(items):
        return pd.DataFrame([{
            "Topic": t["topic"], "Subject": t["subject"], "Chapter": t["chapter"], "Attempts": t["attempts"],
            "Correct": t["correct"], "Incorrect": t["incorrect"], "Accuracy %": t["accuracy"],
            "Avg attempts / question": t["average_attempts"], "Mastery %": t["mastery_percent"],
            "Level": f"{LEVEL_ICONS[t['level']]} {t['level']}"} for t in items])

    for title, names in [("Weakest topics", ["Weak"]), ("Topics needing improvement", ["Needs Improvement"]),
                         ("Strong topics", ["Good", "Strong"]),
                         ("Not enough data yet", ["Insufficient data"])]:
        items = [t for name in names for t in by_level[name]]
        st.subheader(title)
        if items:
            st.dataframe(table(items), hide_index=True, width="stretch")
        else:
            st.caption("None right now.")

    st.subheader("Accuracy by topic")
    frame = pd.DataFrame({"Topic": [label_for(t) for t in stats], "Accuracy %": [t["accuracy"] for t in stats],
                          "Level": [t["level"] for t in stats]})
    colours = {"Weak": "#dc2626", "Needs Improvement": "#f97316", "Good": "#eab308", "Strong": "#16a34a",
               "Insufficient data": "#9ca3af"}
    st.altair_chart(alt.Chart(frame).mark_bar().encode(
        x=alt.X("Accuracy %:Q", scale=alt.Scale(domain=[0, 100])),
        y=alt.Y("Topic:N", sort=None, axis=alt.Axis(labelLimit=260)),
        color=alt.Color("Level:N", scale=alt.Scale(domain=list(colours), range=list(colours.values()))),
        tooltip=["Topic", "Accuracy %", "Level"]), width="stretch")

    st.subheader("Topic details")
    index = st.selectbox("Choose a topic", range(len(stats)),
                         format_func=lambda i: f"{LEVEL_ICONS[stats[i]['level']]} {label_for(stats[i])}"
                                               f" - {stats[i]['accuracy']}%")
    topic = stats[index]
    ids = analytics.topic_question_ids(user_id, topic["subject"], topic["chapter"], topic["topic"])
    st.markdown(f"### {plain(topic['topic'])}")
    st.caption(f"{plain(topic['subject'])} › {plain(topic['chapter'])} · level: {topic['level']} · "
               f"{topic['attempts']} attempts · {topic['accuracy']}% accuracy")
    st.button(f"▶️ Start Revision ({len(ids)} question{'s' if len(ids) != 1 else ''}, weakest first)",
              type="primary", on_click=start_topic_revision, args=(ids,), key="topic_revise")
    st.caption("Answering a question here also updates its normal review schedule.")
    for row in analytics.question_stats(user_id, topic["subject"], topic["chapter"], topic["topic"]):
        detail = analytics.question_detail(user_id, row["question_id"])
        if detail is None:
            continue
        question = detail["question"]
        with st.expander(f"{'❌' if row['last_correct'] == 0 else '✅'} {question['question_text'][:90]} "
                         f"({row['accuracy']}% of {row['attempts']})"):
            correct_text = (question["correct_answer"] if question["question_type"] == "short_answer"
                            else f"{question['correct_label']}. {question['correct_answer']}")
            st.markdown(f"**Correct answer:** {plain(correct_text)}")
            if detail["mistakes"]:
                st.markdown("**Your previous mistakes:**")
                for mistake in detail["mistakes"]:
                    st.markdown(f"- {mistake['attempted_at'][:16]}: you answered "
                                f"{plain(answer_text(question, mistake['chosen']))}")
            else:
                st.caption("No mistakes on this question.")
            if question["source"]:
                show_source(question["source"])

    st.subheader("Recommended questions to revise")
    recommended = analytics.recommended_questions(user_id)
    if recommended:
        st.button(f"▶️ Revise these {len(recommended)} questions",
                  on_click=start_topic_revision, args=([r["question_id"] for r in recommended],),
                  key="recommended_revise")
        for row in recommended:
            question = quiz_database.get_question(row["question_id"])
            if question:
                st.markdown(f"- {plain(question['question_text'])}  \n  "
                            f"*{plain(row['topic'])} · {row['accuracy']}% over {row['attempts']} attempts*")
    else:
        st.success("Nothing to recommend: your latest answers are mostly right.")

    st.subheader("Incorrect answer history")
    history = analytics.incorrect_history(user_id)
    if history:
        st.dataframe(pd.DataFrame([{"When": h["attempted_at"][:16], "Topic": h["topic"],
                                    "Question": h["question_text"]} for h in history]),
                     hide_index=True, width="stretch")
    else:
        st.caption("No incorrect answers yet.")
