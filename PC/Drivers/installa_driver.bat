@echo off
cd /d "%~dp0"

REM Auto-elevazione amministratore
net session >nul 2>&1
if %errorlevel% NEQ 0 (
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

REM Entra nella cartella del driver (accanto a questo .bat)
cd /d "%~dp0CP210x_Universal_Windows_Driver"

echo Cartella: %CD%
echo Installazione driver CP210x...
echo.

pnputil /add-driver "%CD%\silabser.inf" /install
if %errorlevel% EQU 0 (
    echo.
    echo OK - driver installato!
) else (
    echo.
    echo ERRORE durante l'installazione. Codice: %errorlevel%
)

echo.
pause