[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('Prepare','ReadKey','Configure','Start','Check','Stop','Restore')][string]$Phase,
    [string]$GameDirectory,
    [string]$Git = 'git', [string]$Dotnet = 'dotnet', [string]$Node = 'node', [string]$Mitmdump = 'mitmdump',
    [string]$SourceRepository = 'https://github.com/Neoexm/Shittim-Server.git'
)
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
$work = Join-Path $root '.local'
$private = Join-Path $work 'private'
$logs = Join-Path $work 'logs'
$source = Join-Path $work 'source'
$server = Join-Path $work 'server'
$installFile = Join-Path $work 'install.json'
$pinned = '5f3910ea44a8798c213ea12a3e85f182194f92c6'
. (Join-Path $root 'tools\proxy-health.ps1')

function Read-Json([string]$File) { Get-Content -Raw -Encoding UTF8 -LiteralPath $File | ConvertFrom-Json }
function Write-Json($Value, [string]$File) { $Value | ConvertTo-Json -Depth 12 | Set-Content -Encoding UTF8 -LiteralPath $File }
function Run([string]$Executable, [string[]]$Arguments) {
    & $Executable @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $Executable" }
}
function Resolve-Tool([string]$Name) {
    $command = Get-Command $Name -CommandType Application -ErrorAction Stop | Select-Object -First 1
    return $command.Source
}
function Require-Admin {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    if (-not ([Security.Principal.WindowsPrincipal]$identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Run this phase in an elevated PowerShell under the SAME Windows user as Steam (HKCU proxy settings are per user).'
    }
}
function Require-GameClosed {
    if (Get-Process -Name BlueArchive -ErrorAction SilentlyContinue) { throw 'Close Blue Archive normally before this phase. Setup never closes or activates the game for you.' }
}
function Quote-Arg([string]$Value) {
    # Arguments here are file paths/flags, never arbitrary shell code.
    if ($Value.Contains('"') -or $Value.Contains("`n")) { throw 'Unsupported quote/newline in argument.' }
    return '"' + ($Value -replace '(\\+)$', '$1$1') + '"'
}
function Start-Tracked([string]$Name, [string]$Executable, [string[]]$Arguments) {
    $stateFile = Join-Path $work ($Name + '-process.json')
    if (Get-Tracked $Name) { throw "$Name is already running." }
    $argumentLine = ($Arguments | ForEach-Object { Quote-Arg $_ }) -join ' '
    $previousBacktrace=$env:RUST_BACKTRACE
    try {
        if($Name -eq 'proxy'){$env:RUST_BACKTRACE='1'}
        $process = Start-Process -FilePath $Executable -ArgumentList $argumentLine -WorkingDirectory $root -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput (Join-Path $logs ($Name + '.stdout.log')) -RedirectStandardError (Join-Path $logs ($Name + '.stderr.log'))
    } finally { $env:RUST_BACKTRACE=$previousBacktrace }
    try {
        Write-Json @{ id=$process.Id; startTicks=$process.StartTime.ToUniversalTime().Ticks; path=$process.Path } $stateFile
    } catch {
        if (-not $process.HasExited) { Stop-Process -Id $process.Id }
        throw
    }
}
function Get-Tracked([string]$Name) {
    $stateFile = Join-Path $work ($Name + '-process.json')
    if (-not (Test-Path -LiteralPath $stateFile)) { return $null }
    $saved = Read-Json $stateFile
    $process = Get-Process -Id $saved.id -ErrorAction SilentlyContinue
    if ($process -and $process.StartTime.ToUniversalTime().Ticks -eq $saved.startTicks -and $process.Path -eq $saved.path) { return $process }
    return $null
}
function Stop-Tracked([string]$Name) {
    $process = Get-Tracked $Name
    if ($process) {
        # The tracked server is a PowerShell wrapper; stop its dotnet child too.
        & "$env:SystemRoot\System32\taskkill.exe" /PID $process.Id /T /F | Out-Null
        if ($LASTEXITCODE -ne 0 -and (Get-Tracked $Name)) { throw "Could not stop $Name." }
    }
    $file = Join-Path $work ($Name + '-process.json')
    if (Test-Path -LiteralPath $file) { Remove-Item -LiteralPath $file }
}
function Require-FreePorts([int[]]$Ports) {
    $busy = @(Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue | Where-Object { $_.LocalPort -in $Ports })
    if ($busy.Count) { throw ('Port already occupied: ' + (($busy.LocalPort | Select-Object -Unique) -join ', ') + '. Stop the existing instance; setup will not kill unrelated processes.') }
}
function Admin-Api([string]$Route, $Body = $null) {
    $request = [System.Net.HttpWebRequest]::Create("http://127.0.0.1:$($install.apiPort)/api/admin/$Route")
    $request.Proxy = $null
    $request.Timeout = 10000
    if ($null -ne $Body) {
        $request.Method = 'POST'; $request.ContentType = 'application/json'
        $bytes = [Text.Encoding]::UTF8.GetBytes(($Body | ConvertTo-Json -Compress))
        $request.ContentLength = $bytes.Length
        $stream = $request.GetRequestStream()
        try { $stream.Write($bytes,0,$bytes.Length) } finally { $stream.Dispose() }
    }
    $response = $request.GetResponse()
    try {
        $reader = New-Object IO.StreamReader($response.GetResponseStream())
        try { return ($reader.ReadToEnd() | ConvertFrom-Json) } finally { $reader.Dispose() }
    } finally { $response.Dispose() }
}
function Require-Key {
    $file = Join-Path $private 'exceldb-key.txt'
    if (-not (Test-Path -LiteralPath $file)) { throw 'Run ReadKey with the original game running before Configure/Start.' }
    $value = (Get-Content -Raw -LiteralPath $file).Trim()
    if ($value -notmatch '^[0-9a-fA-F]{64}$') { throw 'Local ExcelDB key file has an unexpected format.' }
}
function Check-Certificate {
    $file = Join-Path $private 'certificate.json'
    if (-not (Test-Path -LiteralPath $file)) { throw 'Certificate state missing; run Configure.' }
    $saved = Read-Json $file
    $cert = New-Object Security.Cryptography.X509Certificates.X509Certificate2((Join-Path $work 'mitmproxy\mitmproxy-ca-cert.cer'))
    if ($cert.Thumbprint -ne $saved.thumbprint -or -not (Test-Path -LiteralPath "Cert:\LocalMachine\Root\$($saved.thumbprint)")) { throw 'Local proxy CA changed or is not trusted; run Configure.' }
}
function Check-ProxyException {
    $settings = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
    if ('public.api.nexon.com' -notin @($settings.ProxyOverride -split ';')) { throw 'Game host proxy exception is missing; run Configure.' }
}
function Check-Client {
    Run-Gateway '--check'
    Check-Certificate
    Check-ProxyException
    Require-Key
}
function Run-Gateway([string]$Mode) {
    if ($install.releaseMode) { Run $install.dotnet @((Join-Path $root 'payload\kit-config\kit-config.dll'),'gateway',$root,$Mode) }
    else { Run $install.node @((Join-Path $root 'tools\apply-gateway-key.cjs'),$Mode) }
}

if ($Phase -eq 'Prepare' -and (Test-Path -LiteralPath (Join-Path $root 'release-manifest.json'))) {
    Require-GameClosed
    if (-not $GameDirectory) { throw 'Select the folder containing BlueArchive.exe first.' }
    $game=(Resolve-Path -LiteralPath $GameDirectory).Path
    if (-not (Test-Path -LiteralPath (Join-Path $game 'BlueArchive.exe'))) { throw 'BlueArchive.exe missing in selected directory.' }
    $dotnetPath=Resolve-Tool $Dotnet
    $runtimes=& $dotnetPath --list-runtimes
    if ($LASTEXITCODE -ne 0 -or -not ($runtimes -match '^Microsoft.NETCore.App 10\.') -or -not ($runtimes -match '^Microsoft.AspNetCore.App 10\.')) {
        throw 'Install .NET Runtime 10 x64 AND ASP.NET Core Runtime 10 x64 from https://dotnet.microsoft.com/download/dotnet/10.0 . No SDK required.'
    }
    if ((Get-Tracked 'server') -or (Get-Tracked 'proxy')) { throw 'Stop this kit before Prepare.' }
    if (Test-Path -LiteralPath $installFile) {
        $prior=Read-Json $installFile
        if ($prior.gameDirectory -ne $game) { throw 'This kit belongs to another client. Use a new extracted directory.' }
    }
    $manifest=Read-Json (Join-Path $root 'release-manifest.json')
    foreach ($entry in $manifest.files) {
        $path=Join-Path $root $entry.path
        if (-not (Test-Path -LiteralPath $path) -or (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash -ne $entry.sha256) { throw ('Release file missing or changed: '+$entry.path+'. Extract a fresh copy of the ZIP.') }
    }
    foreach ($dir in @($work,$private,$logs)) { [void](New-Item -ItemType Directory -Force -Path $dir) }
    $install=@{gameDirectory=$game;dotnet=$dotnetPath;mitmdump=(Join-Path $root 'payload\mitmdump.exe');apiPort=5000;gatewayPort=5100;proxyPort=18080;releaseMode=$true;sourceCommit=$pinned;windowsUser=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value}
    Write-Json $install $installFile
    if (-not (Test-Path -LiteralPath (Join-Path $work 'release-prepared.json'))) {
        if (Test-Path -LiteralPath (Join-Path $private 'gateway-key-generated.json')) { throw 'Existing keys found without release marker; refusing to overwrite server.' }
        [void](New-Item -ItemType Directory -Force -Path $server)
        Copy-Item -Path (Join-Path $root 'payload\server\*') -Destination $server -Recurse -Force
        [void](New-Item -ItemType Directory -Force -Path (Join-Path $work 'key-reader'))
        Copy-Item -Path (Join-Path $root 'payload\key-reader\*') -Destination (Join-Path $work 'key-reader') -Recurse -Force
        Write-Json @{releaseId=$manifest.releaseId} (Join-Path $work 'release-prepared.json')
    } elseif ((Read-Json (Join-Path $work 'release-prepared.json')).releaseId -ne $manifest.releaseId) { throw 'Release changed. Use a new extracted directory to preserve keys and saves.' }
    Run $install.dotnet @((Join-Path $root 'payload\kit-config\kit-config.dll'),'configure',$root)
    Write-Output 'Prepared without Git, Node.js or an SDK. Launch the original game from Steam to its title/account screen, then use ReadKey.'
    return
}

if ($Phase -eq 'Prepare') {
    $patchNames=@('shittim-steam-480345-sdk.patch','shittim-steam-480345-ims-identity.patch','shittim-steam-480345-permanent-raid.patch')
    $patchRevision=($patchNames | ForEach-Object {(Get-FileHash -Algorithm SHA256 -LiteralPath (Join-Path $root ('patches\'+$_))).Hash}) -join ':'
    $sourceMarker = Join-Path $work 'source-ready.json'
    if ((Test-Path -LiteralPath $sourceMarker) -and (Read-Json $sourceMarker).patchRevision -ne $patchRevision) {
        throw 'This installation was prepared with another patch revision. Use a fresh checkout and import the account snapshot; existing keys, configuration and saves have not been changed.'
    }
    if (-not $GameDirectory) { throw 'Prepare requires -GameDirectory, the Steam BlueArchive directory.' }
    $game = (Resolve-Path -LiteralPath $GameDirectory).Path
    if (-not (Test-Path -LiteralPath (Join-Path $game 'BlueArchive.exe'))) { throw 'BlueArchive.exe missing in GameDirectory.' }
    foreach ($dir in @($work,$private,$logs)) { [void](New-Item -ItemType Directory -Force -Path $dir) }
    $install = @{ gameDirectory=$game; git=(Resolve-Tool $Git); dotnet=(Resolve-Tool $Dotnet); node=(Resolve-Tool $Node); mitmdump=(Resolve-Tool $Mitmdump); apiPort=5000; gatewayPort=5100; proxyPort=18080; sourceCommit=$pinned; windowsUser=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value }
    if (Test-Path -LiteralPath $installFile) {
        $prior = Read-Json $installFile
        if ($prior.gameDirectory -ne $game) { throw 'This directory already belongs to another client. Use a new checkout.' }
        if ((Get-Tracked 'server') -or (Get-Tracked 'proxy')) { throw 'Stop this kit before running Prepare again.' }
    }
    $sdk = & $install.dotnet --version
    if ($LASTEXITCODE -ne 0 -or $sdk -notmatch '^10\.') { throw '.NET 10 SDK required (tested 10.0.404).' }
    $nodeVersion = & $install.node --version
    if ($LASTEXITCODE -ne 0 -or [int]($nodeVersion.TrimStart('v').Split('.')[0]) -lt 22) { throw 'Node.js 22+ required (tested 26.13.1).' }
    Run $install.mitmdump @('--version')
    Write-Json $install $installFile
    $sourceMarker = Join-Path $work 'source-ready.json'
    if (-not (Test-Path -LiteralPath $sourceMarker)) {
        if (-not (Test-Path -LiteralPath $source)) { Run $install.git @('clone','--no-checkout','--',$SourceRepository,$source) }
        Run $install.git @('-C',$source,'checkout','--detach',$pinned)
        foreach ($name in $patchNames) {
            $patch = Join-Path $root ('patches\' + $name)
            $savedPreference = $ErrorActionPreference
            try {
                $ErrorActionPreference = 'Continue'
                & $install.git -C $source apply --reverse --check $patch 2>$null
                $alreadyApplied = ($LASTEXITCODE -eq 0)
            } finally { $ErrorActionPreference = $savedPreference }
            if ($alreadyApplied) { continue }
            Run $install.git @('-C',$source,'apply','--check',$patch)
            Run $install.git @('-C',$source,'apply',$patch)
        }
        Write-Json @{commit=$pinned; patchesApplied=$true; patchRevision=$patchRevision} $sourceMarker
    }
    if (-not (Test-Path -LiteralPath (Join-Path $work 'server-published.json'))) {
        if (Test-Path -LiteralPath (Join-Path $private 'gateway-key-generated.json')) { throw 'Key pair already initialized. Refusing to publish over it.' }
        Run $install.dotnet @('publish',(Join-Path $source 'Shittim-Server\Shittim-Server.csproj'),'-c','Release','-o',$server)
        Write-Json @{commit=$pinned; time=(Get-Date).ToUniversalTime().ToString('o')} (Join-Path $work 'server-published.json')
    }
    Run $install.dotnet @('publish',(Join-Path $root 'tools\read-client-key\read-client-key.csproj'),'-c','Release','-o',(Join-Path $work 'key-reader'))
    Run $install.node @((Join-Path $root 'tools\configure-local.cjs'))
    Write-Output 'Prepare complete. Start the original game through Steam; wait at the title/account-link screen, then run ReadKey.'
    return
}
if (-not (Test-Path -LiteralPath $installFile)) { throw 'Run Prepare first.' }
$install = Read-Json $installFile
if ($install.windowsUser -ne [Security.Principal.WindowsIdentity]::GetCurrent().User.Value) { throw 'Use the same Windows user that ran Prepare and runs Steam.' }

switch ($Phase) {
    'ReadKey' {
        Require-Admin
        Run $install.dotnet @((Join-Path $work 'key-reader\read-client-key.dll'),(Join-Path $private 'exceldb-key.txt'))
        Require-Key
        Write-Output 'Key validated and saved locally. Close the game normally, then run Configure.'
    }
    'Configure' {
        Require-Admin; Require-GameClosed; Require-Key
        if ((Get-Tracked 'server') -or (Get-Tracked 'proxy')) { throw 'Stop this kit before Configure.' }
        Run-Gateway '--plan'
        $caDir = Join-Path $work 'mitmproxy'
        [void](New-Item -ItemType Directory -Force -Path $caDir)
        $caFile = Join-Path $caDir 'mitmproxy-ca-cert.cer'
        if (-not (Test-Path -LiteralPath $caFile)) {
            Require-FreePorts @($install.proxyPort)
            try {
                Start-Tracked 'ca-init' $install.mitmdump @('--listen-host','127.0.0.1','--listen-port',"$($install.proxyPort)",'--set',"confdir=$caDir",'--set','termlog_verbosity=warn')
                for ($i=0; $i -lt 60 -and -not (Test-Path -LiteralPath $caFile); $i++) { Start-Sleep -Milliseconds 500 }
                if (-not (Test-Path -LiteralPath $caFile)) { throw 'CA generation failed; inspect ca-init logs.' }
            } finally { Stop-Tracked 'ca-init' }
        }
        $cert = New-Object Security.Cryptography.X509Certificates.X509Certificate2($caFile)
        $certStateFile = Join-Path $private 'certificate.json'
        if (Test-Path -LiteralPath $certStateFile) {
            if ((Read-Json $certStateFile).thumbprint -ne $cert.Thumbprint) { throw 'CA changed since setup. Restore the recorded CA before replacing it.' }
        } else {
            Write-Json @{thumbprint=$cert.Thumbprint; existedBefore=(Test-Path -LiteralPath "Cert:\LocalMachine\Root\$($cert.Thumbprint)")} $certStateFile
        }
        if (-not (Test-Path -LiteralPath "Cert:\LocalMachine\Root\$($cert.Thumbprint)")) {
            Import-Certificate -FilePath $caFile -CertStoreLocation 'Cert:\LocalMachine\Root' | Out-Null
        }
        Run-Gateway '--apply'
        & (Join-Path $root 'tools\set-game-proxy-exception.ps1')
        Check-Client
        Write-Output 'Configured. Run Start before launching the game through Steam.'
    }
    'Start' {
        Require-Admin; Require-GameClosed; Check-Client
        if ((Get-Tracked 'server') -or (Get-Tracked 'proxy')) { throw 'Already started or partially running. Use Check; use Stop before retrying Start.' }
        Require-FreePorts @($install.apiPort,$install.gatewayPort,$install.proxyPort)
        try {
            Start-Tracked 'server' "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" @('-NoProfile','-ExecutionPolicy','Bypass','-File',(Join-Path $root 'tools\run-server.ps1'))
            $status = $null
            for ($i=0; $i -lt 180; $i++) {
                if (-not (Get-Tracked 'server')) { throw 'Server exited. Inspect .local/logs/server.stderr.log and server.stdout.log.' }
                try { $status = Admin-Api 'status'; break } catch { Start-Sleep -Seconds 1 }
            }
            if (-not $status -or $status.gameVersion -ne '1.96.480345') { throw 'Server did not become ready for 480345. Inspect server logs.' }
            $selected = Admin-Api 'account/selected'
            if (-not $selected.selectedAccountId) {
                $accounts = @(Admin-Api 'accounts')
                $account = $accounts | Where-Object { $_.nickname -eq 'RaidLocal' } | Select-Object -First 1
                if (-not $account) { $account = Admin-Api 'account/create' @{nickname='RaidLocal'; callName='RaidLocal'} }
                $selected = Admin-Api 'account/select' @{serverId=$account.serverId}
            }
            $detail = Admin-Api "account/$($selected.selectedAccountId)/detail"
            if ($detail.characterCount -lt 1) { throw 'Selected account has no initialized characters.' }
            Start-Tracked 'proxy' $install.mitmdump @('--mode','local:BlueArchive.exe','--listen-host','127.0.0.1','--listen-port',"$($install.proxyPort)",'--no-http2','--set',"confdir=$(Join-Path $work 'mitmproxy')",'-s',(Join-Path $root 'tools\route-game-services.py'),'--set','termlog_verbosity=warn','--set','flow_detail=0')
            $proxyProcess=Get-Tracked 'proxy'
            if (-not $proxyProcess) { throw 'LOCAL_CAPTURE_UNHEALTHY: Local capture failed to start; inspect proxy logs.' }
            $null=Assert-LocalCaptureHealthy -ProxyProcessId $proxyProcess.Id -LogFiles @((Join-Path $logs 'proxy.stdout.log'),(Join-Path $logs 'proxy.stderr.log')) -StableSeconds 5
            Write-Output "Running. Selected local account: $($detail.nickname), ID $($selected.selectedAccountId), characters $($detail.characterCount). Launch through Steam yourself; setup does not activate any window."
        } catch { Stop-Tracked 'proxy'; Stop-Tracked 'server'; throw }
    }
    'Check' {
        Check-Client
        if (-not (Get-Tracked 'server') -or -not (Get-Tracked 'proxy')) { throw 'A tracked service is not running. Run Start with the game closed.' }
        $captureHealth=Assert-LocalCaptureHealthy -ProxyProcessId (Get-Tracked 'proxy').Id -LogFiles @((Join-Path $logs 'proxy.stdout.log'),(Join-Path $logs 'proxy.stderr.log'))
        $status = Admin-Api 'status'
        $selected = Admin-Api 'account/selected'
        $detail = Admin-Api "account/$($selected.selectedAccountId)/detail"
        if ($status.gameVersion -ne '1.96.480345' -or $detail.characterCount -lt 1) { throw 'Version/account validation failed.' }
        $report = @{ checkedAt=(Get-Date).ToUniversalTime().ToString('o'); serverReady=$true; gameVersion=$status.gameVersion; accountId=$selected.selectedAccountId; nickname=$detail.nickname; characterCount=$detail.characterCount; clientPublicKeyMatches=$true; certificateTrusted=$true; proxyExceptionPresent=$true; actualLobby='Requires visual confirmation by user'; battleAndSettlement='Not verified' }
        $report.localCapture=$captureHealth
        Write-Json $report (Join-Path $work 'check.json')
        $report | ConvertTo-Json
    }
    'Stop' {
        Require-Admin; Require-GameClosed
        Stop-Tracked 'proxy'; Stop-Tracked 'server'; Stop-Tracked 'ca-init'
        Write-Output 'Stopped this kit only. Client patch and CA remain; run Restore before returning to official service.'
    }
    'Restore' {
        Require-Admin; Require-GameClosed
        Stop-Tracked 'proxy'; Stop-Tracked 'server'; Stop-Tracked 'ca-init'
        Run-Gateway '--restore'
        & (Join-Path $root 'tools\set-game-proxy-exception.ps1') -Restore
        $certStateFile = Join-Path $private 'certificate.json'
        if (Test-Path -LiteralPath $certStateFile) {
            $saved = Read-Json $certStateFile
            $certPath = "Cert:\LocalMachine\Root\$($saved.thumbprint)"
            if (-not $saved.existedBefore -and (Test-Path -LiteralPath $certPath)) { Remove-Item -LiteralPath $certPath }
            Remove-Item -LiteralPath $certStateFile
        }
        Write-Output 'Original metadata, previous proxy exception and CA trust restored. Local saves, keys and backups retained. To use the private server again: Configure, then Start.'
    }
}
