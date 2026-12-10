# Event logger helper for orchestrator
param(
    [Parameter(Mandatory=$true)][string]$EventsFile,
    [Parameter(Mandatory=$true)][string]$Source,
    [Parameter(Mandatory=$true)][string]$EventType,
    [string]$Message = ""
)

$entry = @{
    wall_time = (Get-Date).ToUniversalTime().ToString("o")
    monotonic_ms = [System.Environment]::TickCount64
    source = $Source
    event = $EventType
    message = $Message
} | ConvertTo-Json -Compress

Add-Content -Path $EventsFile -Value $entry -Encoding UTF8
