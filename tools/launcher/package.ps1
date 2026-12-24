[CmdletBinding()]
param([string]$Name='BA-Local-Launcher-R167-win-x64')
$ErrorActionPreference='Stop'
$root=Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$archive=Join-Path $root ($Name+'.zip')
if(Test-Path -LiteralPath $archive){Remove-Item -LiteralPath $archive}
$files=@(Get-ChildItem -LiteralPath $root -Recurse -File -Force | Where-Object {
 $relative=$_.FullName.Substring($root.Length+1)
 $relative -notmatch '(^|\\)(\.git|\.local|\.github)(\\|$)' -and
 $_.Name -notmatch '^BA-Local-Launcher-.*\.zip(\.sha256)?$'
} | ForEach-Object { $_.FullName.Substring($root.Length+1) })
if(-not($files -contains 'Launch-BA-Local.exe')){throw 'Launcher exe is missing'}
if(-not($files -contains 'setup.ps1')){throw 'setup.ps1 is missing'}
if(-not($files -contains 'tools\desktop-worker.ps1')){throw 'desktop-worker.ps1 is missing'}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$out=[IO.Compression.ZipFile]::Open($archive,'Create')
try{
 foreach($name in $files){
  [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($out,(Join-Path $root $name),$name.Replace('\','/'))
 }
}finally{$out.Dispose()}
$zip=[IO.Compression.ZipFile]::OpenRead($archive)
try{
 if($zip.Entries.Count -ne $files.Count){throw 'Unexpected number of entries'}
 foreach($entry in $zip.Entries){
  if($entry.Length -eq 0){throw "Unexpected empty ZIP member: $($entry.FullName)"}
  $relative=$entry.FullName.Replace('/','\')
  $reader=$entry.Open()
  try{$hash=(Get-FileHash -InputStream $reader -Algorithm SHA256).Hash}finally{$reader.Dispose()}
  if($hash -ne (Get-FileHash -LiteralPath (Join-Path $root $relative)).Hash){throw "Digest mismatch: $($entry.FullName)"}
 }
}finally{$zip.Dispose()}
$digest=(Get-FileHash -Algorithm SHA256 -LiteralPath $archive).Hash.ToLowerInvariant()
($digest+'  '+[IO.Path]::GetFileName($archive))|Set-Content -LiteralPath ($archive+'.sha256') -Encoding ASCII
Write-Output $digest
