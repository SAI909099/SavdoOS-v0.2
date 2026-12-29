[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$composeFile = Join-Path $projectRoot 'docker-compose.yml'

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host 'ERROR: Docker was not found on PATH.' -ForegroundColor Red
    exit 1
}

Write-Host 'Stopping SavdoOS (database data is kept)...' -ForegroundColor Cyan
$previous = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & docker compose -f $composeFile down
    $exitCode = $LASTEXITCODE
}
finally {
    $ErrorActionPreference = $previous
}

if ($exitCode -ne 0) {
    Write-Host 'ERROR: Docker Compose could not stop the stack.' -ForegroundColor Red
    exit $exitCode
}

Write-Host 'SavdoOS stopped. Run .\start-savdoos.ps1 to start it again.' -ForegroundColor Green
