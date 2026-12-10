[CmdletBinding()]
param([string]$SteamExe,[ValidateRange(640,3840)][int]$Width=960,[ValidateRange(360,2160)][int]$Height=540,[switch]$Plan,[switch]$KeepMinimizedUntilReady)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
$work=Join-Path $root '.local'
$install=Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $work 'install.json') | ConvertFrom-Json
if(-not $SteamExe) {
    $steamSettings=Get-ItemProperty 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue
    $SteamExe=$steamSettings.SteamExe
    if(-not $SteamExe -and $steamSettings.SteamPath) {$SteamExe=Join-Path $steamSettings.SteamPath 'steam.exe'}
}
if(-not $SteamExe -or -not (Test-Path -LiteralPath $SteamExe)) {throw 'Steam executable not found. Supply -SteamExe with your steam.exe path.'}
$SteamExe=(Resolve-Path -LiteralPath $SteamExe).Path
$log=Join-Path $work 'logs\client-current.log'
if($log.Contains('"')) {throw 'Invalid path'}
$arguments='-applaunch 3557620 -screen-fullscreen 0 -screen-width '+$Width+' -screen-height '+$Height+' -logFile "'+$log+'"'
if($Plan) {
    @{steam=$SteamExe;arguments=$arguments;game=$install.gameDirectory;log=$log;startsGame=$false} | ConvertTo-Json
    return
}
if(Get-Process BlueArchive -ErrorAction SilentlyContinue) {throw 'Blue Archive is already running. Close it normally first.'}
& (Join-Path $root 'setup.ps1') -Phase Check
& (Join-Path $root 'tools\game-window.ps1') -GameDirectory $install.gameDirectory -Width $Width -Height $Height -PreferencesOnly -BackupFile (Join-Path $work 'private\display-preferences-before.json')
[void](New-Item -ItemType Directory -Force -Path (Split-Path $log -Parent))
# This command is explicitly invoked by the user to open the game. Background
# diagnostics never call it automatically or activate an existing game window.
Start-Process -FilePath $SteamExe -ArgumentList $arguments -WindowStyle Hidden
$watch=Join-Path $root 'tools\game-window.ps1'
$watchArgs=@('-NoProfile','-ExecutionPolicy','Bypass','-File',('"'+$watch+'"'),'-GameDirectory',('"'+$install.gameDirectory+'"'),'-Width',$Width,'-Height',$Height)
if($KeepMinimizedUntilReady){$watchArgs+='-MinimizeOnArrival'}
Start-Process powershell.exe -ArgumentList $watchArgs -WindowStyle Hidden -RedirectStandardOutput (Join-Path $work 'logs\window-watch.stdout.log') -RedirectStandardError (Join-Path $work 'logs\window-watch.stderr.log')
Write-Output "Steam launch requested. Client diagnostic log: $log"
