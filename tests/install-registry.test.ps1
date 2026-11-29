$ErrorActionPreference='Stop'
$kit=Split-Path $PSScriptRoot -Parent
. (Join-Path $kit 'tools\install-registry.ps1')
$fixture=Join-Path $kit ('.local\registry-test-'+[Guid]::NewGuid().ToString('N'))
$prior=Join-Path $fixture 'old-kit';$game=Join-Path $fixture 'game';$metadata=Join-Path $game 'BlueArchive_Data\il2cpp_data\Metadata\global-metadata.dat'
[void](New-Item -ItemType Directory -Force -Path (Join-Path $prior '.local'),(Split-Path $metadata -Parent))
function Get-InstallationIndexPath {return (Join-Path $fixture 'installations.json')}
function Assert($condition,$message){if(-not $condition){throw $message}}
'known metadata'|Set-Content -LiteralPath $metadata
'# fixture'|Set-Content -LiteralPath (Join-Path $prior 'setup.ps1')
@{gameDirectory=$game;expectedMetadataSha256=(Get-FileHash -LiteralPath $metadata).Hash;privateSentinel='never-copy-this'}|ConvertTo-Json|Set-Content -LiteralPath (Join-Path $prior '.local\desktop-existing.json')
Register-DesktopInstallation $prior $game
Assert ((Find-RegisteredInstallation $game).kitDirectory -eq $prior) 'Matching install not found'
Register-DesktopInstallation $prior $game
Assert (@(Get-Content -Raw (Get-InstallationIndexPath)|ConvertFrom-Json).Count -eq 1) 'Duplicate registry entries'
Assert ((Get-Content -Raw (Get-InstallationIndexPath)) -notmatch 'never-copy-this') 'Profile contents leaked into registry'
Assert ($null -eq (Find-RegisteredInstallation (Join-Path $fixture 'other-game'))) 'Wrong game adopted'
'changed metadata'|Set-Content -LiteralPath $metadata
Assert ($null -eq (Find-RegisteredInstallation $game)) 'Modified client adopted'
Assert ($null -eq (Get-VerifiedInstallation (Join-Path $fixture 'missing-kit') $game)) 'Missing kit adopted'
Write-Output 'Installation registry: 6 checks passed; no user registry or game changed.'
