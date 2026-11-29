[CmdletBinding()]
param([string]$SteamExe,[switch]$Plan)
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
$arguments='-applaunch 3557620 -logFile "'+$log+'"'
if($Plan) {
    @{steam=$SteamExe;arguments=$arguments;game=$install.gameDirectory;log=$log;startsGame=$false} | ConvertTo-Json
    return
}
if(Get-Process BlueArchive -ErrorAction SilentlyContinue) {throw 'Blue Archive is already running. Close it normally first.'}
& (Join-Path $root 'setup.ps1') -Phase Check
[void](New-Item -ItemType Directory -Force -Path (Split-Path $log -Parent))
# This command is explicitly invoked by the user to open the game. Background
# diagnostics never call it automatically or activate an existing game window.
Start-Process -FilePath $SteamExe -ArgumentList $arguments -WindowStyle Hidden
Write-Output "Steam launch requested. Client diagnostic log: $log"
