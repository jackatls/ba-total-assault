param([switch]$Restore)
$ErrorActionPreference = 'Stop'
$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings'
$backup = 'E:\bawork\analysis\private\game-proxy-exception-backup.json'
$settings = Get-ItemProperty -LiteralPath $key
if ($Restore) {
    $original = Get-Content -Raw -LiteralPath $backup | ConvertFrom-Json
    if ($original.hadValue) {
        Set-ItemProperty -LiteralPath $key -Name ProxyOverride -Value $original.value
    } else {
        Remove-ItemProperty -LiteralPath $key -Name ProxyOverride -ErrorAction SilentlyContinue
    }
} else {
    if (-not (Test-Path -LiteralPath $backup)) {
        @{ hadValue = ($null -ne $settings.PSObject.Properties['ProxyOverride']); value = $settings.ProxyOverride } | ConvertTo-Json | Set-Content -Encoding UTF8 -LiteralPath $backup
    }
    $parts = @($settings.ProxyOverride -split ';' | Where-Object { $_ })
    if ($parts -notcontains 'public.api.nexon.com') { $parts += 'public.api.nexon.com' }
    Set-ItemProperty -LiteralPath $key -Name ProxyOverride -Value ($parts -join ';')
}
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class GameProxyRefresh {
    [DllImport("wininet.dll", SetLastError=true)]
    public static extern bool InternetSetOption(IntPtr h, int option, IntPtr buffer, int length);
}
'@
[void][GameProxyRefresh]::InternetSetOption([IntPtr]::Zero,39,[IntPtr]::Zero,0)
[void][GameProxyRefresh]::InternetSetOption([IntPtr]::Zero,37,[IntPtr]::Zero,0)
$after = Get-ItemProperty -LiteralPath $key
@{ restored = [bool]$Restore; proxyEnabled = $after.ProxyEnable; proxyServerUnchanged = ($settings.ProxyServer -eq $after.ProxyServer); gameExceptionPresent = ('public.api.nexon.com' -in @($after.ProxyOverride -split ';')) } | ConvertTo-Json
