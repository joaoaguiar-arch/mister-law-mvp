param(
    [string]$ReportPath = ".\apps_validation_report.json",
    [switch]$AttemptInstallMissing
)

$ErrorActionPreference = "Stop"

$ScriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
if (-not [System.IO.Path]::IsPathRooted($ReportPath)) {
    $ReportPath = Join-Path $ScriptDir $ReportPath
}
$ReportDir = Split-Path -Parent $ReportPath
if (-not [string]::IsNullOrWhiteSpace($ReportDir)) {
    New-Item -ItemType Directory -Path $ReportDir -Force | Out-Null
}

function Add-ToPathIfMissing {
    param(
        [Parameter(Mandatory = $true)][string]$TargetPath,
        [Parameter(Mandatory = $true)][ValidateSet("User", "Machine", "Process")][string]$Scope
    )

    if (-not (Test-Path $TargetPath)) {
        return $false
    }

    $current = ""
    if ($Scope -eq "Process") {
        $current = $env:Path
    }
    else {
        $current = [Environment]::GetEnvironmentVariable("Path", $Scope)
    }

    $parts = @()
    if ($current) {
        $parts = $current.Split(";") | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne "" }
    }

    if ($parts -contains $TargetPath) {
        return $true
    }

    $updated = if ($current) { "$current;$TargetPath" } else { $TargetPath }
    if ($Scope -eq "Process") {
        $env:Path = $updated
    }
    else {
        [Environment]::SetEnvironmentVariable("Path", $updated, $Scope)
    }
    return $true
}

function Try-WingetInstall {
    param(
        [Parameter(Mandatory = $true)][string]$Id
    )
    try {
        winget install --id $Id --exact --source winget --accept-package-agreements --accept-source-agreements --disable-interactivity --silent | Out-Host
        return $true
    }
    catch {
        return $false
    }
}

# 1) Corrige PATH do LibreOffice no usuário e na sessão atual.
$libreOfficeProgramDir = "C:\Program Files\LibreOffice\program"
$addedUser = Add-ToPathIfMissing -TargetPath $libreOfficeProgramDir -Scope User
$addedProcess = Add-ToPathIfMissing -TargetPath $libreOfficeProgramDir -Scope Process

# 2) Opcionalmente tenta instalar apps faltantes.
if ($AttemptInstallMissing) {
    $null = Try-WingetInstall -Id "TheDocumentFoundation.LibreOffice"
    $null = Try-WingetInstall -Id "tesseract-ocr.tesseract"
    $null = Try-WingetInstall -Id "Docker.DockerDesktop"
    $null = Try-WingetInstall -Id "Memurai.MemuraiDeveloper"
}

# 3) Validação automática dos 4 apps.
$results = @()

# LibreOffice
$libPath = "C:\Program Files\LibreOffice\program\soffice.exe"
$libCmd = Get-Command soffice -ErrorAction SilentlyContinue
$libInstalled = (Test-Path $libPath) -or ($null -ne $libCmd)
$libVersion = ""
if (Test-Path $libPath) {
    try { $libVersion = (Get-Item $libPath).VersionInfo.ProductVersion } catch {}
}
$results += [PSCustomObject]@{
    app = "LibreOffice"
    installed = $libInstalled
    command_available = ($null -ne $libCmd)
    binary_path = if (Test-Path $libPath) { $libPath } elseif ($libCmd) { $libCmd.Source } else { "" }
    version = $libVersion
    status = if ($libInstalled) { "PASS" } else { "FAIL" }
}

# Tesseract
$tesPaths = @(
    "C:\Program Files\Tesseract-OCR\tesseract.exe",
    "C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"
)
$tesPath = $tesPaths | Where-Object { Test-Path $_ } | Select-Object -First 1
$tesCmd = Get-Command tesseract -ErrorAction SilentlyContinue
$tesInstalled = ($null -ne $tesPath) -or ($null -ne $tesCmd)
$tesVersion = ""
$tesExe = ""
if ($tesPath) { $tesExe = $tesPath } elseif ($tesCmd) { $tesExe = $tesCmd.Source }
if ($tesExe) {
    try { $tesVersion = (& $tesExe --version 2>&1 | Select-Object -First 1 | Out-String).Trim() } catch {}
}
$results += [PSCustomObject]@{
    app = "Tesseract"
    installed = $tesInstalled
    command_available = ($null -ne $tesCmd)
    binary_path = $tesExe
    version = $tesVersion
    status = if ($tesInstalled -and $tesVersion) { "PASS" } elseif ($tesInstalled) { "WARN" } else { "FAIL" }
}

# Docker
$dockerCmd = Get-Command docker -ErrorAction SilentlyContinue
$dockerDesktopPath = "C:\Program Files\Docker\Docker\Docker Desktop.exe"
$dockerCliPath = "C:\Program Files\Docker\Docker\resources\bin\docker.exe"
$dockerInstalled = ($null -ne $dockerCmd) -or (Test-Path $dockerDesktopPath) -or (Test-Path $dockerCliPath)
$dockerVersion = ""
if ($dockerCmd) {
    try { $dockerVersion = (& docker --version 2>&1 | Out-String).Trim() } catch {}
}
$results += [PSCustomObject]@{
    app = "Docker"
    installed = $dockerInstalled
    command_available = ($null -ne $dockerCmd)
    binary_path = if ($dockerCmd) { $dockerCmd.Source } elseif (Test-Path $dockerCliPath) { $dockerCliPath } else { "" }
    version = $dockerVersion
    status = if ($dockerVersion) { "PASS" } elseif ($dockerInstalled) { "WARN" } else { "FAIL" }
}

# Memurai
$memSvc = Get-Service -Name "Memurai*" -ErrorAction SilentlyContinue | Select-Object -First 1
$memPaths = @(
    "C:\Program Files\Memurai\memurai.exe",
    "C:\Program Files\Memurai\memurai-cli.exe"
)
$memPath = $memPaths | Where-Object { Test-Path $_ } | Select-Object -First 1
$memCmd = Get-Command memurai -ErrorAction SilentlyContinue
$memInstalled = ($null -ne $memSvc) -or ($null -ne $memPath) -or ($null -ne $memCmd)
$memVersion = if ($memSvc) { "ServiceStatus=$($memSvc.Status)" } else { "" }
$results += [PSCustomObject]@{
    app = "Memurai"
    installed = $memInstalled
    command_available = ($null -ne $memCmd)
    binary_path = if ($memPath) { $memPath } elseif ($memCmd) { $memCmd.Source } else { "" }
    version = $memVersion
    status = if ($memSvc) { "PASS" } elseif ($memInstalled) { "WARN" } else { "FAIL" }
}

$report = [PSCustomObject]@{
    generated_at = (Get-Date).ToString("s")
    path_fix = [PSCustomObject]@{
        libreoffice_user_path_ok = $addedUser
        libreoffice_process_path_ok = $addedProcess
    }
    results = $results
}

$report | ConvertTo-Json -Depth 5 | Set-Content -Path $ReportPath -Encoding UTF8

Write-Host "Validação concluída. Relatório salvo em: $ReportPath" -ForegroundColor Green
$results | Format-Table -AutoSize
