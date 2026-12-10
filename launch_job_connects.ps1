$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms

$workspace = $PSScriptRoot
$python = Join-Path $env:LOCALAPPDATA "Programs\Python\Python311\python.exe"
$apiUrl = "http://127.0.0.1:8000/api/health"
$appUrl = "http://127.0.0.1:8550"

function Test-Listener([int]$Port) {
    $connection = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue |
        Select-Object -First 1
    return ($null -ne $connection)
}

function Test-ApiHealth {
    try {
        $health = Invoke-RestMethod -Uri $apiUrl -TimeoutSec 3
        return ($health.ok -eq $true -and $health.database -eq "connected")
    } catch {
        return $false
    }
}

function Test-AppHealth {
    try {
        $response = Invoke-WebRequest -Uri $appUrl -TimeoutSec 3
        return ($response.StatusCode -eq 200)
    } catch {
        return $false
    }
}

function Wait-Until([scriptblock]$Condition, [string]$Component, [int]$TimeoutSeconds = 30) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        if (& $Condition) {
            return
        }
        Start-Sleep -Seconds 1
    }
    throw "$Component did not become ready within $TimeoutSeconds seconds."
}

try {
    if (-not (Test-Path $python)) {
        throw "Python 3.11 was not found at $python."
    }

    $mongoService = Get-Service -Name "MongoDB" -ErrorAction SilentlyContinue
    if ($mongoService) {
        if ($mongoService.Status -ne "Running") {
            Start-Service -Name "MongoDB"
        }
    } elseif (-not (Test-Listener 27017)) {
        throw "MongoDB is not running and its Windows service was not found."
    }
    Wait-Until { Test-Listener 27017 } "MongoDB"

    if (-not (Test-ApiHealth)) {
        if (-not (Test-Listener 8000)) {
            Start-Process -FilePath $python `
                -ArgumentList @("manage.py", "runserver", "127.0.0.1:8000", "--noreload") `
                -WorkingDirectory $workspace -WindowStyle Minimized
        }
        Wait-Until { Test-ApiHealth } "Django API"
    }

    $startedApp = $false
    if (-not (Test-AppHealth)) {
        if (-not (Test-Listener 8550)) {
            Start-Process -FilePath $python `
                -ArgumentList @("run_client.py") `
                -WorkingDirectory $workspace -WindowStyle Minimized
            $startedApp = $true
        }
        Wait-Until { Test-AppHealth } "Flet app"
    }

    if (-not $startedApp) {
        Start-Process -FilePath $appUrl
    }
} catch {
    $message = "Job Connects could not start:`r`n`r`n$($_.Exception.Message)`r`n`r`nCheck that MongoDB and Python 3.11 are installed."
    [System.Windows.Forms.MessageBox]::Show(
        $message,
        "Job Connects launcher",
        [System.Windows.Forms.MessageBoxButtons]::OK,
        [System.Windows.Forms.MessageBoxIcon]::Error
    ) | Out-Null
    exit 1
}
