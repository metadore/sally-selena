$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$pythonDir = Join-Path $projectRoot "python"
$logDir = Join-Path $projectRoot "logs"
$logFile = Join-Path $logDir "cyberdeck-backend.log"
$errorLogFile = Join-Path $logDir "cyberdeck-backend-error.log"

New-Item -ItemType Directory -Force -Path $logDir | Out-Null

$backendRunning = $false
$staleDashboard = $false
try {
    $response = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/status" -TimeoutSec 2 -UseBasicParsing
    if ($response.StatusCode -eq 200) {
        try {
            $dashboard = Invoke-WebRequest -Uri "http://127.0.0.1:8000/" -TimeoutSec 2 -UseBasicParsing
            $backendRunning = $dashboard.Content.Contains('data-cyberdeck-ui="selena-dashboard"')
            $staleDashboard = -not $backendRunning
        } catch {
            $staleDashboard = $true
        }
    }
} catch {}

if ($staleDashboard) {
    throw "A backend is already responding on port 8000, but it is not serving the current Cyberdeck dashboard. Stop the verified Cyberdeck backend process and launch again."
}

if (-not $backendRunning) {
    $python = (Get-Command python.exe -ErrorAction SilentlyContinue)
    if (-not $python) {
        throw "Python executable was not found."
    }

    $arguments = @(
        "-u",
        (Join-Path $pythonDir "serial_bridge.py"),
        "--api"
    )

    Start-Process -FilePath $python.Source `
        -ArgumentList $arguments `
        -WorkingDirectory $pythonDir `
        -RedirectStandardOutput $logFile `
        -RedirectStandardError $errorLogFile `
        -WindowStyle Hidden

    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        Start-Sleep -Milliseconds 500
        try {
            $response = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/status" -TimeoutSec 2 -UseBasicParsing
            if ($response.StatusCode -eq 200) {
                $dashboard = Invoke-WebRequest -Uri "http://127.0.0.1:8000/" -TimeoutSec 2 -UseBasicParsing
                if ($dashboard.Content.Contains('data-cyberdeck-ui="selena-dashboard"')) {
                    $backendRunning = $true
                    break
                }
                $staleDashboard = $true
                break
            }
        } catch {}
    }
}

if ($staleDashboard) {
    throw "A backend is already responding on port 8000, but it is not serving the current Cyberdeck dashboard. Stop the verified Cyberdeck backend process and launch again."
}

if (-not $backendRunning) {
    Start-Process $logFile
    throw "Cyberdeck backend did not start. See $logFile"
}

$edge = Join-Path ${env:ProgramFiles(x86)} "Microsoft\Edge\Application\msedge.exe"
$chrome = Join-Path ${env:ProgramFiles} "Google\Chrome\Application\chrome.exe"

if (Test-Path $edge) {
    Start-Process $edge -ArgumentList @(
        "--app=http://127.0.0.1:8000/",
        "--window-size=1060,820"
    )
} elseif (Test-Path $chrome) {
    Start-Process $chrome -ArgumentList @(
        "--app=http://127.0.0.1:8000/",
        "--window-size=1060,820"
    )
} else {
    Start-Process "http://127.0.0.1:8000/"
}
