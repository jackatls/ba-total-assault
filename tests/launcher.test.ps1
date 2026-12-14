$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
foreach($script in 'desktop.ps1','setup.ps1','tools\desktop-worker.ps1','tools\game-window.ps1','tools\start-client.ps1','tools\client-version.ps1','build-release.ps1'){
 $errors=$null
 [void][Management.Automation.Language.Parser]::ParseFile((Join-Path $root $script),[ref]$null,[ref]$errors)
 if($errors){throw ($errors | Out-String)}
}
foreach($name in 'game-window.ps1','start-client.ps1'){
 $scriptText=Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $root "tools\$name")
 if(!$scriptText.Contains('$Width=640') -or !$scriptText.Contains('$Height=360')){throw "Unexpected window defaults in $name"}
}
& (Join-Path $PSScriptRoot 'desktop-state.test.ps1')
& (Join-Path $PSScriptRoot 'desktop.test.ps1')
$exe=Join-Path $root 'Launch-BA-Local.exe'
$probe=Start-Process -FilePath $exe -ArgumentList '--check' -WindowStyle Hidden -PassThru -Wait
if($probe.ExitCode -ne 0){throw "Launcher check failed: $($probe.ExitCode)"}
Write-Output 'Launcher checks passed'
