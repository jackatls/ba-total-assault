# Rebuild the R75 passive helpers and retain fresh diagnostics, replays and timing runs.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$Directory='r75-repeat',
    [string]$Timer='',
    [string]$Previous=''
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
if (!$Previous) { $Previous=Join-Path $local 'r74-center/live/filters58.dll' }
$Previous=(Resolve-Path -LiteralPath $Previous).Path
$filter=(Get-Content -LiteralPath "$PSScriptRoot/evidence/r74-center.json" -Raw -Encoding UTF8|ConvertFrom-Json).helpers.fast
if((Get-FileHash -LiteralPath $Previous -Algorithm SHA256).Hash -ne $filter){throw 'Expected the archived R74 filter'}
Push-Location -LiteralPath $PSScriptRoot
try {
    & $py -B run-passive-r75.py $out --pilot --timer $Timer
    if ($LASTEXITCODE) { throw 'pilot' }
    & "$local/native-build-tools/ziglang/zig.exe" cc -target x86_64-windows-gnu -std=c11 -Wall -Wextra -Werror -O2 -UNDEBUG -DTEST_PASSIVE75 test-conditions-r68.c -o "$out/test75.exe"
    if ($LASTEXITCODE) { throw 'boundary compile' }
    & "$out/test75.exe"
    if ($LASTEXITCODE) { throw 'boundary tests' }
    & $py -B run-passive-r75.py $out --timer $Timer --previous $Previous
    if ($LASTEXITCODE) { throw 'replay, timing or search' }
    & $py -B run-passive-r75.py $out --extra
    if ($LASTEXITCODE) { throw 'additional traversal checks' }
    & $py -B measure-rosters-r70.py $out
    if ($LASTEXITCODE) { throw 'allocation, tick and CPU profiles' }
    & $py -B pair-passive-r75.py --baseline $out --out "$out/pair"
    if ($LASTEXITCODE) { throw 'paired trials' }
    & $py -B passive_trace_r75.py $out --previous $Previous
    if ($LASTEXITCODE) { throw 'independent passive returns' }
    & $py -B census-passive-r75.py $out
    if ($LASTEXITCODE) { throw 'isolated allocation count' }
    & $py -B modes-r73.py $out
    if ($LASTEXITCODE) { throw 'additional modes' }
    & $py -B pair-passive-r75.py --baseline $out --out "$out/split" --split
    if ($LASTEXITCODE) { throw 'passive components' }
    & $py -B pair-passive-r75.py --baseline $out --out "$out/legacy" --legacy
    if ($LASTEXITCODE) { throw 'legacy paired trials' }
    & $py -B summarize-r75.py --results $out --write "$out/r75-passive.json"
    if ($LASTEXITCODE) { throw 'audit' }
} finally {
    Pop-Location
}
