[CmdletBinding()]
param([ValidateSet('Apply','Restore','Check')][string]$Action='Check')
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$work=Join-Path $root '.local'
$install=Get-Content -Raw -Encoding UTF8 (Join-Path $work 'install.json')|ConvertFrom-Json
$target=Join-Path $install.gameDirectory 'BlueArchive_Data\Plugins\x86_64\grap64.dll'
$assembly=Join-Path $install.gameDirectory 'GameAssembly.dll'
$upstream=Join-Path $work 'source\Scripts\grap64.dll'
$backup=Join-Path $work 'private\client-485453\original-grap64.dll'
$originalSha='83906b091321c89f5027a3a7f9934e4ee6deecbb3b72e64124baf0cb8bf31dbd'
$localSha='0b0191a897c1a7f204839ffb82863e37c2ea6dc99f6369e0195762bb3ec2f860'
function Digest([string]$file){(Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()}
if((Digest $assembly) -ne '395e5205bedf8e69dd857697180b899f9b247463c7d34bf0e1bbaa2c7bdc7708'){throw 'Exact 485453 GameAssembly required.'}
if((Digest $upstream) -ne $localSha){throw 'Pinned upstream local adapter differs.'}
$current=Digest $target
if($current -notin @($originalSha,$localSha)){throw 'Unsupported client DLL; no file changed.'}
if($Action -eq 'Check'){@{gameVersion='1.96.485453';mode=if($current -eq $localSha){'upstream-private-adapter'}else{'original'};sha256=$current;backupPresent=(Test-Path -LiteralPath $backup)}|ConvertTo-Json;return}
if(Get-Process BlueArchive -ErrorAction SilentlyContinue){throw 'Close this game before changing its local adapter.'}
if(Test-Path -LiteralPath $backup){if((Digest $backup) -ne $originalSha){throw 'Original backup hash differs.'}}
if($Action -eq 'Apply'){
 if(-not(Test-Path -LiteralPath $backup)){
  if($current -ne $originalSha){throw 'Cannot create a missing original backup from an adapted client.'}
  [void](New-Item -ItemType Directory -Force -Path (Split-Path $backup -Parent))
  Copy-Item -LiteralPath $target -Destination $backup
 }
 Copy-Item -LiteralPath $upstream -Destination $target -Force
 if((Digest $target) -ne $localSha){throw 'Private adapter write verification failed.'}
}else{
 if(-not(Test-Path -LiteralPath $backup)){throw 'Original backup is required.'}
 Copy-Item -LiteralPath $backup -Destination $target -Force
 if((Digest $target) -ne $originalSha){throw 'Original DLL restoration verification failed.'}
}
@{at=(Get-Date).ToUniversalTime().ToString('o');action=$Action;gameVersion='1.96.485453';target=$target;backup=$backup;originalSha256=$originalSha;adapterSha256=$localSha;actualSha256=(Digest $target);source='Pinned upstream Shittim-Server Scripts/grap64.dll';battleVerified=$false}|ConvertTo-Json|Set-Content -Encoding UTF8 (Join-Path $work 'private\client-485453\adapter-state.json')
Write-Output ('Verified private-client adapter action: '+$Action)
