"""Revision Today, My Progress and Weak Topics."""
import altair as alt
import pandas as pd
import streamlit as st

import analytics
import config
import quiz_database
import study_database
from ui_common import (html_table, LEVEL_CLASS, activity_heatmap, card_title, chart_colors, esc, go_to, heat_legend, icon_html,
                       notice, plain, question_widget, show_source, stat_cards, style_chart)
from views_notes import page_head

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
    html_table(["Question", "Notes", "Due", "Level"],
               [(row["question_text"], row["filename"], row["next_review"][:16], row["mastery_status"].title())
                for row in rows])


def revision_page():
    user_id = st.session_state.user_id
    st.button("Home", icon=":material/arrow_back:", on_click=go_to, args=("home",))
    queue = st.session_state.get("rev_queue")
    if queue is not None:
        page_head("Revision Today", "Answer each question, then rate how confident you felt. "
                                    "Your next review date is set from that.")
        run_revision_session(user_id, queue)
        return

    summary = study_database.due_summary(user_id)
    workload = (f"{summary['total_today']} question(s) to review today." if summary["total_today"]
                else "Nothing to review right now.")
    page_head("Revision Today", workload)
    stat_cards([("Due now", summary["due_now"], "ready to revise", "clock"),
                ("Overdue", summary["overdue"], "were due before today", "warn"),
                ("Later today", summary["later_today"], "coming up soon", "clock"),
                ("Total today", summary["total_today"], "to review today", "document")])

    due_ids = study_database.due_question_ids(user_id)
    with st.container(border=True, key="home-revision"):
        if due_ids:
            st.markdown(f'<div class="panel-title">Ready to revise</div>'
                        f'<div class="rev-big">{len(due_ids)}<span>question(s) due now</span></div>'
                        f'<div class="rev-sub">{summary["overdue"]} overdue. Wrong answers come back in 10 minutes.</div>',
                        unsafe_allow_html=True)
            st.button(f"Start revision ({len(due_ids)} question{'s' if len(due_ids) != 1 else ''})",
                      type="primary", icon=":material/play_arrow:", on_click=start_revision, args=(due_ids,))
        else:
            st.markdown('<div class="panel-title">Revision today</div><div class="rev-big">All caught up</div>'
                        '<div class="rev-sub">Nothing is due right now. Attempt a quiz to add questions to your schedule.</div>',
                        unsafe_allow_html=True)
            st.button("Take a quiz", icon=":material/quiz:", on_click=go_to, args=("quizzes",))
    for title, kind, empty in [("Due now", "due", "No questions are due."),
                               ("Later today", "later_today", "Nothing else today."),
                               ("Upcoming", "upcoming", "Nothing scheduled yet.")]:
        with st.container(border=True):
            card_title(title)
            schedule_table(study_database.list_schedule(user_id, kind), empty)


def run_revision_session(user_id, queue):
    index = st.session_state.rev_index
    context = f"rev{st.session_state.rev_run}"
    states = st.session_state.get("attempt_states", {})
    st.button("Stop session", icon=":material/close:", on_click=end_revision)

    if index >= len(queue):
        results = [states[f"{context}-{qid}"] for qid in queue if f"{context}-{qid}" in states]
        right = sum(r["right"] for r in results)
        st.markdown(
            f'<div class="result"><div class="qcount">Session complete</div>'
            f'<div class="big">{right} of {len(queue)} correct</div>'
            f'<div class="sub">Wrong answers come back in 10 minutes; the others at the dates you saw.</div>'
            f'<div class="rs"><div><b>{len(queue)}</b>Reviewed</div><div><b>{right}</b>Correct</div>'
            f'<div><b>{len(results) - right}</b>Incorrect</div></div></div>', unsafe_allow_html=True)
        st.button("Finish", type="primary", icon=":material/check:", on_click=end_revision)
        return

    q = quiz_database.get_question(queue[index])
    if q is None:  # the document was deleted during the session
        next_revision()
        st.rerun()
    st.progress(index / len(queue), text=f"Question {index + 1} of {len(queue)}")
    with st.container(key="quiz-question"):
        state = question_widget(q, context, user_id, source_open=True, style="clean")
    finished = state is not None and state["schedule"] is not None
    if finished:
        last = index + 1 >= len(queue)
        st.button("Finish session" if last else "Next question", type="primary",
                  icon=":material/check:" if last else ":material/arrow_forward:",
                  icon_position="left" if last else "right", on_click=next_revision)
    elif state is not None:
        st.caption("Rate your confidence to continue.")


# ---------------------------------------------------- Step 3: progress dashboard
def progress_page():
    user_id = st.session_state.user_id
    st.button("Home", icon=":material/arrow_back:", on_click=go_to, args=("home",))
    page_head("My Progress", "How your answers are going and how much you have mastered.")
    stats = study_database.user_stats(user_id)
    if not stats["attempts"]:
        with st.container(border=True):
            st.markdown('<div class="empty"><b>No attempts yet</b>Take a quiz and your progress will appear '
                        'here.</div>', unsafe_allow_html=True)
            st.button("Take a quiz", type="primary", icon=":material/quiz:", on_click=go_to, args=("quizzes",))
        return
    stat_cards([("Questions attempted", stats["questions"], "different questions", "document"),
                ("Correct answers", stats["correct"], "in total", "check"),
                ("Incorrect answers", stats["incorrect"], "in total", "error"),
                ("Mastered", stats["mastered"], "questions you know well", "target"),
                ("Pending revision", stats["pending"], "due now", "clock")], columns=5)

    left, right = st.columns(2, gap="medium")
    with left, st.container(border=True):
        card_title("Accuracy")
        st.markdown(f'<div class="big-pct">{stats["accuracy"]}%<small>{stats["attempts"]} attempts in total</small></div>'
                    f'<div class="meter"><i style="width:{min(100, stats["accuracy"])}%"></i></div>',
                    unsafe_allow_html=True)
    with right, st.container(border=True):
        card_title("Mastery")
        share = round(100 * stats["mastered"] / stats["questions"], 1)
        st.markdown(f'<div class="big-pct">{stats["mastered"]} of {stats["questions"]}'
                    f'<small>questions mastered</small></div>'
                    f'<div class="meter lv-strong"><i style="width:{share}%"></i></div>', unsafe_allow_html=True)

    with st.container(border=True):
        card_title("Daily study activity", "Answers per day over the last 14 days.")
        frame = pd.DataFrame(stats["daily"])
        frame["Day"] = pd.to_datetime(frame["day"]).dt.strftime("%d %b")
        long = frame.rename(columns={"correct": "Correct", "incorrect": "Incorrect"}).melt(
            id_vars=["day", "Day"], value_vars=["Correct", "Incorrect"], var_name="Result", value_name="Answers")
        chart = alt.Chart(long).mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3).encode(
            x=alt.X("Day:N", sort=alt.SortField("day"), title=None, axis=alt.Axis(labelAngle=-45)),
            y=alt.Y("Answers:Q", title="Answers", axis=alt.Axis(tickMinStep=1)),
            color=alt.Color("Result:N", title=None, scale=alt.Scale(domain=["Correct", "Incorrect"],
                                                                      range=[chart_colors()["correct"], chart_colors()["incorrect"]])),
            order=alt.Order("Result:N", sort="ascending"),
            tooltip=[alt.Tooltip("Day:N", title="Day"), alt.Tooltip("Result:N", title="Result"),
                     alt.Tooltip("Answers:Q", title="Answers")]).properties(height=260)
        st.altair_chart(style_chart(chart), width="stretch", theme=None)

    with st.container(border=True):
        card_title("Study activity", "Last 12 weeks. A darker square means more answers that day.")
        st.markdown(activity_heatmap(study_database.user_stats(user_id, days=84)["daily"]) + heat_legend(),
                    unsafe_allow_html=True)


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


def topic_card(t):
    css = LEVEL_CLASS[t["level"]]
    chips = (f'<span class="chip"><b>{t["attempts"]}</b> attempts</span>'
             f'<span class="chip"><b>{t["correct"]}</b> correct</span>'
             f'<span class="chip"><b>{t["incorrect"]}</b> incorrect</span>'
             f'<span class="chip"><b>{t["average_attempts"]}</b> avg attempts / question</span>'
             f'<span class="chip"><b>{t["mastery_percent"]}%</b> mastery</span>')
    return (f'<div class="tcard"><div class="tc-top"><div><b>{esc(t["topic"])}</b>'
            f'<span class="sub">{esc(t["subject"])} › {esc(t["chapter"])}</span></div>'
            f'<span class="lvpill {css}"><i></i>{esc(t["level"])}</span></div>'
            f'<div class="acc"><span>Accuracy</span><b>{t["accuracy"]}%</b></div>'
            f'<div class="meter {css}"><i style="width:{min(100, t["accuracy"])}%"></i></div>'
            f'<div class="chips">{chips}</div></div>')


def weak_topics_page():
    user_id = st.session_state.user_id
    page_head("Weak Topics", "Topics worked out from your own answers, weakest first, with the questions to revise.")
    stats = analytics.topic_stats(user_id)
    if not stats:
        with st.container(border=True):
            st.markdown('<div class="empty"><b>No topics yet</b>Attempt some quiz questions first. Your weak topics '
                        'are worked out from your own answers.</div>', unsafe_allow_html=True)
            st.button("Take a quiz", type="primary", icon=":material/quiz:", on_click=go_to, args=("quizzes",))
        return
    notice("info", "How levels work",
           f"A topic gets a level after at least {config.MIN_TOPIC_ATTEMPTS} attempts; until then it is "
           "marked Insufficient data. Levels: Weak 0-49%, Needs Improvement 50-69%, Good 70-84%, "
           "Strong 85-100%. Topics come from the headings in your notes.")

    by_level = {name: [t for t in stats if t["level"] == name]
                for name in ["Weak", "Needs Improvement", "Good", "Strong", "Insufficient data"]}
    st.markdown('<div class="stats n5">' + "".join(
        f'<div class="stat"><div class="stat-top"><span class="stat-label"><span class="dot {LEVEL_CLASS[name]}">'
        f'</span>{esc(name)}</span></div><div class="stat-value">{len(items)}</div>'
        f'<div class="stat-note">topic(s)</div></div>' for name, items in by_level.items()) + "</div>",
        unsafe_allow_html=True)

    for title, names in [("Weakest topics", ["Weak"]), ("Topics needing improvement", ["Needs Improvement"]),
                         ("Strong topics", ["Good", "Strong"]),
                         ("Not enough data yet", ["Insufficient data"])]:
        items = [t for name in names for t in by_level[name]]
        st.subheader(title)
        if items:
            st.markdown('<div class="tgrid">' + "".join(topic_card(t) for t in items) + "</div>",
                        unsafe_allow_html=True)
        else:
            st.caption("None right now.")

    with st.container(border=True):
        card_title("Accuracy by topic")
        frame = pd.DataFrame({"Topic": [label_for(t) for t in stats], "Accuracy %": [t["accuracy"] for t in stats],
                              "Level": [t["level"] for t in stats]})
        colours = chart_colors()["levels"]
        chart = alt.Chart(frame).mark_bar(cornerRadiusTopRight=3, cornerRadiusBottomRight=3).encode(
            x=alt.X("Accuracy %:Q", scale=alt.Scale(domain=[0, 100])),
            y=alt.Y("Topic:N", sort=None, title=None, axis=alt.Axis(labelLimit=260)),
            color=alt.Color("Level:N", title=None, scale=alt.Scale(domain=list(colours), range=list(colours.values()))),
            tooltip=["Topic", "Accuracy %", "Level"])
        st.altair_chart(style_chart(chart), width="stretch", theme=None)

    st.subheader("Topic details")
    index = st.selectbox("Choose a topic", range(len(stats)),
                         format_func=lambda i: f"{label_for(stats[i])} - {stats[i]['accuracy']}% ({stats[i]['level']})")
    topic = stats[index]
    ids = analytics.topic_question_ids(user_id, topic["subject"], topic["chapter"], topic["topic"])
    with st.container(border=True, key="home-revision"):
        st.markdown(f'<div class="panel-title">{esc(topic["topic"])}</div>'
                    f'<div class="rev-sub">{esc(topic["subject"])} › {esc(topic["chapter"])} · level: {esc(topic["level"])} · '
                    f'{topic["attempts"]} attempts · {topic["accuracy"]}% accuracy</div>', unsafe_allow_html=True)
        st.button(f"Start Revision ({len(ids)} question{'s' if len(ids) != 1 else ''}, weakest first)",
                  type="primary", icon=":material/play_arrow:", on_click=start_topic_revision, args=(ids,),
                  key="topic_revise")
        st.caption("Answering a question here also updates its normal review schedule.")
    for row in analytics.question_stats(user_id, topic["subject"], topic["chapter"], topic["topic"]):
        detail = analytics.question_detail(user_id, row["question_id"])
        if detail is None:
            continue
        question = detail["question"]
        with st.expander(f"{question['question_text'][:90]} ({row['accuracy']}% of {row['attempts']})",
                         icon=":material/cancel:" if row["last_correct"] == 0 else ":material/check_circle:"):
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
                show_source(question["source"], style="clean")

    st.subheader("Recommended questions to revise")
    recommended = analytics.recommended_questions(user_id)
    if recommended:
        st.button(f"Revise these {len(recommended)} questions", type="primary", icon=":material/play_arrow:",
                  on_click=start_topic_revision, args=([r["question_id"] for r in recommended],),
                  key="recommended_revise")
        for number, row in enumerate(recommended, 1):
            question = quiz_database.get_question(row["question_id"])
            if question:
                st.markdown(f'<div class="rec"><span class="rn">{number}</span><div><b>{esc(question["question_text"])}</b>'
                            f'<span class="sub">{esc(row["topic"])} · {row["accuracy"]}% over {row["attempts"]} attempts</span>'
                            f'</div></div>', unsafe_allow_html=True)
    else:
        notice("success", "Nothing to recommend", "Your latest answers are mostly right.")

    st.subheader("Incorrect answer history")
    history = analytics.incorrect_history(user_id)
    if history:
        html_table(["When", "Topic", "Question"],
                   [(h["attempted_at"][:16], h["topic"], h["question_text"]) for h in history])
    else:
        st.caption("No incorrect answers yet.")
