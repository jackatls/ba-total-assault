# Rebuild the R85 skill query experiment and retain fresh diagnostics, replays and timing runs.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$Directory='r85-repeat'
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
    foreach ($mode in 'fast','shadow') {
        $extra=@()
        if($mode -ne 'fast'){ $extra+='-DBA_SHADOW85' }
        & $zig cc -O3 -Wall -Wextra -Werror -fno-strict-aliasing -target x86_64-windows-gnu -shared @extra native-keys-r85.c -o "$out/$($mode)85.dll"
        if($LASTEXITCODE){ throw "Compile $mode" }
    }
    foreach ($part in 'pilot','series') {
        & $py -B run-keys-r85.py $out $part
        if ($LASTEXITCODE) { throw "R85 $part" }
    }
    & $py -B pair-keys-r85.py --baseline $out --out "$out/pair"
    if ($LASTEXITCODE) { throw 'R85 within-process comparison' }
    foreach ($part in 'search','replay') {
        & $py -B run-keys-r85.py $out $part
        if ($LASTEXITCODE) { throw "R85 $part" }
    }
    & $py -B alloc_keys_r85.py $out
    if ($LASTEXITCODE) { throw 'R85 allocation comparison' }
    foreach ($part in 'search','extra','cpu') {
        & $py -B audit_keys_r85.py $out $part
        if ($LASTEXITCODE) { throw "R85 $part audit" }
    }
    & $py -B summarize-r85.py --results $out --write "$out/r85-keys.json"
    if ($LASTEXITCODE) { throw 'R85 verification' }
} finally {
    Pop-Location
}
