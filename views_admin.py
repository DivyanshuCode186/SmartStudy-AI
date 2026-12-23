"""Administrator pages: AI Question Quality Report and API Usage. app.py only shows them to admins."""
import csv
import io

import altair as alt
import pandas as pd
import streamlit as st

import config
import pricing
import quiz_database
import usage
from ui_common import (card_title, chart_colors, esc, html_table, notice, page_head, plain, show_source,
                       stat_cards, style_chart)


def _share(part, total):
    return round(100 * part / total) if total else 0


def _bar(percent, css=""):
    return f'<div class="meter {css}"><i style="width:{min(100, max(0, percent))}%"></i></div>'


def _short(text, size=240):
    text = " ".join(str(text or "").split())
    return text if len(text) <= size else text[:size].rstrip() + "..."


def _validation_card(report):
    with st.container(border=True):
        card_title("Validation results",
                   "Every question the AI writes is checked automatically before a student can see it.")
        total = report["generated"]
        if not total:
            st.markdown('<div class="empty"><b>No questions yet</b>Generate a quiz from the Generate Quiz page and '
                        'the validation results will appear here.</div>', unsafe_allow_html=True)
            return
        rows = [("Passed", report["passed_validation"], "ok", "ok"),
                ("Rejected", report["rejected"], "err", "err"),
                ("Flagged by students", report["flagged"], "warn", "warn")]
        html = ""
        for label, count, pill, css in rows:
            html += (f'<div class="vrow"><span><span class="pill {pill}">{esc(label)}</span></span>'
                     f'{_bar(_share(count, total), css)}'
                     f'<span class="vnum">{count}<span>of {total} ({_share(count, total)}%)</span></span></div>')
        st.markdown(html, unsafe_allow_html=True)
        if report["rejection_reasons"]:
            st.markdown("**Why questions were rejected**")
            st.markdown('<div class="chips">' + "".join(
                f'<span class="chip">{esc(r["reason"] or "unknown")} <b>{r["total"]}</b></span>'
                for r in report["rejection_reasons"]) + "</div>", unsafe_allow_html=True)
        st.caption(f"Students reported {report['reported_incorrect']} question(s) as incorrect and "
                   f"{report['reported_bad_source']} as having a bad source reference.")


def _problem_card(report):
    problems = quiz_database.problem_questions()
    rejected, flagged = problems["rejected"], problems["flagged"]
    with st.container(border=True):
        card_title("Problem questions", "Questions that failed validation or that students reported. Newest first.")
        tab_rejected, tab_flagged = st.tabs([f"Rejected ({report['rejected']})",
                                             f"Flagged by students ({report['flagged']})"])
        with tab_rejected:
            if not rejected:
                st.markdown('<div class="empty"><b>No rejected questions</b>Nothing has failed validation.</div>',
                            unsafe_allow_html=True)
            for item in rejected:
                st.markdown(
                    f'<div class="pq"><div class="pq-top"><span class="pill err">Rejected</span>'
                    f'<span class="sub">Question #{item["id"]} · {esc(item["filename"] or "unknown document")}</span></div>'
                    f'<div class="pq-q">{esc(_short(item["question_text"]) or "(no question text was saved)")}</div>'
                    f'<div class="pq-why"><b>Reason:</b> {esc(_short(item["validation_notes"], 300) or "not recorded")}'
                    f'</div></div>', unsafe_allow_html=True)
        with tab_flagged:
            if not flagged:
                st.markdown('<div class="empty"><b>No reports from students</b>Nobody has flagged a question yet.'
                            '</div>', unsafe_allow_html=True)
            for item in flagged:
                kind = {"incorrect": "Incorrect answer", "bad_source": "Bad source reference"}.get(item["kind"],
                                                                                                    item["kind"])
                comment = (f'<div class="pq-why"><b>Student comment:</b> {esc(_short(item["comment"], 300))}</div>'
                           if item["comment"] else "")
                st.markdown(
                    f'<div class="pq"><div class="pq-top"><span class="pill warn">{esc(kind)}</span>'
                    f'<span class="sub">Question #{item["id"]} · {esc(item["filename"] or "unknown document")}</span></div>'
                    f'<div class="pq-q">{esc(_short(item["question_text"]))}</div>{comment}</div>',
                    unsafe_allow_html=True)


def _review_card(question, report):
    with st.container(border=True, key="quality-review"):
        card_title(f"Question #{question['id']}", "Open the original PDF and compare page and lines yourself. Be strict.")
        st.markdown(f'<p class="pq-q" style="margin:.2rem 0 .6rem"><b>{esc(plain(question["question_text"]))}</b></p>',
                    unsafe_allow_html=True)
        rows = []
        for option in question["options"]:
            css = "opt correct" if option["label"] == question["correct_label"] else "opt"
            rows.append(f'<div class="{css}"><span class="lbl">{esc(option["label"])}</span>'
                        f'<span class="tx">{esc(option["text"])}</span></div>')
        if rows:
            st.markdown('<div class="opts">' + "".join(rows) + "</div>", unsafe_allow_html=True)
        label = f"{question['correct_label']}. " if question["correct_label"] else ""
        st.markdown(f'<div class="answer-box"><b>Claimed answer</b>{esc(label + question["correct_answer"])}</div>',
                    unsafe_allow_html=True)
        st.markdown(f'<div class="explain"><b>Explanation</b>{esc(question["explanation"])}</div>',
                    unsafe_allow_html=True)
        show_source(question["source"], style="clean")
        verdict = st.radio("Your verdict", list(quiz_database.VERDICTS), index=None, key=f"verdict{question['id']}",
                           format_func=quiz_database.VERDICTS.get)
        note = st.text_input("Note (optional)", key=f"vnote{question['id']}", max_chars=300)
        if st.button("Save my check", type="primary", disabled=verdict is None, icon=":material/check:"):
            quiz_database.save_review(question["id"], st.session_state.user_id, verdict, note)
            st.rerun()


def quality_page():
    page_head("Quality Report",
              "How good the AI-written questions are. For the administrator or tester: you see question content "
              "from every student's notes here, never their progress.")
    report = quiz_database.quality_report()

    stat_cards([("Questions generated", report["generated"], "all questions the AI wrote", "document"),
                ("Passed validation", report["passed_validation"], "shown to students", "check"),
                ("Rejected", report["rejected"], "failed an automatic check", "error"),
                ("Flagged by students", report["flagged"], "reported a problem", "warn"),
                ("Manually verified", report["reviewed"], f"of {quiz_database.TARGET_TOTAL} required", "target")],
               columns=5)

    _validation_card(report)
    _problem_card(report)

    with st.container(border=True):
        card_title("Manual check results",
                   "Your own checks of questions against the original notes. This decides whether the accuracy "
                   "target is met.")
        stat_cards([("Source reference accuracy",
                     "n/a" if report["source_accuracy"] is None else f"{report['source_accuracy']}%",
                     "not marked 'incorrect source'", "document"),
                    ("Correct answer accuracy",
                     "n/a" if report["answer_accuracy"] is None else f"{report['answer_accuracy']}%",
                     "not marked 'incorrect answer'", "check"),
                    ("Correct and properly sourced", f"{report['review_correct']} of {report['reviewed']}",
                     "fully correct questions", "target")], columns=3)
        status, text = report["target"]
        title, kind = {"met": ("Target met", "success"), "not_met": ("Target not met", "error"),
                       "not_tested": ("Not tested yet", "info")}[status]
        notice(kind, title, text)
        if report["reviewed"]:
            st.markdown('<div class="chips">' + "".join(
                f'<span class="chip">{esc(quiz_database.VERDICTS[v])} <b>{n}</b></span>'
                for v, n in report["verdicts"].items()) + "</div>", unsafe_allow_html=True)
            rows = quiz_database.export_reviews()
            buffer = io.StringIO()
            writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
            st.download_button("Download the manual check report (CSV)", buffer.getvalue(),
                               file_name="manual_quality_check.csv", mime="text/csv",
                               icon=":material/download:")

    st.subheader("Check the next question")
    question = quiz_database.next_unreviewed()
    if not question:
        notice("info", "No unchecked questions left" if report["passed_validation"] else "Nothing to check yet",
               "" if report["passed_validation"] else "Generate a quiz first.")
        return
    st.progress(min(report["reviewed"] / quiz_database.TARGET_TOTAL, 1.0),
                text=f"{report['reviewed']} of {quiz_database.TARGET_TOTAL} required checks done")
    _review_card(question, report)


def _limit_row(title, used, limit, used_text, limit_text):
    """One usage-versus-limit row with a bar and a plain status word."""
    percent = _share(used, limit) if limit else 0
    if limit and used >= limit:
        pill, css, word = "err", "full", "Limit reached"
    elif percent >= 80:
        pill, css, word = "warn", "high", "Close to the limit"
    else:
        pill, css, word = "ok", "", "OK"
    left = max(limit - used, 0) if limit else 0
    st.markdown(
        f'<div class="limit"><div class="lt"><b>{esc(title)}</b><span class="pill {pill}">{esc(word)}</span></div>'
        f'{_bar(percent, css)}<div class="ld">{esc(used_text)} of {esc(limit_text)} used ({percent}%) · '
        f'{esc(f"{left:,}" if isinstance(left, int) else f"{left:,.2f}")} left</div></div>', unsafe_allow_html=True)
    return word != "OK"


def usage_page():
    page_head("API Usage", "How much the AI service has been used, what it costs, and how close you are to the limits.")
    notice("warning", "All costs are estimates",
           "They are calculated from the token counts the AI service reports and the prices in pricing.json. "
           "Your provider's invoice is the real cost.")
    total = usage.overall()
    month = usage.month_totals()
    real_calls = total["calls"] - total["cache_hits"]
    today_rows = usage.today_by_user()
    today_total = sum(r["calls"] for r in today_rows)

    if not real_calls:
        cost_text = "no AI requests yet"
    elif total["cost"] is None:
        cost_text = pricing.money(None)
    else:
        cost_text = pricing.money(total["cost"])
        if total["unpriced"]:
            cost_text += f" for the priced requests; {total['unpriced']} request(s) have no price, so their cost is unknown"
    cost_value = ("none yet" if not real_calls else "unknown" if total["cost"] is None
                  else f"{total['cost']:,.4f}")

    stat_cards([("API requests", real_calls, "requests sent to the AI", "upload"),
                ("Saved-result hits", total["cache_hits"], "reused answers, free", "check"),
                ("Input tokens", f"{total['input_tokens']:,}", "text sent to the AI", "document"),
                ("Output tokens", f"{total['output_tokens']:,}", "text the AI wrote", "document")])
    stat_cards([("Estimated cost, all time", cost_value, pricing.currency() + ", estimate", "info"),
                ("Requests today", today_total, "all students together", "clock"),
                ("Tokens this month", f"{month['tokens']:,}", "input + output", "target")], columns=3)
    st.caption("Estimated cost, all time: " + cost_text)

    unpriced = pricing.unpriced_models()
    near = []
    with st.container(border=True):
        card_title("Limits and what is left",
                   "These limits protect you from a surprise bill. Change them in the .env file.")
        near.append(_limit_row("Tokens this month", month["tokens"], config.MAX_MONTHLY_TOKENS,
                               f"{month['tokens']:,}", f"{config.MAX_MONTHLY_TOKENS:,}"))
        if unpriced:
            notice("info", "Spending limit is not active",
                   "Add prices for " + ", ".join(unpriced) + " to pricing.json to turn on cost estimates and the "
                   "monthly spending limit. Token limits always apply.")
        else:
            near.append(_limit_row("Estimated spend this month", month["cost"], config.MONTHLY_BUDGET,
                                   f"{month['cost']:,.4f} {pricing.currency()}",
                                   f"{config.MONTHLY_BUDGET:,.2f} {pricing.currency()}"))
        daily = config.MAX_AI_REQUESTS_PER_USER_PER_DAY
        st.markdown(f"**AI requests today, per student** (limit {daily} each)")
        if today_rows:
            for row in today_rows:
                near.append(_limit_row(row["username"], row["calls"], daily, str(row["calls"]), str(daily)))
        else:
            st.markdown('<div class="empty"><b>No AI requests today</b>Each student can make '
                        f'{daily} per day.</div>', unsafe_allow_html=True)
    if any(near):
        notice("warning", "Usage is close to a limit",
               "At least one limit above is almost used up. New quizzes may be blocked until it resets.")

    with st.expander("Current limits (change them in .env)"):
        html_table(["Limit", "Value"], [
            ("Questions per request", config.MAX_QUESTIONS_PER_REQUEST),
            ("Pages per request", config.MAX_PAGES_PER_REQUEST),
            ("AI requests per student per day", config.MAX_AI_REQUESTS_PER_USER_PER_DAY),
            ("Monthly estimated spending", f"{config.MONTHLY_BUDGET:,.2f} {pricing.currency()}"),
            ("Monthly tokens", f"{config.MAX_MONTHLY_TOKENS:,}"),
            ("Notes text per request (characters)", f"{config.MAX_TOTAL_CONTEXT_CHARS:,}"),
        ], number_columns=[1])

    days = usage.per_day()
    st.subheader("Requests per day")
    if days:
        frame = pd.DataFrame(days)
        colours = chart_colors()
        bars = alt.Chart(frame).mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, color=colours["correct"],
                                         size=26).encode(
            x=alt.X("day:N", title=None, axis=alt.Axis(labelAngle=-45)),
            y=alt.Y("calls:Q", title="Requests", axis=alt.Axis(tickMinStep=1)),
            tooltip=[alt.Tooltip("day:N", title="Day"), alt.Tooltip("calls:Q", title="Requests"),
                     alt.Tooltip("tokens:Q", title="Tokens", format=",")])
        labels = bars.mark_text(dy=-7, fontSize=11, color=colours["text2"]).encode(text="calls:Q")
        st.altair_chart(style_chart((bars + labels).properties(height=260)), width="stretch", theme=None)
        st.caption("Requests include saved-result hits. The last 14 days with activity are shown.")
    else:
        st.markdown('<div class="empty"><b>No AI requests yet</b>The chart appears after the first quiz is '
                    'generated.</div>', unsafe_allow_html=True)

    def cost_cell(value):
        return "unknown" if value is None or pd.isna(value) else f"≈ {value:,.4f}"

    st.subheader("By student")
    html_table(["Student", "Requests (incl. saved)", "Input tokens", "Output tokens", "Est. cost"],
               [(r["username"], r["calls"], f"{r['input_tokens']:,}", f"{r['output_tokens']:,}", cost_cell(r["cost"]))
                for r in usage.per_user()], number_columns=[1, 2, 3, 4], empty="No AI requests yet.")
    st.subheader("By model and request type")
    html_table(["Provider", "Model", "Purpose", "Requests (incl. saved)", "Input tokens", "Output tokens", "Est. cost"],
               [(r["provider"], r["model"], r["purpose"], r["calls"], f"{r['input_tokens']:,}",
                 f"{r['output_tokens']:,}", cost_cell(r["cost"])) for r in usage.per_model()],
               number_columns=[3, 4, 5, 6], empty="No AI requests yet.")
    st.subheader("Latest requests")
    html_table(["Time", "Student", "Model", "Purpose", "Input", "Output", "Est. cost", "Saved result"],
               [(r["created_at"][:16], r["username"], r["model"], r["purpose"], f"{r['input_tokens']:,}",
                 f"{r['output_tokens']:,}", cost_cell(r["cost"]), "yes" if r["from_cache"] else "no")
                for r in usage.recent()], number_columns=[4, 5, 6], empty="No AI requests yet.")
