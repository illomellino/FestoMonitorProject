@echo off
cd /d "%~dp0"

set PYTHON=C:\Users\loris\AppData\Local\Programs\Python\Python313\python.exe

echo ========================================
echo  Build AirFlowTrace.exe (portabile)
echo ========================================
echo Cartella: %CD%
echo Python: %PYTHON%
echo.

echo === Verifica tkinter ===
"%PYTHON%" -c "import tkinter; print('tkinter OK')"
if errorlevel 1 (
    echo ERRORE: tkinter non disponibile in questo Python
    pause
    exit /b 1
)

echo === Dipendenze ===
"%PYTHON%" -m pip install -r requirements.txt
if errorlevel 1 goto :err

echo === Pulizia build precedente ===
if exist build rmdir /s /q build
if exist dist\AirFlowTrace.exe del /f dist\AirFlowTrace.exe

echo === Compilazione ===
"%PYTHON%" -m PyInstaller --noconfirm --clean AirFlowTrace.spec
if errorlevel 1 goto :err

if exist dist\AirFlowTrace.exe (
    echo.
    echo OK: dist\AirFlowTrace.exe
    dir dist\AirFlowTrace.exe
) else (
    echo ERRORE: exe non generato
    goto :err
)

pause
exit /b 0

:err
echo.
echo ERRORE durante la build. Controlla i messaggi sopra.
pause
exit /b 1