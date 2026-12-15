# Rebuild the collection helpers and retain fresh diagnostics, replays and timing runs.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$Directory='r70-repeat',
    [string]$Timer=''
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
if (!$Timer) { $Timer=Join-Path $local 'r69-probe/pilot/fast.dll' }
$Timer=(Resolve-Path -LiteralPath $Timer).Path
$expected=(Get-Content -LiteralPath "$PSScriptRoot/evidence/r69-timers.json" -Raw -Encoding UTF8|ConvertFrom-Json).helpers.fast
if((Get-FileHash -LiteralPath $Timer -Algorithm SHA256).Hash -ne $expected){throw 'Expected the archived R69 timer'}
Push-Location -LiteralPath $PSScriptRoot
try {
    & $py -B run-rosters-r70.py $out --pilot --timer $Timer
    if ($LASTEXITCODE) { throw 'pilot' }
    & $py -B run-rosters-r70.py $out --timer $Timer
    if ($LASTEXITCODE) { throw 'replay, timing or search' }
    & $py -B run-rosters-r70.py $out --extra
    if ($LASTEXITCODE) { throw 'additional traversal checks' }
    & $py -B measure-rosters-r70.py $out
    if ($LASTEXITCODE) { throw 'allocation, tick and CPU profiles' }
    & $py -B pair-rosters-r70.py --baseline $out --out "$out/pair"
    if ($LASTEXITCODE) { throw 'paired trials' }
    & $py -B summarize-r70.py --results $out --write "$out/r70-rosters.json"
    if ($LASTEXITCODE) { throw 'audit' }
} finally {
    Pop-Location
}
