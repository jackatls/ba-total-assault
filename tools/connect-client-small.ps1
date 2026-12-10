[CmdletBinding()]
param([ValidateRange(640,960)][int]$Width=640,[ValidateRange(360,540)][int]$Height=360)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$install=Get-Content -Raw -Encoding UTF8 (Join-Path $root '.local\install.json')|ConvertFrom-Json
$controller=Join-Path $root 'portable-kit\tools\ba-control\control.cjs'
$previousGame=$env:BA_GAME_DIRECTORY;$previousVersion=$env:BA_ALLOW_EXPERIMENTAL_CLIENT
function Rpc([string[]]$RpcArgs){
 $output=& $install.node $controller @RpcArgs
 if($LASTEXITCODE -ne 0){throw 'Control command failed.'}
 $response=$output|ConvertFrom-Json
 if(-not $response.ok){throw ('Control command failed: '+$response.error.code)}
 return $response.result
}
try{
 $env:BA_GAME_DIRECTORY=$install.gameDirectory
 $env:BA_ALLOW_EXPERIMENTAL_CLIENT='1.96.485453'
 [void](Rpc @('start'))
 $before=Rpc @('state')
 [void](Rpc @('call','display',("[$Width,$Height]")))
 Start-Sleep -Milliseconds 300
 $window=& (Join-Path $PSScriptRoot 'restore-small-window.ps1') -GameProcessId $before.pid -Width $Width -Height $Height
 $graphics=Rpc @('call','syncdisplay',("[$Width,$Height]"))
 $after=Rpc @('state')
 if($after.screen.fullScreen -or $after.screen.width -ne $Width -or $after.screen.height -ne $Height){throw 'Unity render size does not match the physical client.'}
 if($graphics.device.DeviceWidth -ne $Width -or $graphics.device.DeviceHeight -ne $Height -or $graphics.device.NeedsTopBottomLetterBox){throw 'Native graphics cache or letterboxing does not match the small window.'}
 @{nativeWindow=($window|ConvertFrom-Json);unity=$after.screen;graphics=$graphics;runInBackground=$after.runInBackground}|ConvertTo-Json -Depth 5
}finally{
 $env:BA_GAME_DIRECTORY=$previousGame;$env:BA_ALLOW_EXPERIMENTAL_CLIENT=$previousVersion
}
