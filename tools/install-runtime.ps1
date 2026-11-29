[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Destination)
$ErrorActionPreference='Stop'
$Destination=[IO.Path]::GetFullPath($Destination)
[void](New-Item -ItemType Directory -Force -Path $Destination)
$exe=Join-Path $Destination 'dotnet.exe'
if(Test-Path -LiteralPath $exe){$versions=& $exe --list-runtimes;if($LASTEXITCODE -eq 0 -and ($versions -match '^Microsoft.NETCore.App 10\.') -and ($versions -match '^Microsoft.AspNetCore.App 10\.')){return}}
[Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12
$metadata=Invoke-RestMethod 'https://builds.dotnet.microsoft.com/dotnet/release-metadata/10.0/releases.json'
$release=$metadata.releases|Where-Object {$_.'release-version' -eq $metadata.'latest-release'}|Select-Object -First 1
if(-not $release){throw 'Microsoft .NET 10 release metadata is incomplete.'}
Add-Type -AssemblyName System.IO.Compression.FileSystem
foreach($component in @('runtime','aspnetcore-runtime')){
 $entry=$release.$component.files|Where-Object {$_.rid -eq 'win-x64' -and $_.name -like '*.zip'}|Select-Object -First 1
 if(-not $entry -or $entry.hash -notmatch '^[0-9a-fA-F]{128}$'){throw "Missing verified Windows x64 archive: $component"}
 $uri=[Uri]$entry.url
 if($uri.Scheme -ne 'https' -or $uri.Host -notmatch '(^|\.)dotnet\.microsoft\.com$|(^|\.)visualstudio\.microsoft\.com$'){throw 'Unexpected runtime download host.'}
 $zip=Join-Path $Destination ($component+'.zip')
 if(-not(Test-Path -LiteralPath $zip) -or (Get-FileHash -LiteralPath $zip -Algorithm SHA512).Hash -ne $entry.hash){
  Write-Output ("Downloading Microsoft $component "+$release.$component.version)
  $oldProgress=$ProgressPreference
  try{$ProgressPreference='SilentlyContinue';Invoke-WebRequest -UseBasicParsing -Uri $uri -OutFile $zip}finally{$ProgressPreference=$oldProgress}
 }
 if((Get-FileHash -LiteralPath $zip -Algorithm SHA512).Hash -ne $entry.hash){throw 'Runtime archive checksum mismatch; archive not extracted.'}
 $archive=[IO.Compression.ZipFile]::OpenRead($zip)
 try{
  foreach($file in $archive.Entries){
   $path=[IO.Path]::GetFullPath((Join-Path $Destination $file.FullName))
   if(-not $path.StartsWith($Destination.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)){throw 'Unexpected archive path.'}
   if(-not $file.Name){[void](New-Item -ItemType Directory -Force -Path $path);continue}
   [void](New-Item -ItemType Directory -Force -Path (Split-Path $path -Parent))
   [IO.Compression.ZipFileExtensions]::ExtractToFile($file,$path,$true)
  }
 }finally{$archive.Dispose()}
 Remove-Item -LiteralPath $zip
}
$versions=& $exe --list-runtimes
if($LASTEXITCODE -ne 0 -or -not($versions -match '^Microsoft.NETCore.App 10\.') -or -not($versions -match '^Microsoft.AspNetCore.App 10\.')){throw 'Downloaded runtime validation failed.'}
Write-Output 'Local .NET 10 and ASP.NET Core 10 runtimes ready; SDK not installed.'
