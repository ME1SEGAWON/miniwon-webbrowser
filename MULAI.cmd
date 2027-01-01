@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0" || exit /b 1
title Miniwon - Build lokal Windows x64
echo ============================================================
echo   MINIWON BROWSER    /    BUILD LOKAL WINDOWS 11 x64
echo ============================================================
echo.
echo Kode sumber disertakan. EXE baru dibuat setelah tes berhasil.
echo Alat yang diperlukan: MSVC C++ x64, Windows SDK, Rust stable.
echo Internet diperlukan untuk alat build dan dependensi Cargo.
echo.
if /i not "%PROCESSOR_ARCHITECTURE%"=="AMD64" if /i not "%PROCESSOR_ARCHITEW6432%"=="AMD64" goto arch
if not exist "Cargo.toml" goto extract
if not exist "src\main.rs" goto extract
if not exist "assets\blocker.zip" goto extract
if not exist "Build-Windows.cmd" goto extract
set "PATH=%USERPROFILE%\.cargo\bin;%PATH%"
set "FINDER=%ProgramFiles(x86)%\Microsoft Visual Studio\Installer\vswhere.exe"
echo [1/3] Memeriksa Visual Studio C++ dan Windows SDK...
call :checkcpp
if defined CPP goto rust
echo Komponen Visual C++ untuk x64 belum ditemukan.
echo Pemasangan dapat memakan beberapa GB dan memerlukan persetujuan admin.
choice /C YN /N /M "Pasang Microsoft Visual Studio Build Tools 2022 dan C++ lewat WinGet? [Y/N] "
if errorlevel 2 goto stop
if not errorlevel 1 goto stop
where winget.exe >nul 2>&1 || goto nowinget
winget install --exact --source winget --id Microsoft.VisualStudio.2022.BuildTools --override "--wait --passive --norestart --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
call :checkcpp
if not defined CPP goto cpphelp
:rust
echo [2/3] Memeriksa Rust MSVC...
where rustup.exe >nul 2>&1 && goto toolchain
echo Rustup belum ditemukan.
choice /C YN /N /M "Pasang Rustup melalui WinGet? [Y/N] "
if errorlevel 2 goto stop
if not errorlevel 1 goto stop
where winget.exe >nul 2>&1 || goto nowinget
winget install --exact --source winget --id Rustlang.Rustup
where rustup.exe >nul 2>&1 || goto rusthelp
:toolchain
set "RUSTUP_TOOLCHAIN=stable-x86_64-pc-windows-msvc"
rustup run %RUSTUP_TOOLCHAIN% rustc --version >nul 2>&1 && goto build
choice /C YN /N /M "Unduh toolchain Rust stable MSVC x64 via Rustup? [Y/N] "
if errorlevel 2 goto stop
if not errorlevel 1 goto stop
rustup toolchain install %RUSTUP_TOOLCHAIN% --profile minimal || goto rusthelp
:build
echo [3/3] Menjalankan tes dan kompilasi. Log tersimpan di build.log.
echo Proses pertama bisa memakan beberapa menit. Biarkan jendela terbuka.
call Build-Windows.cmd --ci > "build.log" 2>&1
if errorlevel 1 goto failed
if not exist "dist\Miniwon.exe" goto failed
echo.
echo Berhasil. Buka Miniwon.exe dalam folder dist.
type "dist\SHA256.txt"
start "" explorer.exe "%CD%\dist"
pause
exit /b 0
:checkcpp
set "CPP="
if not exist "%FINDER%" exit /b 0
"%FINDER%" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath | findstr /R "." >nul && set "CPP=yes"
if not exist "%ProgramFiles(x86)%\Windows Kits\10\Include\*.*" set "CPP="
exit /b 0
:failed
echo Build belum berhasil. Periksa build.log, terutama baris error pertama.
start "" notepad.exe "%CD%\build.log"
goto stop
:cpphelp
echo Buka Visual Studio Installer, pilih Modify, lalu Desktop development
echo with C++, MSVC x64 dan Windows SDK. Jika diminta, restart dahulu.
echo https://visualstudio.microsoft.com/visual-cpp-build-tools/
goto stop
:rusthelp
echo Periksa instalasi Rust di https://rustup.rs/ lalu buka MULAI.cmd lagi.
goto stop
:nowinget
echo WinGet tidak ditemukan. Pasang App Installer dari Microsoft Store.
goto stop
:extract
echo Ekstrak seluruh ZIP ke folder baru dahulu, misalnya C:\Miniwon.
goto stop
:arch
echo Paket ini ditujukan untuk Windows x64.
:stop
echo Proses dihentikan. Tidak ada EXE baru yang dikonfirmasi.
pause
exit /b 1
