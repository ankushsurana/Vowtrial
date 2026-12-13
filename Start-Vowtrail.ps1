param([switch]$NoBrowser, [switch]$CheckOnly)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$python = Join-Path $backend '.venv\Scripts\python.exe'
$vite = Join-Path $frontend 'node_modules\vite\bin\vite.js'
foreach ($required in @($python, $vite, (Join-Path $root '.env'))) {
    if (-not (Test-Path -LiteralPath $required)) {
        throw "Missing $required. Complete the installation steps in README.md first."
    }
}
$node = (Get-Command node.exe -ErrorAction Stop).Source
if ($CheckOnly) {
    Write-Host 'Ready: Python environment, Node, frontend dependencies, and .env are present.'
    exit 0
}

function Find-ServiceProcess([string]$pattern) {
    Get-CimInstance Win32_Process | Where-Object {
        $_.CommandLine -and $_.Name -match '^(python|pythonw|node)\.exe$' -and
        ($_.CommandLine -match [regex]::Escape($root)) -and
        $_.CommandLine -match $pattern
    } | Select-Object -First 1
}

function Assert-PortAvailable([int]$port) {
    if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
        throw "Port $port is already used by another process. Stop that process or the existing Vowtrail service before retrying."
    }
}

function Start-ServiceProcess([string]$name, [string]$exe, [string[]]$arguments, [string]$directory, [string]$pattern, [int]$port = 0) {
    $existing = Find-ServiceProcess $pattern
    if ($existing) {
        Write-Host "$name already running (PID $($existing.ProcessId))."
        return
    }
    if ($port) { Assert-PortAvailable $port }
    $outLog = Join-Path $directory "$name.log"
    $errLog = Join-Path $directory "$name-error.log"
    $process = Start-Process -FilePath $exe -ArgumentList $arguments -WorkingDirectory $directory -WindowStyle Hidden -PassThru -RedirectStandardOutput $outLog -RedirectStandardError $errLog
    Start-Sleep -Milliseconds 400
    $process.Refresh()
    if ($process.HasExited) { throw "$name exited. Check $errLog" }
    Write-Host "Started $name (PID $($process.Id)). Logs: $errLog"
}

function Wait-ForHttp([string]$url) {
    $deadline = (Get-Date).AddSeconds(90)
    do {
        try {
            $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 2
            if ($response.StatusCode -eq 200) { return }
        } catch { }
        Start-Sleep -Milliseconds 500
    } while ((Get-Date) -lt $deadline)
    throw "Service did not become ready at $url. Check the logs printed above."
}

Start-ServiceProcess 'api' $python @('-m','uvicorn','app.main:app','--host','127.0.0.1','--port','8000','--no-access-log') $backend 'uvicorn\s+app\.main:app' 8000
Wait-ForHttp 'http://127.0.0.1:8000/api/v1/health'
Start-ServiceProcess 'agent' $python @('agent.py','start') $backend 'agent\.py["\s]+start'
Start-ServiceProcess 'worker' $python @('worker.py') $backend 'worker\.py(?:"|\s|$)'
Start-ServiceProcess 'frontend' $node @(('"' + $vite + '"'),'--host','127.0.0.1','--port','5175','--strictPort') $frontend 'vite[\\/]bin[\\/]vite\.js.*--port\s+5175' 5175
Wait-ForHttp 'http://127.0.0.1:5175/'
Write-Host ''
Write-Host 'Vowtrail is ready: http://localhost:5175/' -ForegroundColor Green
Write-Host 'Select Talk > Start listening. Services run in the background after this window closes.'
Write-Host 'Voice requires valid provider credentials and an internet connection.'
if (-not $NoBrowser) { Start-Process 'http://localhost:5175/' }
