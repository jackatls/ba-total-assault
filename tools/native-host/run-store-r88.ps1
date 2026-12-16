# Fresh independent and crossed workers, ordered phase probes and replay audits.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$Directory="r88-repeat"
)
$ErrorActionPreference='Stop'
$local=(Resolve-Path -LiteralPath $LocalRoot).Path
if ($Directory -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._-]*$') { throw 'Use a new directory name' }
$out=Join-Path $local $Directory
if (Test-Path -LiteralPath $out) { throw 'Destination exists' }
$py=(Get-Command $Python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source

$prev=Join-Path $local 'r83-events'
if (!(Test-Path -LiteralPath "$local/r83-events/cpu83/summary.json")) { throw 'Missing original R83 profiles' }
foreach ($file in '0-0-D.command.json','0-0-D/samples.json','0-1-A.command.json','search.command.json',
                  'replay/371.command.json','replay/609.command.json','replay/932.command.json','replay/314159.command.json',
                  'binah/1007-fast.command.json','binah/8-fast.command.json') {
    if (!(Test-Path -LiteralPath "$prev/$file")) { throw "Missing R83 baseline $file" }
}
Push-Location $PSScriptRoot
try {
    New-Item -ItemType Directory -Path $out | Out-Null
    $zig=Join-Path $local 'native-build-tools/ziglang/zig.exe'
    foreach ($mode in 'fast','trace','shadow','history') {
        $extra=@()
        if ($mode -ne 'fast') { $extra+='-DBA_TRACE88' }
        if ($mode -eq 'shadow') { $extra+='-DBA_SHADOW88' }
        if ($mode -eq 'history') { $extra+='-DBA_HISTORY88' }
        & $zig cc -O3 -Wall -Wextra -Werror -fno-strict-aliasing -target x86_64-windows-gnu -shared @extra native-store-r88.c -o "$out/$($mode)88.dll"
        if ($LASTEXITCODE) { throw "Compile $mode" }
    }
    & $zig cc -O2 -Wall -Wextra -Werror -fno-strict-aliasing -fsanitize=undefined -fno-sanitize-recover=undefined -target x86_64-windows-gnu test-store-r88.c -o "$out/store-test.exe"
    if ($LASTEXITCODE) { throw 'Compile tests' }
    & "$out/store-test.exe"
    if ($LASTEXITCODE) { throw 'C boundary tests' }
    foreach ($part in 'pilot','series') {
        & $py -B run-store-r88.py $out $part
        if ($LASTEXITCODE) { throw "R88 $part" }
    }
    foreach ($case in 'pair','layout','kernel') {
        & $py -B pair-store-r88.py --baseline $out --out "$out/$case" --case $case
        if ($LASTEXITCODE) { throw "Paired control $case" }
    }
    foreach ($part in 'search','replay') {
        & $py -B run-store-r88.py $out $part
        if ($LASTEXITCODE) { throw "R88 $part" }
    }
    & $py -B observe_store_r88.py --results $out
    if ($LASTEXITCODE) { throw 'History audit' }
    & $py -B profile_store_r88.py $out
    if ($LASTEXITCODE) { throw 'Profile audit' }
    & $py -B summarize-r88.py --results $out --write "$out/r88-store.json"
    if ($LASTEXITCODE) { throw 'Verification failed' }
} finally {
    Pop-Location
}
