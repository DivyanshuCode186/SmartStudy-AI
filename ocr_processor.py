"""OCR = reading text from a picture. Used for scanned pages."""
import pytesseract
from pdf2image import convert_from_bytes
from PIL import ImageOps

import config


class OCRError(Exception):
    """Raised with a message that is safe to show to the student."""


def check_ocr_setup(language=config.OCR_LANGUAGE):
    """Return a list of problems. An empty list means OCR is ready."""
    problems = []
    tesseract = config.find_tesseract()
    if not tesseract:
        problems.append("Tesseract OCR was not found. See README.md, step 2.")
    else:
        pytesseract.pytesseract.tesseract_cmd = tesseract
        try:
            installed = pytesseract.get_languages(config="")
            missing = [code for code in language.split("+") if code not in installed]
            if missing:
                problems.append(f"Tesseract language data is missing: {', '.join(missing)}")
        except Exception as error:
            problems.append(f"Tesseract could not start: {error}")
    if not config.find_poppler():
        problems.append("Poppler was not found. See README.md, step 3.")
    return problems


def page_to_image(pdf_bytes, page_number, dpi, page_longest_side_points):
    """Convert ONE PDF page into a picture (page_number starts at 1)."""
    # A PDF measures pages in points (72 points = 1 inch)
    largest_safe_dpi = int(config.MAX_IMAGE_SIDE * 72 / max(page_longest_side_points, 1))
    images = convert_from_bytes(
        pdf_bytes,
        dpi=max(30, min(dpi, largest_safe_dpi)),
        first_page=page_number,
        last_page=page_number,
        poppler_path=config.find_poppler(),
    )
    if not images:
        raise OCRError("The page could not be converted into an image.")
    return images[0]


def image_to_lines(image, language, page_mode):
    """Run Tesseract. Returns (list_of_lines, average_confidence).

    A blank string "" in the list marks a paragraph break.
    """
    data = pytesseract.image_to_data(
        image,
        lang=language,
        config=f"--psm {page_mode}",
        timeout=config.OCR_TIMEOUT_SECONDS,
        output_type=pytesseract.Output.DICT,
    )

    lines = []
    confidences = []
    current_line = None
    current_paragraph = None
    words = []

    # Tesseract returns one entry per word; we join words back into lines
    for i, word in enumerate(data["text"]):
        word = word.strip()
        if not word:
            continue
        paragraph = (data["block_num"][i], data["par_num"][i])
        line = paragraph + (data["line_num"][i],)
        if line != current_line:
            if words:
                lines.append(" ".join(words))
                words = []
            if current_paragraph is not None and paragraph != current_paragraph:
                lines.append("")
            current_line, current_paragraph = line, paragraph
        words.append(word)
        confidences.append(float(data["conf"][i]))

    if words:
        lines.append(" ".join(words))

    average = sum(confidences) / len(confidences) if confidences else 0.0
    return lines, round(average, 1)


def ocr_page(pdf_bytes, page_number, page_longest_side_points,
             dpi=config.OCR_DPI, language=config.OCR_LANGUAGE,
             page_mode=3, enhance=False, rotate=0):
    """OCR one page. Returns (lines, confidence) or raises OCRError."""
    problems = check_ocr_setup(language)
    if problems:
        raise OCRError(" ".join(problems))
    try:
        image = page_to_image(pdf_bytes, page_number, dpi, page_longest_side_points)
        if rotate:
            # PIL turns anticlockwise, so use a minus sign to turn clockwise
            image = image.rotate(-rotate, expand=True, fillcolor="white")
        if enhance:
            # Grey + stronger contrast helps with faded photocopies
            image = ImageOps.autocontrast(ImageOps.grayscale(image), cutoff=2)
        return image_to_lines(image, language, page_mode)
    except OCRError:
        raise
    except Exception as error:
        raise OCRError(f"OCR failed: {error}") from error
