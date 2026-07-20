param(
    [string]$ProjectName = "my_assistant"
)

[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new()
$ErrorActionPreference = "Stop"

$root = Join-Path (Get-Location) $ProjectName

$dirs = @(
    "backend/app/core",
    "backend/app/persona",
    "backend/app/memory",
    "backend/app/models",
    "backend/app/storage",
    "backend/app/schemas",
    "backend/app/utils",
    "backend/tests",
    "data/db",
    "data/logs",
    "data/personas",
    "data/snapshots",
    "runtime/configs",
    "runtime/temp",
    "scripts",
    "docs"
)

$files = @(
    "backend/app/main.py",
    "backend/app/core/orchestrator.py",
    "backend/app/core/router.py",
    "backend/app/core/session_state.py",
    "backend/app/core/event_bus.py",

    "backend/app/persona/profile.py",
    "backend/app/persona/state.py",
    "backend/app/persona/adaptive_delta.py",
    "backend/app/persona/registry.py",

    "backend/app/memory/manager.py",
    "backend/app/memory/writer.py",
    "backend/app/memory/retriever.py",
    "backend/app/memory/policies.py",

    "backend/app/models/router.py",
    "backend/app/models/llm_adapter.py",

    "backend/app/storage/db.py",
    "backend/app/storage/repositories.py",
    "backend/app/storage/event_log.py",

    "backend/app/schemas/chat.py",
    "backend/app/schemas/persona.py",
    "backend/app/schemas/memory.py",
    "backend/app/schemas/events.py",

    "backend/tests/test_persona_isolation.py",
    "backend/tests/test_memory_write_gate.py",
    "backend/tests/test_chat_flow.py",

    "runtime/configs/app.yaml",
    "runtime/configs/personas.yaml",
    "runtime/configs/memory.yaml",
    "runtime/configs/models.yaml",

    "scripts/bootstrap_env.ps1",
    "scripts/run_dev.py",

    "docs/architecture_v1.md",
    "docs/phase0_plan.md",
    "docs/roadmap.md",

    ".env.example",
    ".gitignore",
    "environment.yml",
    "pyproject.toml",
    "README.md"
)

if (!(Test-Path $root)) {
    New-Item -ItemType Directory -Path $root | Out-Null
}

foreach ($dir in $dirs) {
    $fullDir = Join-Path $root $dir
    if (!(Test-Path $fullDir)) {
        New-Item -ItemType Directory -Path $fullDir -Force | Out-Null
    }
}

foreach ($file in $files) {
    $fullFile = Join-Path $root $file
    $parent = Split-Path $fullFile -Parent
    if (!(Test-Path $parent)) {
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
    }
    if (!(Test-Path $fullFile)) {
        New-Item -ItemType File -Path $fullFile | Out-Null
    }
}

$pythonPackageDirs = @(
    "backend/app",
    "backend/app/core",
    "backend/app/persona",
    "backend/app/memory",
    "backend/app/models",
    "backend/app/storage",
    "backend/app/schemas",
    "backend/app/utils"
)

foreach ($pkg in $pythonPackageDirs) {
    $initFile = Join-Path $root (Join-Path $pkg "__init__.py")
    if (!(Test-Path $initFile)) {
        New-Item -ItemType File -Path $initFile | Out-Null
    }
}

Write-Host "Project skeleton created at: $root" -ForegroundColor Green