function Ensure-DesktopRuntime {
 $command=Get-Command $request.Dotnet -CommandType Application -ErrorAction SilentlyContinue|Select-Object -First 1
 if($command){
  $versions=& $command.Source --list-runtimes
  if($LASTEXITCODE -eq 0 -and ($versions -match '^Microsoft.NETCore.App 10\.') -and ($versions -match '^Microsoft.AspNetCore.App 10\.')){$request.Dotnet=$command.Source;return}
 }
 $runtime=Join-Path $work 'runtime'
 Write-Output '未找到所需运行时，正在从微软下载 .NET 10 和 ASP.NET Core 10 到本套工具目录，不安装 SDK。'
 & (Join-Path $root 'tools\install-runtime.ps1') -Destination $runtime
 $request.Dotnet=Join-Path $runtime 'dotnet.exe'
}
function Read-FirstRunKey {
 $install=Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $work 'install.json')|ConvertFrom-Json
 $key=Join-Path $work 'private\exceldb-key.txt'
 $deadline=[DateTime]::UtcNow.AddMinutes(3)
 do{
  $savedPreference=$ErrorActionPreference
  try{
   $ErrorActionPreference='Continue'
   & $install.dotnet (Join-Path $work 'key-reader\read-client-key.dll') $key *> (Join-Path $work 'logs\first-run-key-reader.log')
   $ok=$LASTEXITCODE -eq 0
  }finally{$ErrorActionPreference=$savedPreference}
  if($ok -and (Test-Path -LiteralPath $key) -and (Get-Content -Raw -LiteralPath $key).Trim() -match '^[0-9a-fA-F]{64}$'){return}
  Write-Output '正在等待原版游戏初始化。若 Steam 或游戏要求确认，请完成确认；无需进入官方账号。'
  Start-Sleep -Seconds 5
 }while([DateTime]::UtcNow -lt $deadline)
 throw '原版初始化等待超时。请保持原版游戏在标题/账号页，再点启动继续；不会重复导入存档。'
}
function Import-FirstRunAccount { & (Join-Path $root 'tools\import-release-account.ps1') }
function Ensure-FirstRun {
 if($existing){return}
 $state=Get-DesktopSetupState $root
 if(-not(Test-Path -LiteralPath (Join-Path $root 'release-manifest.json'))){Assert-DesktopActionReady $root 'Start';return}
 $progress=Join-Path $work 'first-run.json'
 if($state.stage -ne 'Ready' -and -not(Test-Path -LiteralPath $progress)){
  @{defaultMaxAccount=$true}|ConvertTo-Json|Set-Content -Encoding UTF8 -LiteralPath $progress
 }
 if($state.stage -eq 'Prepare'){
  Ensure-DesktopRuntime
  Write-Output '首次初始化 1/4：准备本机服务文件。'
  Run-Setup 'Prepare';$state=Get-DesktopSetupState $root
 }
 if($state.stage -eq 'ReadKey'){
  Resolve-Game
  Write-Output '首次初始化 2/4：通过 Steam 启动原版，等待并读取本机数据。'
  Launch-Game
  Read-FirstRunKey;$state=Get-DesktopSetupState $root
 }
 if($state.stage -eq 'Configure'){
  Resolve-Game
  Write-Output '首次初始化 3/4：正常关闭原版，再配置本机证书和服务连接。'
  Wait-GameClosed
  Run-Setup 'Configure'
 }
 if(Test-Path -LiteralPath $progress){
  if(-not(Test-Path -LiteralPath (Join-Path $work 'account-imported.json'))){
   Write-Output '首次初始化 4/4：创建并导入默认满配账号。'
   Import-FirstRunAccount
  }
  @{complete=$true;defaultMaxAccount=$true}|ConvertTo-Json|Set-Content -Encoding UTF8 -LiteralPath $progress
 }
 Assert-DesktopActionReady $root 'Start'
}
