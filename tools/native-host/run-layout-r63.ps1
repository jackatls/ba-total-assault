# Requires Capstone 5.0.7 only for preparing the local plan, plus the R60 logs and offline worker.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$CapstonePackages,
    [string]$Directory='r63-repeat'
)
$ErrorActionPreference='Stop'
$local=(Resolve-Path -LiteralPath $LocalRoot).Path
if ($Directory -notmatch '^[a-zA-Z0-9][a-zA-Z0-9._-]*$') { throw 'Use a new directory name' }
$out=Join-Path $local $Directory
if (Test-Path -LiteralPath $out) { throw 'Destination exists' }
$py=(Get-Command $Python -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
foreach ($reference in 'r60-main/cpu/diag/run-015/cpu-paths.json','r60-main/census/diag/run-003/events56.bin.gz') {
    if (!(Test-Path -LiteralPath (Join-Path $local $reference))) { throw "Missing reference $reference" }
}
Push-Location -LiteralPath $PSScriptRoot
try {
    $zig="$local/native-build-tools/ziglang/zig.exe"
    $old="$local/r41-main/passive2.dll"
    $common=@('--game',"$local/all-raid-runtime-01",'--data-dir',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--cpu','10','--casts','52','--passive-r40',$old)
    New-Item -ItemType Directory -Path $out -ErrorAction Stop
    $previousPath=$env:PYTHONPATH
    try {
        if ($CapstonePackages) {
            $env:PYTHONPATH=(Resolve-Path -LiteralPath $CapstonePackages).Path
        }
        & $py -B prepare-layout-r63.py --game "$local/all-raid-runtime-01" --output "$out/checked"
        if ($LASTEXITCODE) { throw 'R63 plan' }
    } finally {
        $env:PYTHONPATH=$previousPath
    }
    & $py -B check-layout-r63.py --baseline "$local/r60-main/compare" --trace "$out/checked/trace63.plan" --out "$out/pilot"
    if($LASTEXITCODE){throw 'R63 pilot'}
    & $py -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --query-r51 "$local/r51-main/query51.dll" --query-sha256 ((Get-FileHash -LiteralPath "$local/r51-main/query51.dll").Hash) --borrow-r46 --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --reader-sha256 ((Get-FileHash -LiteralPath "$local/r49-main/bin/checkpoint49.dll").Hash) --steps-r54 "$local/r54-v2/steps54.dll" --steps-sha256 ((Get-FileHash -LiteralPath "$local/r54-v2/steps54.dll").Hash) --marks-r55 --filters-r58 "$local/r58-main/live/filters58.dll" --filters-sha256 ((Get-FileHash -LiteralPath "$local/r58-main/live/filters58.dll").Hash) --pools-r59 "$local/r59-main/pools59.dll" --pools-sha256 ((Get-FileHash -LiteralPath "$local/r59-main/pools59.dll").Hash) --control-r60 --layout-r63 "$out/checked/layout63.plan" --layout-sha256 ((Get-FileHash -LiteralPath "$out/checked/layout63.plan").Hash)
    if($LASTEXITCODE){throw 'equivalence'}
    if(!(Get-Content "$out/eq/evidence.json" -Raw|ConvertFrom-Json).matched){throw 'bad eq'}
    $variant=@('--query-r51',"$local/r51-main/query51.dll",
              '--reader-r49',"$local/r49-main/bin/checkpoint49.dll",
              '--steps-r54',"$local/r54-v2/steps54.dll",
              '--filters-r58',"$local/r58-main/live/filters58.dll",
              '--pools-r59',"$local/r59-main/pools59.dll",
              '--layout-r63',"$out/checked/layout63.plan")
    $series=[ordered]@{
        compare=@('layout63','both','both','layout63')
        confirm=@('both','layout63','layout63','both')
        isolate=@('control60','layout63','layout63','control60')
        reverse=@('layout63','control60','control60','layout63')
    }
    $series['isolate2']=$series['isolate']
    $series['reverse2']=$series['reverse']
    foreach ($name in $series.Keys) {
        $order=$series[$name]
        & $py -B benchmark-update-series.py @common @variant --repeat 7 --output "$out/$name" --order @order
        if ($LASTEXITCODE) { throw "Benchmark $name" }
    }
    $sargs=@('--game',"$local/all-raid-runtime-01",'--data',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--workers','1','--seeds','1709','20261215','82703','--count','4','--checkpoint','600','--objective','raid-progress','--method','batch','--search-seed','6301','--defer-native-gc')
    $opts=@('--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--passive-r40',$old,'--query-r51',"$local/r51-main/query51.dll",'--reader-r49',"$local/r49-main/bin/checkpoint49.dll",'--steps-r54',"$local/r54-v2/steps54.dll",'--filters-r58',"$local/r58-main/live/filters58.dll",'--pools-r59',"$local/r59-main/pools59.dll")
    $current = Get-Process -Id $PID
    $prev=$current.ProcessorAffinity
    try {
        $current.ProcessorAffinity=[IntPtr]1024
        & $py -B search-native.py @sargs --update-profile layout63 @opts --layout-r63 "$out/checked/layout63.plan" --output "$out/search-layout"
        if($LASTEXITCODE){throw "layout63"}
        & $py -B search-native.py @sargs --update-profile native --output "$out/search-native"
        if($LASTEXITCODE){throw "native"}
        & $py -B search-native.py @sargs --update-profile control60 @opts --output "$out/search-control"
        if($LASTEXITCODE){throw "control60"}
    } finally { $current.ProcessorAffinity=$prev }
    & $py -B profile-allocation-r47.py --frames --zig $zig --baseline "$out/compare" --arm layout63 --out "$out/census"
    if($LASTEXITCODE){throw 'R63 census'}
    & $py -B sample-cpu-r45.py --paths --zig $zig --baseline "$out/compare" --out "$out/cpu" --repeat 15
    if($LASTEXITCODE){throw 'cpu'}
    & $py -B pair-layout-r63.py --baseline "$out/compare" --out "$out/pair"
    if($LASTEXITCODE){throw 'pair'}
    & $py -B check-layout-r63.py --replay "$out/eq" --trace "$out/checked/trace63.plan" --out "$out/shadow"
    if($LASTEXITCODE){throw 'R63 shadows'}
    & $py -B diagnose-control-r60.py --arms control60 layout63 --baseline "$out/isolate" --out "$out/ticks"
    if($LASTEXITCODE){throw 'diagnose'}
    & $py -B profile-allocation-r47.py --paths --zig $zig --baseline "$out/compare" --arm layout63 --out "$out/calls"
    if($LASTEXITCODE){throw 'R63 paths'}
    & $py -B sample-cpu-r45.py --paths --offsets --zig $zig --baseline "$out/isolate" --out "$out/pc-control60" --repeat 15
    if($LASTEXITCODE){throw 'R60 PC diagnostic'}
    & $py -B sample-cpu-r45.py --paths --offsets --zig $zig --baseline "$out/compare" --out "$out/pc-layout63" --repeat 15
    if($LASTEXITCODE){throw 'R63 PC diagnostic'}
    & $py -B summarize-r63.py --results $out --write "$out/r63-layout.json"
    if($LASTEXITCODE){throw 'audit'}
} finally {
    Pop-Location
}
