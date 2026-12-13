@echo off
chcp 65001 > nul
echo [KB 자동매매 스튜디오] 단일 실행 파일(.exe) 빌드를 시작합니다...
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm kb_autotrader.spec
if %ERRORLEVEL% NEQ 0 (
    echo [오류] 빌드에 실패했습니다.
    pause
    exit /b 1
)
echo.
echo [완료] dist\KB_AutoTrader.exe 파일이 생성되었습니다!
echo 이 .exe 파일만 다른 사람에게 공유하면 바로 실행할 수 있습니다.
pause
