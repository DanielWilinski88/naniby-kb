@echo off
rem Windows: kliknij dwukrotnie w Eksploratorze plikow.
chcp 65001 >nul
cd /d "%~dp0.."
rem Typowe miejsca uv i Node, gdyby nie bylo ich w PATH.
set "PATH=%USERPROFILE%\.local\bin;%USERPROFILE%\.cargo\bin;%ProgramFiles%\nodejs;%APPDATA%\npm;%PATH%"
where uv >nul 2>nul
if %ERRORLEVEL%==0 (
  uv run --project narzedzia naniby-kb-reindex
  goto koniec
)
echo [ERR] Brak programu uv. Instalacja: https://docs.astral.sh/uv/getting-started/installation/
set "PYTHONPATH=narzedzia\src"
where py >nul 2>nul && py -3 -m naniby_kb.doctor
:koniec
echo.
pause
