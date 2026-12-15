# Requires the retained R60 diagnostics, fixed replay logs and the offline worker.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$LocalRoot,
    [string]$Python='python.exe',
    [string]$Directory='r64-repeat'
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
    New-Item -ItemType Directory "$out/live" -ErrorAction Stop|Out-Null
    $cc=@('cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing','-target','x86_64-windows-gnu')
    & $zig @cc -shared native-iter-r64.c -o "$out/live/iter64.dll"
    if($LASTEXITCODE){throw 'build r64'}
    & $zig @cc -shared -DBA_ITER_SHADOW native-iter-r64.c -o "$out/live/trace64.dll"
    if($LASTEXITCODE){throw 'trace r64'}
    & $zig @cc test-iter-r64.c -o "$out/live/test-iter.exe"
    if($LASTEXITCODE){throw 'build edge test'}
    & "$out/live/test-iter.exe" | Out-File -Encoding ascii "$out/edges.json"
    if($LASTEXITCODE){throw 'iter guard test'}
    Get-Content -LiteralPath "$out/edges.json"
    & $py -B check-iter-r64.py --baseline "$local/r60-main/compare" --trace "$out/live/trace64.dll" --out "$out/pilot"
    if($LASTEXITCODE){throw 'R64 pilot'}
    & $py -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --query-r51 "$local/r51-main/query51.dll" --query-sha256 ((Get-FileHash -LiteralPath "$local/r51-main/query51.dll").Hash) --borrow-r46 --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --reader-sha256 ((Get-FileHash -LiteralPath "$local/r49-main/bin/checkpoint49.dll").Hash) --steps-r54 "$local/r54-v2/steps54.dll" --steps-sha256 ((Get-FileHash -LiteralPath "$local/r54-v2/steps54.dll").Hash) --marks-r55 --filters-r58 "$local/r58-main/live/filters58.dll" --filters-sha256 ((Get-FileHash -LiteralPath "$local/r58-main/live/filters58.dll").Hash) --pools-r59 "$local/r59-main/pools59.dll" --pools-sha256 ((Get-FileHash -LiteralPath "$local/r59-main/pools59.dll").Hash) --control-r60 --iter-r64 "$out/live/iter64.dll" --iter-sha256 ((Get-FileHash -LiteralPath "$out/live/iter64.dll").Hash)
    if($LASTEXITCODE){throw 'equivalence'}
    if(!(Get-Content "$out/eq/evidence.json" -Raw|ConvertFrom-Json).matched){throw 'bad eq'}
    $variant=@('--query-r51',"$local/r51-main/query51.dll",
              '--reader-r49',"$local/r49-main/bin/checkpoint49.dll",
              '--steps-r54',"$local/r54-v2/steps54.dll",
              '--filters-r58',"$local/r58-main/live/filters58.dll",
              '--pools-r59',"$local/r59-main/pools59.dll",
              '--iter-r64',"$out/live/iter64.dll")
    $series=[ordered]@{
        compare=@('iter64','both','both','iter64')
        confirm=@('both','iter64','iter64','both')
        isolate=@('control60','iter64','iter64','control60')
        reverse=@('iter64','control60','control60','iter64')
    }
    $series['isolate2']=$series['isolate']
    $series['reverse2']=$series['reverse']
    foreach ($name in $series.Keys) {
        $order=$series[$name]
        & $py -B benchmark-update-series.py @common @variant --repeat 7 --output "$out/$name" --order @order
        if ($LASTEXITCODE) { throw "Benchmark $name" }
    }
    $sargs=@('--game',"$local/all-raid-runtime-01",'--data',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--workers','1','--seeds','1709','20261215','82703','--count','4','--checkpoint','600','--objective','raid-progress','--method','batch','--search-seed','6413','--defer-native-gc')
    $opts=@('--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--passive-r40',$old,'--query-r51',"$local/r51-main/query51.dll",'--reader-r49',"$local/r49-main/bin/checkpoint49.dll",'--steps-r54',"$local/r54-v2/steps54.dll",'--filters-r58',"$local/r58-main/live/filters58.dll",'--pools-r59',"$local/r59-main/pools59.dll")
    $current = Get-Process -Id $PID
    $prev=$current.ProcessorAffinity
    try {
        $current.ProcessorAffinity=[IntPtr]1024
        & $py -B search-native.py @sargs --update-profile iter64 @opts --iter-r64 "$out/live/iter64.dll" --output "$out/search-iter"
        if($LASTEXITCODE){throw "iter64"}
        & $py -B search-native.py @sargs --update-profile native --output "$out/search-native"
        if($LASTEXITCODE){throw "native"}
        & $py -B search-native.py @sargs --update-profile control60 @opts --output "$out/search-control"
        if($LASTEXITCODE){throw "control60"}
    } finally { $current.ProcessorAffinity=$prev }
    & $py -B profile-allocation-r47.py --frames --zig $zig --baseline "$out/compare" --arm iter64 --out "$out/census"
    if($LASTEXITCODE){throw 'R64 census'}
    & $py -B sample-cpu-r45.py --paths --zig $zig --baseline "$out/compare" --out "$out/cpu" --repeat 15
    if($LASTEXITCODE){throw 'cpu'}
    & $py -B pair-iter-r64.py --baseline "$out/compare" --out "$out/pair"
    if($LASTEXITCODE){throw 'pair'}
    & $py -B check-iter-r64.py --replay "$out/eq" --trace "$out/live/trace64.dll" --out "$out/shadow"
    if($LASTEXITCODE){throw 'R64 shadows'}
    & $py -B diagnose-control-r60.py --arms control60 iter64 --baseline "$out/isolate" --out "$out/ticks"
    if($LASTEXITCODE){throw 'diagnose'}
    & $py -B profile-allocation-r47.py --paths --zig $zig --baseline "$out/compare" --arm iter64 --out "$out/calls"
    if($LASTEXITCODE){throw 'R64 paths'}
    & $py -B sample-cpu-r45.py --paths --offsets --zig $zig --baseline "$out/isolate" --out "$out/pc-control60" --repeat 15
    if($LASTEXITCODE){throw 'R60 PC diagnostic'}
    & $py -B sample-cpu-r45.py --paths --offsets --zig $zig --baseline "$out/compare" --out "$out/pc-iter64" --repeat 15
    if($LASTEXITCODE){throw 'R64 PC diagnostic'}
    & $py -B summarize-r64.py --results $out --write "$out/r64-iter.json"
    if($LASTEXITCODE){throw 'audit'}
} finally {
    Pop-Location
}
