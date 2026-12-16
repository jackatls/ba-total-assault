# Build R91 and verify both native trajectories and measured performance.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$Directory="r91-repeat"
)
$ErrorActionPreference='Stop'
$local=(Resolve-Path -LiteralPath $LocalRoot).Path
if ($Directory -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._-]*$') { throw 'Use a new directory name' }
$out=Join-Path $local $Directory
if (Test-Path -LiteralPath $out) { throw 'Destination exists' }
$py=(Get-Command $Python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source

$prev=Join-Path $local 'r83-events'
foreach ($file in '0-0-D.command.json','0-0-D/samples.json','0-1-A.command.json','search.command.json',
                  'replay/371.command.json','replay/609.command.json','replay/932.command.json','replay/314159.command.json') {
    if (!(Test-Path -LiteralPath "$prev/$file")) { throw "Missing R83 baseline $file" }
}
Push-Location $PSScriptRoot
try {
    $zig=Join-Path $local 'native-build-tools/ziglang/zig.exe'
    New-Item -ItemType Directory -Path $out | Out-Null
    $cc=@('cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing','-target','x86_64-windows-gnu')
    foreach ($id in 'fast','trace') {
        $flags=@()
        if ($id -ne 'fast') { $flags+='-DBA_TRACE91' }
        & $zig @cc -shared @flags native-frame-r91.c -o "$out/${id}91.dll"
        if ($LASTEXITCODE) { throw "compile $id" }
    }
    foreach ($part in 'pilot','replay','search','series','pair') {
        & $py -B run-frame-r91.py $out $part
        if ($LASTEXITCODE) { throw "R91 $part" }
    }
    & $py -B summarize-r91.py --results $out --write "$out/r91-frame.json"
    if ($LASTEXITCODE) { throw 'R91 verification' }
    & $py -B replay_frame_routes_r91.py --local $local --frame "$out/fast91.dll" --directory "$Directory-routes"
    if ($LASTEXITCODE) { throw 'R91 routes' }
    & $py -B replay_frame_routes_r91.py --local $local --frame "$out/fast91.dll" --directory "$Directory-routes" --collect "$out/routes.json"
    if ($LASTEXITCODE) { throw 'R91 route verification' }
} finally {
    Pop-Location
}
