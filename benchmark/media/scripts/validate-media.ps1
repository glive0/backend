param(
    [string[]]$Ids = @()
)

$ErrorActionPreference = "Stop"
$mediaRoot = Split-Path -Parent $PSScriptRoot
$manifestPath = Join-Path $mediaRoot "manifest.json"

if (-not (Get-Command ffprobe -ErrorAction SilentlyContinue)) {
    throw "ffprobe is required on PATH."
}

$manifest = Get-Content -Raw -Path $manifestPath | ConvertFrom-Json
$assets = $manifest.assets
if ($Ids.Count -gt 0) {
    $assets = $assets | Where-Object { $Ids -contains $_.id }
}

$hasFailure = $false

foreach ($asset in $assets) {
    $filePath = Join-Path $mediaRoot $asset.localPath
    Write-Host "`n=== $($asset.id) ($($asset.name)) ==="
    if (-not (Test-Path $filePath)) {
        Write-Host "  [UNVERIFIED] Local file not present: $($asset.localPath)"
        continue
    }

    if ($filePath.EndsWith(".zip")) {
        $size = (Get-Item $filePath).Length
        Write-Host "  [PASS] Archive present ($size bytes). Extract before ffprobe/FFmpeg."
        continue
    }

    $probeJson = & ffprobe -v error -show_format -show_streams -of json $filePath | ConvertFrom-Json
    $vStream = $probeJson.streams | Where-Object { $_.codec_type -eq "video" } | Select-Object -First 1
    $aStream = $probeJson.streams | Where-Object { $_.codec_type -eq "audio" } | Select-Object -First 1

    $obsRes = if ($vStream) { "$($vStream.width)x$($vStream.height)" } else { "none" }
    $obsVCodec = if ($vStream) { $vStream.codec_name } else { "none" }
    $obsACodec = if ($aStream) { $aStream.codec_name } else { "none" }
    $obsDur = [math]::Round([double]$probeJson.format.duration, 2)

    Write-Host "  Observed: video=$obsVCodec ($obsRes, $($vStream.r_frame_rate)), audio=$obsACodec ($($aStream.sample_rate) Hz, $($aStream.channels) ch), duration=${obsDur}s"

    if ($asset.sha256 -and $asset.sha256 -ne "not_verified") {
        $actualHash = (Get-FileHash -Algorithm SHA256 -Path $filePath).Hash.ToLowerInvariant()
        if ($actualHash -eq $asset.sha256.ToLowerInvariant()) {
            Write-Host "  [PASS] SHA-256 matches manifest."
        } else {
            Write-Host "  [FAIL] SHA-256 mismatch: expected $($asset.sha256), got $actualHash"
            $hasFailure = $true
        }
    } else {
        Write-Host "  [UNVERIFIED] SHA-256 not recorded in manifest."
    }
}

if ($hasFailure) { exit 1 }
