# Restart-loop launcher for the Behind the Billions Telegram control bot
$ErrorActionPreference = "Continue"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Py)) {
    Write-Error "Virtual environment not found at $Py"
    exit 1
}

Write-Host "Starting Behind the Billions Telegram bot (Ctrl+C to stop)..." -ForegroundColor Cyan
while ($true) {
    $ts = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Write-Host "[$ts] Launching python -m btb bot..."
    & $Py -m btb bot
    $code = $LASTEXITCODE
    if ($code -eq 0) {
        Write-Host "Bot exited cleanly (code 0)." -ForegroundColor Green
        break
    }
    Write-Warning "Bot crashed with exit code $code. Restarting in 5 seconds..."
    Start-Sleep -Seconds 5
}
