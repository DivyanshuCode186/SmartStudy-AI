# SmartStudy AI

A study app for college students. Upload your notes (PDF), get quiz questions that point to the **exact page and line**
of your notes, and revise at the right time with spaced repetition. Runs on your own computer.

**Pages:** Login / Register, Home, Upload Notes, My Documents, Generate Quiz, Take Quiz, Revision Today, My Progress,
Weak Topics, and (administrator only) Quality Report and API Usage.

## How it works

1. **Upload** a PDF. Typed text is read directly; scanned pages are read with OCR (Tesseract). You preview, then save.
2. **Generate Quiz**: the AI is only allowed to answer with page and line numbers. The app copies the source text itself
   from the database, checks it, asks the AI a second time (blind) to answer the question from that source alone,
   and throws away anything that fails. Rejected questions are kept with the reason.
3. **Revision Today**: each student has their own schedule (wrong = 10 minutes; confident = 1, 3, 7, 14, 30 days).
   Weak questions are listed first.
4. **Weak Topics**: topics (from headings in your notes) are rated Weak 0-49, Needs Improvement 50-69, Good 70-84,
   Strong 85-100. Fewer than 5 answers shows "Insufficient data".
5. **Cost control**: every AI call is recorded (estimate only). Limits for questions, pages, requests per day, text size
   and monthly tokens. Saved quizzes and verified questions are reused for free.

## Install on a Windows laptop (once)

### Step 1: Python 3.10 or newer
Download from https://www.python.org/downloads/ and tick **Add python.exe to PATH**.

### Step 2: Tesseract OCR
1. Open https://github.com/UB-Mannheim/tesseract/wiki
2. Download the 64-bit installer (`tesseract-ocr-w64-setup-....exe`).
3. Run it and keep the default folder `C:\Program Files\Tesseract-OCR`.
4. English is included. For other languages, tick them under
   "Additional language data" and change `OCR_LANGUAGE` in `config.py`
   (example: `"eng+hin"` for English and Hindi).

Check:

```powershell
& "C:\Program Files\Tesseract-OCR\tesseract.exe" --version
```

The app finds this folder by itself; you do not need to edit PATH.

### Step 3: Poppler (needed by pdf2image)
1. Open https://github.com/oschwartz10612/poppler-windows/releases
2. Under the newest release, download the **Release-....zip** file
   (not "Source code").
3. Create the folder `C:\poppler` and extract the zip into it.

You should end up with something like
`C:\poppler\poppler-XX.XX.X\Library\bin\pdftoppm.exe`.
The app searches inside `C:\poppler` by itself.

### Step 4: Unzip and run setup
1. Right-click `SmartStudy_AI_Final.zip`, **Extract All**.
2. Open the extracted folder and double-click **setup.bat**. It checks Python, creates a private `.venv`, installs the
   packages, and makes a `.env` file. It says clearly if something is missing.
3. Open `.env` in Notepad and paste your key after `ANTHROPIC_API_KEY=`. Save.
   (Without a key everything works except making *new* AI questions.)
4. Optional: type your provider's real prices into `pricing.json` so the cost estimate and monthly money limit work.
   The app never guesses prices.

## Start the app

Double-click **run.bat**, then open http://localhost:8501. The **first account you create becomes the administrator**
(more administrators: `ADMIN_USERNAMES` in `.env`). Keep the black window open; close it to stop.

## Tests

```
.venv\Scripts\python.exe -m unittest discover tests
.venv\Scripts\python.exe tests\pipeline_test.py
```
The first runs the 51 automatic tests. The second runs the 30-page, two-student test with a **simulated** AI and rewrites
`docs/TEST_RESULTS.md`. Read that file: it says exactly what was and was not tested.

## Checking AI quality yourself (the 45 out of 50 target)

This has **not** been done by the author; it needs a real key and your own judgement.
1. Sign in as administrator, upload real notes, generate 50 or more questions (several quizzes).
2. Open **Quality Report**, and for each question read the source lines and choose a verdict
   (Correct / Incorrect answer / Incorrect source reference / Ambiguous / Duplicate).
3. The page shows the result honestly ("Not tested yet" until 50 are checked) and you can export a CSV.

## Files

```
app.py  views_*.py  ui_common.py     screens
auth.py  study_database.py  srs.py  accounts, answers, schedules
quiz_generator.py  quiz_database.py  ai_service.py  ai_guard.py   questions, checks, limits, usage
topics.py  analytics.py  usage.py  pricing.py  pricing.json   weak topics and cost
pdf_processor.py  ocr_processor.py  database.py  migrations.py  config.py
tests/   docs/ (DATABASE.md, schema.sql, SECURITY.md, TEST_RESULTS.md)   sample_pdfs/
setup.bat  run.bat  .env.example  requirements.txt
data/    created on first run: database, PDF copies, app.log   (never share it)
```

## Updating from an older version
Copy your old `data` folder and `.env` into the new folder. See `docs/DATABASE.md`.

## Using Google Gemini (free tier) instead of Anthropic
Make a key at aistudio.google.com, then in `.env` put it after `GEMINI_API_KEY=` and leave `ANTHROPIC_API_KEY` as it is.
The app uses whichever key is filled in (or set `AI_PROVIDER=gemini`). Default model: `gemini-2.5-flash`; change it with
`GENERATION_MODEL` / `VERIFICATION_MODEL` if Google renames it. Free-tier limits apply and Google may use free-tier data,
so do not upload private notes. Gemini support was tested only with a faked reply, not with a real key.

## Light and Dark mode
Use the **Appearance** switch (sun / moon) in the sidebar, or in the top-right corner of the login page. Your choice is
saved in a small browser cookie (`smartstudy_theme`, one year), so it stays after you move between pages, log out and in,
or restart the browser. Nothing is stored in the database. Clearing your browser cookies resets it to Light.

## Known limitations (please read)

- **No real AI run was done during development.** Real question quality, the 45/50 target and the real cost of a 30-page
  PDF are unmeasured. The 30-page test used a simulated AI (see `docs/TEST_RESULTS.md`).
- `setup.bat` and `run.bat` were written but not run on Windows.
- Dark mode may flash white for a moment when the page first loads (Streamlit paints its own background before the app runs).
- OCR is good for printed text, poor for handwriting. Two-column pages and equations may come out in odd order.
- No password reset. Reminders work only while the app is open. No HTTPS: use on your own computer only.
- Dollar costs are estimates from the prices you enter; token counts for the AI come from the provider.
- The administrator can read question text made from every student's notes (not their progress).
- PyMuPDF is AGPL-licensed: check its terms before publishing or selling the app.

## Common problems

| Problem | Fix |
|---|---|
| setup.bat says Python not found | Reinstall Python with "Add to PATH" ticked |
| "Tesseract OCR was not found" | Do step 2, restart the app |
| "Poppler was not found" | Do step 3 |
| Port 8501 busy | Close the other SmartStudy window |
| AI says key rejected | Check `ANTHROPIC_API_KEY` in `.env` |
