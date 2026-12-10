[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$GameDirectory,[int]$Width=960,[int]$Height=540,[switch]$PreferencesOnly,[switch]$Once,[string]$BackupFile,[switch]$MinimizeOnArrival)
$ErrorActionPreference='Stop'
$gameExe=Join-Path ([IO.Path]::GetFullPath($GameDirectory)) 'BlueArchive.exe'
if($Width -lt 640 -or $Width -gt 3840 -or $Height -lt 360 -or $Height -gt 2160){throw 'Unsupported window dimensions.'}
if($PreferencesOnly){
 $path='HKCU:\Software\Nexon Games\Blue Archive'
 if(-not(Test-Path -LiteralPath $path)){[void](New-Item -Path $path)}
 $values=@{'Screenmanager Resolution Width_h182942802'=$Width;'Screenmanager Resolution Height_h2627697771'=$Height;'Screenmanager Resolution Window Width_h2524650974'=$Width;'Screenmanager Resolution Window Height_h1684712807'=$Height;'Screenmanager Resolution Use Native_h1405027254'=0;'Screenmanager Resolution Use Native Default_h1405981789'=0;'Screenmanager Fullscreen mode_h3630240806'=3;'Screenmanager Fullscreen mode Default_h401710285'=3}
 if($BackupFile -and -not(Test-Path -LiteralPath $BackupFile)){
  $key=Get-Item -LiteralPath $path;$saved=@{}
  foreach($name in $values.Keys){$saved[$name]=@{exists=$name -in $key.GetValueNames();value=$key.GetValue($name)}}
  [void](New-Item -ItemType Directory -Force -Path (Split-Path $BackupFile -Parent))
  $saved|ConvertTo-Json -Depth 4|Set-Content -Encoding UTF8 -LiteralPath $BackupFile
 }
 foreach($name in $values.Keys){New-ItemProperty -LiteralPath $path -Name $name -Value $values[$name] -PropertyType DWord -Force|Out-Null}
 Write-Output 'Saved windowed display preferences.'
 return
}
Add-Type -AssemblyName System.Windows.Forms
Add-Type @'
using System;using System.Runtime.InteropServices;
public static class BaWindowLayout {
 [StructLayout(LayoutKind.Sequential)] public struct Rect {public int L,T,R,B;}
 [StructLayout(LayoutKind.Sequential)] public struct MonitorInfo {public int size; public Rect monitor,work; public uint flags;}
 [DllImport("user32.dll")] public static extern IntPtr MonitorFromWindow(IntPtr h,uint flags);
 [DllImport("user32.dll")] public static extern bool GetMonitorInfo(IntPtr monitor,ref MonitorInfo info);
 public static Rect WorkArea(IntPtr h){var info=new MonitorInfo{size=Marshal.SizeOf(typeof(MonitorInfo))};if(!GetMonitorInfo(MonitorFromWindow(h,2),ref info))throw new InvalidOperationException("Monitor query failed");return info.work;}
 [DllImport("user32.dll")] public static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
 [DllImport("user32.dll")] public static extern uint GetDpiForWindow(IntPtr h);
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h,out Rect r);
 [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h,out Rect r);
 [DllImport("user32.dll",EntryPoint="GetWindowLongPtrW")] public static extern IntPtr GetWindowLongPtr(IntPtr h,int i);
 [DllImport("user32.dll",EntryPoint="SetWindowLongPtrW",SetLastError=true)] public static extern IntPtr SetWindowLongPtr(IntPtr h,int i,IntPtr v);
 [DllImport("user32.dll")] public static extern bool AdjustWindowRectEx(ref Rect r,uint s,bool menu,uint ex);
 [DllImport("user32.dll")] public static extern bool AdjustWindowRectExForDpi(ref Rect r,uint s,bool menu,uint ex,uint dpi);
 [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h,IntPtr after,int x,int y,int w,int z,uint flags);
 [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
 [DllImport("user32.dll")] public static extern bool IsZoomed(IntPtr h);
 [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h,int command);
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 public static bool HasFrame(IntPtr h){return (GetWindowLongPtr(h,-16).ToInt64()&0x00C00000)==0x00C00000;}
 public static bool Resize(IntPtr h,int width,int height,int x,int y){
  if(IsZoomed(h))ShowWindow(h,4); // Normal window, without activating it.
  long style=GetWindowLongPtr(h,-16).ToInt64();style=(style&~0x81000000L)|0x00CF0000L;
  SetWindowLongPtr(h,-16,new IntPtr(style));
  var r=new Rect{R=width,B=height};AdjustWindowRectExForDpi(ref r,(uint)style,false,(uint)GetWindowLongPtr(h,-20).ToInt64(),GetDpiForWindow(h));
  return SetWindowPos(h,IntPtr.Zero,x,y,r.R-r.L,r.B-r.T,0x0004|0x0010|0x0020|0x0400);
 }
}
'@
[void][BaWindowLayout]::SetThreadDpiAwarenessContext([IntPtr](-4))
$deadline=[DateTime]::UtcNow.AddSeconds(90)
$selected=$null;$mutex=$null;$locked=$false;$changes=0;$lastDisplay=''
try{
 do{
  if(-not $selected){$selected=Get-Process BlueArchive -ErrorAction SilentlyContinue|Where-Object {$_.Path -eq $gameExe}|Select-Object -First 1
   if($selected){$mutex=New-Object Threading.Mutex($false,('Local\BA-Window-'+$selected.Id));try{$locked=$mutex.WaitOne(0)}catch [Threading.AbandonedMutexException]{$locked=$true};if(-not $locked){return}}}
  if($selected){
   $selected.Refresh();if($selected.HasExited){return}
   $h=$selected.MainWindowHandle
   if($MinimizeOnArrival -and $h -ne [IntPtr]::Zero){[void][BaWindowLayout]::ShowWindow($h,6);Write-Output ('Minimized for native window setup: '+$selected.Id);return}
   if($h -ne [IntPtr]::Zero -and -not [BaWindowLayout]::IsIconic($h)){
    $r=New-Object BaWindowLayout+Rect;[void][BaWindowLayout]::GetClientRect($h,[ref]$r)
    $monitor=[BaWindowLayout]::WorkArea($h)
    $area=@{X=$monitor.L;Y=$monitor.T;Width=$monitor.R-$monitor.L;Height=$monitor.B-$monitor.T;Right=$monitor.R;Bottom=$monitor.B}
    # Leave desktop space for chat even when RDP changes resolution or DPI.
    $scale=[Math]::Min(1,[Math]::Min(($area.Width*0.72)/$Width,(($area.Height*0.8)-60)/$Height))
    $targetWidth=[int][Math]::Floor($Width*$scale);$targetHeight=[int][Math]::Floor($Height*$scale)
    $display="$($area.Width)x$($area.Height):$($targetWidth)x$($targetHeight)"
    if($display -ne $lastDisplay){@{display=$display;clientWidth=$r.R;clientHeight=$r.B;watchingProcess=$selected.Id}|ConvertTo-Json -Compress|Write-Output;$lastDisplay=$display}
    $bounds=New-Object BaWindowLayout+Rect;[void][BaWindowLayout]::GetWindowRect($h,[ref]$bounds)
    if(-not [BaWindowLayout]::HasFrame($h) -or [BaWindowLayout]::IsZoomed($h) -or $r.R -gt $targetWidth+2 -or $r.B -gt $targetHeight+2 -or $bounds.L -lt $area.X -or $bounds.T -lt $area.Y -or $bounds.R -gt $area.Right -or $bounds.B -gt $area.Bottom){
     $foreground=[BaWindowLayout]::GetForegroundWindow()
     $x=$area.X+8;$y=$area.Y+8
     if(-not[BaWindowLayout]::Resize($h,$targetWidth,$targetHeight,$x,$y)){throw 'Window resize request failed.'}
     Start-Sleep -Milliseconds 250
     [void][BaWindowLayout]::GetClientRect($h,[ref]$r);$changes++
     if($r.R -gt $targetWidth+2 -or $r.B -gt $targetHeight+2){
      [void][BaWindowLayout]::ShowWindow($h,6)
      throw 'Client refused the requested small window and has been minimized. No repeated oversized resize attempts.'
     }
     @{processId=$selected.Id;clientWidth=$r.R;clientHeight=$r.B;caption=[BaWindowLayout]::HasFrame($h);foregroundUnchanged=($foreground -eq [BaWindowLayout]::GetForegroundWindow())}|ConvertTo-Json -Compress|Write-Output
    }
    if($Once){return}
   }
  }
  Start-Sleep -Milliseconds 250
 }while($selected -or [DateTime]::UtcNow -lt $deadline)
 Write-Output "Startup window check complete; adjustments: $changes."
}finally{if($locked){$mutex.ReleaseMutex()};if($mutex){$mutex.Dispose()}}
