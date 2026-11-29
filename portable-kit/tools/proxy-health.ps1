# Process health is not proof that a game request was routed. Keep both distinct.
function Get-LocalCaptureHealth {
 param([Parameter(Mandatory=$true)][int]$ProxyProcessId,[object[]]$Processes,[string[]]$LogFiles=@())
 if(-not $PSBoundParameters.ContainsKey('Processes')){$Processes=@(Get-CimInstance Win32_Process -ErrorAction Stop)}
 $parent=@($Processes|Where-Object {$_.ProcessId -eq $ProxyProcessId})
 if($parent.Count -ne 1){return [pscustomobject]@{healthy=$false;reason='PROXY_PROCESS_MISSING';redirectorIds=@();gameTrafficVerified=$false}}
 $ids=New-Object 'Collections.Generic.HashSet[int]';[void]$ids.Add($ProxyProcessId)
 do{$added=$false;foreach($p in $Processes){if($ids.Contains([int]$p.ParentProcessId) -and $ids.Add([int]$p.ProcessId)){$added=$true}}}while($added)
 $redirectors=@($Processes|Where-Object {$ids.Contains([int]$_.ProcessId) -and $_.Name -eq 'windows-redirector.exe'})
 $failure=$null
 foreach($file in $LogFiles){
  if(-not(Test-Path -LiteralPath $file)){continue}
  # Old logs from before this process started must not condemn a new process.
  if($parent[0].CreationDate -and (Get-Item -LiteralPath $file).LastWriteTimeUtc -lt ([datetime]$parent[0].CreationDate).ToUniversalTime()){continue}
  $lines=Get-Content -LiteralPath $file -Encoding UTF8 -Tail 500
  if($lines -match 'redirect daemon exited prematurely|failed to propagate interception config update'){$failure='REDIRECTOR_FAILED';break}
 }
 $reason=if($failure){$failure}elseif($redirectors.Count -ne 1){'REDIRECTOR_NOT_RUNNING'}else{'REDIRECTOR_ALIVE'}
 [pscustomobject]@{healthy=($reason -eq 'REDIRECTOR_ALIVE');reason=$reason;proxyProcessId=$ProxyProcessId;redirectorIds=@($redirectors.ProcessId);gameTrafficVerified=$false}
}
function Assert-LocalCaptureHealthy {
 param([Parameter(Mandatory=$true)][int]$ProxyProcessId,[string[]]$LogFiles=@(),[int]$StableSeconds=0,[int]$TimeoutSeconds=20)
 $deadline=[DateTime]::UtcNow.AddSeconds($TimeoutSeconds);$since=$null
 do{
  $state=Get-LocalCaptureHealth -ProxyProcessId $ProxyProcessId -LogFiles $LogFiles
  if($state.healthy){
   if($null -eq $since){$since=[DateTime]::UtcNow}
   if(([DateTime]::UtcNow-$since).TotalSeconds -ge $StableSeconds){return $state}
  }else{
   $since=$null
   if($state.reason -in @('REDIRECTOR_FAILED','PROXY_PROCESS_MISSING') -or $StableSeconds -eq 0){break}
  }
  Start-Sleep -Milliseconds 500
 }while([DateTime]::UtcNow -lt $deadline)
 throw ('LOCAL_CAPTURE_UNHEALTHY: 游戏流量接管未就绪（'+$state.reason+'）。已阻止继续启动私服客户端。请关闭游戏后使用一键关闭，再启动；仍失败请运行 Collect-Proxy-Diagnostics.cmd。mitmdump 主进程存活不代表接管正常。')
}
