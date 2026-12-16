# Rebuild the R80 object accounting helper and retain fresh diagnostics, replays and timing runs.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$Directory='r80-repeat'
)
$ErrorActionPreference='Stop'
$local=(Resolve-Path -LiteralPath $LocalRoot).Path
if ($Directory -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._-]*$') { throw 'Use a new directory name' }
$out=Join-Path $local $Directory
if (Test-Path -LiteralPath $out) { throw 'Destination exists' }
$py=(Get-Command $Python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source

$prev=Join-Path $local 'r79-locality/second'
$zig=Join-Path $local 'native-build-tools/ziglang/zig.exe'
foreach ($file in '0-0-D.command.json','0-0-D/samples.json','0-1-A.command.json','search.command.json',
                  'replay/371.command.json','replay/609.command.json','replay/932.command.json','replay/314159.command.json') {
    if (!(Test-Path -LiteralPath "$prev/$file")) { throw "Missing R79b baseline $file" }
}
Push-Location $PSScriptRoot
try {
    New-Item -ItemType Directory -Path $out | Out-Null
    $cc=@('cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing','-target','x86_64-windows-gnu','-fsanitize=undefined','-fsanitize-trap=undefined')
    & $zig @cc test-totals-r80.c -o "$out/tests.exe"
    if ($LASTEXITCODE) {throw 'compile tests'}
    & "$out/tests.exe"
    if ($LASTEXITCODE) {throw 'boundary tests'}
    foreach($part in 'pilot','replay','series','search') {
        & $py -B run-totals-r80.py $out $part
        if ($LASTEXITCODE) { throw "R80 $part" }
    }
    & $py -B pair-totals-r80.py --baseline $out --out "$out/pair"
    if ($LASTEXITCODE) { throw 'R80 in-process pairs' }
    & $py -B audit_totals_r80.py $out
    if ($LASTEXITCODE) { throw 'R80 accounting' }
    & $py -B summarize-r80.py --results $out --write "$out/r80-totals.json"
    if ($LASTEXITCODE) { throw 'R80 verification' }
} finally {
    Pop-Location
}
