# organoid-c5-windows/v1, attempt 2: the app step only. Attempt 1 was stopped by setup.ps1 itself: with
# $ErrorActionPreference = "Stop", Windows PowerShell 5.1 turns a program's first stderr line (Matplotlib's
# font-cache notice) into a terminating error. Same environment and driver; output captured by cmd, not PowerShell.
$ErrorActionPreference = "Continue"; $ProgressPreference = "SilentlyContinue"
Set-Location C:\c5
"attempt 2 started $(Get-Date -Format o)" | Out-File -Encoding utf8 attempt2.txt
$env:PYTHONUNBUFFERED = "1"
cmd /c "C:\c5\venv\Scripts\python.exe C:\c5\c5_app_win.py > C:\c5\app-console.txt 2>&1"
"exit code $LASTEXITCODE, ended $(Get-Date -Format o)" | Out-File -Append -Encoding utf8 attempt2.txt
Get-Content C:\c5\app-console.txt -Tail 25
Compress-Archive -Force -Path C:\c5\run, C:\c5\pip-freeze.txt, C:\c5\pip-log.txt, C:\c5\app-console.txt, C:\c5\setup-transcript.txt, C:\c5\attempt2.txt -DestinationPath C:\c5\results.zip
Invoke-WebRequest -UseBasicParsing -Method Put -InFile C:\c5\results.zip "http://10.0.2.2:8089/results.zip" | Out-Null
Write-Host "DONE: results sent" -ForegroundColor Green
