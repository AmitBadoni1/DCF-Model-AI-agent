$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Python = "C:\Users\amitb\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
Set-Location $Root
Write-Host "Transparent DCF AI"
Write-Host "Open http://127.0.0.1:8765 in your browser."
& $Python "scripts\run_frontend.py"

