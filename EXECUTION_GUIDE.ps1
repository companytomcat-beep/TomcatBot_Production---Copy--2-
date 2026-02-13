#!/usr/bin/env pwsh
# TomcatBot Final Execution Commands
# Purpose: Quick reference for running the bot with proper error detection

Write-Host @"
╔════════════════════════════════════════════════════════════════════════════════╗
║                   TomcatBot v1.0 - Execution Commands                         ║
╚════════════════════════════════════════════════════════════════════════════════╝
"@ -ForegroundColor Cyan

Write-Host @"
[1] QUICK TEST (30 seconds, skip MT5, verbose logging):
────────────────────────────────────────────────────────
  & '.\run_bot_with_timeout.ps1' -TimeoutSeconds 30 -Mode verbose -SkipMT5

[2] PRODUCTION MODE (continuous, 60s scan interval):
────────────────────────────────────────────────────────
  `$env:PYTHONPATH = '.' ; & '.\venv\Scripts\python.exe' '.\main.py' --verbose

[3] DRY-RUN MODE (no Telegram notifications):
────────────────────────────────────────────────────────
  `$env:PYTHONPATH = '.' ; & '.\venv\Scripts\python.exe' '.\main.py' --verbose --dry-run

[4] SINGLE CYCLE (test one scan, then exit):
────────────────────────────────────────────────────────
  `$env:PYTHONPATH = '.' ; & '.\venv\Scripts\python.exe' '.\main.py' --once

[5] WITH MT5 CONNECTION (requires hedging account):
────────────────────────────────────────────────────────
  `$env:PYTHONPATH = '.' ; & '.\venv\Scripts\python.exe' '.\main.py' --verbose

════════════════════════════════════════════════════════════════════════════════

CREDENTIAL VERIFICATION:
  - MT5 credentials read from: config/config.yaml/secrets
  - Telegram tokens read from: config/config.yaml/secrets
  - Logs written to: logs/bot_log.txt (Tehran timezone, UTC+03:30)
  - State DB: data_history/bot_state.db

ERROR DETECTION:
  - If terminal doesn't respond after 10s: Process is stuck (likely MT5 connection)
  - If "MT5 credentials missing" in log: config.yaml/secrets not loaded
  - If "TypeError: 'int' and 'NoneType'" in log: run_cycle() not returning int
  - If "Account must be Hedging": MT5 account is not in Hedging mode

════════════════════════════════════════════════════════════════════════════════
"@ -ForegroundColor Yellow

Write-Host "`n[LATEST RUN LOGS]" -ForegroundColor Cyan
if (Test-Path "logs\bot_log.txt") {
    Write-Host (Get-Content "logs\bot_log.txt" -Tail 30) -ForegroundColor Gray
} else {
    Write-Host "No logs available yet" -ForegroundColor Gray
}
