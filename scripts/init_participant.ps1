<#
.SYNOPSIS
Scaffolds a new participant folder under trials/<handle>/ inside this Trial Repo
so any teammate can log their own 6-task trial and PR results back to the team.

.EXAMPLE
.\scripts\init_participant.ps1 -Name jdoe -TrialStart 2026-12-15 -Budget 100
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$Name,

    [string]$TrialStart = (Get-Date -Format 'yyyy-MM-dd'),

    [int]$Budget = 100,

    [switch]$Force
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if ($Name -notmatch '^[A-Za-z0-9][A-Za-z0-9._-]{0,39}$') {
    Write-Error "Invalid participant handle '$Name'. Use 1-40 ASCII letters, digits, '.', '_', or '-'."
    exit 2
}
if ($TrialStart -notmatch '^\d{4}-\d{2}-\d{2}$') {
    Write-Error "Invalid -TrialStart '$TrialStart'. Use YYYY-MM-DD."
    exit 2
}

$TrialRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$TemplatePath = Join-Path $TrialRoot 'templates\trial-log.md'
$ParticipantDir = Join-Path $TrialRoot ("trials\$Name")
$LogPath = Join-Path $ParticipantDir 'trial-log.md'

if (-not (Test-Path $TemplatePath)) {
    Write-Error "Missing template: $TemplatePath"
    exit 1
}

if (-not (Test-Path $ParticipantDir)) {
    New-Item -ItemType Directory -Path $ParticipantDir -Force | Out-Null
}

if ((Test-Path $LogPath) -and -not $Force) {
    Write-Error "Trial log already exists at $LogPath. Pass -Force to overwrite."
    exit 1
}

$content = Get-Content -Path $TemplatePath -Raw
$content = $content.Replace('{{PARTICIPANT}}', $Name)
$content = $content.Replace('{{TRIAL_START}}', $TrialStart)
$content = $content.Replace('{{BUDGET}}', [string]$Budget)
Set-Content -Path $LogPath -Value $content -Encoding UTF8

Write-Output "Initialized participant folder: $ParticipantDir"
Write-Output ""
Write-Output "Next 3 commands:"
Write-Output "  1. Inspect Copilot DB schema (read-only; defaults to %USERPROFILE%\.copilot\session-store.db):"
Write-Output "     python .\scripts\trial_telemetry.py inspect"
Write-Output "  2. Install overlay into your target work DS repo:"
Write-Output "     .\scripts\install_overlay.ps1 -TargetRepo `"C:\path\to\work-ds-repo`" -Verify"
Write-Output "  3. After 6 tasks, export telemetry & run /trial-summary:"
Write-Output "     python .\scripts\trial_telemetry.py report --trial-start $TrialStart --budget $Budget --out `".\trials\$Name\telemetry_report.md`""
