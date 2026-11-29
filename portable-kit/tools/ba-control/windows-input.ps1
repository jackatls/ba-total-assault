param([int]$GamePid)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @'
using System;using System.Drawing;using System.Drawing.Imaging;using System.Runtime.InteropServices;using System.Threading;using System.Collections.Generic;
public static class BAWindowsInput {
 [StructLayout(LayoutKind.Sequential)] public struct POINT {public int X,Y;}
 [StructLayout(LayoutKind.Sequential)] public struct RECT {public int L,T,R,B;}
 [StructLayout(LayoutKind.Sequential)] public struct MOUSEINPUT {public int dx,dy;public uint mouseData,dwFlags,time;public UIntPtr extra;}
 [StructLayout(LayoutKind.Sequential)] public struct KEYBDINPUT {public ushort vk,scan;public uint flags,time;public UIntPtr extra;}
 [StructLayout(LayoutKind.Explicit)] public struct UNION {[FieldOffset(0)] public MOUSEINPUT mouse;[FieldOffset(0)] public KEYBDINPUT key;}
 [StructLayout(LayoutKind.Sequential)] public struct INPUT {public uint type;public UNION data;}
 [DllImport("user32.dll",SetLastError=true)] static extern uint SendInput(uint n,INPUT[] inputs,int size);
 [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
 [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr h,out RECT r);
 [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h,ref POINT p);
 [DllImport("user32.dll")] static extern bool IsWindow(IntPtr h);
 [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
 [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h,int cmd);
 [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
 [DllImport("user32.dll")] static extern IntPtr WindowFromPoint(POINT p);
 [DllImport("user32.dll")] static extern IntPtr GetAncestor(IntPtr h,uint flag);
 [DllImport("user32.dll")] static extern short GetAsyncKeyState(int key);
 [DllImport("user32.dll")] static extern int GetSystemMetrics(int n);
 [DllImport("user32.dll")] static extern uint MapVirtualKey(uint code,uint mapType);
 [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint pid);
 public delegate bool EnumProc(IntPtr h,IntPtr p);
 [DllImport("user32.dll")] static extern bool EnumWindows(EnumProc cb,IntPtr p);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int GetClassName(IntPtr h,System.Text.StringBuilder s,int n);
 static IntPtr window;static volatile bool cancelled,closed;static Thread watcher;static readonly object sync=new object();static readonly HashSet<ushort> held=new HashSet<ushort>();static bool mouseHeld;
 public static void Init(int pid){SetProcessDPIAware();EnumWindows((h,p)=>{uint id;GetWindowThreadProcessId(h,out id);var s=new System.Text.StringBuilder(256);GetClassName(h,s,256);if(id==pid&&s.ToString()=="UnityWndClass"){window=h;return false;}return true;},IntPtr.Zero);if(window==IntPtr.Zero)throw new Exception("GAME_WINDOW_NOT_FOUND");watcher=new Thread(()=>{while(!closed){if((GetAsyncKeyState(0x78)&0x8000)!=0){cancelled=true;Release();}Thread.Sleep(10);}});watcher.IsBackground=true;watcher.Start();}
 public static void Guard(){if(cancelled)throw new Exception("F9_CANCELLED");if(!IsWindow(window)||IsIconic(window))throw new Exception("GAME_WINDOW_UNAVAILABLE");if(GetForegroundWindow()!=window)throw new Exception("GAME_NOT_FOREGROUND");}
 public static int[] Geometry(){RECT r;if(!GetClientRect(window,out r))throw new Exception("WINDOW_RECT_FAILED");POINT p=new POINT();if(!ClientToScreen(window,ref p))throw new Exception("WINDOW_ORIGIN_FAILED");return new int[]{p.X,p.Y,r.R-r.L,r.B-r.T};}
 public static bool Foreground(){return GetForegroundWindow()==window;}
 public static void Focus(){if(cancelled)throw new Exception("F9_CANCELLED");if(IsIconic(window))ShowWindow(window,9);SetForegroundWindow(window);Thread.Sleep(150);Guard();}
 static void Send(INPUT i){if(SendInput(1,new INPUT[]{i},Marshal.SizeOf(typeof(INPUT)))!=1)throw new Exception("SENDINPUT_FAILED_"+Marshal.GetLastWin32Error());}
 static void Move(int x,int y){var g=Geometry();if(x<0||y<0||x>=g[2]||y>=g[3])throw new Exception("OUTSIDE_CLIENT");POINT p=new POINT{X=g[0]+x,Y=g[1]+y};if(GetAncestor(WindowFromPoint(p),2)!=window)throw new Exception("TARGET_OCCLUDED");int l=GetSystemMetrics(76),t=GetSystemMetrics(77),w=GetSystemMetrics(78),h=GetSystemMetrics(79);INPUT i=new INPUT();i.data.mouse.dx=(int)Math.Round((p.X-l)*65535.0/(w-1));i.data.mouse.dy=(int)Math.Round((p.Y-t)*65535.0/(h-1));i.data.mouse.dwFlags=0x8000|0x4000|1;Send(i);}
 public static void Click(int x,int y,int holdMs){if(holdMs<20||holdMs>500)throw new Exception("INVALID_HOLD_DURATION");Guard();lock(sync){Guard();Move(x,y);}Thread.Sleep(20);lock(sync){Guard();INPUT i=new INPUT();i.data.mouse.dwFlags=2;Send(i);mouseHeld=true;}Thread.Sleep(holdMs);lock(sync){INPUT i=new INPUT();i.data.mouse.dwFlags=4;Send(i);mouseHeld=false;}Guard();}
 static INPUT KeyInput(ushort key,bool up){INPUT i=new INPUT();i.type=1;i.data.key.scan=(ushort)MapVirtualKey(key,0);i.data.key.flags=8u|(up?2u:0u);return i;}
 public static void Key(int key,int holdMs){if(holdMs<20||holdMs>500)throw new Exception("INVALID_HOLD_DURATION");if(key<1||key>254||key==0x78)throw new Exception("INVALID_KEY");Guard();lock(sync){Guard();Send(KeyInput((ushort)key,false));held.Add((ushort)key);}Thread.Sleep(holdMs);lock(sync){Send(KeyInput((ushort)key,true));held.Remove((ushort)key);}Guard();}
 public static void Release(){lock(sync){if(mouseHeld){INPUT i=new INPUT();i.data.mouse.dwFlags=4;Send(i);mouseHeld=false;}foreach(ushort k in held){Send(KeyInput(k,true));}held.Clear();}}
 public static byte[] Capture(int x,int y,int w,int h){Guard();var g=Geometry();if(x<0||y<0||w<=0||h<=0||x+w>g[2]||y+h>g[3])throw new Exception("INVALID_CAPTURE_RECT");using(var b=new Bitmap(w,h,PixelFormat.Format32bppArgb)){using(var graphics=Graphics.FromImage(b)){graphics.CopyFromScreen(g[0]+x,g[1]+y,0,0,new Size(w,h),CopyPixelOperation.SourceCopy);}Guard();var bits=b.LockBits(new Rectangle(0,0,w,h),ImageLockMode.ReadOnly,PixelFormat.Format32bppArgb);try{byte[] bytes=new byte[w*h*4];for(int row=0;row<h;row++)Marshal.Copy(IntPtr.Add(bits.Scan0,row*bits.Stride),bytes,row*w*4,w*4);return bytes;}finally{b.UnlockBits(bits);}}}
 public static void Close(){closed=true;Release();if(watcher!=null)watcher.Join(100);}
}
'@
try {
 [BAWindowsInput]::Init($GamePid)
 while($null -ne ($line=[Console]::ReadLine())){
  try {
   $q=$line|ConvertFrom-Json
   switch($q.op){
    'status' {$result=@{geometry=[BAWindowsInput]::Geometry();foreground=[BAWindowsInput]::Foreground()}}
    'guard' {[BAWindowsInput]::Guard();$result=@{ready=$true}}
    'focus' {[BAWindowsInput]::Focus();$result=@{focused=$true}}
    'release' {[BAWindowsInput]::Release();$result=@{released=$true}}
    'click' {$hold=if($q.holdMs){[int]$q.holdMs}else{40};[BAWindowsInput]::Click([int]$q.x,[int]$q.y,$hold);$result=@{backend='Windows.SendInput';x=$q.x;y=$q.y}}
    'key' {$hold=if($q.holdMs){[int]$q.holdMs}else{60};[BAWindowsInput]::Key([int]$q.key,$hold);$result=@{backend='Windows.SendInput';key=$q.key}}
    'capture' {$bytes=[BAWindowsInput]::Capture([int]$q.x,[int]$q.y,[int]$q.width,[int]$q.height);$result=@{width=$q.width;height=$q.height;bgra=[Convert]::ToBase64String($bytes)}}
    default {throw 'UNKNOWN_INPUT_OPERATION'}
   }
   @{id=$q.id;ok=$true;result=$result}|ConvertTo-Json -Compress -Depth 6
  } catch {@{id=$q.id;ok=$false;error=$_.Exception.GetBaseException().Message}|ConvertTo-Json -Compress}
 }
} finally {[BAWindowsInput]::Close()}
