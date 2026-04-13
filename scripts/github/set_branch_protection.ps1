param(
    [Parameter(Mandatory = $true)]
    [string]$Repo,
    [string]$Branch = "main",
    [string[]]$RequiredChecks = @(
        "quality (3.10)",
        "quality (3.11)",
        "quality (3.12)"
    )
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

$payload = @{
    required_status_checks           = @{
        strict   = $true
        contexts = $RequiredChecks
    }
    enforce_admins                   = $true
    required_pull_request_reviews    = @{
        dismiss_stale_reviews           = $true
        require_code_owner_reviews      = $true
        required_approving_review_count = 1
    }
    restrictions                     = $null
    required_linear_history          = $true
    allow_force_pushes               = $false
    allow_deletions                  = $false
    block_creations                  = $false
    required_conversation_resolution = $true
    lock_branch                      = $false
    allow_fork_syncing               = $true
}

$temp = New-TemporaryFile
Set-Content -Path $temp -Value ($payload | ConvertTo-Json -Depth 10) -Encoding UTF8

& $ghPath api `
    --method PUT `
    "repos/$Repo/branches/$Branch/protection" `
    -H "Accept: application/vnd.github+json" `
    --input $temp

Remove-Item $temp -Force
Write-Host "Branch protection applied to $Repo ($Branch)." -ForegroundColor Green
