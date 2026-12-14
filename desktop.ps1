[CmdletBinding()]
param([switch]$SmokeTest,[switch]$NoActivate,[switch]$StartOnOpen)
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[Windows.Forms.Application]::EnableVisualStyles()
$root=$PSScriptRoot;$work=Join-Path $root '.local'
. (Join-Path $root 'tools\desktop-state.ps1')
$isRelease=Test-Path -LiteralPath (Join-Path $root 'release-manifest.json')
if(-not $SmokeTest){
 $identity=[Security.Principal.WindowsIdentity]::GetCurrent()
 if(-not([Security.Principal.WindowsPrincipal]$identity).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)){
  $options=@('-NoProfile','-ExecutionPolicy','Bypass','-STA','-WindowStyle','Hidden','-File',('"'+$PSCommandPath+'"'))
  if($StartOnOpen){$options+='-StartOnOpen'}
  if($NoActivate){$options+='-NoActivate'}
  Start-Process -FilePath (Join-Path $PSHOME 'powershell.exe') -Verb RunAs -WindowStyle Hidden -ArgumentList $options | Out-Null
  return
 }
 [void](New-Item -ItemType Directory -Force -Path $work)
}
if($NoActivate){
 Add-Type -ReferencedAssemblies System.Windows.Forms -TypeDefinition 'public class BaQuietControlForm : System.Windows.Forms.Form { protected override bool ShowWithoutActivation { get { return true; } } }'
 $form=New-Object BaQuietControlForm
}else{$form=New-Object Windows.Forms.Form}
$form.Text='蔚蓝档案 · 本地控制台';$form.Size=New-Object Drawing.Size 980,760
$form.MinimumSize=$form.Size;$form.StartPosition='CenterScreen';$form.BackColor=[Drawing.Color]::FromArgb(242,247,252)
$form.Font=New-Object Drawing.Font 'Microsoft YaHei UI',10
function Label([string]$Text,[int]$X,[int]$Y,[int]$W,[int]$H){$c=New-Object Windows.Forms.Label;$c.Text=$Text;$c.SetBounds($X,$Y,$W,$H);$form.Controls.Add($c);return $c}
function Button([string]$Text,[int]$X,[int]$Y,[int]$W){$c=New-Object Windows.Forms.Button;$c.Text=$Text;$c.SetBounds($X,$Y,$W,42);$c.FlatStyle='Flat';$c.BackColor=[Drawing.Color]::White;$form.Controls.Add($c);return $c}
function Input([string]$Name,[int]$Y){[void](Label $Name 26 $Y 125 28);$c=New-Object Windows.Forms.TextBox;$c.SetBounds(158,$Y,660,28);$form.Controls.Add($c);return $c}
$title=Label '本地私服与游戏启动' 26 18 860 40;$title.Font=New-Object Drawing.Font 'Microsoft YaHei UI',20,([Drawing.FontStyle]::Bold)
[void](Label '窗口模式 1280×720 · 首次配置完成后，一键启动即可' 28 64 880 28)
$game=Input 'BA 安装目录' 106
$browse=Button '选择目录' 830 102 112
$start=Button '一键启动' 28 153 210;$start.BackColor=[Drawing.Color]::FromArgb(86,200,242)
$stop=Button '一键关闭' 254 153 210
$check=Button '检查状态' 480 153 210
$logsButton=Button '打开日志目录' 706 153 236
$status=Label '就绪：先选择含 BlueArchive.exe 的目录。' 28 210 910 32
[void](Label '关闭时会先等待游戏正常退出，再停本地服务；若有游戏内确认框，请确认。' 28 246 910 30)
$advanced=New-Object Windows.Forms.GroupBox;$advanced.Text='首次使用 / 工具路径';$advanced.SetBounds(26,286,916,214);$form.Controls.Add($advanced)
$inputs=@{}
$names=@('SteamExe','Git','Dotnet','Node','Mitmdump');$captions=@('Steam','Git','.NET SDK','Node.js','mitmdump')
for($i=0;$i -lt $names.Count;$i++){
 $l=New-Object Windows.Forms.Label;$l.Text=$captions[$i];$l.SetBounds(14,28+$i*30,92,24);$advanced.Controls.Add($l)
 $t=New-Object Windows.Forms.TextBox;$t.SetBounds(110,25+$i*30,570,27);$advanced.Controls.Add($t);$inputs[$names[$i]]=$t
 if($isRelease -and $names[$i] -in @('Git','Node')){$l.Visible=$false;$t.Visible=$false}
 if($isRelease -and $names[$i] -eq 'Dotnet'){$l.Text='.NET 运行时'}
}
if($isRelease){
 $runtimeLink=New-Object Windows.Forms.Button;$runtimeLink.Text='缺少运行时？打开微软 .NET 10 安装页面';$runtimeLink.SetBounds(110,55,570,27);$advanced.Controls.Add($runtimeLink)
 $runtimeLink.Add_Click({Start-Process 'https://dotnet.microsoft.com/download/dotnet/10.0'})
 $runtimeNote=New-Object Windows.Forms.Label;$runtimeNote.Text='需要 .NET Runtime 和 ASP.NET Core Runtime，均选择 Windows x64。';$runtimeNote.SetBounds(110,115,570,30);$advanced.Controls.Add($runtimeNote)
}
$prepare=New-Object Windows.Forms.Button;$prepare.Text='1. 准备文件';$prepare.SetBounds(704,26,192,42);$advanced.Controls.Add($prepare)
$read=New-Object Windows.Forms.Button;$read.Text='2. 读取本机数据';$read.SetBounds(704,82,192,42);$advanced.Controls.Add($read)
$configure=New-Object Windows.Forms.Button;$configure.Text='3. 完成配置';$configure.SetBounds(704,138,192,42);$advanced.Controls.Add($configure)
$hint=Label '首次流程：准备文件 → 从 Steam 启动原版至登录页 → 读取本机数据 → 关闭游戏 → 完成配置。' 28 507 910 45
$import=$null
if($isRelease){
 $hint.Width=670
 $import=Button '导入满配账号' 716 507 226
 $import.Add_Click({if([Windows.Forms.MessageBox]::Show('会先备份，再将当前本地账号的养成、库存、货币和编队替换为仓库快照。请先退出游戏。继续吗？','导入账号','YesNo','Question') -eq 'Yes'){Begin-Action 'ImportAccount'}})
}
$output=New-Object Windows.Forms.TextBox;$output.SetBounds(28,556,914,150);$output.Multiline=$true;$output.ScrollBars='Vertical';$output.ReadOnly=$true;$output.Font=New-Object Drawing.Font 'Consolas',9;$form.Controls.Add($output)
$stateFile=Join-Path $work 'desktop-fields.json'
if(Test-Path -LiteralPath $stateFile){$saved=Get-Content -Raw -Encoding UTF8 -LiteralPath $stateFile|ConvertFrom-Json;$game.Text=$saved.gameDirectory;foreach($n in $names){$inputs[$n].Text=$saved.$n}}
foreach($n in @('Git','Dotnet','Node','Mitmdump')){if(-not $inputs[$n].Text){$command=Get-Command $n -CommandType Application -ErrorAction SilentlyContinue|Select-Object -First 1;if($command){$inputs[$n].Text=$command.Source}else{$inputs[$n].Text=$n.ToLower()}}}
if($isRelease){
 $inputs.Mitmdump.Text=Join-Path $root 'payload\mitmdump.exe';$inputs.Mitmdump.ReadOnly=$true
 if($inputs.Dotnet.Text -eq 'dotnet'){
  $registered=(Get-ItemProperty 'HKLM:\SOFTWARE\dotnet\Setup\InstalledVersions\x64' -ErrorAction SilentlyContinue).InstallLocation
  foreach($candidate in @((Join-Path "$env:ProgramFiles" 'dotnet\dotnet.exe'),$(if($registered){Join-Path $registered 'dotnet.exe'}))){if($candidate -and (Test-Path -LiteralPath $candidate)){$inputs.Dotnet.Text=$candidate;break}}
 }
}
if(-not $inputs.SteamExe.Text){$inputs.SteamExe.Text=(Get-ItemProperty 'HKCU:\Software\Valve\Steam' -ErrorAction SilentlyContinue).SteamExe}
$existingFile=Join-Path $work 'desktop-existing.json'
if(Test-Path -LiteralPath $existingFile){
 $existing=Get-Content -Raw -Encoding UTF8 -LiteralPath $existingFile|ConvertFrom-Json
 $game.Text=$existing.gameDirectory;$inputs.SteamExe.Text=$existing.steamExe;$inputs.Dotnet.Text=$existing.dotnet;$inputs.Mitmdump.Text=$existing.mitmdump
 $status.Text='已接入本机可用实例，可直接一键启动 / 关闭。';$advanced.Enabled=$false;$hint.Text='当前使用已验证的本机配置。换电脑时将自动显示首次配置流程。'
}elseif(Test-Path -LiteralPath (Join-Path $work 'install.json')){
 $install=Get-Content -Raw -Encoding UTF8 -LiteralPath (Join-Path $work 'install.json')|ConvertFrom-Json
 if(-not $game.Text){$game.Text=$install.gameDirectory}
 foreach($n in @('Git','Dotnet','Node','Mitmdump')){if($install.$n){$inputs[$n].Text=$install.$n}}
}
$script:job=$null;$script:jobLog=$null;$script:jobErr=$null;$script:action=$null
$buttons=@($start,$stop,$check,$prepare,$read,$configure,$browse)
if($import){$buttons+=@($import)}
function Refresh-SetupState {
 $state=Get-DesktopSetupState $root
 $start.Text=if($state.stage -eq 'Ready'){'一键启动'}elseif($isRelease){'一键初始化并启动'}else{'完成首次配置后启动'}
 $read.Enabled=$state.stage -ne 'Prepare'
 $configure.Enabled=$state.stage -in @('Configure','Ready')
 $stop.Enabled=Test-DesktopCanStop $root
 if($import){$import.Enabled=$state.stage -eq 'Ready' -and -not(Test-Path -LiteralPath $existingFile)}
 if(Test-Path -LiteralPath $existingFile){$advanced.Enabled=$false}
 if($state.stage -ne 'Ready'){$hint.Text=if($isRelease){'首次启动会自动准备运行时和本机配置，并导入默认满配账号。若 Steam/游戏弹出确认，请手动确认。'}else{$state.message}}
 return $state
}
$initialState=Refresh-SetupState;$status.Text=$initialState.message
function Begin-Action([string]$Action){
 if($script:job){return}
 if($Action -in @('Prepare','Start') -and (-not $game.Text -or -not(Test-Path -LiteralPath (Join-Path $game.Text 'BlueArchive.exe')))){$status.Text='目录不正确：请选择含 BlueArchive.exe 的文件夹。';return}
 $data=@{action=$Action;gameDirectory=$game.Text}
 foreach($n in $names){$data[$n]=$inputs[$n].Text}
 $data|ConvertTo-Json|Set-Content -Encoding UTF8 -LiteralPath $stateFile
 $operation=[Guid]::NewGuid().ToString('N')
 $requestFile=Join-Path $work ('desktop-request-'+$operation+'.json');$data|ConvertTo-Json|Set-Content -Encoding UTF8 -LiteralPath $requestFile
 $script:jobLog=Join-Path $work ('logs\desktop-'+$operation+'.stdout.log');$script:jobErr=Join-Path $work ('logs\desktop-'+$operation+'.stderr.log')
 [void](New-Item -ItemType Directory -Force -Path (Join-Path $work 'logs'))
 $script:action=$Action;$status.Text='正在执行，请稍候…';$output.Clear();foreach($b in $buttons){$b.Enabled=$false}
 $worker=Join-Path $root 'tools\desktop-worker.ps1'
 try{
  $script:job=Start-Process powershell.exe -ArgumentList @('-NoProfile','-ExecutionPolicy','Bypass','-File',('"'+$worker+'"'),'-RequestFile',('"'+$requestFile+'"')) -WindowStyle Hidden -PassThru -RedirectStandardOutput $script:jobLog -RedirectStandardError $script:jobErr
  $null=$script:job.Handle
 }catch{$status.Text='无法启动操作：'+$_.Exception.Message;foreach($b in $buttons){$b.Enabled=$true};if(Test-Path -LiteralPath $existingFile){$advanced.Enabled=$false}}
}
$browse.Add_Click({$d=New-Object Windows.Forms.FolderBrowserDialog;$d.Description='选择含 BlueArchive.exe 的文件夹';if($d.ShowDialog() -eq 'OK'){$game.Text=$d.SelectedPath};$d.Dispose()})
$start.Add_Click({Begin-Action 'Start'});$stop.Add_Click({Begin-Action 'Stop'});$check.Add_Click({Begin-Action 'Check'})
$prepare.Add_Click({Begin-Action 'Prepare'});$read.Add_Click({Begin-Action 'ReadKey'});$configure.Add_Click({Begin-Action 'Configure'})
$logsButton.Add_Click({$p=Join-Path $work 'logs';[void](New-Item -ItemType Directory -Force -Path $p);Start-Process explorer.exe -ArgumentList ('"'+$p+'"')})
$timer=New-Object Windows.Forms.Timer;$timer.Interval=600
$timer.Add_Tick({
 if(-not $script:job){return}
 $text='';foreach($p in @($script:jobLog,$script:jobErr)){if(Test-Path -LiteralPath $p){$text+=(Get-Content -Encoding UTF8 -LiteralPath $p -Tail 45 -ErrorAction SilentlyContinue|Out-String)}}
 if($output.Text -ne $text){$output.Text=$text;$output.SelectionStart=$output.TextLength;$output.ScrollToCaret()}
 if($script:job.HasExited){
  $script:job.WaitForExit();$ok=$script:job.ExitCode -eq 0
  $status.Text=if($ok){'操作完成。'}else{'操作未完成，请看下方原因；现有存档保留。'}
  $script:job.Dispose();$script:job=$null;foreach($b in $buttons){$b.Enabled=$true}
  if(Test-Path -LiteralPath $existingFile){$advanced.Enabled=$false}
  $next=Refresh-SetupState;if($ok -and $next.stage -ne 'Ready'){$status.Text=$next.message}
 }
})
$form.Add_FormClosing({param($sender,$e) if($script:job){$e.Cancel=$true;$status.Text='操作仍在执行，请完成后再关闭控制台。'}})
if($SmokeTest){@{controls=$form.Controls.Count;buttons=$buttons.Count;windowed=$true;canSelectDirectory=$true;showsWindow=$false;setupStage=$initialState.stage;primaryButton=$start.Text;nextAction=$initialState.action}|ConvertTo-Json;$timer.Dispose();$form.Dispose();return}
if($StartOnOpen -and $initialState.stage -eq 'Ready' -and $game.Text -and
    (Test-Path -LiteralPath (Join-Path $game.Text 'BlueArchive.exe') -PathType Leaf)){
 $form.Add_Shown({Begin-Action 'Start'})
}
$timer.Start();try{if($NoActivate){[Windows.Forms.Application]::Run($form)}else{[void]$form.ShowDialog()}}finally{$timer.Stop();$timer.Dispose();$form.Dispose()}
