[CmdletBinding()]
param([string]$OutputDirectory=(Split-Path (Split-Path $PSScriptRoot -Parent) -Parent))
$ErrorActionPreference='Stop'
$csc=Join-Path $env:SystemRoot 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
$exe=Join-Path $OutputDirectory 'Launch-BA-Local.exe'
& $csc /nologo /utf8output /codepage:65001 /target:winexe /platform:x64 /optimize+ /reference:System.Windows.Forms.dll "/out:$exe" (Join-Path $PSScriptRoot 'Program.cs')
if($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $exe)){throw 'Launcher build failed'}
Get-FileHash -Algorithm SHA256 -LiteralPath $exe
