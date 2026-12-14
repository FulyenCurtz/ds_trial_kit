<#
.SYNOPSIS
Safely installs, verifies, or removes the DS AI Workflow Trial overlay inside a
target work Git repository using `.git/info/exclude` (never modifying `.gitignore`
and refusing loudly if any target overlay path is already tracked by Git).

.EXAMPLE
.\scripts\install_overlay.ps1 -TargetRepo "C:\work\my-ds-repo" -Verify

.EXAMPLE
.\scripts\install_overlay.ps1 -TargetRepo "C:\work\my-ds-repo" -Uninstall
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$TargetRepo,

    [switch]$Verify,
    [switch]$Uninstall,
    [switch]$Force,
    [switch]$PurgeNotes
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$TrialRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$RepoPath = (Resolve-Path $TargetRepo).Path

# Confirm target is a Git repository
$gitDirCheck = & git -C $RepoPath rev-parse --is-inside-work-tree 2>&1
if ($LASTEXITCODE -ne 0 -or ($gitDirCheck | Out-String).Trim() -ne 'true') {
    Write-Error "Target is not a Git repository: $RepoPath"
    exit 1
}

$excludeRel = (& git -C $RepoPath rev-parse --git-path info/exclude 2>&1 | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($excludeRel)) {
    Write-Error "Failed to resolve .git/info/exclude for $RepoPath"
    exit 1
}
$ExcludeFile = if ([System.IO.Path]::IsPathRooted($excludeRel)) {
    $excludeRel
} else {
    Join-Path $RepoPath $excludeRel
}

$BeginMarker = '# BEGIN ds-ai-workflow-trial-kit'
$EndMarker   = '# END ds-ai-workflow-trial-kit'

$ManagedFiles = @(
    @{ Src = '.github\copilot-instructions.md';       Dst = '.github\copilot-instructions.md';       PreserveIfExists = $true  },
    @{ Src = '.github\prompts\cold-audit.prompt.md';   Dst = '.github\prompts\cold-audit.prompt.md';   PreserveIfExists = $false },
    @{ Src = '.github\prompts\hostile-check.prompt.md';Dst = '.github\prompts\hostile-check.prompt.md';PreserveIfExists = $false },
    @{ Src = '.github\prompts\option-0.prompt.md';     Dst = '.github\prompts\option-0.prompt.md';     PreserveIfExists = $false },
    @{ Src = '.github\prompts\rollover.prompt.md';     Dst = '.github\prompts\rollover.prompt.md';     PreserveIfExists = $false },
    @{ Src = '.github\prompts\trial-summary.prompt.md';Dst = '.github\prompts\trial-summary.prompt.md';PreserveIfExists = $false },
    @{ Src = 'scripts\ds_context_pack.py';             Dst = '.trial-kit\ds_context_pack.py';          PreserveIfExists = $false },
    @{ Src = 'templates\NEGATIVE_KNOWLEDGE.md';        Dst = '.trial-kit\NEGATIVE_KNOWLEDGE.md';       PreserveIfExists = $true  }
)

$ExcludeEntries = @(
    '.github/copilot-instructions.md',
    '.github/prompts/cold-audit.prompt.md',
    '.github/prompts/hostile-check.prompt.md',
    '.github/prompts/option-0.prompt.md',
    '.github/prompts/rollover.prompt.md',
    '.github/prompts/trial-summary.prompt.md',
    '.trial-kit/'
)

function Test-TrackedPath {
    param([string]$RelPath)
    $posix = $RelPath -replace '\\', '/'
    $tracked = & git -C $RepoPath ls-files -- $posix 2>$null
    return -not [string]::IsNullOrWhiteSpace(($tracked | Out-String).Trim())
}

function Remove-ExcludeBlock {
    param([string]$FilePath)
    if (-not (Test-Path $FilePath)) { return }
    $lines = Get-Content -Path $FilePath
    $out = New-Object System.Collections.Generic.List[string]
    $inBlock = $false
    foreach ($ln in $lines) {
        if ($ln.Trim() -eq $BeginMarker) { $inBlock = $true; continue }
        if ($ln.Trim() -eq $EndMarker)   { $inBlock = $false; continue }
        if (-not $inBlock) { [void]$out.Add($ln) }
    }
    Set-Content -Path $FilePath -Value $out -Encoding UTF8
}

# Safety check: refuse if ANY managed path is tracked by the company repository
$trackedCollisions = @()
foreach ($item in $ManagedFiles) {
    if (Test-TrackedPath $item.Dst) {
        $trackedCollisions += $item.Dst
    }
}
if ($trackedCollisions.Count -gt 0) {
    Write-Error ("REFUSED: The following overlay path(s) are ALREADY git-tracked in {0}: {1}. Will not overwrite or exclude company-tracked files." -f $RepoPath, ($trackedCollisions -join ', '))
    exit 2
}

if ($Uninstall) {
    foreach ($item in $ManagedFiles) {
        if ($item.Dst -eq '.trial-kit\NEGATIVE_KNOWLEDGE.md' -and -not $PurgeNotes) {
            continue
        }
        $full = Join-Path $RepoPath $item.Dst
        if (Test-Path $full) {
            Remove-Item -Path $full -Force
        }
    }
    $outDir = Join-Path $RepoPath '.trial-kit\out'
    if (Test-Path $outDir) {
        Remove-Item -Path $outDir -Recurse -Force
    }
    if ($PurgeNotes) {
        $tkDir = Join-Path $RepoPath '.trial-kit'
        if (Test-Path $tkDir) { Remove-Item -Path $tkDir -Recurse -Force }
    }
    Remove-ExcludeBlock -FilePath $ExcludeFile
    Write-Output "Uninstalled overlay from $RepoPath (company .gitignore untouched)."
    if (-not $PurgeNotes -and (Test-Path (Join-Path $RepoPath '.trial-kit\NEGATIVE_KNOWLEDGE.md'))) {
        Write-Output "Note: Preserved .trial-kit\NEGATIVE_KNOWLEDGE.md (re-run with -PurgeNotes to delete it)."
    }
    exit 0
}

# 1. Write .git/info/exclude block BEFORE copying files so git status stays clean
$excludeParent = Split-Path -Path $ExcludeFile -Parent
if (-not (Test-Path $excludeParent)) {
    New-Item -ItemType Directory -Path $excludeParent -Force | Out-Null
}
Remove-ExcludeBlock -FilePath $ExcludeFile
$block = @($BeginMarker) + $ExcludeEntries + @($EndMarker)
Add-Content -Path $ExcludeFile -Value $block -Encoding UTF8

# 2. Copy managed overlay files
$copied = 0
$preserved = 0
foreach ($item in $ManagedFiles) {
    $srcPath = Join-Path $TrialRoot $item.Src
    $dstPath = Join-Path $RepoPath $item.Dst
    if (-not (Test-Path $srcPath)) {
        Write-Error "Missing source file in trial kit: $srcPath"
        exit 1
    }
    $dstDir = Split-Path -Path $dstPath -Parent
    if (-not (Test-Path $dstDir)) {
        New-Item -ItemType Directory -Path $dstDir -Force | Out-Null
    }
    if ((Test-Path $dstPath) -and $item.PreserveIfExists -and -not $Force) {
        $preserved++
        continue
    }
    Copy-Item -Path $srcPath -Destination $dstPath -Force
    $copied++
}

$outDirPath = Join-Path $RepoPath '.trial-kit\out'
if (-not (Test-Path $outDirPath)) {
    New-Item -ItemType Directory -Path $outDirPath -Force | Out-Null
}

Write-Output "Installed overlay into $RepoPath (copied=$copied, preserved=$preserved, exclude=$ExcludeFile)."

if ($Verify) {
    $errors = 0
    foreach ($entry in $ExcludeEntries) {
        $probe = $entry.TrimEnd('/')
        & git -C $RepoPath check-ignore -q -- $probe
        if ($LASTEXITCODE -ne 0) {
            Write-Warning "NOT IGNORED by git: $probe"
            $errors++
        }
    }
    $instPath = Join-Path $RepoPath '.github\copilot-instructions.md'
    $instLines = (Get-Content -Path $instPath).Count
    if ($instLines -ge 60) {
        Write-Warning "copilot-instructions.md has $instLines lines (must be < 60 lines)."
        $errors++
    } else {
        Write-Output "Line-cap check PASS: .github/copilot-instructions.md = $instLines / 60 lines."
    }
    if (Test-Path (Join-Path $RepoPath 'AGENTS.md')) {
        Write-Warning "AGENTS.md also exists at repo root. Run 'Chat: Open Customizations' in VS Code to verify Copilot is not loading BOTH files (double token billing)."
    }
    $dirtyOverlay = & git -C $RepoPath status --short -- .github/copilot-instructions.md .github/prompts/ .trial-kit/
    if (-not [string]::IsNullOrWhiteSpace(($dirtyOverlay | Out-String).Trim())) {
        Write-Warning "Git status shows overlay paths: $dirtyOverlay"
        $errors++
    }
    if ($errors -gt 0) {
        Write-Error "Verification failed with $errors warning(s)."
        exit 1
    }
    Write-Output "Verification PASS: all overlay files excluded via .git/info/exclude and git status is clean."
}
