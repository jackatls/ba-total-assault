[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$RequestFile,[switch]$FunctionsOnly)
$ErrorActionPreference='Stop'
[Console]::OutputEncoding=New-Object Text.UTF8Encoding($false)
$root=Split-Path $PSScriptRoot -Parent
. (Join-Path $PSScriptRoot 'desktop-state.ps1')
. (Join-Path $PSScriptRoot 'first-run.ps1')
. (Join-Path $PSScriptRoot 'install-registry.ps1')
. (Join-Path $PSScriptRoot 'proxy-health.ps1')
$work=Join-Path $root '.local'
$request=Get-Content -Raw -Encoding UTF8 -LiteralPath $RequestFile | ConvertFrom-Json
$profileFile=Join-Path $work 'desktop-existing.json'
$existing=$null
if(Test-Path -LiteralPath $profileFile){$existing=Get-Content -Raw -Encoding UTF8 -LiteralPath $profileFile | ConvertFrom-Json}
function Use-RegisteredInstallation {
 if($existing){return}
 $redirect=Join-Path $work 'desktop-redirect.json'
 $known=$null
 if(Test-Path -LiteralPath $redirect){
  $saved=Get-Content -Raw -Encoding UTF8 -LiteralPath $redirect|ConvertFrom-Json
  $known=Get-VerifiedInstallation $saved.kitDirectory $request.gameDirectory
  if(-not $known){throw '原部署目录或游戏文件已变化，无法接入原存档。请保留旧目录并检查配置。'}
 }elseif((Get-DesktopSetupState $root).stage -ne 'Ready'){$known=Find-RegisteredInstallation $request.gameDirectory}
 if($known -and $known.kitDirectory -ne $root){
  $known|ConvertTo-Json|Set-Content -Encoding UTF8 -LiteralPath $redirect
  $script:root=$known.kitDirectory;$script:work=Join-Path $script:root '.local'
  $profile=Join-Path $script:work 'desktop-existing.json'
  $script:existing=if(Test-Path -LiteralPath $profile){Get-Content -Raw -Encoding UTF8 -LiteralPath $profile|ConvertFrom-Json}else{$null}
  Write-Output ('已接入匹配的原部署和存档：'+$known.kitDirectory+'。请保留该目录。')
 }
}
function Api([string]$Route){
 $req=[Net.HttpWebRequest]::Create('http://127.0.0.1:5000/api/admin/'+$Route);$req.Proxy=$null;$req.Timeout=2500
 $res=$req.GetResponse();try{$reader=New-Object IO.StreamReader($res.GetResponseStream());try{return ($reader.ReadToEnd()|ConvertFrom-Json)}finally{$reader.Dispose()}}finally{$res.Dispose()}
}
function Run-Setup([string]$Phase){
 $args=@{Phase=$Phase}
 if($Phase -eq 'Prepare'){
  $args.GameDirectory=$request.gameDirectory
  foreach($name in @('Git','Dotnet','Node','Mitmdump')){if($request.$name){$args[$name]=$request.$name}}
 }
 & (Join-Path $root 'setup.ps1') @args
}
function Find-Existing([string]$Kind){
 $processes=Get-CimInstance Win32_Process
 if($Kind -eq 'server'){
  $ids=@(Get-NetTCPConnection -State Listen -LocalPort 5000,5100 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique)
  return @($processes | Where-Object {$_.ProcessId -in $ids -and $_.ExecutablePath -eq $existing.dotnet -and $_.CommandLine -match 'Shittim-Server.dll'})
 }
 $matching=@($processes | Where-Object {$_.ExecutablePath -eq $existing.mitmdump -and $_.CommandLine -and $_.CommandLine.Contains($existing.proxyScript) -and $_.CommandLine.Contains('local:BlueArchive.exe')})
 return @($matching | Where-Object {$_.ParentProcessId -notin $matching.ProcessId})
}
function Check-Existing {
 if(@(Find-Existing 'server').Count -ne 1 -or @(Find-Existing 'proxy').Count -ne 1){throw '本地服务或代理尚未启动。'}
 $proxyProcess=@(Find-Existing 'proxy')[0]
 $null=Assert-LocalCaptureHealthy -ProxyProcessId $proxyProcess.ProcessId -LogFiles @((Join-Path $work 'logs\desktop-proxy.stdout.log'),(Join-Path $work 'logs\desktop-proxy.stderr.log'))
 $s=Api 'status'; if($s.gameVersion -ne '1.96.480345'){throw '服务端版本不匹配。'}
 $selected=Api 'account/selected';if(-not $selected.selectedAccountId){throw '没有选中的本地账号。'}
 Write-Output ('本地服务正常，账号 ID：'+$selected.selectedAccountId)
}
function Wait-GameClosed {
 $games=@(Get-Process BlueArchive -ErrorAction SilentlyContinue)
 foreach($game in $games){if($game.Path -ne (Join-Path $script:gamePath 'BlueArchive.exe')){throw '另一目录的 BA 正在运行，请先手动退出；本控制台不会关闭它。'}}
 $gameIds=@($games.Id)
 $securityIds=@(Get-CimInstance Win32_Process | Where-Object {$_.Name -like 'grap*' -and $_.ParentProcessId -in $gameIds} | Select-Object -ExpandProperty ProcessId)
 foreach($game in $games){[void]$game.CloseMainWindow()}
 for($i=0;$i -lt 45;$i++){
  if(-not(Get-Process BlueArchive -ErrorAction SilentlyContinue)){break}
  if($i%10 -eq 0){Write-Output '正在等待游戏正常退出；若游戏显示确认框，请在游戏中确认。'}
  Start-Sleep -Seconds 1
 }
 if(Get-Process BlueArchive -ErrorAction SilentlyContinue){throw '游戏尚未正常退出，本地服务保持运行。请先回到大厅并关闭游戏，再点一键关闭。'}
 for($i=0;$i -lt 15;$i++){
  $left=@($securityIds | Where-Object {Get-Process -Id $_ -ErrorAction SilentlyContinue})
  if(-not $left.Count){return}
  Start-Sleep -Seconds 1
 }
 throw '游戏已关闭，相关组件仍在退出。本地服务保持运行，请稍后再试。'
}
function Start-Existing {
 $servers=@(Find-Existing 'server');$proxies=@(Find-Existing 'proxy')
 if($servers.Count -gt 1 -or $proxies.Count -gt 1){throw '发现多个本地服务实例，请先检查。'}
 if(-not $servers.Count){
  if(Get-NetTCPConnection -State Listen -LocalPort 5000,5100 -ErrorAction SilentlyContinue){throw '5000/5100 端口被其他程序占用。'}
  Start-Process -FilePath 'powershell.exe' -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"'+$existing.serverScript+'"')) -WindowStyle Hidden -RedirectStandardOutput (Join-Path $work 'logs\desktop-server.stdout.log') -RedirectStandardError (Join-Path $work 'logs\desktop-server.stderr.log') | Out-Null
 }
 for($i=0;$i -lt 120;$i++){try{$null=Api 'status';break}catch{if($i -eq 119){throw '服务端未能就绪，请查看日志。'};Start-Sleep -Seconds 1}}
 if(-not $proxies.Count){
  $args='--mode local:BlueArchive.exe --no-http2 -s "'+$existing.proxyScript+'" --set termlog_verbosity=warn --set flow_detail=0'
  $previousBacktrace=$env:RUST_BACKTRACE
  try{$env:RUST_BACKTRACE='1';Start-Process -FilePath $existing.mitmdump -ArgumentList $args -WindowStyle Hidden -RedirectStandardOutput (Join-Path $work 'logs\desktop-proxy.stdout.log') -RedirectStandardError (Join-Path $work 'logs\desktop-proxy.stderr.log') | Out-Null}finally{$env:RUST_BACKTRACE=$previousBacktrace}
 }
 $proxyProcess=@(Find-Existing 'proxy')|Select-Object -First 1
 if(-not $proxyProcess){throw 'LOCAL_CAPTURE_UNHEALTHY: 本地代理未能启动，请检查代理日志。'}
 $null=Assert-LocalCaptureHealthy -ProxyProcessId $proxyProcess.ProcessId -LogFiles @((Join-Path $work 'logs\desktop-proxy.stdout.log'),(Join-Path $work 'logs\desktop-proxy.stderr.log')) -StableSeconds 5
 Check-Existing
}
function Resolve-Game {
 if($existing){
  $game=$existing.gameDirectory;$steam=$existing.steamExe;$log=$existing.clientLog
 }else{
  $install=Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $work 'install.json')|ConvertFrom-Json
  $game=$install.gameDirectory;$steam=$request.steamExe;$log=Join-Path $work 'logs\client-current.log'
  if(-not $steam){$steam=(Get-ItemProperty 'HKCU:\Software\Valve\Steam').SteamExe}
 }
 if(-not(Test-Path -LiteralPath (Join-Path $game 'BlueArchive.exe'))){throw 'BA 目录中没有 BlueArchive.exe。'}
 if($request.gameDirectory -and [IO.Path]::GetFullPath($request.gameDirectory).TrimEnd('\') -ne [IO.Path]::GetFullPath($game).TrimEnd('\')){throw 'BA 目录与已配置的实例不同。请使用新的部署目录完成首次配置。'}
 if(-not(Test-Path -LiteralPath $steam)){throw '找不到 Steam，请在首次配置中选择 steam.exe。'}
 $script:gamePath=$game;$script:steamPath=$steam;$script:clientLog=$log
}
function Launch-Game {
 $running=@(Get-Process BlueArchive -ErrorAction SilentlyContinue)
 if($running.Count){
  foreach($p in $running){if($p.Path -ne (Join-Path $script:gamePath 'BlueArchive.exe')){throw '另一目录的 BA 正在运行，请先退出。'}}
  Start-WindowWatch
  Write-Output '游戏已经运行，未重复启动。';return
 }
 $steam=$script:steamPath;$log=$script:clientLog
 Set-LaunchWindowPreferences
 if(Test-Path -LiteralPath $log){Copy-Item -LiteralPath $log -Destination ($log+'.previous') -Force}
 $args='-applaunch 3557620 -screen-fullscreen 0 -screen-width 1280 -screen-height 720 -logFile "'+$log+'"'
 Start-Process -FilePath $steam -ArgumentList $args -WindowStyle Hidden | Out-Null
 Start-WindowWatch
 Write-Output '已通过 Steam 请求窗口化启动（1280×720）。'
}
function Start-WindowWatch {
 $helper=Join-Path $PSScriptRoot 'game-window.ps1'
 $id=[Guid]::NewGuid().ToString('N')
 Start-Process powershell.exe -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"'+$helper+'"'),'-GameDirectory',('"'+$script:gamePath+'"')) -WindowStyle Hidden -RedirectStandardOutput (Join-Path $work ('logs\window-'+$id+'.stdout.log')) -RedirectStandardError (Join-Path $work ('logs\window-'+$id+'.stderr.log'))|Out-Null
}
function Set-LaunchWindowPreferences {
 & (Join-Path $PSScriptRoot 'game-window.ps1') -GameDirectory $script:gamePath -PreferencesOnly -BackupFile (Join-Path $work 'private\display-preferences-before.json')
}
if($FunctionsOnly){return}
$mutex=New-Object Threading.Mutex($false,'Local\BA-Local-Desktop-Operation')
$locked=$false
try {
 try{$locked=$mutex.WaitOne(0)}catch [Threading.AbandonedMutexException]{$locked=$true}
 if(-not $locked){throw '另一项控制台操作正在执行，请等待完成。'}
 [void](New-Item -ItemType Directory -Force -Path (Join-Path $work 'logs'))
 if($request.action -in @('Start','Stop','Check')){Use-RegisteredInstallation}
 if($request.action -ne 'Start'){Assert-DesktopActionReady $root $request.action}
 switch($request.action){
  'Start'{
   Ensure-FirstRun
   Resolve-Game
   if($existing){Start-Existing}else{
    try{Run-Setup 'Check'}catch{if($_.Exception.Message -like 'LOCAL_CAPTURE_UNHEALTHY:*'){throw};Run-Setup 'Start'}
   }
   if($existing){Check-Existing}else{Run-Setup 'Check'}
   Launch-Game
   try{Register-DesktopInstallation $root $script:gamePath}catch{Write-Output '游戏已请求启动，但未能保存本机安装位置；下次请继续使用本目录。'}
  }
  'Stop'{
   if(-not $existing -and -not(Test-Path -LiteralPath (Join-Path $work 'install.json'))){Write-Output '此目录尚未配置，也没有由它启动的服务，无需关闭。';break}
   Resolve-Game
   Wait-GameClosed
   if($existing){foreach($kind in @('proxy','server')){foreach($p in (Find-Existing $kind)){& "$env:SystemRoot\System32\taskkill.exe" /PID $p.ProcessId /T /F | Out-Null;if($LASTEXITCODE -ne 0){throw '停止本地服务失败。'}}};Write-Output '游戏、本地服务和代理已关闭。'}else{Run-Setup 'Stop'}
  }
  'Check'{$state=Get-DesktopSetupState $root;if($state.stage -ne 'Ready'){Write-Output $state.message;break};if($existing){Check-Existing}else{Run-Setup 'Check'};Write-Output ('游戏运行：'+[bool](Get-Process BlueArchive -ErrorAction SilentlyContinue))}
  'Prepare'{if($existing){throw '本机已有可用配置，无需重复首次准备。'};Run-Setup 'Prepare'}
  'ReadKey'{if($existing){throw '本机数据已配置，无需重复读取。'};Run-Setup 'ReadKey'}
  'Configure'{if($existing){throw '本机已有可用配置，无需重复配置。'};Run-Setup 'Configure'}
  'ImportAccount'{if($existing){throw '当前已接入原有账号，不自动覆盖；新电脑分发版才提供此入口。'};& (Join-Path $root 'tools\import-release-account.ps1')}
  default{throw '未知操作。'}
 }
 exit 0
}catch{Write-Output ('操作未完成：'+$_.Exception.Message);exit 1}finally{if($locked){$mutex.ReleaseMutex()};$mutex.Dispose()}
