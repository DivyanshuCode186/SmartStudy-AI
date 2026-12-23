"""All the settings of the app are kept here, so you only edit one file."""
import os
import shutil
from pathlib import Path

from dotenv import load_dotenv

# Reads the secret key from the .env file (if it exists) into environment variables
load_dotenv(Path(__file__).resolve().parent / ".env")

APP_NAME = "SmartStudy AI"

# ---- Folders ----
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"              # created automatically
UPLOAD_DIR = DATA_DIR / "uploads"         # saved copies of your PDFs
DATABASE_PATH = DATA_DIR / "smartstudy.db"

# ---- Upload limits ----
MAX_FILE_SIZE_MB = 50                     # also change .streamlit/config.toml
MAX_PAGES = 300

# ---- Extraction rules ----
MIN_NATIVE_CHARS = 40       # fewer characters than this -> try OCR
MIN_CHARS_ON_SCANNED = 200  # page is mostly a picture and has less than this -> OCR
MIN_OCR_CHARS = 25          # OCR found fewer characters than this -> warning
MIN_OCR_CONFIDENCE = 55     # Tesseract is less sure than this (0-100) -> warning

# ---- OCR ----
OCR_LANGUAGE = "eng"        # for example "eng+hin" after installing Hindi data
OCR_DPI = 300               # picture quality used for OCR
OCR_TIMEOUT_SECONDS = 120   # give up on one page after this long
MAX_IMAGE_SIDE = 5000       # pixels; protects memory on very large pages


def find_tesseract():
    """Return the path of tesseract.exe, or None if it is not installed."""
    candidates = [
        os.environ.get("TESSERACT_CMD"),
        shutil.which("tesseract"),
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Tesseract-OCR" / "tesseract.exe"),
    ]
    for path in candidates:
        if path and Path(path).is_file():
            return path
    return None


def find_poppler():
    """Return the folder that has both Poppler tools, or None if not installed."""
    folders = [os.environ.get("POPPLER_PATH")]
    folders += os.environ.get("PATH", "").split(os.pathsep)

    # Looks anywhere inside C:\poppler, whatever the version folder is called
    root = Path(r"C:\poppler")
    if root.is_dir():
        folders += [str(exe.parent) for exe in root.rglob("pdftoppm.exe")]

    for folder in folders:
        # pdf2image needs pdfinfo AND pdftoppm (shutil.which adds .exe on Windows)
        if folder and shutil.which("pdfinfo", path=folder) and shutil.which("pdftoppm", path=folder):
            return folder
    return None


# ================= Step 2: AI quiz settings =================
def _number(name, default):
    """Read a number from the environment, or use the default if missing/invalid."""
    try:
        return type(default)(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def _has_key(name):
    value = os.environ.get(name, "").strip()
    return bool(value) and not value.lower().startswith("paste")   # the .env.example placeholder is not a key


def _choose_provider():
    """AI_PROVIDER=anthropic or gemini wins. Otherwise use whichever key is really filled in."""
    wanted = os.environ.get("AI_PROVIDER", "").strip().lower()
    if wanted in ("anthropic", "gemini"):
        return wanted
    if not _has_key("ANTHROPIC_API_KEY") and _has_key("GEMINI_API_KEY"):
        return "gemini"
    return "anthropic"


AI_PROVIDER = _choose_provider()
_DEFAULT_MODEL = "gemini-3.5-flash-lite" if AI_PROVIDER == "gemini" else "claude-sonnet-5-5"
GENERATION_MODEL = os.environ.get("GENERATION_MODEL", "").strip() or _DEFAULT_MODEL
VERIFICATION_MODEL = os.environ.get("VERIFICATION_MODEL", "").strip() or _DEFAULT_MODEL
AI_TIMEOUT_SECONDS = 120

MAX_QUESTIONS_PER_REQUEST = _number("MAX_QUESTIONS_PER_REQUEST", 20)
QUESTIONS_PER_AI_CALL = 10        # one AI call writes up to this many questions
MAX_GENERATION_ROUNDS = 3         # tries to replace rejected questions
MAX_CONTEXT_CHARS = 12000         # notes text sent in ONE AI call
MAX_TOTAL_CONTEXT_CHARS = 40000   # notes text sent for ONE quiz request
MIN_CONTEXT_CHARS = 200           # fewer characters than this: too little text for a quiz
MAX_SOURCE_LINES = 5              # a source reference may span at most this many lines
MIN_SOURCE_OVERLAP = 0.25         # share of question/answer words found in the cited lines
DUPLICATE_SIMILARITY = 0.85       # questions this alike count as duplicates
VERIFY_BATCH_SIZE = 10

# ================= Step 4: cost limits, topics, admin =================
PRICING_FILE = BASE_DIR / "pricing.json"      # prices live here, not in code

# Limits (change them in .env). Every limit gives the student a clear message when reached.
MAX_PAGES_PER_REQUEST = _number("MAX_PAGES_PER_REQUEST", 20)          # pages in one quiz request
MAX_AI_REQUESTS_PER_USER_PER_DAY = _number("MAX_AI_REQUESTS_PER_USER_PER_DAY", 60)
MONTHLY_BUDGET = _number("MONTHLY_BUDGET", 5.0)       # estimated spend, in the pricing.json currency
MAX_MONTHLY_TOKENS = _number("MAX_MONTHLY_TOKENS", 2_000_000)  # always enforced, even without prices
# (MAX_QUESTIONS_PER_REQUEST and MAX_TOTAL_CONTEXT_CHARS above are limits too.)

ADMIN_USERNAMES = {n.strip().lower() for n in os.environ.get("ADMIN_USERNAMES", "").split(",") if n.strip()}

# Weak topics
MIN_TOPIC_ATTEMPTS = _number("MIN_TOPIC_ATTEMPTS", 5)  # fewer attempts = "Insufficient data"
LEVELS = [(85, "Strong"), (70, "Good"), (50, "Needs Improvement"), (0, "Weak")]  # accuracy >= first number

LOG_FILE = DATA_DIR / "app.log"
