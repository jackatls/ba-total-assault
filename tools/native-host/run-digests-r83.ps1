# Rebuild the R83 effect name digest experiment and retain fresh diagnostics, replays and timing runs.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$Directory='r83-repeat'
)
$ErrorActionPreference='Stop'
$local=(Resolve-Path -LiteralPath $LocalRoot).Path
if ($Directory -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._-]*$') { throw 'Use a new directory name' }
$out=Join-Path $local $Directory
if (Test-Path -LiteralPath $out) { throw 'Destination exists' }
$py=(Get-Command $Python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source

$prev=Join-Path $local 'r82-lookups'
if (!(Test-Path -LiteralPath "$local/r82-lookups/cpu82/summary.json")) { throw 'Missing original R82 profiles' }
foreach ($file in '0-0-D.command.json','0-0-D/samples.json','0-1-A.command.json','search.command.json',
                  'replay/371.command.json','replay/609.command.json','replay/932.command.json','replay/314159.command.json',
                  'binah/1007-fast.command.json','binah/8-fast.command.json') {
    if (!(Test-Path -LiteralPath "$prev/$file")) { throw "Missing R82 baseline $file" }
}
Push-Location $PSScriptRoot
try {
    New-Item -ItemType Directory -Path $out | Out-Null
    $zig=Join-Path $local 'native-build-tools/ziglang/zig.exe'
    $cc=@('cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing','-target','x86_64-windows-gnu','-fsanitize=undefined','-fsanitize-trap=undefined')
    foreach ($id in 'fast','shadow') {
        $define=if($id -eq 'shadow'){'-DBA_DIGEST_SHADOW'}else{'-DBA_DIGEST_FAST'}
        & $zig @cc $define test-digest-r83.c -o "$out/check-$id.exe"
        if ($LASTEXITCODE) { throw 'Compile digest tests' }
        & "$out/check-$id.exe"
        if ($LASTEXITCODE) { throw 'Digest tests' }
    }
    foreach ($part in 'pilot','series') {
        & $py -B run-digests-r83.py $out $part
        if ($LASTEXITCODE) { throw "R83 $part" }
    }
    & $py -B pair-digests-r83.py --baseline $out --out "$out/pair"
    if ($LASTEXITCODE) { throw 'R83 within-process comparison' }
    foreach ($part in 'search','replay') {
        & $py -B run-digests-r83.py $out $part
        if ($LASTEXITCODE) { throw "R83 $part" }
    }
    & $py -B audit_search_r83.py $out
    if ($LASTEXITCODE) { throw 'R83 search oracle' }
    & $py -B alloc_digests_r83.py $out
    if ($LASTEXITCODE) { throw 'R83 allocation comparison' }
    & $py -B audit_digests_r83.py $out
    if ($LASTEXITCODE) { throw 'R83 additional checks and CPU profiles' }
    & $py -B summarize-r83.py --results $out --write "$out/r83-events.json"
    if ($LASTEXITCODE) { throw 'R83 verification' }
} finally {
    Pop-Location
}
