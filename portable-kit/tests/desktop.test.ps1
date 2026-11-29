$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$fixture=Join-Path $root ('.local\desktop-test-'+[Guid]::NewGuid().ToString('N'))
[void](New-Item -ItemType Directory -Path $fixture)
'{}'|Set-Content -Encoding UTF8 (Join-Path $fixture 'request.json')
. (Join-Path $root 'tools\desktop-worker.ps1') -RequestFile (Join-Path $fixture 'request.json') -FunctionsOnly
function Start-WindowWatch {$script:launchSequence+='Watch'}
function Set-LaunchWindowPreferences {$script:launchSequence+='Preferences'}
function Assert($Condition,[string]$Message){if(-not $Condition){throw $Message}}
$passed=0
# A single CIM instance must count as one, including its proxy parent/child group.
& {
 function Get-CimInstance { @(
  [pscustomobject]@{ProcessId=10;ParentProcessId=1;ExecutablePath='server.exe';CommandLine='dotnet Shittim-Server.dll'},
  [pscustomobject]@{ProcessId=20;ParentProcessId=1;ExecutablePath='proxy.exe';CommandLine='local:BlueArchive.exe route.py'},
  [pscustomobject]@{ProcessId=21;ParentProcessId=20;ExecutablePath='proxy.exe';CommandLine='local:BlueArchive.exe route.py'}) }
 function Get-NetTCPConnection {[pscustomobject]@{OwningProcess=10}}
 function Api($Route){if($Route -eq 'status'){@{gameVersion='1.96.480345'}}else{@{selectedAccountId=2}}}
 function Assert-LocalCaptureHealthy {param($ProxyProcessId,$LogFiles) Assert ($ProxyProcessId -eq 20) 'Wrong capture parent checked';@{healthy=$true}}
 $existing=@{dotnet='server.exe';mitmdump='proxy.exe';proxyScript='route.py'}
 Assert (@(Find-Existing 'proxy').Count -eq 1) 'Proxy child was counted twice'
 Check-Existing
};$passed++
& {
 $script:gamePath='E:\test game';$script:steamPath='steam.exe';$script:clientLog=Join-Path $fixture 'client.log'
 function Get-Process {}
 function Start-Process {param($FilePath,$ArgumentList,$WindowStyle) Assert ($ArgumentList -match '-screen-fullscreen 0 -screen-width 1280 -screen-height 720') 'Missing window mode';Assert ($WindowStyle -eq 'Hidden') 'Visible helper';$script:launched=$true;$script:launchSequence+='Steam'}
 $script:launchSequence=@();$script:launched=$false;Launch-Game;Assert $script:launched 'No Steam launch';Assert (($script:launchSequence -join ',') -eq 'Preferences,Steam,Watch') 'Window preferences/watch not applied on launch'
};$passed++
& {
 function Get-Process {[pscustomobject]@{Path='E:\test game\BlueArchive.exe'}}
 function Start-Process {throw 'Duplicate launch'}
 Launch-Game
};$passed++
& {
 function Get-Process {[pscustomobject]@{Path='E:\other\BlueArchive.exe'}}
 $rejected=$false;try{Launch-Game}catch{$rejected=$true};Assert $rejected 'Other game directory accepted'
};$passed++
& {
 $game=New-Object PSObject -Property @{Id=100;Path='E:\test game\BlueArchive.exe'}
 $game|Add-Member ScriptMethod CloseMainWindow {$script:closeSent=$true;return $true}
 function Get-Process {$game}
 function Get-CimInstance {}
 function Start-Sleep {}
 $script:closeSent=$false;$rejected=$false
 try{Wait-GameClosed}catch{$rejected=$true}
 Assert $script:closeSent 'No graceful close request';Assert $rejected 'Hung game allowed service stop'
};$passed++
& {
 function Get-Process {}
 function Get-CimInstance {}
 Wait-GameClosed
};$passed++
& {
 $existing=@{gameDirectory=$fixture;steamExe=(Join-Path $fixture 'steam.exe');clientLog=(Join-Path $fixture 'client.log')}
 ''|Set-Content (Join-Path $fixture 'BlueArchive.exe');''|Set-Content $existing.steamExe
 $request=@{gameDirectory='E:\wrong game'}
 $rejected=$false;try{Resolve-Game}catch{$rejected=$true};Assert $rejected 'Mismatched directory accepted'
};$passed++
Write-Output "Desktop lifecycle: $passed tests passed. No real processes started or stopped."
