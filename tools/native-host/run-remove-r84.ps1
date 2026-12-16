# Rebuild the R84 removal queue experiment and retain fresh diagnostics, replays and timing runs.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$Directory='r84-repeat'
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
    foreach ($mode in 'fast','trace','control') {
        $extra=@()
        if($mode -ne 'fast'){ $extra+='-DBA_AUDIT84' }
        if($mode -eq 'control'){ $extra+='-DBA_ORIGINAL84' }
        & $zig cc -O3 -Wall -Wextra -Werror -fno-strict-aliasing -target x86_64-windows-gnu -shared @extra native-remove-r84.c -o "$out/$($mode)84.dll"
        if($LASTEXITCODE){ throw "Compile $mode" }
    }
    & $py -B profile-allocation-r47.py --baseline "$prev/inputs83" --arm combined67 --zig $zig --out "$out/paths" --cpu 8 --paths
    if ($LASTEXITCODE) { throw 'R83 allocation paths' }
    foreach ($part in 'pilot','series') {
        & $py -B run-remove-r84.py $out $part
        if ($LASTEXITCODE) { throw "R84 $part" }
    }
    & $py -B pair-remove-r84.py --baseline $out --out "$out/pair"
    if ($LASTEXITCODE) { throw 'R84 within-process comparison' }
    foreach ($part in 'search','replay') {
        & $py -B run-remove-r84.py $out $part
        if ($LASTEXITCODE) { throw "R84 $part" }
    }
    & $py -B clock_remove_r84.py $out
    if ($LASTEXITCODE) { throw 'ProcessRemove timer' }
    & $py -B alloc_remove_r84.py $out
    if ($LASTEXITCODE) { throw 'R84 allocation comparison' }
    foreach ($part in 'search','extra','cpu') {
        & $py -B audit_remove_r84.py $out $part
        if ($LASTEXITCODE) { throw "R84 $part audit" }
    }
    & $py -B summarize-r84.py --results $out --write "$out/r84-remove.json"
    if ($LASTEXITCODE) { throw 'R84 verification' }
} finally {
    Pop-Location
}
