"""Checks the uploaded PDF and extracts its text page by page."""
import pymupdf

import config
import ocr_processor

LIGATURES = {"\ufb00": "ff", "\ufb01": "fi", "\ufb02": "fl", "\ufb03": "ffi", "\ufb04": "ffl"}


class PDFError(Exception):
    """Raised with a message that is safe to show to the student."""


def validate_pdf(filename, pdf_bytes):
    """Check the file. Returns {'page_count', 'repaired'} or raises PDFError."""
    if not filename.lower().endswith(".pdf"):
        raise PDFError("Only .pdf files are allowed.")
    if not pdf_bytes:
        raise PDFError("This file is empty.")
    if len(pdf_bytes) > config.MAX_FILE_SIZE_MB * 1024 * 1024:
        raise PDFError(f"The file is larger than {config.MAX_FILE_SIZE_MB} MB.")
    # Every real PDF has "%PDF-" near the start. Renaming a .docx does not add it.
    if b"%PDF-" not in pdf_bytes[:1024]:
        raise PDFError("This is not a real PDF file (it may be another file renamed to .pdf).")

    try:
        with pymupdf.open(stream=pdf_bytes, filetype="pdf") as document:
            if document.needs_pass:
                raise PDFError("This PDF is password protected. Remove the password and upload again.")
            page_count = document.page_count
            repaired = document.is_repaired
            if page_count == 0:
                raise PDFError("This PDF is corrupted or has no pages.")
            if page_count > config.MAX_PAGES:
                raise PDFError(f"This PDF has {page_count} pages. The limit is {config.MAX_PAGES}.")
            document.load_page(0)  # fails early on badly damaged files
    except PDFError:
        raise
    except Exception as error:
        raise PDFError("This PDF is corrupted and cannot be opened.") from error

    return {"page_count": page_count, "repaired": repaired}


def clean_text(text):
    for symbol, letters in LIGATURES.items():
        text = text.replace(symbol, letters)
    return text.replace("\x00", "").replace("\xa0", " ").rstrip()


def count_chars(lines):
    """Count letters and digits only, so dots and dashes do not count as text."""
    return sum(character.isalnum() for line in lines for character in line)


def extract_native_lines(page):
    """Method A: read the real text stored in the PDF using PyMuPDF."""
    lines = []
    for block in page.get_text("dict")["blocks"]:
        if block["type"] != 0:  # 0 = text, 1 = image
            continue
        block_lines = []
        previous_box = None
        for line in block["lines"]:
            text = clean_text("".join(span["text"] for span in line["spans"]))
            if not text.strip():
                continue
            box = line["bbox"]  # (left, top, right, bottom)
            # A bullet and its sentence are often stored separately: join them
            same_row = (
                previous_box is not None
                and abs((box[1] + box[3]) - (previous_box[1] + previous_box[3])) / 2
                < (box[3] - box[1]) / 2
                and box[0] >= previous_box[2] - 1
            )
            if same_row:
                block_lines[-1] += " " + text.lstrip()
            else:
                block_lines.append(text)
            previous_box = box
        if block_lines:
            if lines:
                lines.append("")  # blank line between paragraphs
            lines.extend(block_lines)
    return lines


def is_mostly_picture(page):
    """True when images cover more than half of the page (typical for scans)."""
    page_area = abs(page.rect.get_area())
    if not page_area:
        return False
    covered = sum(abs((pymupdf.Rect(info["bbox"]) & page.rect).get_area())
                  for info in page.get_image_info())
    return covered / page_area > 0.5


def needs_ocr(native_lines, mostly_picture):
    chars = count_chars(native_lines)
    if chars < config.MIN_NATIVE_CHARS:
        return True
    if mostly_picture and chars < config.MIN_CHARS_ON_SCANNED:
        return True
    # Broken fonts produce many "unknown character" symbols
    return "".join(native_lines).count("\ufffd") > chars * 0.1


def make_page(page_number, lines, method, confidence=None, error=None):
    """Build the result for one page and decide whether to warn the student."""
    chars = count_chars(lines)
    status, warning = "ok", ""

    if error:
        status = "warning" if chars else "unreadable"
        warning = error
    elif chars == 0:
        status = "unreadable"
        warning = "No readable text was found. The page may be blank, a drawing, or a poor scan."
    elif method == "ocr" and chars < config.MIN_OCR_CHARS:
        status = "warning"
        warning = "OCR found very little text. Please compare with the original page."
    elif method == "ocr" and confidence is not None and confidence < config.MIN_OCR_CONFIDENCE:
        status = "warning"
        warning = f"OCR is unsure about this page (confidence {confidence}%). Check for mistakes."

    return {
        "page_number": page_number,
        "lines": lines,
        "method": method,  # "text" or "ocr"
        "confidence": confidence,
        "status": status,  # "ok", "warning" or "unreadable"
        "warning": warning,
    }


def longest_side(pdf_bytes, page_number):
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as document:
        rect = document.load_page(page_number - 1).rect
        return max(rect.width, rect.height)


def extract_page(page, pdf_bytes, page_number):
    native_lines = extract_native_lines(page)
    if not needs_ocr(native_lines, is_mostly_picture(page)):
        return make_page(page_number, native_lines, "text")

    # Method B: the page looks scanned, so use OCR
    try:
        ocr_lines, confidence = ocr_processor.ocr_page(
            pdf_bytes, page_number, max(page.rect.width, page.rect.height))
    except ocr_processor.OCRError as error:
        method = "text" if count_chars(native_lines) else "ocr"
        return make_page(page_number, native_lines, method, error=str(error))

    # Keep whichever method found more text
    if count_chars(ocr_lines) > count_chars(native_lines):
        return make_page(page_number, ocr_lines, "ocr", confidence)
    if count_chars(native_lines):
        return make_page(page_number, native_lines, "text")
    return make_page(page_number, [], "ocr", confidence)


def extract_document(pdf_bytes, on_progress=None):
    """Extract every page. on_progress(done, total) updates the progress bar."""
    pages = []
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as document:
        total = document.page_count
        for index in range(total):
            page_number = index + 1
            try:
                result = extract_page(document.load_page(index), pdf_bytes, page_number)
            except Exception as error:  # one bad page must not stop the others
                result = make_page(page_number, [], "text",
                                   error=f"This page is damaged and could not be read: {error}")
            pages.append(result)
            if on_progress:
                on_progress(page_number, total)
    return pages


def retry_ocr(pdf_bytes, page_number, **options):
    """Run OCR again on one page with different settings."""
    lines, confidence = ocr_processor.ocr_page(
        pdf_bytes, page_number, longest_side(pdf_bytes, page_number), **options)
    return make_page(page_number, lines, "ocr", confidence)


def numbered_lines(lines):
    """Turn lines into [(line_number, text)]. Blank lines get no number."""
    return list(enumerate((line for line in lines if line.strip()), start=1))
