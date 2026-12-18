$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

$Uvicorn = Join-Path $Root ".venv\Scripts\uvicorn.exe"
$ToolsDir = Join-Path $Root "tools"
$Cloudflared = Join-Path $ToolsDir "cloudflared.exe"

if (!(Test-Path $Uvicorn)) {
    Write-Host "ERROR: Virtual environment not found at $Uvicorn" -ForegroundColor Red
    exit 1
}

if (!(Test-Path $Cloudflared)) {
    New-Item -ItemType Directory -Force -Path $ToolsDir | Out-Null
    Write-Host "Downloading official cloudflared binary..." -ForegroundColor Cyan
    Invoke-WebRequest -Uri "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe" -OutFile $Cloudflared
}

# Check if backend is already running on port 8000
$ServerProc = $null
$AlreadyRunning = $false
try {
    $h = Invoke-RestMethod "http://127.0.0.1:8000/health" -TimeoutSec 2
    if ($h.status -eq "ok") { $AlreadyRunning = $true }
} catch {}

if (-not $AlreadyRunning) {
    Write-Host "Starting MEDI-ID backend + frontend server on http://127.0.0.1:8000 ..." -ForegroundColor Cyan
    $env:PYTHONPATH = "backend;ai-service"
    $ServerProc = Start-Process -FilePath $Uvicorn `
        -ArgumentList "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000" `
        -WorkingDirectory $Root `
        -PassThru -NoNewWindow

    $ready = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        try {
            $h = Invoke-RestMethod "http://127.0.0.1:8000/health" -TimeoutSec 2
            if ($h.status -eq "ok") { $ready = $true; break }
        } catch {}
    }
    if (-not $ready) {
        Write-Host "ERROR: MEDI-ID server did not become healthy on port 8000." -ForegroundColor Red
        if ($ServerProc) { Stop-Process -Id $ServerProc.Id -Force -ErrorAction SilentlyContinue }
        exit 1
    }
} else {
    Write-Host "MEDI-ID server is already running on http://127.0.0.1:8000" -ForegroundColor Green
}

Write-Host ""
Write-Host "Starting Cloudflare Public HTTPS Tunnel..." -ForegroundColor Cyan
Write-Host "Keep this window open while using the public link. Press Ctrl+C to stop." -ForegroundColor Yellow
Write-Host ""

$TunnelLog = Join-Path $ToolsDir "cloudflared_live.log"
if (Test-Path $TunnelLog) { Remove-Item $TunnelLog -Force }

$TunnelProc = Start-Process -FilePath $Cloudflared `
    -ArgumentList "tunnel", "--url", "http://127.0.0.1:8000", "--logfile", $TunnelLog `
    -WorkingDirectory $Root `
    -PassThru -NoNewWindow

try {
    $publicUrl = $null
    for ($i = 0; $i -lt 25; $i++) {
        Start-Sleep -Seconds 1
        if (Test-Path $TunnelLog) {
            $raw = Get-Content $TunnelLog -Raw -ErrorAction SilentlyContinue
            $m = [regex]::Match($raw, 'https://[a-z0-9-]+\.trycloudflare\.com')
            if ($m.Success) {
                $publicUrl = $m.Value
                break
            }
        }
    }

    if ($publicUrl) {
        try { Set-Clipboard -Value $publicUrl } catch {}
        Write-Host "==================================================================" -ForegroundColor Green
        Write-Host "  MEDI-ID IS LIVE GLOBALLY (URL copied to clipboard!)" -ForegroundColor Green
        Write-Host "  Public HTTPS URL : $publicUrl" -ForegroundColor White
        Write-Host "  Local URL        : http://127.0.0.1:8000" -ForegroundColor Gray
        Write-Host "  Demo Login       : pharmacist@abcpharmacy.in / MediId@2026" -ForegroundColor Gray
        Write-Host "==================================================================" -ForegroundColor Green
        Write-Host ""
        Write-Host "Press Ctrl+C in this window to stop the server and tunnel." -ForegroundColor Yellow
    } else {
        Write-Host "Tunnel started - check $TunnelLog for the URL." -ForegroundColor Yellow
    }

    Wait-Process -Id $TunnelProc.Id
} finally {
    Write-Host "`nStopping Cloudflare tunnel and MEDI-ID server..." -ForegroundColor Yellow
    if ($TunnelProc -and !$TunnelProc.HasExited) {
        Stop-Process -Id $TunnelProc.Id -Force -ErrorAction SilentlyContinue
    }
    if ($ServerProc -and !$ServerProc.HasExited) {
        Stop-Process -Id $ServerProc.Id -Force -ErrorAction SilentlyContinue
    }
}
