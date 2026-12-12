@echo off
setlocal
cd /d "%~dp0"
echo ============================================
echo   SmartStudy AI - one-time setup
echo ============================================
echo.

rem --- 1. find Python (3.10 or newer) ---
set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY (
    python --version >nul 2>&1 && set "PY=python"
)
if not defined PY (
    echo [ERROR] Python was not found.
    echo   Install Python 3.10 or newer from https://www.python.org/downloads/
    echo   and tick "Add python.exe to PATH" in the installer. Then run setup.bat again.
    goto :fail
)
%PY% -c "import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)"
if errorlevel 1 (
    echo [ERROR] Your Python is too old. SmartStudy AI needs Python 3.10 or newer.
    %PY% --version
    goto :fail
)
echo [OK] Python found:
%PY% --version

rem --- 2. virtual environment ---
if not exist ".venv\Scripts\python.exe" (
    echo.
    echo Creating the private Python environment .venv ...
    %PY% -m venv .venv
    if errorlevel 1 (
        echo [ERROR] Could not create the .venv folder. Check that you have write permission here.
        goto :fail
    )
)
echo [OK] Environment ready.

rem --- 3. packages ---
echo.
echo Installing packages (this can take a few minutes, internet needed) ...
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>&1
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Package installation failed. Check your internet connection and run setup.bat again.
    goto :fail
)
echo [OK] Packages installed.

rem --- 4. settings file ---
if not exist ".env" (
    copy ".env.example" ".env" >nul
    echo [OK] Created .env. Open it in Notepad and paste your ANTHROPIC_API_KEY.
) else (
    echo [OK] .env already exists - left unchanged.
)

rem --- 5. OCR programs (needed only for scanned pages) ---
echo.
set "TESS="
if exist "C:\Program Files\Tesseract-OCR\tesseract.exe" set "TESS=1"
if exist "%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe" set "TESS=1"
where tesseract >nul 2>&1 && set "TESS=1"
if not defined TESS (
    echo [WARNING] Tesseract OCR was not found. Typed PDFs work, scanned PDFs will not.
    echo   Install it from https://github.com/UB-Mannheim/tesseract/wiki  ^(see README.md, step 2^)
)
set "POP="
if exist "C:\poppler" set "POP=1"
where pdftoppm >nul 2>&1 && set "POP=1"
if not defined POP (
    echo [WARNING] Poppler was not found. Scanned PDFs need it.
    echo   See README.md, step 3.
)

echo.
echo ============================================
echo   Setup finished. Start the app with run.bat
echo ============================================
pause
exit /b 0

:fail
echo.
echo Setup did not finish. Fix the problem above and double-click setup.bat again.
pause
exit /b 1
