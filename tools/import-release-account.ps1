$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot -Parent
if(Get-Process BlueArchive -ErrorAction SilentlyContinue){throw 'Close the game normally before importing the account snapshot.'}
$install=Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $root '.local\install.json')|ConvertFrom-Json
if(-not $install.releaseMode){throw 'This command is for the precompiled release package.'}
try{& (Join-Path $root 'setup.ps1') -Phase Check}catch{& (Join-Path $root 'setup.ps1') -Phase Start}
$request=[Net.HttpWebRequest]::Create('http://127.0.0.1:5000/api/admin/account/selected');$request.Proxy=$null;$request.Timeout=10000
$response=$request.GetResponse()
try{$reader=New-Object IO.StreamReader($response.GetResponseStream());try{$selected=$reader.ReadToEnd()|ConvertFrom-Json}finally{$reader.Dispose()}}finally{$response.Dispose()}
if(-not $selected.selectedAccountId){throw 'No initialized local account selected.'}
& (Join-Path $root 'setup.ps1') -Phase Stop
& $install.dotnet (Join-Path $root 'payload\max-profile\max-profile.dll') bundle import (Join-Path $root '.local\server\shittim.sqlite3') $selected.selectedAccountId (Join-Path $root 'accounts\RaidLocal-480345.b64')
if($LASTEXITCODE -ne 0){throw 'Account import failed. Services remain stopped; inspect the log.'}
@{accountId=$selected.selectedAccountId;importedAt=[DateTime]::UtcNow.ToString('o')}|ConvertTo-Json|Set-Content -Encoding UTF8 -LiteralPath (Join-Path $root '.local\account-imported.json')
Write-Output 'Account imported with backup. Click Start to start services and the game.'
