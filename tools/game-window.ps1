[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$GameDirectory,[int]$Width=1280,[int]$Height=720,[switch]$PreferencesOnly,[switch]$Once,[string]$BackupFile)
$ErrorActionPreference='Stop'
$gameExe=Join-Path ([IO.Path]::GetFullPath($GameDirectory)) 'BlueArchive.exe'
if($Width -lt 800 -or $Width -gt 3840 -or $Height -lt 600 -or $Height -gt 2160){throw 'Unsupported window dimensions.'}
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
 [DllImport("user32.dll")] public static extern bool GetClientRect(IntPtr h,out Rect r);
 [DllImport("user32.dll",EntryPoint="GetWindowLongPtrW")] public static extern IntPtr GetWindowLongPtr(IntPtr h,int i);
 [DllImport("user32.dll",EntryPoint="SetWindowLongPtrW",SetLastError=true)] public static extern IntPtr SetWindowLongPtr(IntPtr h,int i,IntPtr v);
 [DllImport("user32.dll")] public static extern bool AdjustWindowRectEx(ref Rect r,uint s,bool menu,uint ex);
 [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h,IntPtr after,int x,int y,int w,int z,uint flags);
 [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
 [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
 public static bool HasFrame(IntPtr h){return (GetWindowLongPtr(h,-16).ToInt64()&0x00C00000)==0x00C00000;}
 public static bool Resize(IntPtr h,int width,int height,int x,int y){
  long style=GetWindowLongPtr(h,-16).ToInt64();style=(style&~0x81000000L)|0x00CF0000L;
  SetWindowLongPtr(h,-16,new IntPtr(style));
  var r=new Rect{R=width,B=height};AdjustWindowRectEx(ref r,(uint)style,false,(uint)GetWindowLongPtr(h,-20).ToInt64());
  return SetWindowPos(h,IntPtr.Zero,x,y,r.R-r.L,r.B-r.T,0x0004|0x0010|0x0020|0x4000);
 }
}
'@
$deadline=[DateTime]::UtcNow.AddSeconds(90)
$selected=$null;$mutex=$null;$locked=$false;$changes=0
try{
 do{
  if(-not $selected){$selected=Get-Process BlueArchive -ErrorAction SilentlyContinue|Where-Object {$_.Path -eq $gameExe}|Select-Object -First 1
   if($selected){$mutex=New-Object Threading.Mutex($false,('Local\BA-Window-'+$selected.Id));try{$locked=$mutex.WaitOne(0)}catch [Threading.AbandonedMutexException]{$locked=$true};if(-not $locked){return}}}
  if($selected){
   $selected.Refresh();if($selected.HasExited){return}
   $h=$selected.MainWindowHandle
   if($h -ne [IntPtr]::Zero -and -not [BaWindowLayout]::IsIconic($h)){
    $r=New-Object BaWindowLayout+Rect;[void][BaWindowLayout]::GetClientRect($h,[ref]$r)
    $area=[Windows.Forms.Screen]::FromHandle($h).WorkingArea
    if(-not [BaWindowLayout]::HasFrame($h) -or $r.R -ge $area.Width -or $r.B -ge $area.Height){
     $foreground=[BaWindowLayout]::GetForegroundWindow()
     $x=$area.X+[Math]::Max(0,[int](($area.Width-$Width)/2));$y=$area.Y+[Math]::Max(0,[int](($area.Height-$Height-40)/2))
     if(-not[BaWindowLayout]::Resize($h,$Width,$Height,$x,$y)){throw 'Window resize request failed.'}
     Start-Sleep -Milliseconds 250
     [void][BaWindowLayout]::GetClientRect($h,[ref]$r);$changes++
     @{processId=$selected.Id;clientWidth=$r.R;clientHeight=$r.B;caption=[BaWindowLayout]::HasFrame($h);foregroundUnchanged=($foreground -eq [BaWindowLayout]::GetForegroundWindow())}|ConvertTo-Json -Compress|Write-Output
    }
    if($Once){return}
   }
  }
  Start-Sleep -Seconds 2
 }while([DateTime]::UtcNow -lt $deadline)
 Write-Output "Startup window check complete; adjustments: $changes."
}finally{if($locked){$mutex.ReleaseMutex()};if($mutex){$mutex.Dispose()}}
