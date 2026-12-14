[CmdletBinding()]
param()
$ErrorActionPreference='Stop'
$root=Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$archive=Join-Path $root 'BA-Local-Launcher-R166-win-x64.zip'
$files=@('Launch-BA-Local.exe','LAUNCHER.md','desktop.ps1','tools/desktop-worker.ps1','tools/game-window.ps1','tools/start-client.ps1','tools/client-version.ps1')
Add-Type -AssemblyName System.IO.Compression.FileSystem
$out=[IO.Compression.ZipFile]::Open($archive,'Create')
try{
 foreach($name in $files){
  [void][IO.Compression.ZipFileExtensions]::CreateEntryFromFile($out,(Join-Path $root $name),$name)
 }
}finally{$out.Dispose()}
$zip=[IO.Compression.ZipFile]::OpenRead($archive)
try{
 if($zip.Entries.Count -ne $files.Count){throw 'Unexpected number of entries'}
 foreach($entry in $zip.Entries){
  if($entry.FullName -notin $files -or $entry.Length -eq 0){throw 'Unexpected ZIP member'}
  $reader=$entry.Open()
  try{$hash=(Get-FileHash -InputStream $reader -Algorithm SHA256).Hash}finally{$reader.Dispose()}
  if($hash -ne (Get-FileHash -LiteralPath (Join-Path $root $entry.FullName)).Hash){throw "Digest mismatch: $($entry.FullName)"}
 }
}finally{$zip.Dispose()}
$digest=(Get-FileHash -Algorithm SHA256 -LiteralPath $archive).Hash.ToLowerInvariant()
($digest+'  '+[IO.Path]::GetFileName($archive))|Set-Content -LiteralPath ($archive+'.sha256') -Encoding ASCII
Write-Output $digest
