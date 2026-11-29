[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$OriginalMetadata,
    [string]$SourceDirectory,
    [string]$Node = 'node',
    [string]$Dotnet = 'dotnet'
)
$ErrorActionPreference = 'Stop'
if (-not $SourceDirectory) { $SourceDirectory = Join-Path $PSScriptRoot '.local\source' }
$resultDirectory = Join-Path $PSScriptRoot '.local\test-results'
[void](New-Item -ItemType Directory -Force -Path $resultDirectory)
$savedMetadata = $env:BA_TEST_METADATA
$savedSource = $env:BA_TEST_SOURCE
$savedHelper = $env:BA_TEST_HELPER
$savedDotnet = $env:BA_TEST_DOTNET
try {
    $env:BA_TEST_METADATA = (Resolve-Path -LiteralPath $OriginalMetadata).Path
    $env:BA_TEST_SOURCE = (Resolve-Path -LiteralPath $SourceDirectory).Path
    $env:BA_TEST_HELPER=$null
    foreach ($file in @('setup.ps1','test.ps1','desktop.ps1','build-release.ps1','tools\desktop-worker.ps1','tools\import-release-account.ps1','tests\release.test.ps1','tools\start-client.ps1','tools\run-server.ps1','tools\set-game-proxy-exception.ps1')) {
        $tokens=$null; $errors=$null
        [void][Management.Automation.Language.Parser]::ParseFile((Join-Path $PSScriptRoot $file),[ref]$tokens,[ref]$errors)
        if ($errors.Count) { throw "PowerShell syntax failed: $file : $($errors.Message -join '; ')" }
    }
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -STA -File (Join-Path $PSScriptRoot 'desktop.ps1') -SmokeTest
    if ($LASTEXITCODE -ne 0) { throw 'Desktop UI smoke test failed.' }
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'tests\desktop.test.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Desktop lifecycle tests failed.' }
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'tests\proxy-health.test.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Proxy capture health tests failed.' }
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'tests\desktop-state.test.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Desktop first-run tests failed.' }
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'tests\first-run.test.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Automatic initialization tests failed.' }
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'tests\install-registry.test.ps1')
    if ($LASTEXITCODE -ne 0) { throw 'Installation reuse tests failed.' }
    & $Node --test --test-reporter=tap (Join-Path $PSScriptRoot 'tests\portable.test.cjs')
    if ($LASTEXITCODE -ne 0) { throw 'Portable deployment regression tests failed.' }
    $helperOutput=Join-Path $PSScriptRoot '.local\kit-config'
    & $Dotnet publish (Join-Path $PSScriptRoot 'tools\kit-config\kit-config.csproj') -c Release -o $helperOutput
    if($LASTEXITCODE -ne 0){throw 'Release configuration helper build failed.'}
    $env:BA_TEST_HELPER=Join-Path $helperOutput 'kit-config.dll'
    $env:BA_TEST_DOTNET=(Get-Command $Dotnet -CommandType Application | Select-Object -First 1).Source
    & $Node --test --test-reporter=tap (Join-Path $PSScriptRoot 'tests\portable.test.cjs')
    if($LASTEXITCODE -ne 0){throw 'Release configuration helper regressions failed.'}
    & $Dotnet test (Join-Path $SourceDirectory 'Shittim-Server.Tests\Shittim-Server.Tests.csproj') -c Release `
        --filter 'FullyQualifiedName~Steam480345SdkTests|FullyQualifiedName~ClientPatchStartupModeTests|FullyQualifiedName~PermanentRaid480345Tests|FullyQualifiedName~ContentInfoModelContractTests' `
        --logger 'trx;LogFileName=steam-480345.trx' --results-directory $resultDirectory
    if ($LASTEXITCODE -ne 0) { throw 'Service regression tests failed.' }
    Write-Output 'Deployment and service regressions passed. Actual second-PC login and battle settlement still require separate acceptance.'
} finally {
    $env:BA_TEST_METADATA = $savedMetadata
    $env:BA_TEST_SOURCE = $savedSource
    $env:BA_TEST_HELPER = $savedHelper
    $env:BA_TEST_DOTNET = $savedDotnet
}
