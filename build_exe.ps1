# Build standalone TraductDF2.exe + Windows installer TraductDF2-Setup.exe
$ErrorActionPreference = "Stop"

$python = "C:\Users\alexp\AppData\Local\Python\pythoncore-3.15-64\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}

& $python -m PyInstaller `
    --noconfirm `
    --onefile `
    --windowed `
    --name "TraductDF2" `
    --icon "assets\icon.ico" `
    --add-data "assets\icon.ico;assets" `
    --collect-all winrt `
    --hidden-import winrt.windows.media.ocr `
    --hidden-import winrt.windows.graphics.imaging `
    --hidden-import winrt.windows.storage.streams `
    --hidden-import winrt.windows.globalization `
    --hidden-import winrt.windows.foundation `
    --hidden-import winrt.windows.foundation.collections `
    main.py

# Clean temporary PyInstaller build artifacts
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue build, __pycache__, TraductDF2.spec

# Build Windows Installer with Inno Setup 6
$isccPaths = @(
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Users\alexp\AppData\Local\Programs\Inno Setup 6\ISCC.exe"
)
$iscc = $isccPaths | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
    & $iscc installer.iss
    Write-Host "Instalador generado: dist\TraductDF2-Setup.exe"
} else {
    Write-Warning "ISCC.exe no encontrado; solo se generó dist\TraductDF2.exe"
}
