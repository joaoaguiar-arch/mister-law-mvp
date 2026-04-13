param(
    [string]$LogRoot = ".\installer_logs",
    [int]$RetriesPerStrategy = 2,
    [int]$TimeoutSeconds = 1800,
    [switch]$SkipDocker,
    [switch]$SkipMemurai,
    [switch]$SkipTesseract,
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"

$ScriptDir = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
if (-not [System.IO.Path]::IsPathRooted($LogRoot)) {
    $LogRoot = Join-Path $ScriptDir $LogRoot
}

function New-LogLine {
    param(
        [string]$Level,
        [string]$Message
    )
    $ts = (Get-Date).ToString("s")
    return "[$ts] [$Level] $Message"
}

function Write-AppLog {
    param(
        [string]$LogFile,
        [string]$Level,
        [string]$Message
    )
    $line = New-LogLine -Level $Level -Message $Message
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
    Write-Host $line
}

function Ensure-PathEntry {
    param([string]$Entry)
    if (-not (Test-Path $Entry)) {
        return $false
    }
    $processParts = $env:Path.Split(";") | ForEach-Object { $_.Trim() }
    if ($processParts -notcontains $Entry) {
        $env:Path = "$env:Path;$Entry"
    }

    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if ([string]::IsNullOrWhiteSpace($userPath)) {
        [Environment]::SetEnvironmentVariable("Path", $Entry, "User")
        return $true
    }

    $userParts = $userPath.Split(";") | ForEach-Object { $_.Trim() } | Where-Object { $_ -ne "" }
    if ($userParts -contains $Entry) {
        return $true
    }
    [Environment]::SetEnvironmentVariable("Path", "$userPath;$Entry", "User")
    return $true
}

function Test-TesseractInstalled {
    $paths = @(
        "C:\Program Files\Tesseract-OCR\tesseract.exe",
        "C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"
    )
    $exe = $paths | Where-Object { Test-Path $_ } | Select-Object -First 1
    $cmd = Get-Command tesseract -ErrorAction SilentlyContinue
    if (-not $exe -and $cmd) {
        $exe = $cmd.Source
    }
    $version = ""
    if ($exe) {
        try {
            $version = (& $exe --version 2>&1 | Select-Object -First 1 | Out-String).Trim()
        }
        catch {
            $version = ""
        }
    }
    [PSCustomObject]@{
        installed = [bool]$exe
        command_available = [bool]$cmd
        binary_path = if ($exe) { $exe } else { "" }
        version = $version
    }
}

function Test-DockerInstalled {
    $cmd = Get-Command docker -ErrorAction SilentlyContinue
    $desktopExe = "C:\Program Files\Docker\Docker\Docker Desktop.exe"
    $cliExe = "C:\Program Files\Docker\Docker\resources\bin\docker.exe"
    $binary = ""
    if ($cmd) {
        $binary = $cmd.Source
    }
    elseif (Test-Path $cliExe) {
        $binary = $cliExe
    }
    elseif (Test-Path $desktopExe) {
        $binary = $desktopExe
    }

    $version = ""
    if ($cmd) {
        try {
            $version = (& docker --version 2>&1 | Out-String).Trim()
        }
        catch {
            $version = ""
        }
    }
    [PSCustomObject]@{
        installed = [bool]$binary
        command_available = [bool]$cmd
        binary_path = $binary
        version = $version
    }
}

function Test-MemuraiInstalled {
    $svc = Get-Service -Name "Memurai*" -ErrorAction SilentlyContinue | Select-Object -First 1
    $paths = @(
        "C:\Program Files\Memurai\memurai.exe",
        "C:\Program Files\Memurai\memurai-cli.exe"
    )
    $exe = $paths | Where-Object { Test-Path $_ } | Select-Object -First 1
    $cmd = Get-Command memurai -ErrorAction SilentlyContinue
    if (-not $exe -and $cmd) {
        $exe = $cmd.Source
    }
    $version = if ($svc) { "ServiceStatus=$($svc.Status)" } else { "" }
    [PSCustomObject]@{
        installed = [bool]($svc -or $exe)
        command_available = [bool]$cmd
        binary_path = if ($exe) { $exe } else { "" }
        version = $version
    }
}

function Test-AppInstalled {
    param([string]$AppName)
    switch ($AppName) {
        "Tesseract" { return Test-TesseractInstalled }
        "Docker" { return Test-DockerInstalled }
        "Memurai" { return Test-MemuraiInstalled }
        default { throw "App desconhecido: $AppName" }
    }
}

function Invoke-ExternalWithTimeout {
    param(
        [string]$FilePath,
        [string[]]$Arguments,
        [string]$StdOutFile,
        [string]$StdErrFile,
        [int]$TimeoutSec
    )
    $proc = Start-Process -FilePath $FilePath `
        -ArgumentList $Arguments `
        -NoNewWindow `
        -PassThru `
        -RedirectStandardOutput $StdOutFile `
        -RedirectStandardError $StdErrFile

    $finished = $proc.WaitForExit($TimeoutSec * 1000)
    if (-not $finished) {
        try { $proc.Kill($true) } catch {}
        return [PSCustomObject]@{
            timed_out = $true
            exit_code = $null
            duration_seconds = $TimeoutSec
        }
    }
    return [PSCustomObject]@{
        timed_out = $false
        exit_code = $proc.ExitCode
        duration_seconds = [int](([DateTime]::Now - $proc.StartTime).TotalSeconds)
    }
}

function Build-Strategies {
    param([string]$AppName)
    switch ($AppName) {
        "Tesseract" {
            return @(
                [PSCustomObject]@{
                    name = "winget_tesseract_community_silent"
                    file = "winget"
                    args = @("install", "--id", "tesseract-ocr.tesseract", "--exact", "--source", "winget", "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity", "--silent")
                },
                [PSCustomObject]@{
                    name = "winget_tesseract_mannheim_silent"
                    file = "winget"
                    args = @("install", "--id", "UB-Mannheim.TesseractOCR", "--exact", "--source", "winget", "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity", "--silent")
                },
                [PSCustomObject]@{
                    name = "direct_installer_silent"
                    file = "powershell"
                    args = @(
                        "-NoProfile",
                        "-Command",
                        '$u="https://github.com/tesseract-ocr/tesseract/releases/download/5.5.0/tesseract-ocr-w64-setup-5.5.0.20241111.exe";$f="$env:TEMP\tesseract_setup.exe";Invoke-WebRequest -Uri $u -OutFile $f -UseBasicParsing;& $f /S'
                    )
                }
            )
        }
        "Docker" {
            return @(
                [PSCustomObject]@{
                    name = "winget_docker_silent"
                    file = "winget"
                    args = @("install", "--id", "Docker.DockerDesktop", "--exact", "--source", "winget", "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity", "--silent")
                },
                [PSCustomObject]@{
                    name = "winget_docker_non_silent"
                    file = "winget"
                    args = @("install", "--id", "Docker.DockerDesktop", "--exact", "--source", "winget", "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity")
                }
            )
        }
        "Memurai" {
            return @(
                [PSCustomObject]@{
                    name = "winget_memurai_silent"
                    file = "winget"
                    args = @("install", "--id", "Memurai.MemuraiDeveloper", "--exact", "--source", "winget", "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity", "--silent")
                },
                [PSCustomObject]@{
                    name = "winget_memurai_non_silent"
                    file = "winget"
                    args = @("install", "--id", "Memurai.MemuraiDeveloper", "--exact", "--source", "winget", "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity")
                }
            )
        }
        default { throw "App desconhecido: $AppName" }
    }
}

# Preparacao de diretórios de log.
$runId = (Get-Date).ToString("yyyyMMdd_HHmmss")
$runDir = Join-Path $LogRoot "run_$runId"
New-Item -ItemType Directory -Path $runDir -Force | Out-Null

$isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$summary = [ordered]@{
    run_id = $runId
    started_at = (Get-Date).ToString("s")
    machine = $env:COMPUTERNAME
    is_admin = $isAdmin
    dry_run = [bool]$DryRun
    timeout_seconds = $TimeoutSeconds
    retries_per_strategy = $RetriesPerStrategy
    apps = @()
}

$apps = @()
if (-not $SkipTesseract) { $apps += "Tesseract" }
if (-not $SkipDocker) { $apps += "Docker" }
if (-not $SkipMemurai) { $apps += "Memurai" }

foreach ($app in $apps) {
    $appSlug = $app.ToLowerInvariant()
    $appDir = Join-Path $runDir $appSlug
    New-Item -ItemType Directory -Path $appDir -Force | Out-Null
    $appLog = Join-Path $appDir "app.log"
    $attemptEvents = New-Object System.Collections.Generic.List[object]

    Write-AppLog -LogFile $appLog -Level "INFO" -Message "Iniciando fluxo resiliente para $app"
    if (-not $isAdmin) {
        Write-AppLog -LogFile $appLog -Level "WARN" -Message "Sessao sem privilegio de administrador. Algumas instalacoes podem falhar."
    }

    # Ajuste de PATH de bins conhecidos.
    switch ($app) {
        "Tesseract" { Ensure-PathEntry -Entry "C:\Program Files\Tesseract-OCR" | Out-Null }
        "Docker" { Ensure-PathEntry -Entry "C:\Program Files\Docker\Docker\resources\bin" | Out-Null }
        "Memurai" { Ensure-PathEntry -Entry "C:\Program Files\Memurai" | Out-Null }
    }

    $before = Test-AppInstalled -AppName $app
    Write-AppLog -LogFile $appLog -Level "INFO" -Message ("Estado inicial: installed={0}, command={1}, path='{2}', version='{3}'" -f $before.installed, $before.command_available, $before.binary_path, $before.version)

    $finalStatus = "FAILED"
    $finalMessage = "Nao instalado apos todas as estrategias."
    if ($before.installed) {
        $finalStatus = "ALREADY_INSTALLED"
        $finalMessage = "Aplicativo ja estava instalado."
    }
    else {
        $strategies = Build-Strategies -AppName $app
        foreach ($strategy in $strategies) {
            $strategySucceeded = $false
            for ($attempt = 1; $attempt -le $RetriesPerStrategy; $attempt++) {
                $stdout = Join-Path $appDir ("{0}_attempt{1}_stdout.log" -f $strategy.name, $attempt)
                $stderr = Join-Path $appDir ("{0}_attempt{1}_stderr.log" -f $strategy.name, $attempt)
                $commandLine = "{0} {1}" -f $strategy.file, ($strategy.args -join " ")
                Write-AppLog -LogFile $appLog -Level "INFO" -Message ("Tentativa {0}/{1} | estrategia={2} | cmd={3}" -f $attempt, $RetriesPerStrategy, $strategy.name, $commandLine)

                $invokeResult = $null
                if ($DryRun) {
                    $invokeResult = [PSCustomObject]@{
                        timed_out = $false
                        exit_code = 0
                        duration_seconds = 0
                    }
                    Set-Content -Path $stdout -Value "DRY_RUN: comando nao executado." -Encoding UTF8
                    Set-Content -Path $stderr -Value "" -Encoding UTF8
                }
                else {
                    $invokeResult = Invoke-ExternalWithTimeout -FilePath $strategy.file -Arguments $strategy.args -StdOutFile $stdout -StdErrFile $stderr -TimeoutSec $TimeoutSeconds
                }

                $after = Test-AppInstalled -AppName $app
                $event = [ordered]@{
                    timestamp = (Get-Date).ToString("s")
                    strategy = $strategy.name
                    attempt = $attempt
                    command = $commandLine
                    exit_code = $invokeResult.exit_code
                    timed_out = $invokeResult.timed_out
                    duration_seconds = $invokeResult.duration_seconds
                    installed_after_attempt = $after.installed
                    command_available_after_attempt = $after.command_available
                    version_after_attempt = $after.version
                    stdout_file = $stdout
                    stderr_file = $stderr
                }
                $attemptEvents.Add([PSCustomObject]$event)

                if ($after.installed) {
                    Write-AppLog -LogFile $appLog -Level "INFO" -Message ("Sucesso na estrategia={0}, tentativa={1}" -f $strategy.name, $attempt)
                    $strategySucceeded = $true
                    $finalStatus = "INSTALLED"
                    $finalMessage = ("Instalado via estrategia '{0}' tentativa {1}." -f $strategy.name, $attempt)
                    break
                }
                else {
                    Write-AppLog -LogFile $appLog -Level "WARN" -Message ("Falha na estrategia={0}, tentativa={1} | exit={2} | timeout={3}" -f $strategy.name, $attempt, $invokeResult.exit_code, $invokeResult.timed_out)
                }
            }
            if ($strategySucceeded) { break }
        }
    }

    # Pós-ajuste de PATH
    switch ($app) {
        "Tesseract" { Ensure-PathEntry -Entry "C:\Program Files\Tesseract-OCR" | Out-Null }
        "Docker" { Ensure-PathEntry -Entry "C:\Program Files\Docker\Docker\resources\bin" | Out-Null }
        "Memurai" { Ensure-PathEntry -Entry "C:\Program Files\Memurai" | Out-Null }
    }

    $finalState = Test-AppInstalled -AppName $app
    $appSummary = [ordered]@{
        app = $app
        status = $finalStatus
        message = $finalMessage
        initial_state = $before
        final_state = $finalState
        attempts = $attemptEvents
        log_file = $appLog
    }

    $appSummaryPath = Join-Path $appDir "summary.json"
    $appSummary | ConvertTo-Json -Depth 6 | Set-Content -Path $appSummaryPath -Encoding UTF8
    Write-AppLog -LogFile $appLog -Level "INFO" -Message ("Status final: {0} | {1}" -f $finalStatus, $finalMessage)
    $summary.apps += $appSummary
}

$summary.finished_at = (Get-Date).ToString("s")
$summaryPath = Join-Path $runDir "summary.json"
$summary | ConvertTo-Json -Depth 7 | Set-Content -Path $summaryPath -Encoding UTF8

Write-Host ""
Write-Host "Instalacao resiliente concluida." -ForegroundColor Green
Write-Host "Diretorio de logs: $runDir"
Write-Host "Resumo geral: $summaryPath"
