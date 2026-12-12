@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\activate.bat" (
    echo [ERROR] Setup is not finished. Double-click setup.bat first.
    pause
    exit /b 1
)
call ".venv\Scripts\activate.bat"
echo ============================================
echo   SmartStudy AI is starting.
echo   Open this address in your browser:
echo.
echo        http://localhost:8501
echo.
echo   Keep this window open. Close it to stop the app.
echo ============================================
python -m streamlit run app.py
if errorlevel 1 (
    echo.
    echo [ERROR] The app stopped with an error. If port 8501 is busy, close the other SmartStudy window.
)
pause
