param(
    [string]$ProjectRoot = "",
    [string]$EndAt = "2026-04-07 08:00:00",
    [int]$PilotBase = 120,
    [int]$PilotStep = 20,
    [int]$PilotMax = 220,
    [int]$MaxRetries = 2,
    [int]$CycleTimeoutMinutes = 55
)

$ErrorActionPreference = "Stop"
try { $global:PSNativeCommandUseErrorActionPreference = $false } catch {}

if ([string]::IsNullOrWhiteSpace($ProjectRoot)) {
    $ProjectRoot = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
}
$ProjectRoot = (Resolve-Path $ProjectRoot).Path
$endDt = [datetime]::Parse($EndAt)

function Resolve-InputPdf {
    param([string]$BaseDir,[string[]]$Patterns)
    foreach ($pat in $Patterns) {
        $found = Get-ChildItem -Path $BaseDir -Recurse -File -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -like $pat } |
            Sort-Object LastWriteTime -Descending |
            Select-Object -First 1
        if ($found) { return $found.FullName }
    }
    return ""
}

$downloads = "C:\Users\laisb\Downloads"
$oabPdf = Resolve-InputPdf -BaseDir $downloads -Patterns @("*Como Passar na OAB*5*000*Quest*Coment*.pdf", "*OAB*5*000*Quest*Coment*.pdf")
$tccPdf = Resolve-InputPdf -BaseDir $downloads -Patterns @("*TCC*PEDRO*ATUALIZA*FINAL*PDF*.pdf", "*TCC*PEDRO*.pdf")
$legalDictPdf = Resolve-InputPdf -BaseDir $downloads -Patterns @("*Dicion*rio Jur*dico*.pdf", "*Dicion*rio*Juridico*.pdf")
$ptDictPdf = Resolve-InputPdf -BaseDir $downloads -Patterns @("*dicionario-pt.pdf")

$required = @(
    @{name="oab_pdf"; path=$oabPdf},
    @{name="tcc_pdf"; path=$tccPdf},
    @{name="legal_dict_pdf"; path=$legalDictPdf},
    @{name="pt_dict_pdf"; path=$ptDictPdf}
)
foreach ($item in $required) {
    if ([string]::IsNullOrWhiteSpace($item.path) -or -not (Test-Path $item.path)) {
        throw "Arquivo obrigatório ausente: $($item.name)"
    }
}

$loopId = "loop_" + (Get-Date -Format "yyyyMMdd_HHmmss")
$loopDir = Join-Path $ProjectRoot ("outputs\" + $loopId)
$cyclesDir = Join-Path $loopDir "cycles"
New-Item -ItemType Directory -Path $cyclesDir -Force | Out-Null

$outputsRoot = Join-Path $ProjectRoot "outputs"
$summaryJsonl = Join-Path $loopDir "summary.jsonl"
$summaryMd = Join-Path $loopDir "summary.md"
$masterLog = Join-Path $loopDir "master.log"
$statusFile = Join-Path $loopDir "status.json"
$rollupPath = Join-Path $outputsRoot "hourly_rollup.md"

"# Loop Contínuo MVP Dr. Joao`n" | Set-Content -Path $summaryMd -Encoding UTF8
if (-not (Test-Path $rollupPath)) {
    "# Hourly Rollup Mister Law`n" | Set-Content -Path $rollupPath -Encoding UTF8
}

function Write-Log([string]$msg) {
    $line = "[{0}] {1}" -f (Get-Date -Format "s"), $msg
    Add-Content -Path $masterLog -Value $line -Encoding UTF8
    Write-Host $line
}

function Get-LatestRunDir([string]$root) {
    $dirs = Get-ChildItem -Path $root -Directory -ErrorAction SilentlyContinue |
        Where-Object { $_.Name -like "run_*" } |
        Sort-Object LastWriteTime -Descending
    if ($dirs -and $dirs.Count -gt 0) { return $dirs[0].FullName }
    return ""
}

function Invoke-WithRetry {
    param(
        [scriptblock]$Runner,
        [string]$LogPath,
        [int]$Retries,
        [int]$TimeoutMinutes,
        [string]$StepName,
        [string]$WorkDir
    )

    $attempts = @()
    for ($attempt = 1; $attempt -le ($Retries + 1); $attempt++) {
        $attemptStart = Get-Date
        $attemptLog = "$LogPath.attempt$attempt.log"

        Push-Location $WorkDir
        try {
            $oldEap = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            & $Runner *>&1 | Tee-Object -FilePath $attemptLog | Out-Null
            $exitCode = $LASTEXITCODE
        }
        catch {
            $exitCode = 1
            $_ | Out-String | Add-Content -Path $attemptLog -Encoding UTF8
        }
        finally {
            $ErrorActionPreference = $oldEap
            Pop-Location
        }
        $elapsedAttempt = [math]::Round(((Get-Date) - $attemptStart).TotalSeconds, 2)
        $timedOut = $elapsedAttempt -gt ($TimeoutMinutes * 60)

        $attemptItem = [ordered]@{
            step = $StepName
            attempt = $attempt
            start = $attemptStart.ToString("s")
            end = (Get-Date).ToString("s")
            timed_out = $timedOut
            exit_code = $exitCode
            log_file = $attemptLog
            elapsed_seconds = $elapsedAttempt
        }
        $attempts += [PSCustomObject]$attemptItem

        if (-not $timedOut -and $exitCode -eq 0) {
            return [PSCustomObject]@{ success = $true; attempts = $attempts; last_exit = 0 }
        }

        Write-Log "[$StepName] tentativa $attempt falhou (exit=$exitCode timeout=$timedOut)"
    }

    return [PSCustomObject]@{ success = $false; attempts = $attempts; last_exit = ($attempts[-1].exit_code) }
}

function Get-QualityMetrics([string]$runDir) {
    $qaPath = Join-Path $runDir "reports\qa_report.json"
    $datasetPath = Join-Path $runDir "datasets\question_canonical.jsonl"
    $internalPath = Join-Path $runDir "datasets\question_internal.jsonl"
    $incidencePath = Join-Path $runDir "reports\article_incidence.json"
    $packsPath = Join-Path $runDir "reports\packs_manifest.json"

    $qa = Get-Content $qaPath -Raw | ConvertFrom-Json
    $inc = @()
    if (Test-Path $incidencePath) { $inc = Get-Content $incidencePath -Raw | ConvertFrom-Json }
    $packs = @()
    if (Test-Path $packsPath) { $packs = Get-Content $packsPath -Raw | ConvertFrom-Json }

    $records = (Get-Content $datasetPath | Measure-Object -Line).Lines
    $articlesUnique = @($inc | Select-Object -ExpandProperty artigo_norm -ErrorAction SilentlyContinue | Sort-Object -Unique).Count

    $docxCount = 0
    $pdfCount = 0
    foreach ($p in $packs) {
        if ($p.assets_word_pdf.docx) { $docxCount += 1 }
        if ($p.assets_word_pdf.pdf) { $pdfCount += 1 }
    }

    $internal = @()
    if (Test-Path $internalPath) { $internal = Get-Content $internalPath | ForEach-Object { $_ | ConvertFrom-Json } }
    $planalto = 0
    if ($internal.Count -gt 0) {
        $planalto = @($internal | Where-Object { ($_.qa_flags -contains 'planalto_confirmed') }).Count
    }

    return [PSCustomObject]@{
        records = [int]$records
        qa_total = [int]$qa.total_records
        qa_approved = [int]$qa.approved_records
        qa_rejected = [int]$qa.rejected_records
        qa_dup = [int]$qa.duplicate_records
        qa_reasons = $qa.reasons
        articles_unique = [int]$articlesUnique
        packs_docx = [int]$docxCount
        packs_pdf = [int]$pdfCount
        planalto_confirmed = [int]$planalto
    }
}

function Get-AgentMap([string]$runDir, [bool]$ok) {
    $auditPath = Join-Path $runDir "reports\audit.jsonl"
    $done = @{}
    if (Test-Path $auditPath) {
        Get-Content $auditPath | ForEach-Object {
            if (-not [string]::IsNullOrWhiteSpace($_)) {
                $j = $_ | ConvertFrom-Json
                $done[$j.step] = $j.status
            }
        }
    }

    $s = if ($ok) { "feito" } else { "falhou" }
    return [ordered]@{
        a1 = @{ feito = if($ok){"orquestração do ciclo"}else{"ciclo interrompido"}; proximo = "agendar próximo ciclo e consolidar logs" }
        a2 = @{ feito = if($done['collect_fgv_sources'] -eq 'ok'){"índice FGV coletado"}else{"coleta não concluída"}; proximo = "atualizar fontes oficiais FGV" }
        a3 = @{ feito = if($done['parse_questions'] -eq 'ok'){"questões extraídas/reconstruídas"}else{"parser pendente"}; proximo = "refinar parsing de blocos críticos" }
        a4 = @{ feito = if($done['qa_consistency'] -eq 'ok'){"validação QA executada"}else{"QA pendente"}; proximo = "reduzir rejeições e falsos positivos" }
        a5 = @{ feito = if($done['legal_article_mining'] -eq 'ok'){"mineração de artigos realizada"}else{"mineração pendente"}; proximo = "confirmar vínculos Planalto" }
        a6 = @{ feito = if(($done['build_style_profile'] -eq 'ok') -and ($done['rewrite_editorial_voice'] -eq 'ok')){"perfil + reescrita editorial aplicados"}else{"editorial parcial"}; proximo = "sofisticar voz Dr. João" }
        a7 = @{ feito = if($done['compose_product_packs'] -eq 'ok'){"pack DOCX/PDF gerado"}else{"composição pendente"}; proximo = "ampliar packs por matéria" }
        a8 = @{ feito = if($done['growth_intelligence'] -eq 'ok'){"brief de growth gerado"}else{"growth pendente"}; proximo = "otimizar ângulos Meta Ads" }
    }
}

function Write-HourlyReport {
    param(
        [string]$runDir,
        [datetime]$hourStamp,
        [string]$runId,
        [object]$metrics,
        [object]$agentMap,
        [object]$testResult,
        [object]$mvpResult,
        [double]$elapsed
    )

    $reportsDir = Join-Path $runDir "reports"
    New-Item -ItemType Directory -Path $reportsDir -Force | Out-Null
    $hourTag = $hourStamp.ToString("yyyyMMdd_HH")
    $hourlyPath = Join-Path $reportsDir ("hourly_report_" + $hourTag + ".md")

    $err = "tests_exit=$($testResult.last_exit); mvp_exit=$($mvpResult.last_exit); retries_tests=$($testResult.attempts.Count-1); retries_mvp=$($mvpResult.attempts.Count-1)"

    $content = @()
    $content += "- Hora: $($hourStamp.ToString('yyyy-MM-dd HH:mm:ss zzz'))"
    $content += "- Run ID: $runId"
    $content += "- Agente 1 (Orchestrator): $($agentMap.a1.feito) / próximo: $($agentMap.a1.proximo)"
    $content += "- Agente 2 (FGV Collector): $($agentMap.a2.feito) / próximo: $($agentMap.a2.proximo)"
    $content += "- Agente 3 (Question Parser): $($agentMap.a3.feito) / próximo: $($agentMap.a3.proximo)"
    $content += "- Agente 4 (QA & Consistency): $($agentMap.a4.feito) / próximo: $($agentMap.a4.proximo)"
    $content += "- Agente 5 (Legal Article Miner): $($agentMap.a5.feito) / próximo: $($agentMap.a5.proximo)"
    $content += "- Agente 6 (Editorial Voice): $($agentMap.a6.feito) / próximo: $($agentMap.a6.proximo)"
    $content += "- Agente 7 (Product Composer): $($agentMap.a7.feito) / próximo: $($agentMap.a7.proximo)"
    $content += "- Agente 8 (Growth Intelligence): $($agentMap.a8.feito) / próximo: $($agentMap.a8.proximo)"
    $content += "- KPIs: questões=$($metrics.records); aprovadas=$($metrics.qa_approved)/$($metrics.qa_total); artigos_únicos=$($metrics.articles_unique); packs_docx=$($metrics.packs_docx); packs_pdf=$($metrics.packs_pdf); planalto_confirmed=$($metrics.planalto_confirmed)"
    $content += "- Erros/retries: $err"
    $content += "- Artefatos gerados (paths):"
    $content += "  - $runDir\manifest.json"
    $content += "  - $runDir\reports\audit.jsonl"
    $content += "  - $runDir\reports\qa_report.json"
    $content += "  - $runDir\reports\article_incidence.json"
    $content += "  - $runDir\datasets\question_canonical.jsonl"
    $content += "  - $runDir\reports\packs_manifest.json"
    $content += "  - duração_ciclo_segundos=$elapsed"

    $content -join "`n" | Set-Content -Path $hourlyPath -Encoding UTF8

    Add-Content -Path $rollupPath -Encoding UTF8 -Value ("`n## " + $hourStamp.ToString("yyyy-MM-dd HH:00") + " | " + $runId)
    Add-Content -Path $rollupPath -Encoding UTF8 -Value ("- KPIs: questões=" + $metrics.records + "; aprovadas=" + $metrics.qa_approved + "/" + $metrics.qa_total + "; artigos_únicos=" + $metrics.articles_unique + "; packs_docx=" + $metrics.packs_docx + "; packs_pdf=" + $metrics.packs_pdf)
    Add-Content -Path $rollupPath -Encoding UTF8 -Value ("- Relatório hora: " + $hourlyPath)

    return $hourlyPath
}

$cycle = 1
Write-Log "Início do loop contínuo. Projeto: $ProjectRoot | EndAt: $($endDt.ToString('s'))"

while ((Get-Date) -lt $endDt) {
    $cycleStart = Get-Date
    $cycleTag = "cycle_{0:000}" -f $cycle
    $cycleDir = Join-Path $cyclesDir $cycleTag
    New-Item -ItemType Directory -Path $cycleDir -Force | Out-Null

    $pilot = [Math]::Min($PilotBase + (($cycle - 1) % 6) * $PilotStep, $PilotMax)
    Write-Log "[$cycleTag] Iniciando ciclo com pilot-size=$pilot"

    $testRunner = { & python -B -m unittest discover -s tests -v }
    $testResult = Invoke-WithRetry -Runner $testRunner -LogPath (Join-Path $cycleDir "tests") -Retries $MaxRetries -TimeoutMinutes $CycleTimeoutMinutes -StepName "tests" -WorkDir $ProjectRoot

    $mvpRunner = {
        & python -m mister_law.cli run-mvp `
            --oab-pdf $oabPdf `
            --tcc-pdf $tccPdf `
            --legal-dict-pdf $legalDictPdf `
            --pt-dict-pdf $ptDictPdf `
            --output-dir $outputsRoot `
            --pilot-size $pilot `
            --dr-name "Dr. Joao"
    }
    $mvpResult = Invoke-WithRetry -Runner $mvpRunner -LogPath (Join-Path $cycleDir "mvp") -Retries $MaxRetries -TimeoutMinutes $CycleTimeoutMinutes -StepName "run_mvp" -WorkDir $ProjectRoot

    $runDir = ""
    if ($mvpResult.success) {
        $runDir = Get-LatestRunDir -root $outputsRoot
    }
    $metrics = [PSCustomObject]@{ records = 0; qa_total = 0; qa_approved = 0; qa_rejected = 0; qa_dup = 0; qa_reasons = @{}; articles_unique = 0; packs_docx = 0; packs_pdf = 0; planalto_confirmed = 0 }
    $agentMap = Get-AgentMap -runDir $runDir -ok $false
    if ($mvpResult.success -and -not [string]::IsNullOrWhiteSpace($runDir)) {
        try {
            $metrics = Get-QualityMetrics -runDir $runDir
            $agentMap = Get-AgentMap -runDir $runDir -ok $true
        }
        catch {
            Write-Log "[$cycleTag] Falha ao coletar métricas/agentes: $($_.Exception.Message)"
        }
    }

    $cycleEnd = Get-Date
    $elapsed = [math]::Round(($cycleEnd - $cycleStart).TotalSeconds, 2)
    $runId = if ($runDir) { Split-Path $runDir -Leaf } else { "run_unavailable" }

    $hourlyPath = ""
    if ($runDir) {
        $hourlyPath = Write-HourlyReport -runDir $runDir -hourStamp $cycleStart -runId $runId -metrics $metrics -agentMap $agentMap -testResult $testResult -mvpResult $mvpResult -elapsed $elapsed
    }

    $payload = [ordered]@{
        timestamp_start = $cycleStart.ToString("s")
        timestamp_end = $cycleEnd.ToString("s")
        cycle = $cycle
        cycle_tag = $cycleTag
        pilot_size = $pilot
        tests_success = $testResult.success
        mvp_success = $mvpResult.success
        tests_exit = $testResult.last_exit
        mvp_exit = $mvpResult.last_exit
        run_dir = $runDir
        run_id = $runId
        elapsed_seconds = $elapsed
        metrics = $metrics
        hourly_report = $hourlyPath
    }
    ($payload | ConvertTo-Json -Depth 10 -Compress) | Add-Content -Path $summaryJsonl -Encoding UTF8

    Add-Content -Path $summaryMd -Encoding UTF8 -Value ("## $cycleTag`n- Inicio: $($cycleStart.ToString('s'))`n- Fim: $($cycleEnd.ToString('s'))`n- Pilot: $pilot`n- Tests: success=$($testResult.success) exit=$($testResult.last_exit)`n- MVP: success=$($mvpResult.success) exit=$($mvpResult.last_exit)`n- Run: $runDir`n- Hourly report: $hourlyPath`n- KPIs: questoes=$($metrics.records), aprovadas=$($metrics.qa_approved)/$($metrics.qa_total), artigos_unicos=$($metrics.articles_unique), docx=$($metrics.packs_docx), pdf=$($metrics.packs_pdf)`n")

    $status = [ordered]@{
        now = (Get-Date).ToString("s")
        end_at = $endDt.ToString("s")
        cycle = $cycle
        loop_dir = $loopDir
        last_run_dir = $runDir
        last_hourly_report = $hourlyPath
        sleeping = $true
    }
    $status | ConvertTo-Json -Depth 8 | Set-Content -Path $statusFile -Encoding UTF8

    Write-Log "[$cycleTag] Concluído. elapsed=${elapsed}s run=$runId"

    $nextTick = $cycleStart.AddHours(1)
    if ($elapsed -gt ($CycleTimeoutMinutes * 60)) {
        $nextTick = $nextTick.AddHours(1)
        Write-Log "[$cycleTag] Execução passou de ${CycleTimeoutMinutes}min. Próximo ciclo será pulado conforme regra."
    }

    while ((Get-Date) -lt $nextTick -and (Get-Date) -lt $endDt) {
        Start-Sleep -Seconds 20
    }

    $cycle += 1
}

$final = [ordered]@{
    finished_at = (Get-Date).ToString("s")
    end_at = $endDt.ToString("s")
    loop_dir = $loopDir
    summary_jsonl = $summaryJsonl
    summary_md = $summaryMd
    rollup = $rollupPath
}
$final | ConvertTo-Json -Depth 8 | Set-Content -Path (Join-Path $loopDir "final_status.json") -Encoding UTF8
Write-Log "Loop finalizado."
