[CmdletBinding()]
param([Parameter(Mandatory=$true)][int]$GameProcessId,[int]$Width=640,[int]$Height=360,[switch]$Plan)
$ErrorActionPreference='Stop'
if($Width -lt 640 -or $Width -gt 960 -or $Height -lt 360 -or $Height -gt 540){throw 'Use a bounded small window.'}
$game=Get-Process -Id $GameProcessId -ErrorAction Stop
if($game.ProcessName -ne 'BlueArchive'){throw 'This helper only restores the selected BA window.'}
Add-Type @'
using System;using System.Runtime.InteropServices;
public static class BaSmallRestore {
 [StructLayout(LayoutKind.Sequential)] public struct Rect{public int L,T,R,B;}
 [StructLayout(LayoutKind.Sequential)] public struct Point{public int X,Y;}
 [StructLayout(LayoutKind.Sequential)] public struct Placement{public uint Length,Flags,Show;public Point Min,Max;public Rect Normal;}
 [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr c);
 [DllImport("user32.dll")] public static extern bool GetWindowPlacement(IntPtr h,ref Placement p);
 [DllImport("user32.dll")] public static extern bool SetWindowPlacement(IntPtr h,ref Placement p);
 [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h,out Rect r);
 [DllImport("user32.dll")] public static extern bool ShowWindowAsync(IntPtr h,int n);
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
 [DllImport("user32.dll",EntryPoint="GetWindowLongPtrW")] public static extern IntPtr GetStyle(IntPtr h,int n);
 [DllImport("user32.dll",EntryPoint="SetWindowLongPtrW")] public static extern IntPtr SetStyle(IntPtr h,int n,IntPtr v);
 [DllImport("user32.dll")] public static extern bool AdjustWindowRectExForDpi(ref Rect r,uint s,bool menu,uint ex,uint dpi);
}
'@
[void][BaSmallRestore]::SetThreadDpiAwarenessContext([IntPtr](-4))
$window=$game.MainWindowHandle
if($window -eq [IntPtr]::Zero){throw 'No game window yet.'}
$foreground=[BaSmallRestore]::GetForegroundWindow()
$windowStyle=([BaSmallRestore]::GetStyle($window,-16).ToInt64() -band (-bnot [long]0x81000000)) -bor [long]0x00CF0000
if(-not $Plan){[void][BaSmallRestore]::SetStyle($window,-16,[IntPtr]$windowStyle)}
$rect=New-Object BaSmallRestore+Rect;$rect.R=$Width;$rect.B=$Height
if(-not[BaSmallRestore]::AdjustWindowRectExForDpi([ref]$rect,[uint32]$windowStyle,$false,[uint32][BaSmallRestore]::GetStyle($window,-20).ToInt64(),[BaSmallRestore]::GetDpiForWindow($window))){throw 'Cannot compute window frame.'}
$placement=New-Object BaSmallRestore+Placement;$placement.Length=[Runtime.InteropServices.Marshal]::SizeOf($placement)
if(-not[BaSmallRestore]::GetWindowPlacement($window,[ref]$placement)){throw 'Cannot read window placement.'}
$placement.Flags=0;$placement.Show=4
$normal=New-Object BaSmallRestore+Rect;$normal.L=8;$normal.T=8
$normal.R=8+$rect.R-$rect.L;$normal.B=8+$rect.B-$rect.T
$placement.Normal=$normal
if($Plan){@{dpi=[BaSmallRestore]::GetDpiForWindow($window);style=[BaSmallRestore]::GetStyle($window,-16).ToInt64();requestedWidth=$Width;requestedHeight=$Height;frame=$rect;placement=$placement}|ConvertTo-Json -Depth 5;return}
if(-not[BaSmallRestore]::SetWindowPlacement($window,[ref]$placement)){throw 'Cannot restore small window.'}
foreach($delay in @(50,250,500)){
 Start-Sleep -Milliseconds $delay
 $client=New-Object BaSmallRestore+Rect
 if(-not[BaSmallRestore]::GetClientRect($window,[ref]$client) -or $client.R -ne $Width -or $client.B -ne $Height){
  [void][BaSmallRestore]::ShowWindowAsync($window,6);throw "Client size differs ($($client.R)x$($client.B)) and has been minimized."
 }
}
@{gamePid=$GameProcessId;hwnd=$window.ToInt64();width=$client.R;height=$client.B;foregroundUnchanged=($foreground -eq [BaSmallRestore]::GetForegroundWindow())}|ConvertTo-Json -Compress
