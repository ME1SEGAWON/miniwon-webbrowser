@echo off
setlocal
cd /d "%~dp0"
set "CARGO_TARGET_DIR=%CD%\target"
set "RUSTFLAGS=-C target-feature=+crt-static -C link-arg=/NODEFAULTLIB:libucrt.lib -C link-arg=/DEFAULTLIB:ucrt.lib"
where cargo.exe >nul 2>&1 || goto tools
if /i "%GITHUB_ACTIONS%"=="true" (
  python -B -m unittest -v test_migrasi || goto fail
)
cargo test --locked -p madify || goto fail
cargo build --release --locked -p madify || goto fail
if not exist dist mkdir dist
copy /Y "target\release\madify.exe" "dist\Miniwon.exe" >nul || goto fail
for %%F in (LICENSE THIRD-PARTY.md BACA-DULU.txt MIGRASI-BRAVE.cmd migrasi.py) do (
  copy /Y "%%F" "dist\%%F" >nul || goto fail
)
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $hash=(Get-FileHash -LiteralPath 'dist\Miniwon.exe' -Algorithm SHA256).Hash; Set-Content -Path 'dist\SHA256.txt' -Value ($hash + '  Miniwon.exe') -Encoding ASCII" || goto fail
echo Selesai. Buka dist\Miniwon.exe
if /i not "%~1"=="--ci" pause
exit /b 0
:tools
echo Pasang Rust MSVC x64 dan Visual Studio Build Tools C++ dengan Windows SDK.
:fail
echo Build gagal. Periksa pesan di atas.
if /i not "%~1"=="--ci" pause
exit /b 1
