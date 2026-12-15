# Rebuild the R78 passive helpers and retain fresh diagnostics, replays and timing runs.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$Directory='r78-repeat'
)
$ErrorActionPreference='Stop'
$local=(Resolve-Path -LiteralPath $LocalRoot).Path
if ($Directory -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._-]*$') { throw 'Use a new directory name' }
$out=Join-Path $local $Directory
if (Test-Path -LiteralPath $out) { throw 'Destination exists' }
$py=(Get-Command $Python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source

$prev=Join-Path $local 'r77-timer'
$zig=Join-Path $local 'native-build-tools/ziglang/zig.exe'
$legacy=Join-Path $local 'r41-hotpath/passive41.dll'
foreach ($file in '0-0-D.command.json','0-0-D/samples.json','0-1-A.command.json','search-rosters.command.json',
                  'replay/371.command.json','replay/609.command.json','replay/932.command.json','replay/314159.command.json') {
    if (!(Test-Path -LiteralPath "$prev/$file")) { throw "Missing R77 baseline $file" }
}
if (!(Test-Path -LiteralPath $legacy)) { throw 'Provide R41 passive comparison library' }
Push-Location $PSScriptRoot
try {
    New-Item -ItemType Directory -Path $out | Out-Null
    $cc=@('cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing','-target','x86_64-windows-gnu')
    & $zig @cc -fsanitize=undefined -fsanitize-trap=undefined test-geometry-r78.c -o "$out/test78.exe"
    if ($LASTEXITCODE) { throw 'compile boundary tests' }
    & "$out/test78.exe"
    if ($LASTEXITCODE) { throw 'boundary tests' }
    & $zig @cc -shared switch-passive-r78.c -o "$out/switch.dll"
    if ($LASTEXITCODE) { throw 'switch' }
    & $zig @cc -shared -DBA_R78_INTERIOR native-passive-r41.c -o "$out/fast.dll"
    if ($LASTEXITCODE) { throw 'geometry' }
    & $py -B pair-passive-r78.py "$out/prev41" $prev $legacy "$out/switch.dll"
    if ($LASTEXITCODE) { throw 'R41 pair' }
    & $py -B pair-passive-r78.py "$out/current" $prev "$out/fast.dll" "$out/switch.dll"
    if ($LASTEXITCODE) { throw 'R78 pair' }
    & $py -B probe-passive-r78.py $out $prev $zig
    if ($LASTEXITCODE) { throw 'live calls and clock' }
    foreach ($part in 'replay','series','search') {
        & $py -B run-geometry-r78.py $out $part
        if ($LASTEXITCODE) { throw "R78 $part" }
    }
    & $py -B summarize-r78.py --results $out --write "$out/r78-geometry.json"
    if ($LASTEXITCODE) { throw 'audit' }
} finally {
    Pop-Location
}
