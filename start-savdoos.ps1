[CmdletBinding()]
param(
    [switch]$NoBrowser,
    [switch]$SkipBuild
)

$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$composeFile = Join-Path $projectRoot 'docker-compose.yml'
$envFile = Join-Path $projectRoot '.env'
$envExample = Join-Path $projectRoot '.env.example'

function Write-Step {
    param([string]$Message)
    Write-Host "`n==> $Message" -ForegroundColor Cyan
}

function Stop-WithError {
    param([string]$Message)
    Write-Host "`nERROR: $Message" -ForegroundColor Red
    exit 1
}

function Test-DockerEngine {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & docker info --format '{{.ServerVersion}}' *> $null
        return ($LASTEXITCODE -eq 0)
    }
    catch {
        return $false
    }
    finally {
        $ErrorActionPreference = $previous
    }
}

function Invoke-Docker {
    param([string[]]$DockerArgs)
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try {
        & docker @DockerArgs 2>&1 | ForEach-Object {
            if ($_ -is [System.Management.Automation.ErrorRecord]) {
                Write-Host $_.Exception.Message
            }
            else {
                Write-Host $_
            }
        }
        return $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previous
    }
}

function Test-Url {
    param([string]$Url)
    try {
        $response = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5 -ErrorAction Stop
        return ($response.StatusCode -eq 200)
    }
    catch {
        return $false
    }
}

Set-Location -LiteralPath $projectRoot

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Stop-WithError 'Docker was not found. Install Docker Desktop, make sure it is running, then run this script again.'
}

if (-not (Test-Path -LiteralPath $composeFile)) {
    Stop-WithError "docker-compose.yml was not found in $projectRoot. Keep this script in the SavdoOS repository root."
}

if (-not (Test-Path -LiteralPath $envFile)) {
    if (-not (Test-Path -LiteralPath $envExample)) {
        Stop-WithError '.env is missing and .env.example was not found.'
    }
    Write-Step 'Creating .env from .env.example'
    Copy-Item -LiteralPath $envExample -Destination $envFile
    Write-Host '  Created .env. Add your SECRET_KEY and Telegram tokens when you need Telegram integration.'
}

if (-not (Test-DockerEngine)) {
    $dockerDesktopCandidates = @(
        (Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\Docker Desktop.exe'),
        (Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe')
    )
    $dockerDesktop = $dockerDesktopCandidates |
        Where-Object { Test-Path -LiteralPath $_ } |
        Select-Object -First 1

    if (-not $dockerDesktop) {
        Stop-WithError 'Docker is not running. Start Docker Desktop, wait until the engine is ready, then run this script again.'
    }

    Write-Step 'Starting Docker Desktop'
    Start-Process -FilePath $dockerDesktop
    Write-Host '  Waiting for the Docker engine...'

    $deadline = (Get-Date).AddSeconds(150)
    do {
        Start-Sleep -Seconds 2
        if (Test-DockerEngine) {
            break
        }
    } while ((Get-Date) -lt $deadline)

    if (-not (Test-DockerEngine)) {
        Stop-WithError 'Docker did not become ready within 150 seconds. Finish starting Docker Desktop, then rerun this script.'
    }
}

$composeArgs = @('compose', '-f', $composeFile)

Write-Step 'Validating Docker Compose configuration'
$exitCode = Invoke-Docker -DockerArgs ($composeArgs + @('config', '--quiet'))
if ($exitCode -ne 0) {
    Stop-WithError 'Docker Compose rejected the configuration. Check the output above.'
}

if ($SkipBuild) {
    Write-Step 'Starting SavdoOS'
    $exitCode = Invoke-Docker -DockerArgs ($composeArgs + @('up', '-d'))
}
else {
    Write-Step 'Building and starting SavdoOS (the first run can take a few minutes)'
    $exitCode = Invoke-Docker -DockerArgs ($composeArgs + @('up', '-d', '--build'))
}

if ($exitCode -ne 0) {
    Stop-WithError 'Docker Compose could not start the stack. Check the output above.'
}

Write-Step 'Waiting for the web app and API to become ready'
$webUrl = 'http://localhost:5173'
$healthUrl = 'http://localhost:8000/health'
$docsUrl = 'http://localhost:8000/api/docs'
$deadline = (Get-Date).AddSeconds(120)
$webReady = $false
$apiReady = $false

do {
    if (-not $webReady) {
        $webReady = Test-Url -Url $webUrl
    }
    if (-not $apiReady) {
        $apiReady = Test-Url -Url $healthUrl
    }
    if ($webReady -and $apiReady) {
        break
    }
    Start-Sleep -Seconds 2
} while ((Get-Date) -lt $deadline)

if (-not ($webReady -and $apiReady)) {
    Write-Host "`nContainer status:" -ForegroundColor Yellow
    Invoke-Docker -DockerArgs ($composeArgs + @('ps')) | Out-Host
    Write-Host "`nRecent API logs:" -ForegroundColor Yellow
    Invoke-Docker -DockerArgs ($composeArgs + @('logs', '--tail=40', 'api')) | Out-Host
    Stop-WithError 'SavdoOS did not become ready within 120 seconds. Check the logs above.'
}

Write-Host "`nSavdoOS is running." -ForegroundColor Green
Write-Host "  Web app : $webUrl"
Write-Host "  API docs: $docsUrl"
Write-Host "  Health  : $healthUrl"
Write-Host "  Stop    : .\stop-savdoos.ps1"

if (-not $NoBrowser) {
    Start-Process -FilePath $webUrl
}
