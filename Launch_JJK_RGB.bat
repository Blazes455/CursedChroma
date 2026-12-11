@echo off
setlocal
cd /d "%~dp0"
if exist "venv\Scripts\pythonw.exe" (
    start "" "venv\Scripts\pythonw.exe" "jjk_rgb_app.py" %*
    exit /b 0
)
where pythonw >nul 2>nul
if %ERRORLEVEL%==0 (
    start "" pythonw "jjk_rgb_app.py" %*
) else (
    python "jjk_rgb_app.py" %*
)
