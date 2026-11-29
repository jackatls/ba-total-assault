$ErrorActionPreference = 'Stop'
$work = Join-Path (Split-Path $PSScriptRoot -Parent) '.local'
$install = Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $work 'install.json') | ConvertFrom-Json
$env:DOTNET_ROOT = Split-Path $install.dotnet -Parent
$env:SHITTIM_EXCELDB_SQLCIPHER_KEY = (Get-Content -Raw -LiteralPath (Join-Path $work 'private\exceldb-key.txt')).Trim()
Set-Location -LiteralPath (Join-Path $work 'server')
try {
    & $install.dotnet 'Shittim-Server.dll' '--skip-client-patches'
    exit $LASTEXITCODE
} finally { Remove-Item Env:\SHITTIM_EXCELDB_SQLCIPHER_KEY -ErrorAction SilentlyContinue }
