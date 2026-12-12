"""Generate Quiz, Take Quiz (list) and the quiz page."""
import logging

import streamlit as st

import ai_service
import config
import database
import pricing
import quiz_database
import quiz_generator
import usage
from ui_common import go_to, plain, question_widget

DIFFICULTIES = ["Easy", "Medium", "Hard"]


def open_quiz(set_id):
    st.session_state.quiz_set_id = set_id
    st.session_state.qi = 0
    st.session_state.quiz_run = st.session_state.get("quiz_run", 0) + 1  # a fresh attempt
    go_to("quiz")

def go_question(step):
    st.session_state.qi += step

def quiz_page():
    st.button("← Back to quizzes", on_click=go_to, args=("quizzes",))
    set_id = st.session_state.get("quiz_set_id", 0)
    owned = quiz_database.get_set_for(st.session_state.user_id, set_id)   # only your own quizzes
    questions = quiz_database.get_questions(set_id) if owned else []
    if not questions:
        st.error("This quiz was not found or has no verified questions.")
        return
    context = f"quiz{set_id}-{st.session_state.get('quiz_run', 0)}"
    states = st.session_state.get("attempt_states", {})
    total = len(questions)
    i = min(max(st.session_state.qi, 0), total - 1)
    q = questions[i]
    done = sum(1 for item in questions
               if states.get(f"{context}-{item['id']}", {}).get("schedule") is not None)

    st.progress(done / total, text=f"{done} of {total} finished")
    st.subheader(f"Question {i + 1} of {total}")
    state = question_widget(q, context, st.session_state.user_id)
    waiting_for_rating = state is not None and state["schedule"] is None

    back, forward = st.columns(2)
    back.button("← Previous", disabled=i == 0, on_click=go_question, args=(-1,), width="stretch")
    forward.button("Next →", disabled=i == total - 1 or waiting_for_rating, on_click=go_question,
                   args=(1,), width="stretch")
    if waiting_for_rating:
        st.caption("Rate your confidence to continue.")
    if done == total:
        score = sum(states[f"{context}-{item['id']}"]["right"] for item in questions)
        st.success(f"🎉 Quiz finished: {score} / {total} correct. "
                   "Your revision dates are saved under **Revision Today**.")


# ------------------------------------------------------------ Generate Quiz
def generate_page():
    user_id = st.session_state.user_id
    st.header("🧠 Generate Quiz")
    if not ai_service.is_configured():
        st.warning(ai_service.SETUP_MESSAGE + "\n\nUntil then you can still make quizzes from questions "
                   "you already have, and take saved quizzes.")

    documents = database.list_documents(user_id)
    if not documents:
        st.info("Upload notes first, then come back here.")
        st.button("⬆️ Upload Notes", type="primary", on_click=go_to, args=("upload",))
        return

    index = st.selectbox("Notes", range(len(documents)),
                         format_func=lambda i: f"{documents[i]['filename']} ({documents[i]['page_count']} pages)")
    document = documents[index]
    pages = document["page_count"]
    limit = min(pages, config.MAX_PAGES_PER_REQUEST)
    if pages > 1:
        start, end = st.slider("Chapter = page range", 1, pages, (1, min(pages, limit)))
    else:
        start, end = 1, 1
    if end - start + 1 > limit:
        st.warning(f"One request can use at most {config.MAX_PAGES_PER_REQUEST} pages. Narrow the range.")
    focus = st.text_input("Topic or chapter name (optional)", placeholder="e.g. Process scheduling", max_chars=100)
    first, second, third = st.columns(3)
    counts = [n for n in (5, 10, 15, 20) if n <= config.MAX_QUESTIONS_PER_REQUEST] or [config.MAX_QUESTIONS_PER_REQUEST]
    count = first.selectbox("Number of questions", counts)
    difficulty = second.selectbox("Difficulty", DIFFICULTIES, index=1)
    qtype = third.selectbox("Question type", list(quiz_generator.TYPE_LABELS), format_func=quiz_generator.TYPE_LABELS.get)
    force_new = st.checkbox("Write brand-new questions even if I already have some (uses AI requests)")

    used = usage.requests_today(user_id)
    st.caption(f"AI requests today: {used} of {config.MAX_AI_REQUESTS_PER_USER_PER_DAY}. "
               "Saved and reused questions cost nothing.")

    if st.button("✨ Generate quiz", type="primary", disabled=end - start + 1 > limit):
        try:
            try:
                ai = ai_service.AnthropicAI()
            except ai_service.AINotConfigured:
                ai = None                                  # saved questions can still be used
            with st.status("Working...", expanded=True) as status:
                result = quiz_generator.generate_quiz(
                    document["id"], start, end, focus, difficulty, qtype, count, ai,
                    force_new=force_new, progress=status.write, user_id=user_id)
                status.update(label="Done", state="complete")
            st.session_state.gen_result = result
        except (ai_service.AINotConfigured, ai_service.AIError, quiz_generator.GenerationError) as error:
            st.session_state.pop("gen_result", None)
            st.error(str(error))
        except Exception:                                  # never show raw errors to a student
            logging.exception("Quiz generation failed")
            st.session_state.pop("gen_result", None)
            st.error("Something went wrong while making the quiz. Nothing was lost. Please try again; "
                     "if it keeps happening, tell the administrator (details are in data/app.log).")

    result = st.session_state.get("gen_result")
    if result:
        if result["cached"]:
            st.success(f"Reusing your saved quiz with {result['verified']} verified questions. No AI credits used.")
        else:
            st.success(f"{result['verified']} of {result['requested']} questions are ready "
                       f"({result['reused']} reused for free, {result['verified'] - result['reused']} newly written "
                       f"and verified; {result['rejected']} rejected by checking).")
            if result["stopped"]:
                st.warning(result["stopped"])
            elif result["verified"] < result["requested"]:
                st.warning("Fewer questions than requested passed verification. Unverified questions are never "
                           "shown. Try a larger page range or generate again.")
            if result["was_cut"]:
                st.info("Your notes were longer than the size limit, so only the first part was used.")
        if result["verified"]:
            st.button("▶️ Start quiz", type="primary", on_click=open_quiz, args=(result["quiz_set_id"],))


# --------------------------------------------------------------- Take Quiz
def quiz_list_page():
    st.header("📝 Take Quiz")
    sets = [s for s in quiz_database.list_sets(st.session_state.user_id) if s["verified_count"]]
    if not sets:
        st.info("You have no quizzes yet.")
        st.button("🧠 Generate a quiz", type="primary", on_click=go_to, args=("generate",))
        return
    for saved in sets:
        with st.container(border=True):
            info, button = st.columns([6, 1], vertical_alignment="center")
            info.markdown(f"**{plain(saved['filename'])}** · pages {saved['page_start']}-{saved['page_end']}")
            info.caption(f"{saved['verified_count']} questions · {saved['difficulty']} · "
                         f"{quiz_generator.TYPE_LABELS[saved['question_type']]} · {saved['created_at']}"
                         + (f" · topic: {plain(saved['focus'])}" if saved["focus"] else ""))
            button.button("Open", key=f"open{saved['id']}", on_click=open_quiz, args=(saved["id"],))
