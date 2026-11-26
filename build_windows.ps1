$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (!(Test-Path "vendor\exiftool\exiftool.exe")) { throw "Missing vendor\exiftool\exiftool.exe. See README.md." }
py -3 -m venv .venv
& ".\.venv\Scripts\python.exe" -m pip install --upgrade pip
& ".\.venv\Scripts\python.exe" -m pip install -r requirements.txt
$extra = @()
if (Test-Path "vendor\exiftool\exiftool_files") {
  $extra = @("--add-data", "vendor\exiftool\exiftool_files;vendor\exiftool\exiftool_files")
}
& ".\.venv\Scripts\pyinstaller.exe" --noconfirm --clean --windowed --onefile `
    --name TimestampFix `
    --icon "assets\TimestampFix.ico" `
    --add-binary "vendor\exiftool\exiftool.exe;vendor\exiftool" `
    @extra src\main.py
Write-Host "Build complete: dist\TimestampFix.exe"
