"""Home, Upload Notes, My Documents and the saved-document viewer."""
import streamlit as st

import config
import database
import ocr_processor
import pdf_processor
import quiz_database
import study_database
import topics
from ui_common import ICONS, activity_heatmap, go_to, plain, show_numbered

# ---------------------------------------------------------------- Home page
def home_page():
    user_id = st.session_state.user_id
    user = st.session_state.current_user
    first_name = plain(user["name"].split()[0])
    st.markdown(f'<div class="greet"><span>Hi,</span> {first_name}!<br>What do you want to study today?</div>',
                unsafe_allow_html=True)

    summary = study_database.due_summary(user_id)
    stats = study_database.user_stats(user_id, days=84)
    documents = database.list_documents(user_id)
    columns = st.columns(4)
    cards = [("My documents", len(documents), "your uploaded notes"),
             ("Due now", summary["due_now"], f"{summary['overdue']} overdue"),
             ("Accuracy", f"{stats['accuracy']}%", f"{stats['attempts']} answers so far"),
             ("Mastered", stats["mastered"], "questions you know well")]
    for column, (label, value, note) in zip(columns, cards):
        column.markdown(f'<div class="card"><div class="label">{label}</div>'
                        f'<div class="big">{value}</div><div class="note">{note}</div></div>',
                        unsafe_allow_html=True)

    left, right = st.columns([3, 2])
    with left:
        st.markdown('<div class="card"><div class="label">Your study activity, last 12 weeks</div>'
                    + activity_heatmap(stats["daily"])
                    + '<div class="legend">Each square is one day. Brighter means more questions answered.</div></div>',
                    unsafe_allow_html=True)
    with right:
        if summary["due_now"]:
            st.warning(f"⏰ **{summary['due_now']}** question(s) are ready to revise now.")
        else:
            st.success("Nothing is due right now. Nice work!")
        st.button("🔁 Start Revision Today", type="primary", width="stretch", on_click=go_to, args=("revision",))

    first, second, third, fourth = st.columns(4)
    first.button("⬆️ Upload Notes", type="primary", width="stretch", on_click=go_to, args=("upload",))
    second.button("🧠 Generate Quiz", width="stretch", on_click=go_to, args=("generate",))
    third.button("🔁 Revision Today", width="stretch", on_click=go_to, args=("revision",))
    fourth.button("🎯 Weak Topics", width="stretch", on_click=go_to, args=("weak",))

    st.subheader("Recent documents")
    if not documents:
        st.info("No documents yet. Click **Upload Notes** to add your first PDF.")
    for document in documents[:3]:
        document_row(document)
    if len(documents) > 3:
        st.button("See all my documents →", on_click=go_to, args=("documents",))


def document_row(document, deletable=False):
    with st.container(border=True):
        info, view, delete = st.columns([6, 1, 1], vertical_alignment="center")
        badge = "✅ Complete" if document["extraction_status"] == "complete" else "⚠️ Needs review"
        info.markdown(f"**📄 {plain(document['filename'])}**")
        info.caption(f"Subject: {plain(topics.subject_for(document['id']))} · {document['page_count']} page(s) · "
                     f"uploaded {document['upload_date']} · {badge}")
        view.button("View", key=f"view{document['id']}", width="stretch",
                    on_click=go_to, args=("document", document["id"]))
        if deletable:
            with delete.popover("Delete", width="stretch"):
                st.write("This deletes the document, its quizzes and your progress on its questions. "
                         "It cannot be undone.")
                st.button("Yes, delete", key=f"delete{document['id']}",
                          on_click=delete_own_document, args=(document["id"],))


def delete_own_document(document_id):
    if database.get_document_for(st.session_state.user_id, document_id):   # only your own
        database.delete_document(document_id)


# ------------------------------------------------------------ My Documents
def documents_page():
    st.header("📄 My Documents")
    documents = database.list_documents(st.session_state.user_id)
    if not documents:
        st.info("No documents yet. Click **Upload Notes** to add your first PDF.")
        st.button("⬆️ Upload Notes", type="primary", on_click=go_to, args=("upload",))
        return
    st.caption("Only you can see these documents.")
    for document in documents:
        document_row(document, deletable=True)



def upload_page():
    st.button("← Home", on_click=go_to, args=("home",))
    st.header("Upload Notes")
    uploaded = st.file_uploader(
        f"Choose a PDF (up to {config.MAX_FILE_SIZE_MB} MB)", type=["pdf"])
    if uploaded is None:
        st.session_state.pop("work", None)
        return

    pdf_bytes = uploaded.getvalue()
    try:
        info = pdf_processor.validate_pdf(uploaded.name, pdf_bytes)
    except pdf_processor.PDFError as error:
        st.session_state.pop("work", None)
        st.error(str(error))
        return

    name_box, pages_box, size_box = st.columns([3, 1, 1])
    name_box.markdown(f"**File name**  \n{plain(uploaded.name)}")
    pages_box.metric("Pages", info["page_count"])
    size_box.metric("Size", f"{len(pdf_bytes) / 1024 / 1024:.2f} MB")
    if info["repaired"]:
        st.warning("This PDF was damaged and has been partly repaired. Check every page carefully.")

    owner = st.session_state.user_id
    digest = database.file_hash(pdf_bytes, owner)
    existing = database.find_by_hash(digest)
    if existing:
        st.success(f"This PDF is saved (document ID {existing['id']}).")
        st.button("Open saved document", on_click=go_to, args=("document", existing["id"]))
        return

    # "work" remembers the extraction while you click around the page
    work = st.session_state.get("work")
    if work is None or work["hash"] != digest:
        if not st.button("🔍 Extract text", type="primary"):
            return
        bar = st.progress(0.0, text="Starting...")
        pages = pdf_processor.extract_document(
            pdf_bytes,
            on_progress=lambda done, total: bar.progress(done / total, text=f"Read page {done} of {total}"))
        st.session_state.work = {"hash": digest, "pages": pages, "candidate": None}
        st.rerun()

    preview_and_save(uploaded.name, pdf_bytes, work)


def preview_and_save(filename, pdf_bytes, work):
    pages = work["pages"]
    problems = [p for p in pages if p["status"] != "ok"]

    st.subheader("Preview before saving")
    st.write(f"Typed pages: **{sum(p['method'] == 'text' for p in pages)}** · "
             f"OCR pages: **{sum(p['method'] == 'ocr' for p in pages)}** · "
             f"Pages with warnings: **{len(problems)}**")
    for page in problems:
        st.warning(f"Page {page['page_number']}: {page['warning']}")

    index = st.selectbox(
        "Page to preview", range(len(pages)),
        format_func=lambda i: f"{ICONS[pages[i]['status']]} Page {i + 1} "
                              f"({'OCR' if pages[i]['method'] == 'ocr' else 'typed text'})")
    page = pages[index]
    if page["confidence"] is not None:
        st.caption(f"OCR confidence: {page['confidence']}%")
    show_numbered(pdf_processor.numbered_lines(page["lines"]))
    retry_panel(pdf_bytes, work, index)

    st.divider()
    subject = st.text_input("Subject of these notes (optional)", key=f"subject-{work['hash']}", max_chars=80,
                            placeholder="e.g. Operating Systems  (default: the file name)")
    has_text = any(pdf_processor.numbered_lines(p["lines"]) for p in pages)
    accepted = True
    if not has_text:
        st.error("No text could be extracted from any page, so this document cannot be saved. "
                 "Retry OCR or upload a clearer scan.")
    elif problems:
        numbers = ", ".join(str(p["page_number"]) for p in problems)
        accepted = st.checkbox(
            f"I checked page(s) {numbers} and want to save even though text may be missing or wrong.",
            key=f"accept-{work['hash']}-{numbers}")

    if st.button("💾 Save to library", type="primary", disabled=not (has_text and accepted)):
        document_id = database.save_document(filename, pdf_bytes, pages, st.session_state.user_id)
        topics.set_subject(document_id, subject)
        st.session_state.pop("work", None)
        go_to("document", document_id)
        st.rerun()


def retry_panel(pdf_bytes, work, index):
    page_number = index + 1
    with st.expander("🔁 Retry OCR on this page", expanded=work["pages"][index]["status"] != "ok"):
        first, second = st.columns(2)
        dpi = first.select_slider("Image quality (DPI)", [200, 300, 400], value=400)
        rotate = second.selectbox("Rotate clockwise (for sideways scans)", [0, 90, 180, 270])
        mode = first.selectbox(
            "Page layout", [3, 6, 11], index=1,
            format_func={3: "Automatic", 6: "One block of text", 11: "Scattered text"}.get)
        enhance = second.checkbox("Boost contrast (faded photocopies)", value=True)

        if st.button("Run OCR again"):
            with st.spinner("Reading the page..."):
                try:
                    result = pdf_processor.retry_ocr(
                        pdf_bytes, page_number, dpi=dpi, rotate=rotate,
                        page_mode=mode, enhance=enhance)
                    work["candidate"] = result
                except ocr_processor.OCRError as error:
                    work["candidate"] = None
                    st.error(str(error))

        candidate = work["candidate"]
        if candidate and candidate["page_number"] == page_number:
            st.markdown("**New result** (your current text is unchanged until you accept)")
            show_numbered(pdf_processor.numbered_lines(candidate["lines"]))
            if candidate["warning"]:
                st.warning(candidate["warning"])
            use, keep = st.columns(2)
            if use.button("Use new result", disabled=not pdf_processor.count_chars(candidate["lines"])):
                work["pages"][index] = candidate
                work["candidate"] = None
                st.rerun()
            if keep.button("Keep current text"):
                work["candidate"] = None
                st.rerun()

def document_page():
    st.button("← Home", on_click=go_to, args=("home",))
    document = database.get_document_for(st.session_state.user_id, st.session_state.document_id)
    if not document:
        st.error("Document not found.")
        return
    st.header(f"📄 {plain(document['filename'])}")
    st.caption(f"Document ID {document['id']} · {document['page_count']} page(s) · "
               f"uploaded {document['upload_date']} · {document['extraction_status']}")

    pages = database.get_pages(document["id"])
    index = st.selectbox("Page", range(len(pages)),
                         format_func=lambda i: f"{ICONS[pages[i]['status']]} Page {i + 1}")
    if pages[index]["warning"]:
        st.warning(pages[index]["warning"])
    rows = database.get_lines(document["id"], index + 1)
    show_numbered([(row["line_number"], row["text"]) for row in rows])
    st.download_button("Download all extracted text", document["full_text"],
                       file_name=f"document_{document['id']}.txt", on_click="ignore")
