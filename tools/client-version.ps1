function Assert-LocalClientVersion([string]$WorkDirectory,$Status){
    # Original 480345 installations predate the clientVersion field.
    $expected='1.96.480345'
    $statePath=Join-Path $WorkDirectory 'private\gateway-key-state.json'
    if(Test-Path -LiteralPath $statePath -PathType Leaf){
        $saved=Get-Content -Raw -Encoding UTF8 -LiteralPath $statePath | ConvertFrom-Json
        if($null -eq $saved){throw 'Empty installation record'}
        if($saved.PSObject.Properties['clientVersion']){
            $expected=$saved.clientVersion
            if($expected -isnot [string] -or $expected -notin @('1.96.480345','1.96.485453','1.96.491433')){
                throw 'Unrecognized installation version. Check the existing deployment before starting.'
            }
        }
    }
    if($null -eq $Status -or $Status.gameVersion -isnot [string] -or $Status.gameVersion -ne $expected){
        throw "Server version does not match the configured client ($expected)."
    }
}
