$ErrorActionPreference='Stop'
$kit=Split-Path $PSScriptRoot -Parent
. (Join-Path $kit 'tools\desktop-state.ps1')
. (Join-Path $kit 'tools\first-run.ps1')
function New-Fixture {
 $path=Join-Path $kit ('.local\auto-test-'+[Guid]::NewGuid().ToString('N'))
 [void](New-Item -ItemType Directory -Force -Path (Join-Path $path '.local\private'))
 '{}'|Set-Content (Join-Path $path 'release-manifest.json')
 return $path
}
function Put([string]$Name){'{}'|Set-Content (Join-Path $work $Name)}
function Ensure-DesktopRuntime {$script:events+='Runtime'}
function Resolve-Game {$script:events+='Resolve'}
function Launch-Game {$script:events+='LaunchOriginal'}
function Wait-GameClosed {$script:events+='CloseOriginal'}
function Read-FirstRunKey {$script:events+='ReadKey';Put 'private\exceldb-key.txt'}
function Run-Setup($Phase){
 $script:events+=$Phase
 if($Phase -eq 'Prepare'){Put 'install.json';Put 'prepared.json'}
 if($Phase -eq 'Configure'){Put 'private\gateway-key-state.json';Put 'private\certificate.json'}
}
function Import-FirstRunAccount {$script:events+='ImportMax';Put 'account-imported.json'}
function Assert($condition,$message){if(-not $condition){throw $message}}
$existing=$null;$root=New-Fixture;$work=Join-Path $root '.local';$script:events=@()
$null=Ensure-FirstRun
Assert (($script:events -join ',') -eq 'Runtime,Prepare,Resolve,LaunchOriginal,ReadKey,Resolve,CloseOriginal,Configure,ImportMax') 'Fresh sequence differs'
Assert ((Get-DesktopSetupState $root).stage -eq 'Ready') 'Fresh setup not ready'
$script:events=@();$null=Ensure-FirstRun
Assert ($script:events.Count -eq 0) 'Restart imported or reconfigured account again'
& {
 $root=New-Fixture;$work=Join-Path $root '.local';Put 'install.json';Put 'prepared.json';Put 'private\exceldb-key.txt'
 $script:events=@();$null=Ensure-FirstRun
 Assert (($script:events -join ',') -eq 'Resolve,CloseOriginal,Configure,ImportMax') 'Resume did not continue at Configure'
}
& {
 $root=New-Fixture;$work=Join-Path $root '.local'
 foreach($name in @('install.json','prepared.json','private\exceldb-key.txt','private\gateway-key-state.json','private\certificate.json')){Put $name}
 $script:events=@();$null=Ensure-FirstRun
 Assert ($script:events.Count -eq 0) 'Already configured account overwritten without first-run state'
}
& {
 $existing=@{gameDirectory='existing'};$script:events=@();$null=Ensure-FirstRun
 Assert ($script:events.Count -eq 0) 'Adopted instance modified'
}
& {
 $root=New-Fixture;$work=Join-Path $root '.local';$script:events=@()
 function Read-FirstRunKey {throw 'Test initialization timeout'}
 $failed=$false;try{$null=Ensure-FirstRun}catch{$failed=$true}
 Assert $failed 'Timeout not surfaced'
 Assert ('Configure' -notin $script:events -and 'ImportMax' -notin $script:events) 'Continued after missing key'
 Assert ((Get-DesktopSetupState $root).stage -eq 'ReadKey') 'Failure not resumable'
}
Write-Output 'Automatic first-run: 6 scenarios passed. No real game, certificate, network or database operations.'
