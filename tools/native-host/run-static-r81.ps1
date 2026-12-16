# Rebuild the R81 read barrier experiment and retain fresh diagnostics, replays and timing runs.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$Directory='r81-repeat'
)
$ErrorActionPreference='Stop'
$local=(Resolve-Path -LiteralPath $LocalRoot).Path
if ($Directory -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._-]*$') { throw 'Use a new directory name' }
$out=Join-Path $local $Directory
if (Test-Path -LiteralPath $out) { throw 'Destination exists' }
$py=(Get-Command $Python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source

$prev=Join-Path $local 'r79-locality/second'
if (!(Test-Path -LiteralPath "$local/r79-locality/cpu79/summary.json")) { throw 'Missing original R79b profiles' }
foreach ($file in '0-0-D.command.json','0-0-D/samples.json','0-1-A.command.json','search.command.json',
                  'replay/371.command.json','replay/609.command.json','replay/932.command.json','replay/314159.command.json') {
    if (!(Test-Path -LiteralPath "$prev/$file")) { throw "Missing R79b baseline $file" }
}
Push-Location $PSScriptRoot
try {
    New-Item -ItemType Directory -Path $out | Out-Null
    & $py -B run-static-r81.py $out pilot --mode inline
    if ($LASTEXITCODE) { throw 'Inline mfence pilot' }
    foreach($part in 'pilot','replay','series','search') {
        & $py -B run-static-r81.py $out $part
        if ($LASTEXITCODE) { throw "R81 $part" }
    }
    & $py -B pair-static-r81.py --baseline $out --out "$out/pair"
    if ($LASTEXITCODE) { throw 'R81 in-process pairs' }
    & $py -B pair-static-r81.py --baseline $out --out "$out/inline-pair" --compare inline
    if ($LASTEXITCODE) { throw 'R81 inline pairs' }
    & $py -B count_static_r81.py $out
    if ($LASTEXITCODE) { throw 'R81 call counts' }
    & $py -B -c "from pathlib import Path; import sys,profile_sets_r79 as p; root=Path(sys.argv[1]); p.run(root,work=root,label='81')" $out
    if ($LASTEXITCODE) { throw 'R81 CPU sampling' }
    & $py -B summarize-r81.py --results $out --write "$out/r81-static.json"
    if ($LASTEXITCODE) { throw 'R81 verification' }
} finally {
    Pop-Location
}
