# Rebuild the R79 set helpers and retain fresh diagnostics, replays and timing runs.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$Directory='r79-repeat'
)
$ErrorActionPreference='Stop'
$local=(Resolve-Path -LiteralPath $LocalRoot).Path
if ($Directory -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._-]*$') { throw 'Use a new directory name' }
$out=Join-Path $local $Directory
if (Test-Path -LiteralPath $out) { throw 'Destination exists' }
$py=(Get-Command $Python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source

$prev=Join-Path $local 'r78-passive'
$zig=Join-Path $local 'native-build-tools/ziglang/zig.exe'
foreach ($file in '0-0-D.command.json','0-0-D/samples.json','0-1-A.command.json','search.command.json',
                  'replay/371.command.json','replay/609.command.json','replay/932.command.json','replay/314159.command.json') {
    if (!(Test-Path -LiteralPath "$prev/$file")) { throw "Missing R78 baseline $file" }
}
Push-Location $PSScriptRoot
try {
    New-Item -ItemType Directory -Path $out | Out-Null
    $cc=@('cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing','-target','x86_64-windows-gnu','-fsanitize=undefined','-fsanitize-trap=undefined')
    foreach ($name in 'main','second') {
        $extra=if($name -eq 'second'){'-DBA_SET_SECOND'}else{'-DBA_SET_TEST'}
        & $zig @cc $extra test-sets-r79.c -o "$out/test-$name.exe"
        if ($LASTEXITCODE) {throw 'compile tests'}
        & "$out/test-$name.exe"
        if ($LASTEXITCODE) {throw 'boundary tests'}
    }
    foreach($part in 'pilot','second','replay','series','search') {
        & $py -B run-sets-r79.py $out $part
        if ($LASTEXITCODE) { throw "R79 $part" }
    }
    & $py -B pair-sets-r79.py --baseline $out --out "$out/pair"
    if ($LASTEXITCODE) { throw 'Pair with original set methods' }
    & $py -B pair-sets-r79.py --baseline $out --out "$out/pair-second" --second "$out/second/fast.dll"
    if ($LASTEXITCODE) { throw 'Compare set variants' }
    foreach($part in 'replay','series','search') {
        & $py -B run-sets-r79.py $out $part --variant-second
        if ($LASTEXITCODE) { throw "Second variant $part" }
    }
    & $py -B pair-sets-r79.py --baseline "$out/second" --out "$out/second/pair"
    if ($LASTEXITCODE) { throw 'Second pair with original set methods' }
    & $py -B clock_sets_r79.py $out
    if ($LASTEXITCODE) { throw 'QPC diagnostic' }
    & $py -B profile_sets_r79.py $out
    if ($LASTEXITCODE) { throw 'CPU sampling' }
    & $py -B summarize-r79.py --results $out --write "$out/r79-sets.json"
    if ($LASTEXITCODE) { throw 'R79 verification' }
} finally {
    Pop-Location
}
