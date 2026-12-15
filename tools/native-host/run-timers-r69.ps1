# Rebuild the timer helpers and retain fresh diagnostics, replays and timing runs.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$Directory='r69-repeat'
)
$ErrorActionPreference='Stop'
$local=(Resolve-Path -LiteralPath $LocalRoot).Path
if ($Directory -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._-]*$') { throw 'Use a new directory name' }
$out=Join-Path $local $Directory
if (Test-Path -LiteralPath $out) { throw 'Destination exists' }
$py=(Get-Command $Python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source

foreach ($file in '0-0-C.command.json','0-0-C/samples.json','0-1-A.command.json','search.command.json','371.command.json','609.command.json','932.command.json','314159.command.json') {
    if (!(Test-Path -LiteralPath (Join-Path $local "r67-combined/$file"))) { throw "Missing reference $file" }
}
Push-Location -LiteralPath $PSScriptRoot
try {
    & $py -B run-timers-r69.py $out --pilot
    if ($LASTEXITCODE) { throw 'timer pilot' }
    & $py -B run-timers-r69.py $out
    if ($LASTEXITCODE) { throw 'replay, timing or search' }
    & $py -B run-timers-r69.py $out --cpu
    if ($LASTEXITCODE) { throw 'CPU diagnostics' }
    & $py -B run-timers-r69.py $out --diagnostics
    if ($LASTEXITCODE) { throw 'additional timer checks' }
    & $py -B summarize-r69.py --results $out --write "$out/r69-timers.json"
    if ($LASTEXITCODE) { throw 'audit' }
} finally {
    Pop-Location
}
