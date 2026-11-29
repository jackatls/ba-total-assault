function Get-DesktopSetupState([string]$Directory) {
 $local=Join-Path $Directory '.local'
 if(Test-Path -LiteralPath (Join-Path $local 'desktop-redirect.json')){return [pscustomobject]@{stage='Ready';message='已接入原部署和存档，请保留原部署目录。';action='Start'}}
 if(Test-Path -LiteralPath (Join-Path $local 'desktop-existing.json')){return [pscustomobject]@{stage='Ready';message='已接入本机可用配置，可以一键启动。';action='Start'}}
 if(-not(Test-Path -LiteralPath (Join-Path $local 'install.json')) -or -not(Test-Path -LiteralPath (Join-Path $local 'prepared.json'))){return [pscustomobject]@{stage='Prepare';message='首次使用：选择 BA 目录和 .NET 路径，然后点击「1. 准备文件」。';action='Prepare'}}
 if(-not(Test-Path -LiteralPath (Join-Path $local 'private\exceldb-key.txt'))){return [pscustomobject]@{stage='ReadKey';message='下一步：从 Steam 启动原版至标题/账号页，再点击「2. 读取本机数据」。';action='ReadKey'}}
 foreach($name in @('private\gateway-key-state.json','private\certificate.json')){
  if(-not(Test-Path -LiteralPath (Join-Path $local $name))){return [pscustomobject]@{stage='Configure';message='下一步：正常退出游戏，再点击「3. 完成配置」。';action='Configure'}}
 }
 return [pscustomobject]@{stage='Ready';message='首次配置已完成，可以一键启动；运行时还会检查证书、服务和账号。';action='Start'}
}
function Test-DesktopCanStop([string]$Directory) {
 $local=Join-Path $Directory '.local'
 return ((Test-Path -LiteralPath (Join-Path $local 'desktop-existing.json')) -or (Test-Path -LiteralPath (Join-Path $local 'install.json')) -or (Test-Path -LiteralPath (Join-Path $local 'desktop-redirect.json')))
}
function Assert-DesktopActionReady([string]$Directory,[string]$Action) {
 $state=Get-DesktopSetupState $Directory
 if($Action -in @('Start','ImportAccount') -and $state.stage -ne 'Ready'){throw $state.message}
 if($Action -in @('ReadKey','Configure') -and $state.stage -eq 'Prepare'){throw $state.message}
 if($Action -eq 'Configure' -and $state.stage -eq 'ReadKey'){throw $state.message}
}
