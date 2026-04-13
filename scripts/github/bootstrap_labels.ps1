param(
    [Parameter(Mandatory = $true)]
    [string]$Repo
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ghPath = Join-Path $env:ProgramFiles "GitHub CLI\\gh.exe"
if (-not (Test-Path $ghPath)) {
    $ghPath = "gh"
}

& $ghPath auth status *> $null
if ($LASTEXITCODE -ne 0) {
    throw "GitHub CLI is not authenticated. Run: gh auth login --hostname github.com --git-protocol https --web"
}

$labels = @(
    @{ name = "priority:p0"; color = "B60205"; description = "Highest urgency" },
    @{ name = "priority:p1"; color = "D93F0B"; description = "High priority" },
    @{ name = "priority:p2"; color = "FBCA04"; description = "Normal priority" },
    @{ name = "type:bug"; color = "D73A4A"; description = "Defect or regression" },
    @{ name = "type:feature"; color = "0E8A16"; description = "Net new capability" },
    @{ name = "type:refactor"; color = "5319E7"; description = "Internal improvement" },
    @{ name = "type:research"; color = "1D76DB"; description = "Discovery and analysis work" },
    @{ name = "status:blocked"; color = "000000"; description = "Blocked by dependency" },
    @{ name = "status:in-progress"; color = "0052CC"; description = "Work in progress" },
    @{ name = "status:ready-for-review"; color = "0E8A16"; description = "Ready for review" },
    @{ name = "agent:orchestrator"; color = "C5DEF5"; description = "Agent 1 scope" },
    @{ name = "agent:fgv"; color = "C5DEF5"; description = "Agent 2 scope" },
    @{ name = "agent:parser"; color = "C5DEF5"; description = "Agent 3 scope" },
    @{ name = "agent:qa"; color = "C5DEF5"; description = "Agent 4 scope" },
    @{ name = "agent:legal-miner"; color = "C5DEF5"; description = "Agent 5 scope" },
    @{ name = "agent:editorial"; color = "C5DEF5"; description = "Agent 6 scope" },
    @{ name = "agent:composer"; color = "C5DEF5"; description = "Agent 7 scope" },
    @{ name = "agent:growth"; color = "C5DEF5"; description = "Agent 8 scope" }
)

foreach ($label in $labels) {
    $json = $label | ConvertTo-Json -Depth 5
    $temp = New-TemporaryFile
    Set-Content -Path $temp -Value $json -Encoding UTF8

    & $ghPath api --method POST "repos/$Repo/labels" --input $temp *> $null
    if ($LASTEXITCODE -ne 0) {
        & $ghPath api --method PATCH "repos/$Repo/labels/$($label.name)" --input $temp *> $null
    }
    Remove-Item $temp -Force
}

Write-Host "Labels synchronized for $Repo." -ForegroundColor Green
