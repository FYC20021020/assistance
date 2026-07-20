param(
    [string]$BaseUrl = "http://127.0.0.1:8000"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

Write-Host "[1/5] health"
python scripts/dev_check.py --base-url $BaseUrl health

Write-Host "[2/5] personas"
python scripts/dev_check.py --base-url $BaseUrl personas

Write-Host "[3/5] candidate preference scenario"
python scripts/dev_check.py --base-url $BaseUrl scenario candidate_preference --session smoke-pref

Write-Host "[4/5] memory status"
python scripts/dev_check.py --base-url $BaseUrl memory-status

Write-Host "[5/5] candidates"
python scripts/dev_check.py --base-url $BaseUrl candidates
