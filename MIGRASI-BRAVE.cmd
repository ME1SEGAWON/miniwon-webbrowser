@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "ASSISTANT=%~dp0migrasi.py"
cd /d "%SystemRoot%\System32" || exit /b 1
if not exist "%ASSISTANT%" goto missing
where py.exe >nul 2>&1
if not errorlevel 1 (
  py.exe -3 -I -X utf8 "%ASSISTANT%"
  if not errorlevel 1 exit /b 0
  goto problem
)
where python.exe >nul 2>&1 || goto problem
python.exe -I -X utf8 "%ASSISTANT%"
if not errorlevel 1 exit /b 0
:problem
echo Periksa Python 3.11 atau lebih baru dengan Tcl/Tk dan SQLite.
echo Gunakan installer resmi dari https://www.python.org/downloads/windows/
pause
exit /b 1
:missing
echo Ekstrak seluruh ZIP. File migrasi.py perlu ada di samping file CMD.
pause
exit /b 1
