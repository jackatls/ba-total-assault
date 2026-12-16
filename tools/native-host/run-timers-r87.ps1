# Rebuild either R86 or R87, compare against R40 and R83, and audit each run.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [ValidateSet(86,87)][int]$Revision=87,
    [string]$Directory="r$Revision-repeat"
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
    $flags=@('-DBA_STEP_TIMERS','-DBA_CHAINS77','-DBA_MARKS86')
    if ($Revision -eq 87) { $flags+='-DBA_COLUMNS87' }
    foreach ($mode in 'fast','shadow','trace') {
        $extra=@()
        if ($mode -ne 'fast') { $extra+='-DBA_STEP_TRACE' }
        if ($mode -eq 'shadow') { $extra+='-DBA_TIMER_SHADOW' }
        & $zig cc -O3 -Wall -Wextra -Werror -fno-strict-aliasing -target x86_64-windows-gnu -shared @flags @extra native-steps-r54.c -o "$out/$($mode)$Revision.dll"
        if ($LASTEXITCODE) { throw "Compile $mode" }
    }
    foreach ($part in 'pilot','series') {
        & $py -B run-marks-r86.py $out $part
        if ($LASTEXITCODE) { throw "R$Revision $part" }
    }
    & $py -B pair-marks-r86.py --baseline $out --out "$out/pair"
    if ($LASTEXITCODE) { throw 'R$Revision within-process comparison' }
    foreach ($part in 'search','replay') {
        & $py -B run-marks-r86.py $out $part
        if ($LASTEXITCODE) { throw "R$Revision $part" }
    }
    & $py -B "summarize-r$Revision.py" --results $out --write "$out/r$Revision-timers.json"
    if ($LASTEXITCODE) { throw 'Verification failed' }
    if ($Revision -eq 87) {
        & $py -B architecture_r87.py --sample $out
        if ($LASTEXITCODE) { throw 'R87 sampling failed' }
        & $py -B architecture_r87.py --results $out --write "$out/architecture.json"
        if ($LASTEXITCODE) { throw 'Architecture audit failed' }
    }
} finally {
    Pop-Location
}
