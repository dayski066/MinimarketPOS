@echo off
echo ============================================================
echo   Compilando MinimarketPOS v1.1.0
echo ============================================================

cd /d %~dp0..

echo.
echo [1/2] Compilando ejecutable con PyInstaller...
python -m PyInstaller build_installer\MinimarketPOS.spec --noconfirm --clean
if errorlevel 1 (
    echo ERROR: Fallo la compilacion con PyInstaller
    pause
    exit /b 1
)

echo.
echo [2/2] Creando instalador con Inno Setup...
"C:\Program Files (x86)\Inno Setup 6\ISCC.exe" build_installer\instalador.iss
if errorlevel 1 (
    echo ERROR: Fallo la creacion del instalador
    pause
    exit /b 1
)

echo.
echo ============================================================
echo   Instalador creado en: instalador_output\
echo ============================================================
pause
