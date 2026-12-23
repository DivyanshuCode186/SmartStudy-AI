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
from ui_common import esc, go_to, icon_html, notice, plain, question_widget
from views_notes import page_head

DIFFICULTIES = ["Easy", "Medium", "Hard"]


def open_quiz(set_id):
    st.session_state.quiz_set_id = set_id
    st.session_state.qi = 0
    st.session_state.quiz_run = st.session_state.get("quiz_run", 0) + 1  # a fresh attempt
    go_to("quiz")

def go_question(step):
    st.session_state.qi += step

def quiz_page():
    st.button("Back to quizzes", icon=":material/arrow_back:", on_click=go_to, args=("quizzes",))
    set_id = st.session_state.get("quiz_set_id", 0)
    owned = quiz_database.get_set_for(st.session_state.user_id, set_id)   # only your own quizzes
    questions = quiz_database.get_questions(set_id) if owned else []
    if not questions:
        notice("error", "Quiz not found", "This quiz was not found or has no verified questions.")
        return
    context = f"quiz{set_id}-{st.session_state.get('quiz_run', 0)}"
    states = st.session_state.get("attempt_states", {})
    total = len(questions)
    i = min(max(st.session_state.qi, 0), total - 1)
    q = questions[i]
    done = sum(1 for item in questions
               if states.get(f"{context}-{item['id']}", {}).get("schedule") is not None)

    document = database.get_document(owned["document_id"])
    title = document["filename"] if document else "Quiz"
    chips = (f'<span class="chip">Pages {owned["page_start"]}-{owned["page_end"]}</span>'
             f'<span class="chip">{esc(owned["difficulty"])}</span>'
             f'<span class="chip">{esc(quiz_generator.TYPE_LABELS.get(owned["question_type"], ""))}</span>')
    st.markdown(f'<div class="quiz-head"><div><p class="qcount">Question {i + 1} of {total}</p>'
                f'<div class="qt">{esc(title)}</div></div><div class="chips" style="margin:0">{chips}</div></div>',
                unsafe_allow_html=True)
    st.progress(done / total, text=f"{done} of {total} finished")

    with st.container(key="quiz-question"):
        state = question_widget(q, context, st.session_state.user_id, style="clean")
    waiting_for_rating = state is not None and state["schedule"] is None

    back, forward = st.columns(2)
    back.button("Previous", icon=":material/arrow_back:", disabled=i == 0, on_click=go_question,
                args=(-1,), width="stretch")
    forward.button("Next", icon=":material/arrow_forward:", icon_position="right",
                   disabled=i == total - 1 or waiting_for_rating, on_click=go_question,
                   args=(1,), width="stretch")
    if waiting_for_rating:
        st.caption("Rate your confidence to continue.")
    if done == total:
        score = sum(states[f"{context}-{item['id']}"]["right"] for item in questions)
        percent = round(100 * score / total)
        message = ("Excellent work." if percent >= 80 else "Good effort. Review the missed questions."
                   if percent >= 50 else "Keep practising. Your missed questions will come back in Revision Today.")
        st.markdown(
            f'<div class="result"><div class="qcount">Quiz finished</div>'
            f'<div class="big">{score} / {total} correct</div><div class="sub">{message} '
            f'Your revision dates are saved under Revision Today.</div>'
            f'<div class="rs"><div><b>{percent}%</b>Score</div><div><b>{score}</b>Correct</div>'
            f'<div><b>{total - score}</b>Incorrect</div></div></div>', unsafe_allow_html=True)
        first, second, third = st.columns(3)
        first.button("Revision Today", key="result-revision", type="primary", icon=":material/event_repeat:",
                     on_click=go_to, args=("revision",), width="stretch")
        second.button("Retake quiz", key="result-retake", icon=":material/refresh:",
                      on_click=open_quiz, args=(set_id,), width="stretch")
        third.button("All quizzes", key="result-quizzes", icon=":material/list:",
                     on_click=go_to, args=("quizzes",), width="stretch")


# ------------------------------------------------------------ Generate Quiz
def card_title(title, subtitle=""):
    sub = f'<p class="card-sub">{esc(subtitle)}</p>' if subtitle else ""
    st.markdown(f'<div class="card-title">{esc(title)}</div>{sub}', unsafe_allow_html=True)


def generate_page():
    user_id = st.session_state.user_id
    page_head("Generate Quiz", "Pick your notes and a page range. Every question is checked against your own text "
                               "and comes with the exact page and line it was taken from.")
    if not ai_service.is_configured():
        st.warning(ai_service.SETUP_MESSAGE + "\n\nUntil then you can still make quizzes from questions "
                   "you already have, and take saved quizzes.", icon=":material/warning:")

    documents = database.list_documents(user_id)
    if not documents:
        with st.container(border=True):
            st.markdown('<div class="empty"><b>No notes yet</b>Upload notes first, then come back here.</div>',
                        unsafe_allow_html=True)
            st.button("Upload Notes", type="primary", icon=":material/upload_file:",
                      on_click=go_to, args=("upload",))
        return

    with st.container(border=True, key="gen-notes"):
        card_title("Notes and pages", "Choose the document and the chapter (page range) to study.")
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
            notice("warning", "Too many pages",
                   f"One request can use at most {config.MAX_PAGES_PER_REQUEST} pages. Narrow the range.")

    with st.container(border=True, key="gen-options"):
        card_title("Quiz options", "All of these are optional except the numbers and type.")
        focus = st.text_input("Topic or chapter name (optional)", placeholder="e.g. Process scheduling", max_chars=100)
        first, second, third = st.columns(3)
        counts = [n for n in (5, 10, 15, 20) if n <= config.MAX_QUESTIONS_PER_REQUEST] or [config.MAX_QUESTIONS_PER_REQUEST]
        count = first.selectbox("Number of questions", counts)
        difficulty = second.selectbox("Difficulty", DIFFICULTIES, index=1)
        qtype = third.selectbox("Question type", list(quiz_generator.TYPE_LABELS), format_func=quiz_generator.TYPE_LABELS.get)
        force_new = st.checkbox("Write brand-new questions even if I already have some (uses AI requests)")

    used = usage.requests_today(user_id)
    cap = config.MAX_AI_REQUESTS_PER_USER_PER_DAY
    share = min(100, round(100 * used / cap)) if cap else 100
    level = "full" if share >= 100 else "high" if share >= 80 else ""
    with st.container(border=True, key="gen-usage"):
        st.markdown(
            f'<div class="meter-label"><span>AI requests today</span><span><b>{used}</b> of {cap}</span></div>'
            f'<div class="meter {level}"><i style="width:{share}%"></i></div>'
            f'<div class="meter-label"><span>Saved and reused questions cost nothing.</span></div>',
            unsafe_allow_html=True)

    if st.button("Generate quiz", type="primary", icon=":material/auto_awesome:", width="stretch",
                 disabled=end - start + 1 > limit):
        try:
            try:
                ai = ai_service.make_ai()
            except ai_service.AINotConfigured:
                ai = None                                  # saved questions can still be used
            with st.status("Generating your quiz...", expanded=True) as status:
                result = quiz_generator.generate_quiz(
                    document["id"], start, end, focus, difficulty, qtype, count, ai,
                    force_new=force_new, progress=status.write, user_id=user_id)
                status.update(label="Quiz ready", state="complete")
            st.session_state.gen_result = result
        except (ai_service.AINotConfigured, ai_service.AIError, quiz_generator.GenerationError) as error:
            st.session_state.pop("gen_result", None)
            notice("error", "The quiz could not be made", str(error))
        except Exception:                                  # never show raw errors to a student
            logging.exception("Quiz generation failed")
            st.session_state.pop("gen_result", None)
            notice("error", "Something went wrong while making the quiz",
                   "Nothing was lost. Please try again; if it keeps happening, tell the administrator "
                   "(details are in data/app.log).")

    result = st.session_state.get("gen_result")
    if result:
        if result["cached"]:
            notice("success", "Saved quiz found",
                   f"Reusing your saved quiz with {result['verified']} verified questions. No AI credits used.")
        else:
            notice("success", f"{result['verified']} of {result['requested']} questions are ready",
                   f"{result['reused']} reused for free, {result['verified'] - result['reused']} newly written "
                   f"and verified; {result['rejected']} rejected by checking.")
            if result["stopped"]:
                notice("warning", "Generation stopped early", result["stopped"])
            elif result["verified"] < result["requested"]:
                notice("warning", "Fewer questions than requested",
                       "Fewer questions than requested passed verification. Unverified questions are never "
                       "shown. Try a larger page range or generate again.")
            if result["was_cut"]:
                notice("info", "Notes were shortened",
                       "Your notes were longer than the size limit, so only the first part was used.")
        if result["verified"]:
            st.button("Start quiz", type="primary", icon=":material/play_arrow:",
                      on_click=open_quiz, args=(result["quiz_set_id"],))


# --------------------------------------------------------------- Take Quiz
def quiz_list_page():
    page_head("Take Quiz", "Your saved quizzes. Open one to answer it one question at a time.")
    sets = [s for s in quiz_database.list_sets(st.session_state.user_id) if s["verified_count"]]
    if not sets:
        with st.container(border=True):
            st.markdown('<div class="empty"><b>No quizzes yet</b>Generate your first quiz from your notes.</div>',
                        unsafe_allow_html=True)
            st.button("Generate a quiz", type="primary", icon=":material/auto_awesome:",
                      on_click=go_to, args=("generate",))
        return
    st.caption(f"{len(sets)} quiz(zes)")
    for saved in sets:
        with st.container(border=True):
            info, button = st.columns([6, 1.1], vertical_alignment="center")
            topic = f'<span class="chip">Topic: {esc(saved["focus"])}</span>' if saved["focus"] else ""
            info.markdown(
                f'<div class="doc"><span class="doc-ic">{icon_html("document")}</span><div class="doc-meta">'
                f'<b>{esc(saved["filename"])}</b><span>Pages {saved["page_start"]}-{saved["page_end"]} · '
                f'{esc(saved["created_at"])}</span></div></div>'
                f'<div class="chips"><span class="chip"><b>{saved["verified_count"]}</b> questions</span>'
                f'<span class="chip">{esc(saved["difficulty"])}</span>'
                f'<span class="chip">{esc(quiz_generator.TYPE_LABELS[saved["question_type"]])}</span>{topic}</div>',
                unsafe_allow_html=True)
            button.button("Open", key=f"open{saved['id']}", icon=":material/play_arrow:", width="stretch",
                          on_click=open_quiz, args=(saved["id"],))
