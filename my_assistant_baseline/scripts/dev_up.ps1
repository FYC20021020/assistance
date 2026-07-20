param(
    [int]$Port = 8000,
    [switch]$WithUI,
    [int]$UiPort = 7860,
    [switch]$NoBrowser,
    [switch]$SkipWarmup,
    [switch]$AllowDegradedVoice
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$PidDir = Join-Path $Root ".dev"
New-Item -ItemType Directory -Force -Path $PidDir | Out-Null

$BackendPidFile = Join-Path $PidDir "backend.pid"
$UiPidFile = Join-Path $PidDir "ui.pid"

Write-Host "Starting backend on port $Port ..."
$backend = Start-Process -FilePath python -ArgumentList @(
    "-m", "uvicorn", "backend.app.main:app",
    "--reload", "--host", "127.0.0.1", "--port", "$Port",
    "--ws-ping-interval", "30", "--ws-ping-timeout", "30"
) -WorkingDirectory $Root -PassThru
$backend.Id | Out-File -Encoding ascii $BackendPidFile

$ready = $false
for ($i = 0; $i -lt 40; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/health" -Method Get -TimeoutSec 3
        if ($resp.status -eq "ok") {
            $ready = $true
            break
        }
    } catch {
    }
}

if (-not $ready) {
    Write-Host "Backend did not become ready in time."
    exit 1
}

$doctor = $null
try {
    $doctor = Invoke-RestMethod -Uri "http://127.0.0.1:$Port/doctor" -Method Get -TimeoutSec 5
} catch {
    Write-Host "Backend came up, but /doctor could not be read: $($_.Exception.Message)"
    Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
    exit 1
}

function Get-FailedDoctorChecks {
    param([object]$Checks)

    $failed = @()
    if ($null -eq $Checks) {
        return $failed
    }

    if ($Checks -is [System.Collections.IDictionary]) {
        foreach ($entry in $Checks.GetEnumerator()) {
            if (-not [bool]$entry.Value) {
                $failed += [string]$entry.Key
            }
        }
        return $failed
    }

    foreach ($prop in $Checks.PSObject.Properties) {
        if (-not [bool]$prop.Value) {
            $failed += [string]$prop.Name
        }
    }
    return $failed
}

if (($doctor.status -ne "ok") -and (-not $AllowDegradedVoice)) {
    Write-Host "Backend is up, but diagnostics are degraded. Refusing to continue."
    Write-Host "Failed checks:"
    $failedChecks = Get-FailedDoctorChecks -Checks $doctor.checks
    if ($failedChecks.Count -eq 0) {
        Write-Host " - (no individual failed checks were returned; inspect /doctor directly)"
    } else {
        foreach ($name in $failedChecks) {
            Write-Host " - $name"
        }
    }
    Write-Host "Hint: use -AllowDegradedVoice only if you knowingly want a degraded text-first session."
    Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
    exit 1
}

Write-Host "Backend ready: http://127.0.0.1:$Port"
if ($doctor.status -ne "ok") {
    Write-Host "Diagnostics degraded, but continuing because -AllowDegradedVoice was provided."
}

if (-not $SkipWarmup) {
    $FastModel = if ($env:FAST_MODEL_NAME) { $env:FAST_MODEL_NAME } else { "qwen3:4b" }
    $OllamaApi = if ($env:OLLAMA_BASE_URL) { $env:OLLAMA_BASE_URL.TrimEnd("/") } else { "http://localhost:11434/api" }
    try {
        Write-Host "Prewarming fast model: $FastModel ..."
        $WarmPayload = @{
            model = $FastModel
            messages = @(
                @{ role = "system"; content = "Warm up the model and reply briefly." },
                @{ role = "user"; content = "你好" }
            )
            stream = $false
            keep_alive = if ($env:OLLAMA_KEEP_ALIVE) { $env:OLLAMA_KEEP_ALIVE } else { "30m" }
            options = @{ num_predict = 8; num_ctx = 1024; temperature = 0.2 }
        } | ConvertTo-Json -Depth 6
        Invoke-RestMethod -Uri "$OllamaApi/chat" -Method Post -ContentType "application/json" -Body $WarmPayload -TimeoutSec 90 | Out-Null
        Write-Host "Warmup complete."
    } catch {
        Write-Host "Warmup skipped: $($_.Exception.Message)"
    }
}

if (-not $NoBrowser) {
    Start-Process "http://127.0.0.1:$Port/docs" | Out-Null
}

if ($WithUI) {
    Write-Host "Starting Gradio dev UI on port $UiPort ..."
    $ui = Start-Process -FilePath python -ArgumentList @("scripts/dev_ui.py") -WorkingDirectory $Root -PassThru
    $ui.Id | Out-File -Encoding ascii $UiPidFile
    if (-not $NoBrowser) {
        Start-Sleep -Seconds 2
        Start-Process "http://127.0.0.1:$UiPort" | Out-Null
    }
}

Write-Host "Done."
