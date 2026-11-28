# organoid-c5-windows/v1: fetch the bundle from the box, check every file, install Python 3.9.13 and the app's
# pinned requirements, run the driver, and send the results back. Run in C:\c5.
$ErrorActionPreference = "Stop"; $ProgressPreference = "SilentlyContinue"
$B = "http://10.0.2.2:8088"; Set-Location C:\c5
Start-Transcript -Path C:\c5\setup-transcript.txt -Force
function Step($m) { Write-Host "`n=== $m ===" -ForegroundColor Cyan }
Step "fetch bundle"
Invoke-WebRequest -UseBasicParsing "$B/bundle.zip" -OutFile bundle.zip
Invoke-WebRequest -UseBasicParsing "$B/bundle.sha256" -OutFile bundle.sha256
$want = (Get-Content bundle.sha256).Split(" ")[0]
if ((Get-FileHash bundle.zip -Algorithm SHA256).Hash.ToLower() -ne $want) { throw "bundle.zip hash mismatch" }
Expand-Archive bundle.zip -DestinationPath C:\c5 -Force
Step "check every file against the box's manifest"
$bad = 0
foreach ($l in Get-Content C:\c5\MANIFEST.sha256) {
  $h, $p = $l -split "  ", 2; $f = Join-Path C:\c5 ($p -replace "/", "\")
  if ((Get-FileHash -LiteralPath $f -Algorithm SHA256).Hash.ToLower() -ne $h) { Write-Host "MISMATCH $p"; $bad++ }
}
if ($bad) { throw "$bad files differ from the manifest" } else { Write-Host "all files match" }
Step "Python 3.9.13 installer: MD5 and signature"
$py = "C:\c5\python-3.9.13-amd64.exe"
if ((Get-FileHash $py -Algorithm MD5).Hash.ToLower() -ne "e7062b85c3624af82079794729618eca") { throw "installer MD5 differs from python.org" }
$sig = Get-AuthenticodeSignature $py; Write-Host "signature:" $sig.Status $sig.SignerCertificate.Subject
if ($sig.Status -ne "Valid") { throw "installer signature not valid" }
Step "install Python 3.9.13 (to C:\c5\py39, no PATH change)"
if (-not (Test-Path C:\c5\py39\python.exe)) {
  Start-Process $py -Wait -ArgumentList "/quiet","InstallAllUsers=0","TargetDir=C:\c5\py39","PrependPath=0","Include_launcher=0","Include_test=0","Shortcuts=0","AssociateFiles=0"
}
& C:\c5\py39\python.exe --version
Step "venv and the app's pinned requirements"
& C:\c5\py39\python.exe -m venv C:\c5\venv
$vp = "C:\c5\venv\Scripts\python.exe"
& $vp -m pip install --disable-pip-version-check setuptools==74.1.2 2>&1 | Out-File -Append pip-log.txt
& $vp -m pip install --disable-pip-version-check -r C:\c5\cellscope-requirements.txt 2>&1 | Out-File -Append pip-log.txt
if ($LASTEXITCODE) { throw "requirements install failed (pip-log.txt)" }
& $vp -m pip freeze | Out-File -Encoding utf8 pip-freeze.txt
Step "run the app (organoid-c5-windows/v1 driver)"
$env:PYTHONUNBUFFERED = "1"
& $vp C:\c5\c5_app_win.py 2>&1 | Tee-Object -FilePath C:\c5\app-console.txt
Step "send results back to the box"
Stop-Transcript
Compress-Archive -Force -Path C:\c5\run, C:\c5\pip-freeze.txt, C:\c5\pip-log.txt, C:\c5\app-console.txt, C:\c5\setup-transcript.txt -DestinationPath C:\c5\results.zip
Invoke-WebRequest -UseBasicParsing -Method Put -InFile C:\c5\results.zip "http://10.0.2.2:8089/results.zip" | Out-Null
Write-Host "DONE: results sent" -ForegroundColor Green
