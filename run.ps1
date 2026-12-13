# NeonClipping launcher (Windows). Creates .venv on first run, starts the app, opens the browser.
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

# Ensure FFmpeg is on PATH
$ffmpegBins = Get-ChildItem -Path "$env:LOCALAPPDATA\Microsoft\WinGet\Packages" -Filter "ffmpeg.exe" -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
if ($ffmpegBins) {
    $ffmpegDir = Split-Path $ffmpegBins.FullName
    if ($env:PATH -notlike "*$ffmpegDir*") {
        $env:PATH = "$ffmpegDir;$env:PATH"
    }
}

if (-not (Test-Path .venv/Scripts/python.exe)) {
    python -m venv .venv
    .venv/Scripts/python.exe -m pip install -r requirements.txt
}
$chromePath = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
if (Test-Path $chromePath) {
    Start-Process $chromePath -ArgumentList 'http://127.0.0.1:8770'
} else {
    Start-Process 'http://127.0.0.1:8770'
}
.venv/Scripts/python.exe app.py
