# organoid-c5-windows/v2: run in the v1 VM, reusing v1's C:\c5 (application, model, venv). Native programs run
# under cmd, never with PowerShell's "Stop" on stderr (v1's attempt 1). Fetches F10 and the v2 driver from the
# box, checks their SHA-256 against the protocol, records pip freeze, runs the app step once, sends the results.
$ErrorActionPreference = "Continue"; $ProgressPreference = "SilentlyContinue"
Set-Location C:\c5
$log = "C:\c5\c5w2-transcript.txt"
"c5w2 started $(Get-Date -Format o)" | Out-File -Encoding utf8 $log
$want = @{
  "fixtures\F10_nuclei_C1.tif" = "bda04a4d838c6567b6388dbb0c49d63eb1a17d546b1ae7d71064d5285c0de1ca";
  "fixtures\F10_nuclei_C2.tif" = "bda04a4d838c6567b6388dbb0c49d63eb1a17d546b1ae7d71064d5285c0de1ca";
  "c5w2_app_win.py"            = "f6f51c29da8fa43b2d301b84a19d3e731497371ba6dcadbde085d90007a0c38e"
}
$bad = 0
foreach ($k in $want.Keys) {
  $url = "http://10.0.2.2:8088/v2/" + ($k -replace '\\', '/')
  Invoke-WebRequest -UseBasicParsing $url -OutFile "C:\c5\$k"
  $h = (Get-FileHash -Algorithm SHA256 "C:\c5\$k").Hash.ToLower()
  "$k $h $(if ($h -eq $want[$k]) {'ok'} else {'MISMATCH'})" | Out-File -Append -Encoding utf8 $log
  if ($h -ne $want[$k]) { $bad++ }
}
if ($bad -gt 0) { "STOPPED: $bad input hash mismatch(es); the app step was not run" | Out-File -Append -Encoding utf8 $log }
else {
  cmd /c "C:\c5\venv\Scripts\python.exe -m pip freeze > C:\c5\pip-freeze-v2.txt 2>&1"
  $env:PYTHONUNBUFFERED = "1"
  cmd /c "C:\c5\venv\Scripts\python.exe C:\c5\c5w2_app_win.py > C:\c5\app-console-v2.txt 2>&1"
  "app exit code $LASTEXITCODE, ended $(Get-Date -Format o)" | Out-File -Append -Encoding utf8 $log
  Get-Content C:\c5\app-console-v2.txt -Tail 15
}
$files = @("C:\c5\c5w2-transcript.txt") + (@("C:\c5\run", "C:\c5\pip-freeze-v2.txt", "C:\c5\app-console-v2.txt") | Where-Object { Test-Path $_ })
Compress-Archive -Force -Path $files -DestinationPath C:\c5\results-v2.zip
Invoke-WebRequest -UseBasicParsing -Method Put -InFile C:\c5\results-v2.zip "http://10.0.2.2:8089/results.zip" | Out-Null
Write-Host "DONE: results sent" -ForegroundColor Green
