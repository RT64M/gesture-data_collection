param(
    [string]$HostName = "127.0.0.1",
    [int]$Port = 8765,
    [string]$Database = "",
    [ValidateSet("cdn", "local")]
    [string]$MediaPipeAssets = "cdn",
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"

function Pause-BeforeExit {
    Write-Host ""
    Write-Host "Press Enter to close this window..."
    [void][System.Console]::ReadLine()
}

function Test-PortOpen {
    param([string]$HostName, [int]$Port)
    try {
        $Client = New-Object System.Net.Sockets.TcpClient
        $Async = $Client.BeginConnect($HostName, $Port, $null, $null)
        $Ready = $Async.AsyncWaitHandle.WaitOne(250)
        if ($Ready) {
            $Client.EndConnect($Async)
            $Client.Close()
            return $true
        }
        $Client.Close()
        return $false
    } catch {
        return $false
    }
}

function Find-FreePort {
    param([string]$HostName, [int]$StartPort)
    for ($Candidate = $StartPort; $Candidate -le ($StartPort + 50); $Candidate++) {
        if (-not (Test-PortOpen -HostName $HostName -Port $Candidate)) {
            return $Candidate
        }
    }
    throw "No free port found between $StartPort and $($StartPort + 50)."
}

function Stop-ExistingServerOnPort {
    param([int]$Port)
    try {
        $Connections = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction Stop
        foreach ($Conn in $Connections) {
            if ($Conn.OwningProcess) {
                Write-Host "Stopping existing process $($Conn.OwningProcess) on port $Port" -ForegroundColor Yellow
                Stop-Process -Id $Conn.OwningProcess -Force -ErrorAction SilentlyContinue
            }
        }
    } catch {
        return
    }
}

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

if ([string]::IsNullOrWhiteSpace($Database)) {
    $Database = Join-Path $Root "data\gesture_data.sqlite"
} elseif (-not [System.IO.Path]::IsPathRooted($Database)) {
    $Database = Join-Path $Root $Database
}
$Database = [System.IO.Path]::GetFullPath($Database)

$env:UV_CACHE_DIR = ".uv-cache"
New-Item -ItemType Directory -Force -Path "data", "runs", ".uv-cache" | Out-Null

$UvCommand = Get-Command uv -ErrorAction SilentlyContinue
if (-not $UvCommand) {
    Write-Host "uv was not found on PATH." -ForegroundColor Red
    Write-Host "Install uv first, then run this script again."
    Pause-BeforeExit
    exit 1
}

$Url = "http://$HostName`:$Port"

Write-Host "Gesture Dataset Manager" -ForegroundColor Cyan
Write-Host "Root: $Root"
Write-Host "Database: $Database"
Write-Host "Frontend: admin + collect"
Write-Host "MediaPipe assets: $MediaPipeAssets"
Write-Host "URL: $Url"
Write-Host ""
Write-Host "Keep this window open while using the web UI."
Write-Host "Press Ctrl+C here to stop the server."
Write-Host ""

Stop-ExistingServerOnPort -Port $Port

if (-not $NoBrowser) {
    $OpenBrowserCommand = "Start-Sleep -Seconds 2; Start-Process '$Url'"
    Start-Process -FilePath "powershell.exe" -ArgumentList @("-NoProfile", "-Command", $OpenBrowserCommand) -WindowStyle Hidden | Out-Null
}

try {
    uv run python -m gesture_eval.web serve --db $Database --host $HostName --port $Port --mediapipe-assets $MediaPipeAssets
} catch {
    Write-Host ""
    Write-Host "Failed to start the web UI:" -ForegroundColor Red
    Write-Host $_.Exception.Message
    Pause-BeforeExit
    exit 1
}

Write-Host ""
Write-Host "Server stopped."
Pause-BeforeExit
