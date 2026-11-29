[CmdletBinding()]
param([string]$KitDirectory)
$ErrorActionPreference='Stop'
if(-not $KitDirectory){$KitDirectory=Split-Path $PSScriptRoot -Parent}
$KitDirectory=(Resolve-Path -LiteralPath $KitDirectory).Path
$work=Join-Path $KitDirectory '.local'
$out=Join-Path $work ('diagnostics\proxy-'+(Get-Date -Format 'yyyyMMdd-HHmmss'))
[void](New-Item -ItemType Directory -Path $out -Force)
. (Join-Path $PSScriptRoot 'proxy-health.ps1')
function Save-Data($Value,[string]$Name){[IO.File]::WriteAllText((Join-Path $out $Name),(ConvertTo-Json -InputObject $Value -Depth 8),[Text.UTF8Encoding]::new($false))}
$identity=[Security.Principal.WindowsIdentity]::GetCurrent()
$os=Get-CimInstance Win32_OperatingSystem
Save-Data @{timeUtc=[DateTime]::UtcNow.ToString('o');windowsVersion=$os.Version;build=$os.BuildNumber;architecture=$os.OSArchitecture;administrator=([Security.Principal.WindowsPrincipal]$identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator);proxySettingsChanged=$false;scope='local capture process, driver and related event diagnostics; no keys or account data'} 'system.json'
$processes=@(Get-CimInstance Win32_Process)
$relevant=@($processes|Where-Object {$_.Name -match '^(mitmdump|windows-redirector)\.exe$'}|Select-Object Name,ProcessId,ParentProcessId,ExecutablePath,CreationDate)
Save-Data $relevant 'processes.json'
$tracked=Join-Path $work 'proxy-process.json'
if(Test-Path -LiteralPath $tracked){
 $saved=Get-Content -Raw -Encoding UTF8 -LiteralPath $tracked|ConvertFrom-Json
 $logs=@((Join-Path $work 'logs\proxy.stdout.log'),(Join-Path $work 'logs\proxy.stderr.log'))
 Save-Data (Get-LocalCaptureHealth -ProxyProcessId $saved.id -Processes $processes -LogFiles $logs) 'health.json'
}
foreach($name in @('proxy.stdout.log','proxy.stderr.log','desktop-proxy.stdout.log','desktop-proxy.stderr.log')){
 $file=Join-Path $work ('logs\'+$name)
 if(Test-Path -LiteralPath $file){
  $text=(Get-Content -Encoding UTF8 -LiteralPath $file -Tail 1500) -join "`r`n"
  $text=$text -replace '(?i)(token|ticket|password|authorization|cookie|secret)(\s*[:=]\s*)\S+','$1$2[REDACTED]'
  $text=$text -replace '[A-Za-z0-9+/_=-]{90,}','[LONG_VALUE]'
  [IO.File]::WriteAllText((Join-Path $out $name),$text,[Text.UTF8Encoding]::new($false))
 }
}
try{Save-Data @(Get-CimInstance Win32_SystemDriver|Where-Object {$_.Name -match 'WinDivert' -or $_.PathName -match 'WinDivert'}|Select-Object Name,State,Status,StartMode,PathName) 'drivers.json'}catch{Save-Data @{error=$_.Exception.Message} 'drivers.json'}
$start=[DateTime]::Now.AddHours(-4)
foreach($log in @('Application','System','Microsoft-Windows-CodeIntegrity/Operational','Microsoft-Windows-Windows Defender/Operational')){
 try{
  $events=@(Get-WinEvent -FilterHashtable @{LogName=$log;StartTime=$start} -MaxEvents 300 -ErrorAction Stop|Where-Object {$_.Message -match '(?i)windivert|windows-redirector|mitmdump'}|Select-Object TimeCreated,Id,ProviderName,LevelDisplayName,Message)
  Save-Data @{log=$log;events=$events;note='Only up to 300 recent events are searched; no match is not proof of no driver issue.'} (($log -replace '[^a-zA-Z0-9-]','_')+'.json')
 }catch{Save-Data @{log=$log;unavailable=$_.Exception.Message} (($log -replace '[^a-zA-Z0-9-]','_')+'.json')}
}
foreach($exe in @((Join-Path $KitDirectory 'payload\mitmdump.exe'))){if(Test-Path -LiteralPath $exe){Save-Data @{file=$exe;sha256=(Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash} 'proxy-binary.json'}}
$zip=$out+'.zip'
Compress-Archive -LiteralPath $out -DestinationPath $zip
Write-Output ('诊断已保存：'+$zip)
Write-Output '只读取相关进程、驱动和错误日志；未修改 VPN、全局代理、证书或账号。'
