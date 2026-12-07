#requires -Version 5.1

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$EnvFile
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Get-EnvironmentValue {
    param(
        [string]$Path,
        [string]$Name,
        [string]$Default
    )

    foreach ($line in Get-Content -LiteralPath $Path) {
        if ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$') {
            if ($matches[1] -eq $Name) {
                $value = $matches[2].Trim()
                if ($value.Length -ge 2 -and
                    (($value[0] -eq '"' -and $value[$value.Length - 1] -eq '"') -or
                    ($value[0] -eq "'" -and $value[$value.Length - 1] -eq "'"))) {
                    $value = $value.Substring(1, $value.Length - 2)
                } else {
                    $commentIndex = $value.IndexOf(' #', [StringComparison]::Ordinal)
                    if ($commentIndex -ge 0) {
                        $value = $value.Substring(0, $commentIndex).TrimEnd()
                    }
                }

                if ([string]::IsNullOrWhiteSpace($value)) {
                    return $Default
                }
                return $value
            }
        }
    }
    return $Default
}

$envPath = if ([IO.Path]::IsPathRooted($EnvFile)) {
    [IO.Path]::GetFullPath($EnvFile)
} else {
    [IO.Path]::GetFullPath((Join-Path (Get-Location).Path $EnvFile))
}
if (-not (Test-Path -LiteralPath $envPath -PathType Leaf)) {
    throw "Environment file not found: $envPath"
}

$srsConfig = Get-EnvironmentValue -Path $envPath -Name 'SRS_CONFIG_FILE' -Default './infra/srs/config/srs.conf'
$mediamtxConfig = Get-EnvironmentValue -Path $envPath -Name 'MEDIAMTX_CONFIG_FILE' -Default './infra/mediamtx/config/mediamtx.yml'
$repoRoot = Split-Path -Parent $PSScriptRoot

$failed = $false
foreach ($configuration in @(
    [pscustomobject]@{ Name = 'SRS'; Path = $srsConfig },
    [pscustomobject]@{ Name = 'MediaMTX'; Path = $mediamtxConfig }
)) {
    $resolved = if ([IO.Path]::IsPathRooted($configuration.Path)) {
        [IO.Path]::GetFullPath($configuration.Path)
    } else {
        [IO.Path]::GetFullPath((Join-Path $repoRoot $configuration.Path))
    }

    if (-not (Test-Path -LiteralPath $resolved -PathType Leaf)) {
        [Console]::Error.WriteLine("$($configuration.Name) configuration file not found: $resolved")
        $failed = $true
        continue
    }

    if ((Get-Item -LiteralPath $resolved).Length -eq 0) {
        [Console]::Error.WriteLine("$($configuration.Name) configuration file is empty: $resolved")
        $failed = $true
        continue
    }

    try {
        $stream = [IO.File]::Open($resolved, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
        $stream.Dispose()
    } catch {
        [Console]::Error.WriteLine("$($configuration.Name) configuration file is unreadable: $resolved")
        $failed = $true
        continue
    }

    Write-Output "$($configuration.Name) configuration OK: $resolved"
}

if ($failed) {
    exit 1
}
