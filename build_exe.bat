@echo off
cd /d "%~dp0"
echo [KB AutoTrader Studio] Building standalone .exe...
".\.venv\Scripts\python.exe" -m PyInstaller --noconfirm kb_autotrader.spec
if %ERRORLEVEL% NEQ 0 (
    echo [ERROR] Build failed. Make sure KB_AutoTrader.exe is closed.
    pause
    exit /b 1
)
echo.
echo [DONE] dist\KB_AutoTrader.exe created successfully!
pause
