# Pre-PR check script. Owner: team leader.
# Usage (from repo root):  powershell -ExecutionPolicy Bypass -File scripts/check.ps1
# Optional:                -SkipFrontend   skip frontend lint/build (backend-only change)
# Messages are in English on purpose: Windows PowerShell 5.1 misreads UTF-8 files without BOM.

param(
    [switch]$SkipFrontend
)

$ErrorActionPreference = 'Continue'
$repoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $repoRoot

$results = New-Object System.Collections.ArrayList

function Add-Result([string]$name, [string]$status, [string]$detail) {
    [void]$results.Add([pscustomobject]@{ Step = $name; Status = $status; Detail = $detail })
}

function Invoke-Step([string]$name, [scriptblock]$action) {
    Write-Host ""
    Write-Host "==== $name ====" -ForegroundColor Cyan
    & $action
    if ($LASTEXITCODE -eq 0) { Add-Result $name 'PASS' '' } else { Add-Result $name 'FAIL' "exit code $LASTEXITCODE" }
}

# ---- 0. Git context ----
Write-Host "==== Git context ====" -ForegroundColor Cyan
$branch = (git branch --show-current) 2>$null
Write-Host "Branch: $branch"
if ($branch -eq 'main') {
    Write-Host "WARNING: you are on main. Create a feature branch before committing." -ForegroundColor Yellow
}
git fetch origin --quiet 2>$null
$changed = @()
if ($LASTEXITCODE -eq 0) {
    $base = (git merge-base HEAD origin/main) 2>$null
    if ($base) {
        $changed = @(git diff --name-only $base) + @(git diff --name-only) + @(git ls-files --others --exclude-standard) | Sort-Object -Unique
        $behind = (git rev-list --count HEAD..origin/main) 2>$null
        if ($behind -and [int]$behind -gt 0) {
            Write-Host "WARNING: branch is $behind commit(s) behind origin/main. Run: git rebase origin/main" -ForegroundColor Yellow
        }
    }
}
Write-Host "Changed files vs origin/main (check they are all in YOUR ownership, see docs/team/ownership.md):"
if ($changed.Count -eq 0) { Write-Host "  (none detected)" } else { $changed | ForEach-Object { Write-Host "  $_" } }

# ---- Backend ----
$python = Join-Path $repoRoot '.venv\Scripts\python.exe'
if (-not (Test-Path $python)) {
    Add-Result 'backend' 'FAIL' '.venv not found; create it first (see docs/team/git-workflow.md)'
} elseif (-not (Test-Path (Join-Path $repoRoot 'pyproject.toml'))) {
    Add-Result 'backend' 'SKIP' 'pyproject.toml not created yet (leader Day 0 task)'
} else {
    Invoke-Step 'ruff check' { & $python -m ruff check . }

    $changedPy = @($changed | Where-Object { $_ -like '*.py' -and (Test-Path $_) })
    if ($changedPy.Count -gt 0) {
        Invoke-Step 'ruff format --check (changed files only)' { & $python -m ruff format --check @changedPy }
    } else {
        Add-Result 'ruff format --check (changed files only)' 'SKIP' 'no changed .py files'
    }

    Invoke-Step 'pytest (full suite)' { & $python -m pytest -q }

    $lintImports = Join-Path $repoRoot '.venv\Scripts\lint-imports.exe'
    if (Test-Path $lintImports) {
        Invoke-Step 'lint-imports' { & $lintImports }
    } else {
        Add-Result 'lint-imports' 'FAIL' 'import-linter not installed in .venv'
    }
}

# ---- Frontend ----
$frontend = Join-Path $repoRoot 'frontend'
if ($SkipFrontend) {
    Add-Result 'frontend' 'SKIP' '-SkipFrontend given'
} elseif (-not (Test-Path (Join-Path $frontend 'package.json'))) {
    Add-Result 'frontend' 'SKIP' 'frontend/package.json not found'
} elseif (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
    Add-Result 'frontend' 'FAIL' 'frontend/node_modules missing; run npm ci in frontend/'
} else {
    Push-Location $frontend
    Invoke-Step 'frontend lint' { npm run lint }
    Invoke-Step 'frontend build' { npm run build }
    Pop-Location
}

# ---- Summary ----
Write-Host ""
Write-Host "==== Summary ====" -ForegroundColor Cyan
$results | Format-Table -AutoSize | Out-String -Width 200 | Write-Host
$failed = @($results | Where-Object { $_.Status -eq 'FAIL' })
if ($failed.Count -gt 0) {
    Write-Host "CHECK FAILED: fix the failing steps before opening a PR." -ForegroundColor Red
    exit 1
}
Write-Host "CHECK PASSED (SKIP steps are listed above; mention them in the PR if relevant)." -ForegroundColor Green
exit 0
