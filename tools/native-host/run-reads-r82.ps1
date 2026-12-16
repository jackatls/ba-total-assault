# Rebuild the R82 live lookup experiment and retain fresh diagnostics, replays and timing runs.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$Directory='r82-repeat'
)
$ErrorActionPreference='Stop'
$local=(Resolve-Path -LiteralPath $LocalRoot).Path
if ($Directory -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._-]*$') { throw 'Use a new directory name' }
$out=Join-Path $local $Directory
if (Test-Path -LiteralPath $out) { throw 'Destination exists' }
$py=(Get-Command $Python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source

$prev=Join-Path $local 'r81-static'
if (!(Test-Path -LiteralPath "$local/r81-static/cpu81/summary.json")) { throw 'Missing original R81 profiles' }
foreach ($file in '0-0-D.command.json','0-0-D/samples.json','0-1-A.command.json','search.command.json',
                  'replay/371.command.json','replay/609.command.json','replay/932.command.json','replay/314159.command.json') {
    if (!(Test-Path -LiteralPath "$prev/$file")) { throw "Missing R81 baseline $file" }
}
Push-Location $PSScriptRoot
try {
    New-Item -ItemType Directory -Path $out | Out-Null
    $zig=Join-Path $local 'native-build-tools/ziglang/zig.exe'
    $cc=@('cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing','-target','x86_64-windows-gnu','-fsanitize=undefined','-fsanitize-trap=undefined')
    foreach ($id in 61,82) {
        $define=if($id -eq 82){'-DBA_STATS_R82'}else{'-DBA_STATS_R61'}
        & $zig @cc $define test-stats-r61.c -o "$out/check$id.exe"
        if ($LASTEXITCODE) { throw 'Compile stat lookup tests' }
        & "$out/check$id.exe"
        if ($LASTEXITCODE) { throw 'Stat lookup tests' }
    }
    foreach ($part in 'pilot','replay','series','search') {
        & $py -B run-reads-r82.py $out $part
        if ($LASTEXITCODE) { throw "R82 $part" }
    }
    & $py -B pair-reads-r82.py --baseline $out --out "$out/pair"
    if ($LASTEXITCODE) { throw 'R82 paired controls' }
    & $py -B pair-reads-r82.py --baseline $out --out "$out/narrow-pair" --compare narrow
    if ($LASTEXITCODE) { throw 'R82 paired site coverage' }
    & $py -B audit_reads_r82.py $out
    if ($LASTEXITCODE) { throw 'R82 extra checks and CPU sampling' }
    & $py -B check_binah_r82.py $out
    if ($LASTEXITCODE) { throw 'Binah equivalence' }
    & $py -B summarize-r82.py --results $out --write "$out/r82-lookups.json"
    if ($LASTEXITCODE) { throw 'R82 verification' }
} finally {
    Pop-Location
}
