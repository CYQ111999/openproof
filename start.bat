@echo off
chcp 936 >nul
setlocal EnableDelayedExpansion
title OpenProof Workbench

rem ============================================================================
rem  OpenProof one-click launcher.  LAUNCHER ONLY: it initialises the data
rem  directory, picks a free port, starts `openproof serve`, opens the browser,
rem  and guarantees cleanup.  No business logic lives here; the serve command
rem  keeps owning argument parsing and all runtime behaviour.
rem ============================================================================

cd /d "%~dp0"

rem All runtime data stays on drive D (never drive C).
set "HOME_DIR=D:\workbuddy¹¤×÷ÎÄµµ\openproof-data"
set "STATE=%HOME_DIR%\.launcher.port"
if not exist "%HOME_DIR%" mkdir "%HOME_DIR%" >nul 2>&1

rem ---- Idempotency -----------------------------------------------------------
rem A healthy workbench from a previous double-click is reused as-is: we only
rem open another browser tab and never spawn a second server or touch its data.
if exist "%STATE%" (
    set /p RUNPORT=<"%STATE%"
    set "CODE="
    for /f "delims=" %%c in ('curl -s -o nul -w "%%{http_code}" --max-time 2 "http://127.0.0.1:!RUNPORT!/api/health" 2^>nul') do set "CODE=%%c"
    if "!CODE!"=="200" (
        echo [openproof] workbench already running on port !RUNPORT! - opening browser.
        start "" "http://127.0.0.1:!RUNPORT!/"
        exit /b 0
    )
    del "%STATE%" >nul 2>&1
)

rem ---- Free port: start at the fixed default and increase while occupied -----
set "PORT=8765"
:find_port
set "PCODE="
for /f "delims=" %%c in ('curl -s -o nul -w "%%{http_code}" --max-time 1 "http://127.0.0.1:!PORT!/api/health" 2^>nul') do set "PCODE=%%c"
if "!PCODE!"=="200" (
    rem Another OpenProof instance is already healthy on this port: reuse it.
    echo !PORT!> "%STATE%"
    echo [openproof] detected existing workbench on port !PORT! - opening browser.
    start "" "http://127.0.0.1:!PORT!/"
    exit /b 0
)
netstat -ano | findstr /C:":!PORT! " >nul 2>&1
if errorlevel 1 goto :port_ready
set /a PORT+=1
if !PORT! GEQ 8815 (
    echo [openproof] no free port between 8765 and 8814.
    exit /b 1
)
goto :find_port
:port_ready

echo !PORT!> "%STATE%"
set "OPENPROOF_HOME=%HOME_DIR%"
echo [openproof] data  : %HOME_DIR%
echo [openproof] url   : http://127.0.0.1:!PORT!/
echo [openproof] close this window or press Ctrl+C to stop the service.

rem Open the browser shortly after the server has had time to bind.
start "" /B powershell -NoProfile -Command "Start-Sleep -Seconds 3; Start-Process 'http://127.0.0.1:!PORT!/'" >nul 2>&1

rem Run serve in the foreground: Ctrl+C reaches the interpreter and is handled
rem gracefully by openproof serve; closing this window terminates the only
rem server process, so no orphan is left behind and the port is released.
python -m openproof.cli serve --host 127.0.0.1 --port !PORT!

rem Cleanup on graceful exit (a forced window close leaves only a stale marker,
rem which the idempotency check above safely discards on the next launch).
del "%STATE%" >nul 2>&1
echo [openproof] stopped.
endlocal
