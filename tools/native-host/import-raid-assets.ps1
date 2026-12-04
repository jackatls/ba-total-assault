param(
    [Parameter(Mandatory=$true)][string]$Client,
    [Parameter(Mandatory=$true)][string]$Output
)
$ErrorActionPreference = 'Stop'
# Requires a logged-in windowed client and an already started control bridge.
# Never starts the game, changes the roster, or enters a live battle.
if (-not (Test-Path -LiteralPath $Output)) { New-Item -ItemType Directory -Path $Output | Out-Null }
$catalog = Join-Path $Output 'catalog.json'
$selections = Join-Path $Output 'asset-selections.json'
$assets = Join-Path $Output 'assets-cache'
if (-not (Test-Path -LiteralPath $catalog)) {
    & node (Join-Path $PSScriptRoot 'capture-raid-catalog.cjs') $catalog
    if ($LASTEXITCODE -ne 0) { throw 'Native raid catalog capture failed' }
}
if (-not (Test-Path -LiteralPath $selections)) {
    & python (Join-Path $PSScriptRoot 'plan-raid-assets.py') --catalog $catalog --client $Client --output $selections
    if ($LASTEXITCODE -ne 0) { throw 'Raid resource selection failed' }
}
& node (Join-Path $PSScriptRoot 'capture-assets.cjs') $selections $assets --resume --continue-on-error
if ($LASTEXITCODE -ne 0) { throw 'Some resources failed; inspect assets-cache/manifest.json and rerun to retry' }
Write-Output 'Raid scene resources cached. Combat data closure and per-Boss equivalence still require validation.'
