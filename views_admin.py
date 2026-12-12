"""Administrator pages: AI Question Quality Report and API Usage. app.py only shows them to admins."""
import csv
import io

import pandas as pd
import streamlit as st

import config
import pricing
import quiz_database
import usage
from ui_common import plain, show_source


def quality_page():
    st.header("📊 AI Question Quality Report")
    st.caption("For the administrator / tester. You can see question content from every student's notes here "
               "(never their progress).")
    report = quiz_database.quality_report()

    columns = st.columns(5)
    columns[0].metric("Questions generated", report["generated"], border=True)
    columns[1].metric("Passed automated validation", report["passed_validation"], border=True)
    columns[2].metric("Rejected", report["rejected"], border=True)
    columns[3].metric("Flagged by students", report["flagged"], border=True)
    columns[4].metric("Manually verified", report["reviewed"], border=True)
    if report["rejection_reasons"]:
        st.caption("Rejected because: " + ", ".join(f"{r['reason']} ({r['total']})" for r in report["rejection_reasons"]))
    st.caption(f"Student reports: {report['reported_incorrect']} 'incorrect', "
               f"{report['reported_bad_source']} 'bad source reference'.")

    st.subheader("Manual check results")
    first, second, third = st.columns(3)
    first.metric("Source reference accuracy",
                 "n/a" if report["source_accuracy"] is None else f"{report['source_accuracy']}%", border=True,
                 help="Share of manually checked questions NOT marked 'incorrect source reference'")
    second.metric("Correct answer accuracy",
                  "n/a" if report["answer_accuracy"] is None else f"{report['answer_accuracy']}%", border=True,
                  help="Share of manually checked questions NOT marked 'incorrect answer'")
    third.metric("Correct AND properly sourced", f"{report['review_correct']} of {report['reviewed']}", border=True)
    status, text = report["target"]
    {"met": st.success, "not_met": st.error, "not_tested": st.info}[status](text)
    if report["reviewed"]:
        st.write("Verdicts: " + " · ".join(f"{quiz_database.VERDICTS[v]}: {n}" for v, n in report["verdicts"].items()))
        rows = quiz_database.export_reviews()
        buffer = io.StringIO()
        writer = csv.DictWriter(buffer, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
        st.download_button("⬇️ Download the manual check report (CSV)", buffer.getvalue(),
                           file_name="manual_quality_check.csv", mime="text/csv")

    st.subheader("Check the next question")
    question = quiz_database.next_unreviewed()
    if not question:
        st.write("No unchecked questions left." if report["passed_validation"] else "Generate a quiz first.")
        return
    st.progress(min(report["reviewed"] / quiz_database.TARGET_TOTAL, 1.0),
                text=f"{report['reviewed']} of {quiz_database.TARGET_TOTAL} required checks done")
    with st.container(border=True):
        st.markdown(f"**Question #{question['id']}:** {plain(question['question_text'])}")
        for option in question["options"]:
            st.markdown(f"- {option['label']}. {plain(option['text'])}")
        label = f"{question['correct_label']}. " if question["correct_label"] else ""
        st.markdown(f"**Claimed answer:** {plain(label + question['correct_answer'])}")
        st.markdown(f"**Explanation:** {plain(question['explanation'])}")
        show_source(question["source"])
        st.caption("Open the original PDF and compare page and lines yourself. Be strict.")
        verdict = st.radio("Your verdict", list(quiz_database.VERDICTS), index=None, key=f"verdict{question['id']}",
                           format_func=quiz_database.VERDICTS.get)
        note = st.text_input("Note (optional)", key=f"vnote{question['id']}", max_chars=300)
        if st.button("Save my check", type="primary", disabled=verdict is None):
            quiz_database.save_review(question["id"], st.session_state.user_id, verdict, note)
            st.rerun()


def usage_page():
    st.header("💰 API Usage")
    st.warning("All costs on this page are **ESTIMATES** calculated from the token counts the AI service reports "
               "and the prices you entered in `pricing.json`. Your provider's invoice is the real cost.")
    total = usage.overall()
    month = usage.month_totals()
    columns = st.columns(4)
    columns[0].metric("API requests", total["calls"] - total["cache_hits"], border=True)
    columns[1].metric("Saved-result hits (free)", total["cache_hits"], border=True)
    columns[2].metric("Input tokens", f"{total['input_tokens']:,}", border=True)
    columns[3].metric("Output tokens", f"{total['output_tokens']:,}", border=True)
    real_calls = total["calls"] - total["cache_hits"]
    if not real_calls:
        cost_text = "no AI requests yet"
    elif total["cost"] is None:
        cost_text = pricing.money(None)
    else:
        cost_text = pricing.money(total["cost"])
        if total["unpriced"]:
            cost_text += f" for the priced requests; {total['unpriced']} request(s) have no price, so their cost is unknown"
    st.write(f"**Estimated cost, all time:** {cost_text}")

    st.subheader("This month vs. limits")
    st.write(f"Tokens: **{month['tokens']:,}** of {config.MAX_MONTHLY_TOKENS:,}")
    st.progress(min(month["tokens"] / config.MAX_MONTHLY_TOKENS, 1.0))
    unpriced = pricing.unpriced_models()
    if unpriced:
        st.info("Spending limit inactive for: " + ", ".join(unpriced) + ". Add their prices to `pricing.json` "
                "to enable cost estimates and the monthly spending limit. Token limits always apply.")
    else:
        st.write(f"Estimated spend: **{month['cost']:,.4f} {pricing.currency()}** of {config.MONTHLY_BUDGET:,.2f}")
        st.progress(min(month["cost"] / config.MONTHLY_BUDGET, 1.0) if config.MONTHLY_BUDGET else 0.0)

    with st.expander("Current limits (change them in .env)"):
        st.table(pd.DataFrame([
            ("Questions per request", config.MAX_QUESTIONS_PER_REQUEST),
            ("Pages per request", config.MAX_PAGES_PER_REQUEST),
            ("AI requests per student per day", config.MAX_AI_REQUESTS_PER_USER_PER_DAY),
            ("Monthly estimated spending", f"{config.MONTHLY_BUDGET:,.2f} {pricing.currency()}"),
            ("Monthly tokens", f"{config.MAX_MONTHLY_TOKENS:,}"),
            ("Notes text per request (characters)", f"{config.MAX_TOTAL_CONTEXT_CHARS:,}"),
        ], columns=["Limit", "Value"]).astype(str).set_index("Limit"))

    def show(title, rows, empty):
        st.subheader(title)
        if rows:
            frame = pd.DataFrame(rows)
            if "cost" in frame:
                frame["cost"] = frame["cost"].map(lambda c: "unknown" if pd.isna(c) else f"≈ {c:,.4f}")
                frame = frame.rename(columns={"cost": "est. cost"})
            st.dataframe(frame, hide_index=True, width="stretch")
        else:
            st.caption(empty)

    show("By student", usage.per_user(), "No AI requests yet.")
    show("By model and request type", usage.per_model(), "No AI requests yet.")
    days = usage.per_day()
    if days:
        st.subheader("Requests per day")
        st.bar_chart(pd.DataFrame(days).set_index("day")[["calls"]])
    show("Latest requests", usage.recent(), "No AI requests yet.")
