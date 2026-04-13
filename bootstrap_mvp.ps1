param(
    [switch]$SkipPython,
    [switch]$SkipApps,
    [switch]$IncludeHeavyApps,
    [switch]$SkipPathUpdate,
    [string]$ReportPath = ".\bootstrap_mvp_report.json"
)

$ErrorActionPreference = "Stop"

function New-Result {
    param(
        [string]$Name,
        [string]$Type,
        [string]$Status,
        [string]$Message
    )
    [PSCustomObject]@{
        name = $Name
        type = $Type
        status = $Status
        message = $Message
        timestamp = (Get-Date).ToString("s")
    }
}

function Ensure-UserPathContains {
    param([string]$EntryPath)
    try {
        $entry = [System.IO.Path]::GetFullPath($EntryPath)
        $entry = $entry.TrimEnd('\')
        $current = [Environment]::GetEnvironmentVariable("Path", "User")
        if ([string]::IsNullOrWhiteSpace($current)) {
            [Environment]::SetEnvironmentVariable("Path", $entry, "User")
            return (New-Result -Name "PATH" -Type "env" -Status "ok" -Message "created with $entry")
        }
        $parts = $current.Split(";") |
            ForEach-Object { $_.Trim() } |
            Where-Object { $_ -ne "" } |
            ForEach-Object {
                try {
                    ([System.IO.Path]::GetFullPath($_)).TrimEnd('\')
                }
                catch {
                    $_
                }
            }

        $uniqueParts = [System.Collections.Generic.List[string]]::new()
        foreach ($part in $parts) {
            if (-not $uniqueParts.Contains($part)) {
                $uniqueParts.Add($part)
            }
        }

        if ($uniqueParts.Contains($entry)) {
            $updated = $uniqueParts -join ";"
            [Environment]::SetEnvironmentVariable("Path", $updated, "User")
            return (New-Result -Name "PATH" -Type "env" -Status "ok" -Message "already contains $entry")
        }
        $updated = (($uniqueParts + $entry) | Select-Object -Unique) -join ";"
        [Environment]::SetEnvironmentVariable("Path", $updated, "User")
        return (New-Result -Name "PATH" -Type "env" -Status "ok" -Message "added $entry")
    }
    catch {
        return (New-Result -Name "PATH" -Type "env" -Status "failed" -Message $_.Exception.Message)
    }
}

function Install-PipPackage {
    param([string]$Package)
    try {
        python -m pip install --upgrade $Package | Out-Host
        return (New-Result -Name $Package -Type "python" -Status "ok" -Message "installed")
    }
    catch {
        return (New-Result -Name $Package -Type "python" -Status "failed" -Message $_.Exception.Message)
    }
}

function Install-WingetPackage {
    param(
        [string]$Id,
        [string]$Name
    )
    $markers = @(
        "Nenhum instalador aplicável encontrado",
        "No applicable installer found",
        "No package found matching input criteria",
        "Nenhum pacote foi encontrado"
    )
    $alreadyInstalledMarkers = @(
        "Foi encontrado um pacote existente já instalado",
        "No available upgrade found",
        "Nenhuma atualização disponível foi encontrada",
        "Installed package is up to date"
    )

    try {
        $listed = winget list --id $Id --source winget 2>&1 | Out-String
        foreach ($marker in $alreadyInstalledMarkers) {
            if ($listed -like "*$marker*") {
                return (New-Result -Name $Name -Type "app" -Status "ok" -Message "already installed")
            }
        }
        if ($listed -notlike "*Nenhum pacote instalado foi encontrado*") {
            if ($listed -match [regex]::Escape($Id)) {
                return (New-Result -Name $Name -Type "app" -Status "ok" -Message "already installed")
            }
        }
    }
    catch {
        # segue para tentativa de instalacao
    }

    try {
        $output = winget install --id $Id --exact --source winget --accept-package-agreements --accept-source-agreements --disable-interactivity --silent --scope user 2>&1 | Out-String
        $failedByText = $false
        foreach ($marker in $markers) {
            if ($output -like "*$marker*") {
                $failedByText = $true
                break
            }
        }
        if (-not $failedByText) {
            foreach ($marker in $alreadyInstalledMarkers) {
                if ($output -like "*$marker*") {
                    return (New-Result -Name $Name -Type "app" -Status "ok" -Message "already installed")
                }
            }
        }
        if ($LASTEXITCODE -eq 0 -and -not $failedByText) {
            return (New-Result -Name $Name -Type "app" -Status "ok" -Message "installed user scope")
        }
    }
    catch {
        $output = $_.Exception.Message
    }

    try {
        $output2 = winget install --id $Id --exact --source winget --accept-package-agreements --accept-source-agreements --disable-interactivity --silent 2>&1 | Out-String
        $failedByText = $false
        foreach ($marker in $markers) {
            if ($output2 -like "*$marker*") {
                $failedByText = $true
                break
            }
        }
        if (-not $failedByText) {
            foreach ($marker in $alreadyInstalledMarkers) {
                if ($output2 -like "*$marker*") {
                    return (New-Result -Name $Name -Type "app" -Status "ok" -Message "already installed")
                }
            }
        }
        if ($LASTEXITCODE -eq 0 -and -not $failedByText) {
            return (New-Result -Name $Name -Type "app" -Status "ok" -Message "installed default scope")
        }
        return (New-Result -Name $Name -Type "app" -Status "failed" -Message ($output2.Trim()))
    }
    catch {
        return (New-Result -Name $Name -Type "app" -Status "failed" -Message $_.Exception.Message)
    }
}

$results = New-Object System.Collections.Generic.List[object]

Write-Host "== Bootstrap MVP Dr. Joao ==" -ForegroundColor Cyan
python -m pip install --upgrade pip setuptools wheel | Out-Host

if (-not $SkipPathUpdate) {
    $userScripts = python -c "import site; print(site.USER_BASE + r'\Scripts')"
    if ($userScripts) {
        $results.Add((Ensure-UserPathContains -EntryPath $userScripts.Trim()))
    }
}

if (-not $SkipPython) {
    $pythonPackages = @(
        "pyarrow",
        "pymupdf",
        "pypdf",
        "requests",
        "playwright",
        "duckdb",
        "prefect",
        "spacy",
        "ocrmypdf",
        "pytest"
    )

    foreach ($pkg in $pythonPackages) {
        Write-Host "Installing Python package: $pkg" -ForegroundColor Yellow
        $results.Add((Install-PipPackage -Package $pkg))
    }

    try {
        Write-Host "Installing Playwright browser: chromium" -ForegroundColor Yellow
        python -m playwright install chromium | Out-Host
        $results.Add((New-Result -Name "playwright-chromium" -Type "python" -Status "ok" -Message "installed"))
    }
    catch {
        $results.Add((New-Result -Name "playwright-chromium" -Type "python" -Status "failed" -Message $_.Exception.Message))
    }

    try {
        Write-Host "Installing spaCy PT model: pt_core_news_lg" -ForegroundColor Yellow
        python -m spacy download pt_core_news_lg | Out-Host
        $results.Add((New-Result -Name "pt_core_news_lg" -Type "python-model" -Status "ok" -Message "installed"))
    }
    catch {
        try {
            Write-Host "Fallback spaCy model: pt_core_news_md" -ForegroundColor Yellow
            python -m spacy download pt_core_news_md | Out-Host
            $results.Add((New-Result -Name "pt_core_news_md" -Type "python-model" -Status "ok" -Message "installed"))
        }
        catch {
            $results.Add((New-Result -Name "spacy-pt-model" -Type "python-model" -Status "failed" -Message $_.Exception.Message))
        }
    }
}

if (-not $SkipApps) {
    $coreApps = @(
        @{ id = "TheDocumentFoundation.LibreOffice"; name = "LibreOffice" },
        @{ id = "tesseract-ocr.tesseract"; name = "Tesseract OCR" }
    )

    foreach ($app in $coreApps) {
        Write-Host "Installing app: $($app.name)" -ForegroundColor Yellow
        $results.Add((Install-WingetPackage -Id $app.id -Name $app.name))
    }

    $libreOfficeProgram = "C:\Program Files\LibreOffice\program"
    if (Test-Path $libreOfficeProgram) {
        $results.Add((Ensure-UserPathContains -EntryPath $libreOfficeProgram))
    }

    if ($IncludeHeavyApps) {
        $heavyApps = @(
            @{ id = "Docker.DockerDesktop"; name = "Docker Desktop" },
            @{ id = "Memurai.MemuraiDeveloper"; name = "Memurai (Redis-compatible)" }
        )
        foreach ($app in $heavyApps) {
            Write-Host "Installing heavy app: $($app.name)" -ForegroundColor Yellow
            $results.Add((Install-WingetPackage -Id $app.id -Name $app.name))
        }
    }
}

$summary = [PSCustomObject]@{
    generated_at = (Get-Date).ToString("s")
    machine = $env:COMPUTERNAME
    python = (python --version)
    include_heavy_apps = [bool]$IncludeHeavyApps
    results = $results
}

$json = $summary | ConvertTo-Json -Depth 5
$json | Set-Content -Path $ReportPath -Encoding UTF8

Write-Host ""
Write-Host "Bootstrap concluido. Relatorio: $ReportPath" -ForegroundColor Green
Write-Host "Resumo:" -ForegroundColor Cyan
$results | Group-Object status | ForEach-Object {
    Write-Host ("  {0}: {1}" -f $_.Name, $_.Count)
}
