# Runs the built program on a real Windows machine, without earbuds.
$ErrorActionPreference = 'Stop'
$exe = Resolve-Path 'dist/BlueDeck/BlueDeck.exe'
$check = Start-Process $exe '--check' -PassThru -Wait
if ($check.ExitCode) { Get-Content "$env:LOCALAPPDATA\BlueDeck\log.txt"; throw 'A part did not load.' }
$app = Start-Process $exe '--demo --tray' -PassThru
try {
    Start-Sleep 8
    $data = "$env:LOCALAPPDATA\BlueDeck-demo"
    $url = (Get-Content "$data\running.json" | ConvertFrom-Json).url.Split('#')[0]
    $page = Invoke-WebRequest $url -UseBasicParsing
    if ($page.Headers['X-App'] -ne 'BlueDeck') { throw 'The window page is wrong.' }
    $log = Get-Content "$data\log.txt" -Raw
    if ($log -match 'ERROR') { throw $log }
    Write-Host $log
} finally { Stop-Process $app -Force -ErrorAction SilentlyContinue }
