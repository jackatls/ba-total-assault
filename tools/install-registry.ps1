function Get-InstallationIndexPath {
 return Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'BA-Local\installations.json'
}
function Get-VerifiedInstallation([string]$KitDirectory,[string]$GameDirectory) {
 $kit=[IO.Path]::GetFullPath($KitDirectory).TrimEnd('\')
 $game=[IO.Path]::GetFullPath($GameDirectory).TrimEnd('\')
 $local=Join-Path $kit '.local'
 $profile=Join-Path $local 'desktop-existing.json'
 if(Test-Path -LiteralPath $profile){
  $settings=Get-Content -Raw -Encoding UTF8 -LiteralPath $profile|ConvertFrom-Json
  $expected=$settings.expectedMetadataSha256
 }else{
  $install=Join-Path $local 'install.json';$state=Join-Path $local 'private\gateway-key-state.json'
  if(-not(Test-Path -LiteralPath $install) -or -not(Test-Path -LiteralPath $state)){return $null}
  $settings=Get-Content -Raw -Encoding UTF8 -LiteralPath $install|ConvertFrom-Json
  $expected=(Get-Content -Raw -Encoding UTF8 -LiteralPath $state|ConvertFrom-Json).patchedSha256
 }
 if(-not $settings.gameDirectory -or [IO.Path]::GetFullPath($settings.gameDirectory).TrimEnd('\') -ne $game -or $expected -notmatch '^[0-9a-fA-F]{64}$'){return $null}
 $metadata=Join-Path $game 'BlueArchive_Data\il2cpp_data\Metadata\global-metadata.dat'
 if(-not(Test-Path -LiteralPath $metadata) -or (Get-FileHash -LiteralPath $metadata -Algorithm SHA256).Hash -ne $expected){return $null}
 if(-not(Test-Path -LiteralPath (Join-Path $kit 'setup.ps1'))){return $null}
 return [pscustomobject]@{kitDirectory=$kit;gameDirectory=$game;metadataSha256=$expected}
}
function Register-DesktopInstallation([string]$KitDirectory,[string]$GameDirectory) {
 $verified=Get-VerifiedInstallation $KitDirectory $GameDirectory
 if(-not $verified){return}
 $path=Get-InstallationIndexPath
 $entries=@();if(Test-Path -LiteralPath $path){$entries=@(Get-Content -Raw -Encoding UTF8 -LiteralPath $path|ConvertFrom-Json)}
 $entries=@($entries|Where-Object {$_.gameDirectory -ne $verified.gameDirectory})+@($verified)
 [void](New-Item -ItemType Directory -Force -Path (Split-Path $path -Parent))
 ConvertTo-Json -InputObject $entries -Depth 4|Set-Content -Encoding UTF8 -LiteralPath $path
}
function Find-RegisteredInstallation([string]$GameDirectory) {
 if(-not $GameDirectory){return $null}
 $path=Get-InstallationIndexPath
 if(-not(Test-Path -LiteralPath $path)){return $null}
 $game=[IO.Path]::GetFullPath($GameDirectory).TrimEnd('\')
 foreach($entry in @(Get-Content -Raw -Encoding UTF8 -LiteralPath $path|ConvertFrom-Json)){
  if($entry.gameDirectory -eq $game){$verified=Get-VerifiedInstallation $entry.kitDirectory $game;if($verified){return $verified}}
 }
 return $null
}
