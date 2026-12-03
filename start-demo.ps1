$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
Write-Host 'Opening the research dashboard (reports/requests_dashboard.html)'
Start-Process (Resolve-Path 'reports/requests_dashboard.html')
