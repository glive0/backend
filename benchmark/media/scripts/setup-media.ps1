param(
    [string[]]$Ids = @(),
    [switch]$All,
    [switch]$Force,
    [int]$Retries = 3
)

$ErrorActionPreference = "Stop"
$mediaRoot = Split-Path -Parent $PSScriptRoot
$manifestPath = Join-Path $mediaRoot "manifest.json"

if (-not (Test-Path $manifestPath)) {
    throw "Manifest not found at $manifestPath"
}

$manifest = Get-Content -Raw -Path $manifestPath | ConvertFrom-Json
$targets = $manifest.assets | Where-Object {
    $_.downloadUrl -and $_.downloadUrl -ne "not_applicable"
}

if ($Ids.Count -gt 0) {
    $targets = $targets | Where-Object { $Ids -contains $_.id }
} elseif (-not $All) {
    Write-Host "Specify -Ids @('ext-360p30') or -All to download external assets from manifest.json."
    exit 0
}

foreach ($asset in $targets) {
    $destPath = Join-Path $mediaRoot $asset.localPath
    $destDir = Split-Path -Parent $destPath
    if (-not (Test-Path $destDir)) {
        New-Item -ItemType Directory -Force -Path $destDir | Out-Null
    }

    if ((Test-Path $destPath) -and -not $Force) {
        if ($asset.sha256 -and $asset.sha256 -ne "not_verified") {
            $actualHash = (Get-FileHash -Algorithm SHA256 -Path $destPath).Hash.ToLowerInvariant()
            if ($actualHash -eq $asset.sha256.ToLowerInvariant()) {
                Write-Host "[SKIP] $($asset.id) already exists and SHA-256 matches."
                continue
            }
        } else {
            Write-Host "[SKIP] $($asset.id) already exists at $($asset.localPath)."
            continue
        }
    }

    $downloaded = $false
    for ($attempt = 1; $attempt -le $Retries; $attempt++) {
        try {
            Write-Host "[DOWNLOAD] $($asset.id) (attempt $attempt/$Retries): $($asset.downloadUrl)"
            Invoke-WebRequest -Uri $asset.downloadUrl -OutFile $destPath -UseBasicParsing
            $downloaded = $true
            break
        } catch {
            Write-Warning "Attempt $attempt failed for $($asset.id): $($_.Exception.Message)"
            if ($attempt -lt $Retries) { Start-Sleep -Seconds 2 }
        }
    }

    if (-not $downloaded) {
        throw "Failed to download $($asset.id) after $Retries attempts."
    }

    if ($asset.sha256 -and $asset.sha256 -ne "not_verified") {
        $actualHash = (Get-FileHash -Algorithm SHA256 -Path $destPath).Hash.ToLowerInvariant()
        if ($actualHash -ne $asset.sha256.ToLowerInvariant()) {
            throw "SHA-256 mismatch for $($asset.id): expected $($asset.sha256), got $actualHash"
        }
        Write-Host "[OK] $($asset.id) SHA-256 verified."
    } else {
        Write-Host "[OK] $($asset.id) downloaded (no expected SHA-256 in manifest; run validate-media.ps1)."
    }
}
