[CmdletBinding()]
param([string]$Dotnet='dotnet',[string]$Git='git',[Parameter(Mandatory=$true)][string]$Mitmdump,[string]$SourceDirectory,[string]$OutputDirectory)
$ErrorActionPreference='Stop'
$root=$PSScriptRoot
if(-not $SourceDirectory){$SourceDirectory=Join-Path $root '.local\source'}
if(-not $OutputDirectory){$OutputDirectory=Join-Path $root '.local\releases'}
$SourceDirectory=(Resolve-Path -LiteralPath $SourceDirectory).Path
$id='BA-Local-480345-win-x64-'+(Get-Date -Format 'yyyyMMdd-HHmmss')
$build=Join-Path $root ('.local\release-build\'+$id)
$stage=Join-Path $OutputDirectory $id
if(Test-Path -LiteralPath $stage){throw 'Release destination already exists.'}
[void](New-Item -ItemType Directory -Force -Path $build,$stage)
function Publish([string]$Project,[string]$Name){
 $target=Join-Path $build $Name
 & $Dotnet publish $Project -c Release -r win-x64 --self-contained false -o $target
 if($LASTEXITCODE -ne 0){throw "Publish failed: $Name"}
 return $target
}
# Native payloads are framework-dependent Windows x64. SDKs and runtimes are not shipped.
foreach($entry in @(
 @{project=(Join-Path $SourceDirectory 'Shittim-Server\Shittim-Server.csproj');name='server'},
 @{project=(Join-Path $root 'tools\read-client-key\read-client-key.csproj');name='key-reader'},
 @{project=(Join-Path $root 'tools\kit-config\kit-config.csproj');name='kit-config'},
 @{project=(Join-Path $root 'tools\max-profile\max-profile.csproj');name='max-profile'})){
 Publish $entry.project $entry.name | Write-Output
}
function Copy-Relative([string]$From,[string]$To,[string]$Relative){
 $destination=Join-Path $To $Relative
 [void](New-Item -ItemType Directory -Force -Path (Split-Path $destination -Parent))
 Copy-Item -LiteralPath (Join-Path $From $Relative) -Destination $destination
}
$kitFiles=@('desktop.ps1','Launch-BA-Local.cmd','setup.ps1','README.md','RELEASE-README.txt','build-release.ps1','test.ps1','tools\desktop-worker.ps1','tools\run-server.ps1','tools\set-game-proxy-exception.ps1','tools\start-client.ps1','tools\import-release-account.ps1','tools\apply-gateway-key.cjs','tools\configure-local.cjs')
foreach($file in $kitFiles){Copy-Relative $root $stage $file}
Copy-Relative $root $stage 'tools\desktop-state.ps1'
Copy-Relative $root $stage 'tools\client-version.ps1'
Copy-Relative $root $stage 'tools\launcher\Program.cs'
Copy-Relative $root $stage 'tools\launcher\build.ps1'
& (Join-Path $root 'tools\launcher\build.ps1') -OutputDirectory $stage
Copy-Relative $root $stage 'tools\first-run.ps1'
Copy-Relative $root $stage 'tools\install-runtime.ps1'
Copy-Relative $root $stage 'tools\install-registry.ps1'
Copy-Relative $root $stage 'tools\game-window.ps1'
foreach($folder in @('accounts','patches','reports','tests','tools\kit-config','tools\max-profile','tools\read-client-key')){
 foreach($file in (Get-ChildItem -LiteralPath (Join-Path $root $folder) -Recurse -File | Where-Object {$_.FullName -notmatch '\\(bin|obj)\\'})){
  Copy-Relative $root $stage $file.FullName.Substring($root.Length+1)
 }
}
foreach($file in (Get-ChildItem -LiteralPath $build -Recurse -File)){
 $relative=$file.FullName.Substring($build.Length+1)
 if($relative -match '(?i)\.(pem|pdb|sqlite3|db|log)$|(^|\\)(Backups|Logs|Custom)(\\|$)'){continue}
 if($file.Name -in @('Config.json','ServerInfoConfig.json')){continue}
 Copy-Relative $build (Join-Path $stage 'payload') $relative
}
[void](New-Item -ItemType Directory -Force -Path (Join-Path $stage 'payload'))
Copy-Item -LiteralPath $Mitmdump -Destination (Join-Path $stage 'payload\mitmdump.exe')
Copy-Relative $root $stage 'tools\route-game-services.py'
# Copy reviewed source files from the patched checkout, never its .git, bin/obj or runtime state.
$safePath=$SourceDirectory.Replace('\','/')
$sourceFiles=@(& $Git -c "safe.directory=$safePath" -C $SourceDirectory ls-files --cached --others --exclude-standard)
if($LASTEXITCODE -ne 0){throw 'Could not enumerate upstream source.'}
foreach($file in $sourceFiles){
 if($file -match '(?i)(^|/)(bin|obj|\.git|\.local|Logs|Backups)/|\.(pem|p12|pfx|key|dll|exe|sqlite3|db|log)$'){continue}
 Copy-Relative $SourceDirectory (Join-Path $stage 'source\Shittim-Server') $file
}
# The upstream project copies development keys; distributed source intentionally has none.
$project=Join-Path $stage 'source\Shittim-Server\Shittim-Server\Shittim-Server.csproj'
$xml=[IO.File]::ReadAllText($project)
$xml=$xml.Replace('<None Include="config\GatewayPrivateKey.pem"','<None Condition="Exists(''config\GatewayPrivateKey.pem'')" Include="config\GatewayPrivateKey.pem"').Replace('<None Include="config\GatewayPublicKey.pem"','<None Condition="Exists(''config\GatewayPublicKey.pem'')" Include="config\GatewayPublicKey.pem"')
[IO.File]::WriteAllText($project,$xml)
Copy-Relative $root $stage 'third-party\mitmproxy-LICENSE.txt'
Copy-Relative $root $stage 'third-party\SOURCES.txt'
$manifest=@{releaseId=$id;clientVersion='1.96.480345';runtime='Microsoft.NETCore.App 10.x and Microsoft.AspNetCore.App 10.x, Windows x64';sourceCommit='5f3910ea44a8798c213ea12a3e85f182194f92c6';files=@()}
$manifest.files=@(Get-ChildItem -LiteralPath $stage -Recurse -File | ForEach-Object {@{path=$_.FullName.Substring($stage.Length+1).Replace('\','/');sha256=(Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash.ToLowerInvariant()}})
$manifest|ConvertTo-Json -Depth 5|Set-Content -LiteralPath (Join-Path $stage 'release-manifest.json') -Encoding UTF8
if(Get-ChildItem -LiteralPath $stage -Recurse -File | Where-Object {$_.FullName.Substring($stage.Length+1) -match '(^|\\)\.local\\|\.(pem|pfx|p12|key|sqlite3|db|log)$'}){throw 'Unexpected local/private material in release.'}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip=Join-Path $OutputDirectory ($id+'.zip')
[IO.Compression.ZipFile]::CreateFromDirectory($stage,$zip,[IO.Compression.CompressionLevel]::Optimal,$true)
$hash=(Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
($hash+'  '+[IO.Path]::GetFileName($zip))|Set-Content -LiteralPath ($zip+'.sha256') -Encoding ASCII
@{directory=$stage;zip=$zip;sha256=$hash;MiB=[math]::Round((Get-Item -LiteralPath $zip).Length/1MB,1)}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $root '.local\last-release.json') -Encoding UTF8
Get-Content -LiteralPath (Join-Path $root '.local\last-release.json')
