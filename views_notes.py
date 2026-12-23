"""Home, Upload Notes, My Documents and the saved-document viewer."""
import streamlit as st

import config
import database
import ocr_processor
import pdf_processor
import quiz_database
import study_database
import topics
from ui_common import (activity_heatmap, esc, go_to, heat_legend, icon_html, plain,
                       show_numbered)

# ---------------------------------------------------------------- Home page
def home_page():
    user_id = st.session_state.user_id
    user = st.session_state.current_user
    first_name = esc(user["name"].split()[0])
    summary = study_database.due_summary(user_id)
    stats = study_database.user_stats(user_id, days=84)
    documents = database.list_documents(user_id)

    # 1. Welcome
    if not documents:
        subtitle = "Upload your first notes to get quizzes with the exact page and line as proof."
    elif summary["due_now"]:
        subtitle = f"{summary['due_now']} question(s) are ready to revise. A short session keeps them fresh."
    else:
        subtitle = "Nothing is due right now. Take a quiz or add new notes to keep going."
    with st.container(key="home-hero"):
        st.markdown(f'<div class="hero-label">Welcome back</div><div class="hero-title">Hi, {first_name}</div>'
                    f'<div class="hero-sub">{subtitle}</div>', unsafe_allow_html=True)
        if not documents:
            st.button("Upload notes", key="home_start", type="primary", icon=":material/upload_file:",
                      on_click=go_to, args=("upload",))
        else:
            st.button("Start studying", key="home_start", type="primary", icon=":material/play_arrow:",
                      on_click=go_to, args=("revision" if summary["due_now"] else "quizzes",))

    # 2. Statistics (the same four numbers as before)
    cards = [("My documents", len(documents), "your uploaded notes", "document"),
             ("Due now", summary["due_now"], f"{summary['overdue']} overdue", "clock"),
             ("Accuracy", f"{stats['accuracy']}%", f"{stats['attempts']} answers so far", "target"),
             ("Mastered", stats["mastered"], "questions you know well", "check")]
    st.markdown('<div class="stats">' + "".join(
        f'<div class="stat"><div class="stat-top"><span class="stat-label">{label}</span>'
        f'<span class="stat-ic">{icon_html(icon)}</span></div>'
        f'<div class="stat-value">{value}</div><div class="stat-note">{note}</div></div>'
        for label, value, note, icon in cards) + '</div>', unsafe_allow_html=True)

    # 3. Revision + quick actions
    left, right = st.columns([3, 2], gap="medium")
    with left, st.container(border=True, key="home-revision"):
        if summary["due_now"]:
            st.markdown(f'<div class="panel-title">Revision today</div>'
                        f'<div class="rev-big">{summary["due_now"]}<span>question(s) due now</span></div>'
                        f'<div class="rev-sub">{summary["overdue"]} overdue · {summary["later_today"]} more later today</div>',
                        unsafe_allow_html=True)
        else:
            later = f" {summary['later_today']} more are due later today." if summary["later_today"] else ""
            st.markdown('<div class="panel-title">Revision today</div><div class="rev-big">All caught up</div>'
                        f'<div class="rev-sub">Nothing is due right now. Nice work!{later}</div>',
                        unsafe_allow_html=True)
        st.button("Start Revision Today", type="primary", icon=":material/event_repeat:",
                  on_click=go_to, args=("revision",))
    with right, st.container(border=True, key="home-actions"):
        st.markdown('<div class="panel-title">Quick actions</div><div class="panel-sub">Jump straight to a task.</div>',
                    unsafe_allow_html=True)
        first, second = st.columns(2)
        first.button("Upload Notes", width="stretch", icon=":material/upload_file:", on_click=go_to, args=("upload",))
        second.button("Generate Quiz", width="stretch", icon=":material/auto_awesome:", on_click=go_to, args=("generate",))
        third, fourth = st.columns(2)
        third.button("Revision Today", width="stretch", icon=":material/event_repeat:", on_click=go_to, args=("revision",))
        fourth.button("Weak Topics", width="stretch", icon=":material/target:", on_click=go_to, args=("weak",))

    # 4. Recent documents + 5. Activity
    left, right = st.columns([3, 2], gap="medium")
    with left, st.container(border=True, key="home-docs"):
        st.markdown('<div class="panel-title">Recent documents</div>', unsafe_allow_html=True)
        if not documents:
            st.markdown('<div class="empty"><b>No documents yet</b>Click <b style="display:inline">Upload Notes</b> '
                        'to add your first PDF.</div>', unsafe_allow_html=True)
        for document in documents[:3]:
            recent_document_row(document)
        if len(documents) > 3:
            st.button("See all my documents", type="tertiary", icon=":material/arrow_forward:",
                      icon_position="right", on_click=go_to, args=("documents",))
    with right, st.container(border=True, key="home-activity"):
        st.markdown('<div class="panel-title">Study activity</div><div class="panel-sub">Last 12 weeks</div>'
                    + activity_heatmap(stats["daily"]) + heat_legend(), unsafe_allow_html=True)


def recent_document_row(document):
    """Home-page version of a document row (My Documents keeps using document_row)."""
    info, view = st.columns([5, 1.2], vertical_alignment="center")
    pill = ('<span class="pill ok">Complete</span>' if document["extraction_status"] == "complete"
            else '<span class="pill warn">Needs review</span>')
    info.markdown(
        f'<div class="doc"><span class="doc-ic">{icon_html("document")}</span><div class="doc-meta">'
        f'<b>{esc(document["filename"])}</b><span>{esc(topics.subject_for(document["id"]))} · '
        f'{document["page_count"]} page(s) · {esc(document["upload_date"])}</span></div>{pill}</div>',
        unsafe_allow_html=True)
    view.button("View", key=f"view{document['id']}", width="stretch",
                on_click=go_to, args=("document", document["id"]))


STATUS_SUFFIX = {"ok": "", "warning": " (warning)", "unreadable": " (unreadable)"}


def status_pill(document):
    return ('<span class="pill ok">Complete</span>' if document["extraction_status"] == "complete"
            else '<span class="pill warn">Needs review</span>')


def page_head(title, subtitle):
    st.markdown(f'<div class="page-head"><h1 class="page-title">{esc(title)}</h1>'
                f'<p class="page-sub">{esc(subtitle)}</p></div>', unsafe_allow_html=True)


def document_row(document, deletable=False):
    with st.container(border=True):
        info, view, delete = st.columns([6, 1.1, 1.1], vertical_alignment="center")
        info.markdown(
            f'<div class="doc"><span class="doc-ic">{icon_html("document")}</span><div class="doc-meta">'
            f'<b>{esc(document["filename"])}</b><span>{esc(topics.subject_for(document["id"]))} · '
            f'{document["page_count"]} page(s) · uploaded {esc(document["upload_date"])}</span></div>'
            f'{status_pill(document)}</div>', unsafe_allow_html=True)
        view.button("View", key=f"view{document['id']}", width="stretch", icon=":material/visibility:",
                    on_click=go_to, args=("document", document["id"]))
        if deletable:
            with delete.popover("Delete", width="stretch", icon=":material/delete:"):
                st.write("This deletes the document, its quizzes and your progress on its questions. "
                         "It cannot be undone.")
                st.button("Yes, delete", key=f"delete{document['id']}",
                          on_click=delete_own_document, args=(document["id"],))


def delete_own_document(document_id):
    if database.get_document_for(st.session_state.user_id, document_id):   # only your own
        database.delete_document(document_id)


# ------------------------------------------------------------ My Documents
def documents_page():
    documents = database.list_documents(st.session_state.user_id)
    page_head("My Documents", "Your uploaded notes. Only you can see these documents.")
    if not documents:
        with st.container(border=True):
            st.markdown(f'<div class="empty"><b>No documents yet</b>Upload a PDF of your notes to get started. '
                        f'Typed and scanned PDFs both work.</div>', unsafe_allow_html=True)
            st.button("Upload Notes", type="primary", icon=":material/upload_file:",
                      on_click=go_to, args=("upload",))
        return
    st.caption(f"{len(documents)} document(s)")
    with st.container(key="doc-list"):
        for document in documents:
            document_row(document, deletable=True)


def file_card(name, detail, pill, done=False):
    css = "filecard done" if done else "filecard"
    st.markdown(f'<div class="{css}"><span class="doc-ic">{icon_html("document")}</span><div class="fc-meta">'
                f'<b>{esc(name)}</b><span>{detail}</span></div>{pill}</div>', unsafe_allow_html=True)


def upload_page():
    st.button("Home", icon=":material/arrow_back:", on_click=go_to, args=("home",))
    page_head("Upload Notes", "Add a PDF of your notes. Every quiz question will point back to its page and line.")
    st.markdown(
        '<div class="steps"><div class="step"><i>1</i><div><b>Choose a PDF</b>Typed or scanned</div></div>'
        '<div class="step"><i>2</i><div><b>Extract the text</b>Scanned pages are read with OCR</div></div>'
        '<div class="step"><i>3</i><div><b>Check and save</b>Review the pages before saving</div></div></div>',
        unsafe_allow_html=True)
    with st.container(border=True, key="upload-drop"):
        st.markdown(f'<div class="chips" style="margin:0 0 .8rem"><span class="chip"><b>PDF</b> files only</span>'
                    f'<span class="chip">Typed text and scanned pages (OCR)</span>'
                    f'<span class="chip">Up to <b>{config.MAX_FILE_SIZE_MB} MB</b></span></div>',
                    unsafe_allow_html=True)
        st.markdown('<div class="drop-hint"><b>Drag and drop your PDF into the box below</b>, '
                    'or use the Upload button to pick it from your device.</div>', unsafe_allow_html=True)
        uploaded = st.file_uploader(
            f"Choose a PDF (up to {config.MAX_FILE_SIZE_MB} MB)", type=["pdf"])
    if uploaded is None:
        st.session_state.pop("work", None)
        return

    pdf_bytes = uploaded.getvalue()
    size = f"{len(pdf_bytes) / 1024 / 1024:.2f} MB"
    try:
        info = pdf_processor.validate_pdf(uploaded.name, pdf_bytes)
    except pdf_processor.PDFError as error:
        st.session_state.pop("work", None)
        file_card(uploaded.name, size, '<span class="pill err">Rejected</span>')
        st.error(str(error))
        return

    owner = st.session_state.user_id
    digest = database.file_hash(pdf_bytes, owner)
    existing = database.find_by_hash(digest)
    work = st.session_state.get("work")
    detail = f'{info["page_count"]} page(s) · {size}'
    if existing:
        file_card(uploaded.name, detail, '<span class="pill ok">Already saved</span>', done=True)
    elif work is not None and work["hash"] == digest:
        file_card(uploaded.name, detail, '<span class="pill ok">Text extracted</span>', done=True)
    else:
        file_card(uploaded.name, detail, '<span class="pill info">Ready to extract</span>')
    if info["repaired"]:
        st.warning("This PDF was damaged and has been partly repaired. Check every page carefully.")

    if existing:
        st.success(f"This PDF is saved (document ID {existing['id']}).")
        st.button("Open saved document", icon=":material/open_in_new:", on_click=go_to,
                  args=("document", existing["id"]))
        return

    # "work" remembers the extraction while you click around the page
    work = st.session_state.get("work")
    if work is None or work["hash"] != digest:
        if not st.button("Extract text", type="primary", icon=":material/search:"):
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
    st.markdown(f'<div class="chips" style="margin:0 0 .8rem">'
                f'<span class="chip">Typed pages <b>{sum(p["method"] == "text" for p in pages)}</b></span>'
                f'<span class="chip">OCR pages <b>{sum(p["method"] == "ocr" for p in pages)}</b></span>'
                f'<span class="chip">Pages with warnings <b>{len(problems)}</b></span></div>',
                unsafe_allow_html=True)
    for page in problems:
        st.warning(f"Page {page['page_number']}: {page['warning']}")

    index = st.selectbox(
        "Page to preview", range(len(pages)),
        format_func=lambda i: f"Page {i + 1} ({'OCR' if pages[i]['method'] == 'ocr' else 'typed text'})"
                              f"{STATUS_SUFFIX[pages[i]['status']]}")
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

    if st.button("Save to library", type="primary", icon=":material/save:", disabled=not (has_text and accepted)):
        document_id = database.save_document(filename, pdf_bytes, pages, st.session_state.user_id)
        topics.set_subject(document_id, subject)
        st.session_state.pop("work", None)
        go_to("document", document_id)
        st.rerun()


def retry_panel(pdf_bytes, work, index):
    page_number = index + 1
    with st.expander("Retry OCR on this page", icon=":material/refresh:", expanded=work["pages"][index]["status"] != "ok"):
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
    back, library, _ = st.columns([1, 1.3, 4])
    back.button("Home", icon=":material/arrow_back:", on_click=go_to, args=("home",), width="stretch")
    library.button("My Documents", icon=":material/description:", key="viewer-library",
                   on_click=go_to, args=("documents",), width="stretch")
    document = database.get_document_for(st.session_state.user_id, st.session_state.document_id)
    if not document:
        st.error("Document not found.")
        return
    st.markdown(
        f'<div class="page-head"><h1 class="page-title">{esc(document["filename"])}</h1>'
        f'<div class="chips"><span class="chip">{icon_html("document", "#667085", 14)}'
        f'<b>{esc(topics.subject_for(document["id"]))}</b></span>'
        f'<span class="chip">{document["page_count"]} page(s)</span>'
        f'<span class="chip">Uploaded {esc(document["upload_date"])}</span>'
        f'<span class="chip">Document ID {document["id"]}</span>{status_pill(document)}</div></div>',
        unsafe_allow_html=True)

    pages = database.get_pages(document["id"])
    pick, download = st.columns([3, 2], vertical_alignment="bottom")
    with pick:
        index = st.selectbox("Page", range(len(pages)),
                             format_func=lambda i: f"Page {i + 1}{STATUS_SUFFIX[pages[i]['status']]}")
    download.download_button("Download all extracted text", document["full_text"], icon=":material/download:",
                             file_name=f"document_{document['id']}.txt", on_click="ignore", width="stretch")
    with st.container(key="viewer-reading"):
        if pages[index]["warning"]:
            st.warning(pages[index]["warning"])
        rows = database.get_lines(document["id"], index + 1)
        show_numbered([(row["line_number"], row["text"]) for row in rows])
