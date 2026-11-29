$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
. (Join-Path $root 'tools\desktop-state.ps1')
$fixture=Join-Path $root ('.local\state-test-'+[Guid]::NewGuid().ToString('N'))
[void](New-Item -ItemType Directory -Force -Path (Join-Path $fixture '.local\private'))
function Expect([string]$Stage){$actual=Get-DesktopSetupState $fixture;if($actual.stage -ne $Stage){throw "Expected $Stage, got $($actual.stage)"}}
function Put([string]$Name){'{}'|Set-Content -LiteralPath (Join-Path $fixture ('.local\'+$Name))}
Expect 'Prepare'
$denied=$false;try{Assert-DesktopActionReady $fixture 'Start'}catch{$denied=$true};if(-not $denied){throw 'Fresh Start should guide preparation'}
Put 'install.json';Expect 'Prepare'
Put 'prepared.json';Expect 'ReadKey'
$denied=$false;try{Assert-DesktopActionReady $fixture 'Configure'}catch{$denied=$true};if(-not $denied){throw 'Configure skipped key reading'}
Put 'private\exceldb-key.txt';Expect 'Configure'
Put 'private\gateway-key-state.json';Expect 'Configure'
Put 'private\certificate.json';Expect 'Ready'
Assert-DesktopActionReady $fixture 'Start'
Put 'desktop-existing.json';Expect 'Ready'
$redirectOnly=Join-Path $fixture 'redirect-only'
[void](New-Item -ItemType Directory -Force -Path (Join-Path $redirectOnly '.local'))
if(Test-DesktopCanStop $redirectOnly){throw 'Unconfigured directory can stop processes'}
'{}'|Set-Content -LiteralPath (Join-Path $redirectOnly '.local\desktop-redirect.json')
if(-not(Test-DesktopCanStop $redirectOnly)){throw 'Stop disabled for adopted installation'}
Write-Output 'Desktop first-run: 12 assertions passed.'
