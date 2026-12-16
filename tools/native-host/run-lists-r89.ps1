# Build R89 and verify both native trajectories and measured performance.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$Directory="r89-repeat"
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
    $zig=Join-Path $local 'native-build-tools/ziglang/zig.exe'
    New-Item -ItemType Directory -Path $out | Out-Null
    $cc=@('cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing','-target','x86_64-windows-gnu')
    foreach ($id in 'fast','trace','oracle') {
        $flags=@()
        if ($id -ne 'fast') { $flags+='-DBA_TRACE89' }
        if ($id -eq 'oracle') { $flags+='-DBA_ORACLE89' }
        & $zig @cc -shared @flags native-lists-r89.c -o "$out/${id}89.dll"
        if ($LASTEXITCODE) { throw "compile $id" }
    }
    & $zig cc -O2 -Wall -Wextra -Werror -fno-strict-aliasing -fsanitize=undefined -fno-sanitize-recover=undefined -target x86_64-windows-gnu test-lists-r89.c -o "$out/lists-test.exe"
    if ($LASTEXITCODE) { throw 'Compile tests' }
    & "$out/lists-test.exe"
    if ($LASTEXITCODE) { throw 'C boundary tests' }
    & $py -B run-lists-r89.py $out pilot
    if ($LASTEXITCODE) { throw 'R89 pilot' }

    & $zig cc -O3 -Wall -Wextra -Werror -fno-strict-aliasing -target x86_64-windows-gnu -shared -DBA_TRACE89 -DBA_SOURCES89 native-lists-r89.c -o "$out/sources89.dll"
    if ($LASTEXITCODE) { throw 'Compile source diagnostic' }
    & $py -B observe_lists_r89.py $out
    if ($LASTEXITCODE) { throw 'R89 source diagnostic' }
    foreach ($part in 'search','replay') {
        & $py -B run-lists-r89.py $out $part
        if ($LASTEXITCODE) { throw "R89 $part" }
    }
    & $py -B summarize-r89.py --results $out --write "$out/r89-lists.json"
    if ($LASTEXITCODE) { throw 'R89 verification' }
    & $py -B replay_list_routes_r89.py --local $local --lists "$out/fast89.dll" --directory "$Directory-routes"
    if ($LASTEXITCODE) { throw 'R89 routes' }
    & $py -B replay_list_routes_r89.py --local $local --lists "$out/fast89.dll" --directory "$Directory-routes" --collect "$out/routes.json"
    if ($LASTEXITCODE) { throw 'R89 route verification' }
} finally {
    Pop-Location
}
