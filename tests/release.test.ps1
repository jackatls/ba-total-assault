[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Zip,[Parameter(Mandatory=$true)][string]$DotnetRoot,[Parameter(Mandatory=$true)][string]$OriginalMetadata)
$ErrorActionPreference='Stop'
$kitRoot=Split-Path $PSScriptRoot -Parent
$fixture=Join-Path $kitRoot ('.local\release-tests\'+[Guid]::NewGuid().ToString('N'))
[void](New-Item -ItemType Directory -Force -Path $fixture)
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive=[IO.Compression.ZipFile]::OpenRead($Zip)
try{
 $bad=@($archive.Entries|Where-Object {$_.FullName -match '(?i)(^|/)(\.local|\.git|node_modules|sdk)/|\.(pem|p12|pfx|key|sqlite3|db|log)$|/(node|git|dotnet)\.exe$'})
 if($bad.Count){throw 'Local state, private files or unnecessary dependency found in ZIP.'}
}finally{$archive.Dispose()}
[IO.Compression.ZipFile]::ExtractToDirectory($Zip,$fixture)
$release=(Get-ChildItem -LiteralPath $fixture -Directory|Select-Object -First 1).FullName
$freshUi=& powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -File (Join-Path $release 'desktop.ps1') -SmokeTest
if($LASTEXITCODE -ne 0){throw 'Fresh GUI construction failed.'}
$fresh=$freshUi|ConvertFrom-Json
if($fresh.setupStage -ne 'Prepare'){throw 'Unconfigured release did not identify its first-run state.'}
$runtime=Join-Path $fixture 'runtime-only'
[void](New-Item -ItemType Directory -Path $runtime)
Copy-Item -LiteralPath (Join-Path $DotnetRoot 'dotnet.exe') -Destination $runtime
foreach($folder in @('host','shared')){Copy-Item -LiteralPath (Join-Path $DotnetRoot $folder) -Destination $runtime -Recurse}
$dotnet=Join-Path $runtime 'dotnet.exe'
$sdks=@(& $dotnet --list-sdks)
if($LASTEXITCODE -ne 0 -or $sdks.Count){throw 'Test host unexpectedly contains an SDK.'}
$game=Join-Path $fixture 'Game path with spaces'
[void](New-Item -ItemType Directory -Path $game)
''|Set-Content -LiteralPath (Join-Path $game 'BlueArchive.exe')
$metadata=Join-Path $game 'BlueArchive_Data\il2cpp_data\Metadata\global-metadata.dat'
[void](New-Item -ItemType Directory -Force -Path (Split-Path $metadata -Parent))
Copy-Item -LiteralPath $OriginalMetadata -Destination $metadata
foreach($relative in @('Preload/TableBundles/ExcelDB.db','Preload/TableBundles/Excel.zip','GameData/TableBundles/HexaMap.zip','GameData/TableBundles/TableBoardMapData.zip')){
 $path=Join-Path $game ('BlueArchive_Data\StreamingAssets\PUB\Resource\'+$relative)
 [void](New-Item -ItemType Directory -Force -Path (Split-Path $path -Parent))
 [IO.File]::WriteAllBytes($path,(New-Object byte[] 1024))
}
# Synthetic resources test preparation and file layout, not real game/table loading.
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $release 'setup.ps1') -Phase Prepare -GameDirectory $game -Dotnet $dotnet
if($LASTEXITCODE -ne 0){throw 'Fresh release preparation failed with runtime-only host.'}
& powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -File (Join-Path $release 'desktop.ps1') -SmokeTest
if($LASTEXITCODE -ne 0){throw 'Released GUI construction failed.'}
$helper=Join-Path $release 'payload\kit-config\kit-config.dll'
foreach($mode in @('--plan','--apply','--check','--restore')){
 & $dotnet $helper gateway $release $mode
 if($LASTEXITCODE -ne 0){throw "Released helper failed: $mode"}
}
if((Get-FileHash -LiteralPath $metadata).Hash -ne (Get-FileHash -LiteralPath $OriginalMetadata).Hash){throw 'Restore did not reproduce original metadata.'}
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $release 'setup.ps1') -Phase Prepare -GameDirectory $game -Dotnet $dotnet
if($LASTEXITCODE -ne 0){throw 'Repeated release preparation failed.'}
& (Join-Path $release 'payload\mitmdump.exe') --version
if($LASTEXITCODE -ne 0){throw 'Bundled mitmdump did not execute.'}
@{passed=$true;runtimeWithoutSdk=$true;gitRequired=$false;nodeRequired=$false;freshAndRepeatedPrepare=$true;guiConstruction=$true;metadataRoundTrip=$true;mitmdumpExecutes=$true;actualGameStarted=$false;secondPhysicalPc=$false;zipSha256=(Get-FileHash -LiteralPath $Zip).Hash.ToLowerInvariant()}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $kitRoot '.local\release-test-result.json') -Encoding UTF8
Get-Content -LiteralPath (Join-Path $kitRoot '.local\release-test-result.json')
