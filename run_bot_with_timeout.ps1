# TomcatBot Live Execution Script with Timeout & Error Handling
# Purpose: Run the bot with automatic timeout, kill on error, proper logging

param(
    [int]$TimeoutSeconds = 120,
    [string]$Mode = "verbose",
    [switch]$DryRun,
    [switch]$SkipMT5
)

$ErrorActionPreference = "Continue"

# Set working directory
$BotDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $BotDir

# Construct command
$PythonExe = ".\venv\Scripts\python.exe"
$Script = ".\main.py"
$Arguments = @($Script)

if ($Mode -eq "verbose") {
    $Arguments += "--verbose"
}
if ($DryRun) {
    $Arguments += "--dry-run"
}
if ($SkipMT5) {
    $Arguments += "--skip-mt5"
}

Write-Host "[STARTUP] TomcatBot v1.0 Live Validation Run" -ForegroundColor Cyan
Write-Host "[CONFIG] Timeout: ${TimeoutSeconds}s | Mode: $Mode | DryRun: $DryRun | SkipMT5: $SkipMT5" -ForegroundColor Cyan
Write-Host "[START] Executing at $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -ForegroundColor Green

# Set environment
$env:PYTHONPATH = '.'

# Start process with timeout
try {
    $ProcessParams = @{
        FilePath       = $PythonExe
        ArgumentList   = $Arguments
        NoNewWindow    = $false
        PassThru       = $true
        ErrorAction    = "Stop"
    }
    
    $Process = Start-Process @ProcessParams
    $ProcessId = $Process.Id
    Write-Host "[PROCESS] Started with PID: $ProcessId" -ForegroundColor Yellow
    
    # Wait for process with timeout
    $ExitedWithinTimeout = $Process.WaitForExit($TimeoutSeconds * 1000)
    
    if ($ExitedWithinTimeout) {
        $ExitCode = $Process.ExitCode
        Write-Host "[EXIT] Process exited with code: $ExitCode" -ForegroundColor Green
        
        if ($ExitCode -eq 0) {
            Write-Host "[SUCCESS] Bot executed successfully" -ForegroundColor Green
        } else {
            Write-Host "[ERROR] Bot exited with error code $ExitCode" -ForegroundColor Red
        }
    } else {
        Write-Host "[TIMEOUT] Process running longer than ${TimeoutSeconds}s - killing..." -ForegroundColor Yellow
        $Process.Kill()
        $Process.WaitForExit()
        Write-Host "[KILLED] Process terminated after timeout" -ForegroundColor Red
    }
    
} catch {
    Write-Host "[FATAL] Failed to start bot: $_" -ForegroundColor Red
    exit 1
}

# Log Analysis
Write-Host "`n[LOG ANALYSIS] Reading last 50 lines of logs/bot_log.txt..." -ForegroundColor Cyan

$LogFile = Join-Path $BotDir "logs\bot_log.txt"
if (Test-Path $LogFile) {
    Write-Host "`n--- LAST 50 LINES OF BOT LOG ---" -ForegroundColor Yellow
    Get-Content $LogFile -Tail 50 | ForEach-Object { Write-Host $_ }
    Write-Host "`n--- END LOG ---" -ForegroundColor Yellow
    
    # Quick log analysis
    $LogContent = Get-Content $LogFile -Tail 100 | Out-String
    $ErrorCount = ($LogContent | Select-String -Pattern "ERROR|CRITICAL|EXCEPTION" -AllMatches | Measure-Object -Line).Count
    $WarningCount = ($LogContent | Select-String -Pattern "WARNING" -AllMatches | Measure-Object -Line).Count
    
    Write-Host "`n[LOG STATS] Errors: $ErrorCount | Warnings: $WarningCount" -ForegroundColor Cyan
    
} else {
    Write-Host "[WARNING] Log file not found: $LogFile" -ForegroundColor Yellow
}

# State DB Check
Write-Host "`n[STATE CHECK] Verifying bot_state.db..." -ForegroundColor Cyan
$StateDb = Join-Path $BotDir "data_history\bot_state.db"
if (Test-Path $StateDb) {
    $Size = (Get-Item $StateDb).Length
    Write-Host "[STATE] bot_state.db exists (size: $Size bytes)" -ForegroundColor Green
} else {
    Write-Host "[STATE] bot_state.db not created yet" -ForegroundColor Yellow
}

Write-Host "`n[COMPLETE] Validation run finished at $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')" -ForegroundColor Green
