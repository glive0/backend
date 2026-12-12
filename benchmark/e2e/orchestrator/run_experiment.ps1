# Phase 1+ Orchestrator: Resolve -> Validate -> Approve -> Execute -> Cleanup -> Report
param(
    [Parameter(Mandatory=$true)][string]$ExperimentPath,
    [switch]$NonInteractiveApprove
)

$ErrorActionPreference = "Stop"
$E2ERoot = Split-Path -Parent $PSScriptRoot
$RepoRoot = Split-Path -Parent (Split-Path -Parent $E2ERoot)
$Python = Join-Path $E2ERoot ".venv\Scripts\python.exe"

$RunId = (Get-Date).ToUniversalTime().ToString("yyyyMMddTHHmmssZ") + "_" + [System.IO.Path]::GetFileNameWithoutExtension($ExperimentPath)
$RunDir = Join-Path $E2ERoot "runs\$RunId"
$RawDir = Join-Path $RunDir "raw"
$EventsFile = Join-Path $RunDir "events.ndjson"
$ResolvedYaml = Join-Path $RunDir "config.resolved.yaml"

New-Item -ItemType Directory -Force -Path $RawDir, "$RawDir\player", "$RawDir\publisher", "$RawDir\infrastructure", "$RawDir\logs" | Out-Null

# 1. Resolve, Validate, and Approval Gate
$approveFlag = if ($NonInteractiveApprove) { "--non-interactive-approve" } else { "" }
& $Python (Join-Path $E2ERoot "resolver\validate_config.py") $ExperimentPath --out $ResolvedYaml $approveFlag
if ($LASTEXITCODE -ne 0) {
    Write-Error "Configuration validation or approval failed (exit $LASTEXITCODE)."
    exit $LASTEXITCODE
}

& "$PSScriptRoot\log_event.ps1" -EventsFile $EventsFile -Source "orchestrator" -EventType "run_started" -Message $RunId

# Capture environment.json
@{
    run_id = $RunId
    python_version = (& $Python --version 2>&1)
    ffmpeg_version = ((& ffmpeg -version 2>&1) | Select-Object -First 1)
    docker_version = (& docker --version 2>&1)
} | ConvertTo-Json | Set-Content -Path (Join-Path $RunDir "environment.json") -Encoding UTF8

$ffmpegProc = $null
$playerProc = $null
try {
    # 2. Verify SRS readiness (local or remote)
    $srsResp = Invoke-RestMethod -Uri "http://127.0.0.1:1985/api/v1/versions" -TimeoutSec 5
    if ($srsResp.code -ne 0) { throw "SRS API not ready" }
    & "$PSScriptRoot\log_event.ps1" -EventsFile $EventsFile -Source "infrastructure" -EventType "srs_ready" -Message "SRS $($srsResp.data.version)"

    # 3. Start FFmpeg RTMP publisher (Media-01)
    $mediaPath = Join-Path $RepoRoot "benchmark\media\fixtures\canonical\Media-01\source.mkv"
    $pubLog = Join-Path $RawDir "publisher\ffmpeg.log"
    $pubErr = Join-Path $RawDir "publisher\ffmpeg.err.log"
    $ffmpegArgs = "-re -stream_loop -1 -i `"$mediaPath`" -c copy -f flv rtmp://127.0.0.1:1935/live/e2e_phase1"
    $ffmpegProc = Start-Process -FilePath "ffmpeg" -ArgumentList $ffmpegArgs -RedirectStandardOutput $pubLog -RedirectStandardError $pubErr -PassThru -NoNewWindow
    & "$PSScriptRoot\log_event.ps1" -EventsFile $EventsFile -Source "publisher" -EventType "publisher_started" -Message "pid=$($ffmpegProc.Id)"

    # 4. Verify ingest is live on SRS before playback
    $ingestLive = $false
    for ($i = 0; $i -lt 15; $i++) {
        Start-Sleep -Seconds 1
        $streams = Invoke-RestMethod -Uri "http://127.0.0.1:1985/api/v1/streams/" -TimeoutSec 3
        if ($streams.streams | Where-Object { $_.name -eq "e2e_phase1" -and $_.publish.active }) {
            $ingestLive = $true
            break
        }
    }
    if (-not $ingestLive) { throw "Ingest stream e2e_phase1 did not become active on SRS" }
    & "$PSScriptRoot\log_event.ps1" -EventsFile $EventsFile -Source "ingest" -EventType "ingest_live" -Message "e2e_phase1"

    # 5 & 6. Execute either comprehensive 23-metric lifecycle or single-stage playback
    $resolvedContent = Get-Content -Path $ResolvedYaml -Raw
    if ($resolvedContent -match "mode:\s*comprehensive") {
        & $Python (Join-Path $E2ERoot "orchestrator\comprehensive_runner.py") --run-dir $RunDir --media $mediaPath --duration 12
    } else {
        $hlsUrl = "http://127.0.0.1:8080/live/e2e_phase1.m3u8"
        $playerOut = Join-Path $RawDir "player\viewer_1.json"
        & $Python (Join-Path $E2ERoot "player\browser_driver.py") --player-url "http://127.0.0.1:5173/" --protocol hls --stream-url $hlsUrl --duration 12 --out $playerOut --events $EventsFile
        & $Python (Join-Path $E2ERoot "reporting\result_builder.py") --run-dir $RunDir
        & $Python (Join-Path $E2ERoot "reporting\mongo_sink.py") --run-dir $RunDir
    }
    & "$PSScriptRoot\log_event.ps1" -EventsFile $EventsFile -Source "orchestrator" -EventType "run_completed" -Message $RunId
    & $Python (Join-Path $E2ERoot "orchestrator\cleanup.py") --run-dir $RunDir
    Write-Host "Run completed: $RunDir"
}
finally {
    if ($ffmpegProc -and -not $ffmpegProc.HasExited) {
        Stop-Process -Id $ffmpegProc.Id -Force -ErrorAction SilentlyContinue
        & "$PSScriptRoot\log_event.ps1" -EventsFile $EventsFile -Source "cleanup" -EventType "publisher_stopped" -Message "pid=$($ffmpegProc.Id)"
    }
}
