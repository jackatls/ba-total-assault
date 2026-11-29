$ErrorActionPreference='Stop'
. (Join-Path $PSScriptRoot '..\tools\proxy-health.ps1')
function Assert($Condition,[string]$Message){if(-not $Condition){throw $Message}}
$fixture=Join-Path $PSScriptRoot ('..\.local\proxy-health-test-'+[Guid]::NewGuid().ToString('N'))
[void](New-Item -ItemType Directory -Path $fixture)
$parent=[pscustomobject]@{ProcessId=100;ParentProcessId=1;Name='mitmdump.exe';CreationDate=[DateTime]::UtcNow.AddMinutes(-1)}
$child=[pscustomobject]@{ProcessId=101;ParentProcessId=100;Name='mitmdump.exe'}
$redirector=[pscustomobject]@{ProcessId=102;ParentProcessId=101;Name='windows-redirector.exe'}
$unrelated=[pscustomobject]@{ProcessId=200;ParentProcessId=199;Name='windows-redirector.exe'}
$passed=0
$result=Get-LocalCaptureHealth -ProxyProcessId 100 -Processes @($parent,$child,$redirector,$unrelated)
Assert $result.healthy 'Valid descendant redirector rejected'
Assert ($result.redirectorIds.Count -eq 1 -and $result.redirectorIds[0] -eq 102) 'Unrelated redirector included'
Assert (-not $result.gameTrafficVerified) 'Process health falsely claimed routed traffic';$passed++
$result=Get-LocalCaptureHealth -ProxyProcessId 100 -Processes @($parent,$child,$unrelated)
Assert (-not $result.healthy -and $result.reason -eq 'REDIRECTOR_NOT_RUNNING') 'Live parent hid redirector failure';$passed++
$result=Get-LocalCaptureHealth -ProxyProcessId 100 -Processes @($child,$redirector)
Assert ($result.reason -eq 'PROXY_PROCESS_MISSING') 'Missing parent accepted';$passed++
$log=Join-Path $fixture 'proxy.stdout.log'
'Task failed: redirect daemon exited prematurely.'|Set-Content -LiteralPath $log
$result=Get-LocalCaptureHealth -ProxyProcessId 100 -Processes @($parent,$child,$redirector) -LogFiles @($log)
Assert ($result.reason -eq 'REDIRECTOR_FAILED') 'Fatal log ignored while child present';$passed++
[IO.File]::SetLastWriteTimeUtc($log,[DateTime]::UtcNow.AddHours(-1))
$result=Get-LocalCaptureHealth -ProxyProcessId 100 -Processes @($parent,$child,$redirector) -LogFiles @($log)
Assert $result.healthy 'Stale previous-process log rejected healthy new process';$passed++
& {
 $script:checks=0
 function Get-LocalCaptureHealth {param($ProxyProcessId,$LogFiles) $script:checks++;if($script:checks -eq 1){[pscustomobject]@{healthy=$true;reason='REDIRECTOR_ALIVE'}}else{[pscustomobject]@{healthy=$false;reason='REDIRECTOR_FAILED'}}}
 function Start-Sleep {}
 $rejected=$false;try{$null=Assert-LocalCaptureHealthy -ProxyProcessId 100 -StableSeconds 5}catch{$rejected=$_.Exception.Message.StartsWith('LOCAL_CAPTURE_UNHEALTHY:')}
 Assert ($rejected -and $script:checks -eq 2) 'Redirector death during stabilization not rejected'
};$passed++
Write-Output "Proxy health: $passed tests passed; no processes or network configuration changed."
