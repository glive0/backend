param(
    [switch]$Force
)

$ErrorActionPreference = "Stop"

$opensslCommand = Get-Command openssl -ErrorAction Stop
$certificateDirectory = Join-Path $PSScriptRoot "certificates"
$keyPath = Join-Path $certificateDirectory "server.key"
$certificatePath = Join-Path $certificateDirectory "server.crt"
$pendingKeyPath = Join-Path $certificateDirectory "server.pending.key"
$pendingCertificatePath = Join-Path $certificateDirectory "server.pending.crt"

if (-not $Force -and ((Test-Path $keyPath) -or (Test-Path $certificatePath))) {
    throw "A local certificate already exists. Use -Force to replace it."
}

New-Item -ItemType Directory -Path $certificateDirectory -Force | Out-Null

try {
    & $opensslCommand.Source req -x509 -newkey rsa:2048 -sha256 -nodes -days 365 `
        -keyout $pendingKeyPath `
        -out $pendingCertificatePath `
        -subj "/CN=localhost" `
        -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"

    if ($LASTEXITCODE -ne 0) {
        throw "OpenSSL failed to generate the local certificate."
    }

    Move-Item -Path $pendingKeyPath -Destination $keyPath -Force
    Move-Item -Path $pendingCertificatePath -Destination $certificatePath -Force
}
finally {
    Remove-Item -Path $pendingKeyPath, $pendingCertificatePath -Force -ErrorAction SilentlyContinue
}
