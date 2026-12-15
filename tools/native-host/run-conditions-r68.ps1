# Rebuild the two helpers and retain fresh diagnostics, replays and timing runs.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$Directory='r68-repeat'
)
$ErrorActionPreference='Stop'
$local=(Resolve-Path -LiteralPath $LocalRoot).Path
if ($Directory -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._-]*$') { throw 'Use a new directory name' }
$out=Join-Path $local $Directory
if (Test-Path -LiteralPath $out) { throw 'Destination exists' }
$py=(Get-Command $Python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
$zig="$local/native-build-tools/ziglang/zig.exe"
foreach ($file in '0-0-C.command.json','0-0-C/samples.json','2-0-B.command.json','2-0-B/samples.json','0-1-A.command.json','search.command.json','371.command.json','609.command.json','932.command.json','314159.command.json') {
    if (!(Test-Path -LiteralPath (Join-Path $local "r67-combined/$file"))) { throw "Missing reference $file" }
}
Push-Location -LiteralPath $PSScriptRoot
try {
    & $py -B profile-combined-r68.py $out --zig $zig
    if ($LASTEXITCODE) { throw 'reference probes' }
    New-Item -ItemType Directory "$out/live" -ErrorAction Stop|Out-Null
    $cc=@('cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing','-target','x86_64-windows-gnu')
    & $zig @cc -shared native-conditions-r68.c -o "$out/live/conditions68.dll"
    if($LASTEXITCODE){throw 'build conditions68'}
    & $zig @cc -shared -DBA_CONDITION_TRACE native-conditions-r68.c -o "$out/live/trace68.dll"
    if($LASTEXITCODE){throw 'build trace68'}
    & $zig @cc test-conditions-r68.c -o "$out/live/edges.exe"
    if($LASTEXITCODE){throw 'build edge test'}
    & "$out/live/edges.exe" |Out-File -Encoding ascii "$out/edges.json"
    if($LASTEXITCODE){throw 'edge test'}
    Get-Content "$out/edges.json"
    & $py -B run-conditions-r68.py $out --pilot
    if ($LASTEXITCODE) { throw 'pilot' }
    & $py -B run-conditions-r68.py $out
    if ($LASTEXITCODE) { throw 'replay or timing' }
    & $py -B measure-conditions-r68.py $out --zig $zig
    if ($LASTEXITCODE) { throw 'search or probes' }
    & $py -B summarize-r68.py --results $out --write "$out/r68-conditions.json"
    if ($LASTEXITCODE) { throw 'audit' }
} finally {
    Pop-Location
}
