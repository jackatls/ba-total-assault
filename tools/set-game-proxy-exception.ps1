param([switch]$Restore)
$ErrorActionPreference = 'Stop'
$private = Join-Path (Split-Path $PSScriptRoot -Parent) '.local\private'
[void](New-Item -ItemType Directory -Force -Path $private)
$backup = Join-Path $private 'proxy-exception.json'
$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
$hostName = 'public.api.nexon.com'
$settings = Get-ItemProperty -LiteralPath $key
$current = [string]$settings.ProxyOverride
if ($Restore) {
    if (-not (Test-Path -LiteralPath $backup)) { Write-Output 'No proxy exception state.'; return }
    $original = Get-Content -Raw -Encoding UTF8 -LiteralPath $backup | ConvertFrom-Json
    if ($current -eq $original.appliedValue) {
        if ($original.hadValue) { Set-ItemProperty -LiteralPath $key -Name ProxyOverride -Value $original.value }
        else { Remove-ItemProperty -LiteralPath $key -Name ProxyOverride -ErrorAction SilentlyContinue }
    } elseif ($current -ne [string]$original.value) {
        throw 'ProxyOverride was changed by another app after setup. No registry change made; see .local/private/proxy-exception.json and restore only the added host manually.'
    }
    Remove-Item -LiteralPath $backup
} else {
    $parts = @($current -split ';' | Where-Object { $_ })
    if ($parts -notcontains $hostName) { $parts += $hostName }
    $applied = $parts -join ';'
    if (Test-Path -LiteralPath $backup) {
        $original = Get-Content -Raw -Encoding UTF8 -LiteralPath $backup | ConvertFrom-Json
        if ($current -ne $original.appliedValue -and $current -ne [string]$original.value) {
            throw 'Proxy settings changed since setup. Restore/reconcile the recorded exception before configuring again.'
        }
    } else {
        @{ hadValue = ($null -ne $settings.PSObject.Properties['ProxyOverride']); value = $current; appliedValue = $applied } |
            ConvertTo-Json | Set-Content -Encoding UTF8 -LiteralPath $backup
    }
    Set-ItemProperty -LiteralPath $key -Name ProxyOverride -Value $applied
}
if (-not ('BaLocalProxyRefresh' -as [type])) {
    Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class BaLocalProxyRefresh {
    [DllImport("wininet.dll", SetLastError=true)]
    public static extern bool InternetSetOption(IntPtr h, int option, IntPtr buffer, int length);
}
'@
}
[void][BaLocalProxyRefresh]::InternetSetOption([IntPtr]::Zero,39,[IntPtr]::Zero,0)
[void][BaLocalProxyRefresh]::InternetSetOption([IntPtr]::Zero,37,[IntPtr]::Zero,0)
Write-Output 'Game host exception updated; ProxyEnable and ProxyServer left intact.'
