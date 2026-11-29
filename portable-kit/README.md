# Blue Archive Steam 本地私服：480345 复现步骤

当前机器已实际进入 `RaidLocal` 私服账号大厅、学生列表和模拟总力战实际战斗，用户已确认。真实客户端的中途退出结算及放弃请求也已返回成功。**胜利结算、重登后的战绩和完整的第二台电脑端到端验收尚未完成。** 自动检查通过代表服务和配置就绪，不能代替游戏画面的验收。

本方案保留 Steam 正常启动，只替换客户端 metadata 中三个网关 RSA 公钥片段，并把指定游戏服务请求导向本机。服务端以 `--skip-client-patches` 运行，避免上游其他自动客户端修改混入这套方案。

## 桌面控制台：选择目录，一键开关

群内分发请使用 `build-release.ps1` 生成的 Windows x64 ZIP，先读 `RELEASE-README.txt`。ZIP 附带已编译的服务端、账号导入工具、mitmdump 和打好补丁的上游源码，不要求接收者安装 Git、Node.js 或 .NET SDK；需要 .NET Runtime 10 x64 和 ASP.NET Core Runtime 10 x64。分发版 GUI 提供运行时下载入口与「导入满配账号」，缺少运行时会明确提示。以下 Git/SDK/Node.js 步骤供源码构建者使用。

维护者构建分发包：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build-release.ps1 -Dotnet 'dotnet' -Git 'git' -Mitmdump '实际的mitmdump.exe路径' -OutputDirectory 'D:\BA-releases'
```

构建使用 `.local/source` 中已应用三个补丁的源码。发布脚本不复制已使用的 `.local`、原始数据库或私钥，服务密钥和代理 CA 由收件人在首次配置时生成。源码副本位于 ZIP 的 `source/Shittim-Server`，固定上游版本和补丁可追溯；账号导入只使用随包白名单快照。解压后可检查 `release-manifest.json` 的文件校验值。

双击仓库根目录的 `Launch-BA-Local.cmd`。控制台会申请管理员权限，请使用运行 Steam 的同一 Windows 用户。

分发版现在可以直接选择游戏目录并点击「一键初始化并启动」：自动复用或下载本目录专用 .NET 运行时，准备服务文件，启动原版并等待本机数据读取，正常关闭原版，配置本机证书和连接，首次导入默认满配账号，再启动私服游戏。Steam/游戏要求的人工确认仍由用户完成。失败会保留阶段供重试，已经导入的账号不会因日常启动再次被覆盖；原有已配置实例也不会自动重置账号。下方三步按钮保留供手动排查。

- 在 BA 安装目录框粘贴路径，或点击「选择目录」，选择包含 `BlueArchive.exe` 的文件夹。
- 首次使用填写工具路径，依次点击「1. 准备文件」→ 自己从 Steam 启动原始游戏至标题/账号页 →「2. 读取本机数据」→ 正常退出游戏 →「3. 完成配置」。具体条件和失败排查见后文；首次步骤不能仅靠输入目录跳过。
- 配置完成后点击「一键启动」：等待服务和代理就绪，再通过 Steam 请求以 1280×720 窗口启动游戏。已有游戏不会重复启动或主动置前。启动游戏本身仍可能按 Steam/游戏行为显示窗口。
- 「一键关闭」先请求游戏正常关闭，等待进程和本次游戏的关联组件退出，然后停止本地代理和服务；Steam 保持运行。建议先从战斗回到大厅。游戏确认框需要自己确认；45 秒仍未退出会保留服务并报告失败，不强杀游戏。
- 「检查状态」及操作日志帮助定位失败；关闭控制台窗口本身不会停掉游戏或服务。

账号快照已随仓库提供，新电脑按后文「导入已提交的满配账号快照」导入；首次配置不会自动覆盖账号。偶发 NGS/启动 Loading 尚未完全定位，GUI 不代表该问题已消除。

旧部署若补丁版本不同，Prepare 会明确拒绝静默复用旧二进制。请使用新目录部署并导入账号，保留旧目录作回退；不要覆盖旧部署的密钥、配置和数据库。

## 固定版本与准备条件

| 项目 | 本次验证组合 |
| --- | --- |
| 平台 | Windows x64，Steam 正常运行，拥有管理员权限 |
| 游戏 | Steam app `3557620`，build `26858948`，客户端 `1.96.480345` |
| 原始 metadata SHA-256 | `dabc629e989728a8083ec9eac551e07aa41406d55facd535c071a4dd860ce3b0` |
| 上游 | [Neoexm/Shittim-Server](https://github.com/Neoexm/Shittim-Server)，固定提交 `5f3910ea44a8798c213ea12a3e85f182194f92c6` |
| .NET SDK | `10.0.404`，需要 SDK，不只是 Runtime |
| Node.js | 本机 `26.13.1`，脚本最低要求 22 |
| mitmproxy / mitmdump | `12.2.3`，需要支持 Windows 的 `local:BlueArchive.exe` 捕获模式 |
| Git | Git for Windows |

请从各工具官方发行渠道安装上述工具，并让 `git`、`dotnet`、`node`、`mitmdump` 可在 PowerShell 中运行。首次构建需要联网访问 GitHub 和 NuGet。游戏需完整下载，先保留一份自己合法安装的匹配版本原始文件。**新电脑下载的最新版若已不同，本脚本会拒绝修改，不能用改版本号的方法混过检查。** 本仓库不包含游戏本体、游戏数据、数据表密钥或证书私钥。

进入 Steam 游戏“管理 → 浏览本地文件”得到 `BlueArchive.exe` 所在目录。新部署使用独立仓库目录，不要覆盖本机正在运行的旧 `runtime`。

```powershell
git clone https://github.com/jackatls/ba-total-assault.git
cd ba-total-assault
```

仓库是私有的，克隆时使用有权限的 GitHub 账号。后续在仓库根目录执行命令。使用**运行 Steam 的同一个 Windows 用户**打开管理员 PowerShell；不要切换成另一个管理员账号，否则修改的是另一个人的系统代理设置。脚本不会自动切换游戏窗口。

## 1. 准备服务端、资源和本机密钥对

把路径换成自己的游戏目录：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -Phase Prepare -GameDirectory 'D:\SteamLibrary\steamapps\common\BlueArchive'
```

工具未加入 PATH 时，可在同一条 `Prepare` 命令后追加自己的可执行文件路径：

```powershell
-Git 'D:\Tools\Git\cmd\git.exe' -Dotnet 'D:\Tools\dotnet\dotnet.exe' -Node 'D:\Tools\node\node.exe' -Mitmdump 'D:\Tools\mitmproxy\mitmdump.exe'
```

Prepare 会固定上游提交，依次应用本仓库三个补丁（SDK、身份适配、模拟总力战），编译服务端和只读密钥提取工具，生成本机专用 RSA-4096 密钥对，并从游戏复制以下四个必要资源到 `.local/server/Resources/Custom`：

```text
BlueArchive_Data/StreamingAssets/PUB/Resource/
  Preload/TableBundles/ExcelDB.db
  Preload/TableBundles/Excel.zip
  GameData/TableBundles/HexaMap.zip
  GameData/TableBundles/TableBoardMapData.zip
```

它还配置本机 API `5000`、网关 `5100`、版本 `480345-local`、自定义数据表，以及各地区到本机的地址。此步骤不安装证书、不写游戏目录、不改系统代理。

## 2. 从本机运行中的原始游戏读取数据表密钥

先通过 Steam 启动**原始游戏**，等到标题或账号关联界面，让初始化完成。此时不要启动本地捕获代理，也不要先改公钥。在管理员 PowerShell 执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -Phase ReadKey
```

工具复用上游 `Tools/ExcelDbKeyTool/RunningClient.cs`，只读访问游戏进程，并使用游戏自己的 ExcelDB 验证结果。密钥保存在 `.local/private/exceldb-key.txt`，不会输出值。看到 `Key validated` 后，**正常退出游戏**。

如果提示找不到密钥对象，让游戏继续完成初始化后重试；确认读取工具和游戏属于同一用户，并以管理员身份运行。若机器无法正常运行匹配的原始客户端，此步骤尚未满足，不能跳过后继续。已经自行保留的同版本有效密钥也可放入该文件，由服务端启动时验证。

## 3. 配置证书、公钥和代理例外

确保游戏已退出，执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -Phase Configure
```

脚本会：

1. 检查客户端版本和公钥替换计划，保存完整原始 metadata 备份。
2. 在 `.local/mitmproxy` 生成这台部署专用的代理 CA，将其公共证书导入本机受信任根证书库，并记录是否原先已存在。
3. 按上游方法替换 `global-metadata.dat` 中长度为 `272 / 272 / 255` 的三个公钥片段；应用后校验完整文件哈希。
4. 在当前 Windows 用户 `ProxyOverride` 中加入 `public.api.nexon.com`，保存原值，刷新 WinINet 设置。保留 `ProxyEnable`、`ProxyServer`。

最后一步是这次 **Invalid authentication (5001)** 的关键：原先部分 Unity 请求绕过游戏进程捕获，经系统代理到达官方 `getPolicyList.nx`，官方无法接受本地会话。加入例外并重启游戏后，`enterToy.nx`、`getPolicyList.nx`、`getUserInfo.nx` 才实际到达本地服务，随后进入大厅。

若使用 PAC、TUN 或其他代理软件且仍绕过捕获，还需在该软件规则中让 `public.api.nexon.com` 走 DIRECT；这类环境不在本机已验证组合内。以代理日志是否出现上述请求为判断依据。

## 4. 启动并进入私服

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -Phase Start
```

脚本后台启动服务端和 mitmdump，检测端口占用，等待服务可用。如果还没有选定账号，会创建或复用 `RaidLocal`，调用完整账号初始化并选定真实 ID，验证至少存在初始角色。不会把本机的账号 ID `2` 写死给其他电脑。

看到 `Running. Selected local account...` 后，**自己从 Steam 启动游戏**。如果出现账号关联页面，选择 **Play without Account Linking**。出现地区选项时可选 Asia；本地配置中的这些地区都指向同一台本地服务，并不是连接对应地区的官方账号。

建议使用本次成功方式的可迁移启动入口，它从注册表找到 Steam 并保存当前 Unity 日志：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\start-client.ps1
```

Steam 路径未注册时追加 `-SteamExe '实际的steam.exe路径'`；追加 `-Plan` 只展示启动计划，不开窗口。此入口仅在你主动运行时启动游戏，后台诊断不会自动调用它。它不保证消除偶发的 NGS 140/0，相关验收和排查记录见下文。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -Phase Check
```

Check 只读检查服务状态、选中账号和初始角色、公钥匹配、证书信任及代理例外，保存 `.local/check.json`。它不会发送模拟登录请求重置游戏会话。验收应看到：实际进入选中账号大厅、角色正常显示；总力战还需另行验证进场、操作、结算和重新登录后的存档。

重新登录：正常退出游戏，再从 Steam 启动；服务端和代理保持运行。平时开机后，管理员 PowerShell 执行 `Start` 即可，不必重做 Prepare、ReadKey 或 Configure。

## 5. 停止、恢复和迁移

先退出游戏，再停止本套脚本启动的进程：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -Phase Stop
```

返回官方环境前执行完整恢复：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -Phase Restore
```

Restore 停止本套服务，用原始备份恢复 metadata，只在当前文件仍匹配已知哈希时写入；还原代理例外，并移除本套安装、此前不存在的 CA 信任。它保留本地账号、密钥和备份。再次使用私服时执行 `Configure` → `Start`。

如果 Steam 更新或其他工具改过 metadata，恢复会拒绝覆盖未知文件；先保留现场，再通过 Steam 校验获取当前官方原始文件。若代理例外被别的程序改动，脚本会保留现状并报错，可依据 `.local/private/proxy-exception.json` 手工撤销本次添加的单个域名，再继续恢复。

换电脑时重新执行本文件的 1—4 步，使用该电脑上的游戏路径和新生成的 CA/RSA 密钥。需要迁移角色存档时，**两边服务都停止后**备份旧 `.local/server/shittim.sqlite3` 及其尚存的 `-wal`、`-shm` 文件，再成套复制到新服务器对应目录。先完成新机首次部署验证，再替换存档；不要只在服务运行中复制主数据库文件。

`.local/` 含存档、数据表密钥、CA 私钥、RSA 私钥、原始游戏文件备份和日志，已加入 gitignore；不要提交或打包公开上传。不要重新 `dotnet publish` 覆盖已初始化的 server 目录，否则上游随构建复制的默认公钥可能和客户端失配。

## 修改青辉石（可选，本地账号）

本次当前机器的 `RaidLocal` 已设置并读回验证为 `99,999,999`。新部署不会自动获得这个数。需要同样设置时，服务运行后在 PowerShell 执行：

```powershell
$base = 'http://127.0.0.1:5000/api/admin'
$selected = Invoke-RestMethod "$base/account/selected"
$body = @{accountServerId=$selected.selectedAccountId; currencyType=4; amount=99999999} | ConvertTo-Json
Invoke-RestMethod "$base/currency/set" -Method Post -ContentType 'application/json' -Body $body
Invoke-RestMethod "$base/account/$($selected.selectedAccountId)/currencies"
```

`Gem=4` 是总青辉石类型；服务端同时设置免费/付费分量，避免下一次刷新又被重新计算覆盖。退出游戏后重新从 Steam 启动，刷新客户端显示。

## 出错时检查什么

| 表现 | 检查方向 |
| --- | --- |
| Prepare 报不支持 metadata | 版本必须匹配原始 SHA；不能用其他版本或以前改过的 metadata |
| Unpacking 卡住 | 客户端公钥与 `.local/server/Config/GatewayPublicKey.pem` 是否配对；API/网关和本地捕获是否运行 |
| Invalid authentication / 5001 | `.local/logs/proxy.stdout.log` 是否实际看到 `getPolicyList.nx`、`enterToy.nx`；检查代理例外并彻底重启游戏 |
| game table not loaded | 四个资源是否完整且同版本；ReadKey 是否成功；server 日志是否通过 ExcelDB 验证和表加载 |
| 10009 / 140001 | 仅凭编号无法确定根因；先检查 Check、证书、端口与该次请求是否出现在代理日志 |
| 账号关联界面 | 选择不关联；若循环返回，查看本地 SDK 请求和服务器日志，不要反复绑定官方账号 |
| Start 报端口占用 | 先停止旧实例；不要同时运行旧 runtime 和新部署，脚本不会强杀占用者 |
| 读取进程/安装证书被拒绝 | 使用同一 Windows 用户的管理员 PowerShell；受管理电脑仍可能限制这些操作 |

日志目录是 `.local/logs`，服务端自己的日志在 `.local/server/Logs`。分享问题时只提供错误行及请求路径，不分享原始 token、数据库密钥、私钥或完整 wire dump。

## 导入已提交的满配账号快照

本仓库现在包含实际账号快照 [`accounts/RaidLocal-480345.b64`](accounts/RaidLocal-480345.b64) 及其 [校验清单](accounts/RaidLocal-480345.b64.manifest.json)。这是 gzip 压缩 JSON 的 Base64 文本，包含当时的 90 级账号、270 名学生、929 件装备（810 件已穿戴）、270 把专武、66 件爱用品、939 类道具、货币余额及 1 组编队。导出采用字段白名单，不包含 Steam/Nexon 身份、登录令牌、客户端数据表密钥、CA 或 RSA 私钥。

它包含养成、库存及普通任务进度；当前另含从第 1 章至普通 4-3 的 52 条前置路线记录。道具和未穿戴装备的库存已降到每种最多 9,999，为战斗奖励留空间。其他进度由新账号的完整初始化提供，不包含未验证的总力战战绩。不要把快照当作整库或官方账号备份。

新电脑先完成前面的 Prepare → ReadKey → Configure → Start，确保创建了完整的本地账号。然后在游戏关闭状态下执行：

```powershell
$uid = (Invoke-RestMethod 'http://127.0.0.1:5000/api/admin/account/selected').selectedAccountId
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -Phase Stop
dotnet publish .\tools\max-profile\max-profile.csproj -c Release -o .\.local\max-profile
dotnet .\.local\max-profile\max-profile.dll bundle import .\.local\server\shittim.sqlite3 $uid .\accounts\RaidLocal-480345.b64
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup.ps1 -Phase Start
powershell -NoProfile -ExecutionPolicy Bypass -File .\tools\start-client.ps1
```

导入会先验证 SHA-256、自动备份并在单一事务中写入。当前目标账号的养成、货币、库存和编队会被快照替换，登录身份保留为新电脑本地初始化的身份。学生和装备实例编号会重新映射；已经存在的学生按角色类型匹配，不要求账号 ID 或原始数据库内部编号相同。普通任务历史按关卡编号合并，保留目标账号其他关卡的进度。

可先执行 `bundle test` 代替 `bundle import`：它只在自动创建的数据库副本中新建另一个账号，测试导入、绑定、货币、重复导入和源账号保持不变。本机此项已通过，测试目标账号 ID 为 4，源账号 ID 为 2。**这仍不能代替另一台物理电脑的 Steam/NGS/证书/代理端到端验证。**

自行更新快照时使用 `bundle export <数据库路径> <账号ID> <目标.b64路径>`，同时保留生成的 `.manifest.json`。不要提交 `.local/server/Backups` 中的原始数据库备份。

## 总力战入口前置进度

480345 客户端要求普通任务 4-1（`1041101`）。上游新账号初始化使用 `Id < 1008001` 的旧编号范围，当前第 1 章已经从 `1011101` 起，导致默认前期记录漏掉。满配角色不会自动补任务进度。

本版客户端的 `CampaignStageHistoryDB.IsClearedEver` 是忽略 JSON 输入的只读属性，实际计算为 `ClearTurnRecord > 0 && FirstClearRewardReceive.HasValue`。仅发送 `IsClearedEver=true` 不足以解锁。当前工具按 `CampaignChapterExcel.PreChapterId` 追溯前置章节，按 `NormalCampaignStageId` 顺序补至 4-1，共 46 条普通路线记录，并填写这两个必要字段；不修改客户端，不发放通关奖励，不写入总力战战果。首次通关奖励标记为已领取，因此这些补齐关卡不会再次领取首次奖励。

用户已确认修复后能进入总力战。随后按用户要求把普通任务进度继续补到 4-3（`1041103`），共 52 条。导入最新快照已经包含这些记录。对既有账号单独修复，退出游戏后执行（路径与 `$uid` 同前）：

```powershell
dotnet .\.local\max-profile\max-profile.dll raid-unlock .\.local\server .\.local\private\exceldb-key.txt $uid plan 1041103
dotnet .\.local\max-profile\max-profile.dll raid-unlock .\.local\server .\.local\private\exceldb-key.txt $uid test 1041103
dotnet .\.local\max-profile\max-profile.dll raid-unlock .\.local\server .\.local\private\exceldb-key.txt $uid apply 1041103
```

省略末尾关卡编号只补至 4-1。`test` 只修改数据库副本，验证完整前置链、客户端实际通关条件、重复执行不重复建记录，以及其他关卡/账号/学生/装备/道具/货币不变。`apply` 先保存到服务器 `Backups/raid-unlock`，再以单一事务写入。重新登录或请求 `Campaign_List` 后刷新；数据库修复不等同于总力战实战验收，赛季、战斗、结算仍需分别确认。

## 为战斗奖励保留库存空间

旧版满配把材料堆叠到 `StackableMax=999999`，客户端在出击前检查奖励时提示 `Insufficient inventory space`。最新快照及满配工具改为每种最多 9,999；较小的表上限仍遵守。对旧存档，退出游戏后执行：

```powershell
dotnet .\.local\max-profile\max-profile.dll inventory-cap .\.local\server\shittim.sqlite3 $uid 9999 test
dotnet .\.local\max-profile\max-profile.dll inventory-cap .\.local\server\shittim.sqlite3 $uid 9999 apply
```

此命令只降低超过目标的道具和未绑定装备堆叠，保留低于目标的数量；不动已穿戴装备、角色养成、专武、爱用品及货币。先自动备份，再事务写入，重登或重新请求物品列表后刷新显示。

## 重跑自动化测试

先完成 `Prepare`，然后使用自己保留的 **480345 原始 metadata** 执行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\test.ps1 -OriginalMetadata 'D:\Backup\global-metadata.dat'
```

如果已经执行过 `Configure`，本套保存的原始备份可直接使用：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\test.ps1 -OriginalMetadata '.\.local\private\original-global-metadata.dat'
```

工具不在 PATH 时追加 `-Node '实际的node.exe路径' -Dotnet '实际的dotnet.exe路径'`。上游源码默认使用 Prepare 生成的 `.local/source`，也可用 `-SourceDirectory` 指定已经按顺序应用两个补丁的源码目录。

测试入口 [`test.ps1`](test.ps1) 会检查 PowerShell 语法，执行 [`tests/portable.test.cjs`](tests/portable.test.cjs) 的 8 项部署回归，再运行两个补丁中的 `Steam480345SdkTests` 和 `ClientPatchStartupModeTests`。失败会返回非零退出码。服务端测试使用独立进程和随机本地端口，不登录现有游戏账号；部署测试只写 `.local/test-fixtures` 下的副本，不改真实客户端、证书或注册表。

部署回归覆盖备份/恢复、只改公钥片段、重复执行、错误版本、过期计划、损坏备份、修改后的客户端、公钥失配、账号与存档保留、四个资源复制及缺失资源拒绝。资源复制测试使用合成文件，存档保留测试使用哨兵文件，**不代表真实 ExcelDB 解密、真实数据库迁移或战斗存档已通过**。服务端测试覆盖实际 MVC 路由、加密国家响应、平台配置、IMS 身份一致性和禁用自动客户端修改。

服务端 TRX 结果保存在 `.local/test-results/steam-480345.trx`。隔离测试副本留在 `.local/test-fixtures` 便于复查，包含本地原始 metadata 副本和临时 RSA 密钥，不要上传。本仓库只提交脱敏测试摘要，原始游戏 fixture 由运行者自己提供。

## 全角色解锁与当前版本合法满配

[`tools/max-profile`](tools/max-profile) 将选定本地账号养成到 **480345 数据表定义的上限**，不改攻击力、生命值、技能倍率或游戏表。当前机器已应用并通过数据库及在线管理 API 读回；用户已确认大厅和学生列表正常，总力战尚未完成实战验证。

本次结果：账号 90 级；270 名已发布可用学生全部解锁，90 级、5 星、好感 100、技能 5/10/10/10、三项潜能各 25；每人三个装备槽 T10/70 级，专武按 `Unlock` 标志到 4 星/60 级；66 名学生有可用爱用品，提升到 T2。939 种已发布、未过期、可入库存道具及 119 种装备库存现在按 `min(StackableMax, 9999)` 配给；最初堆到表上限导致奖励入库空间不足，已按用户要求降低。过期活动物品、立即使用型物品、NPC、测试/未发布学生不加入。货币不由此工具改动，此前另设的青辉石余额不被重置，游戏内正常消费仍会扣除。

本次重登曾出现安全模块初始化 `140/0`，失败时还没有发出账号和背包读取请求。关闭游戏、执行游戏自带 `NGService.exe -install` 重新注册后，一次普通启动仍卡住；随后使用正常 Steam 启动并增加 Unity 日志参数，账号认证、LoginSync、背包及大厅协议均成功，用户确认“大厅和学生列表正常”。不能据此认定日志参数是修复原因，也不能把 NGS 服务处于 Stopped 单独当作故障证据——成功这次它也处于 Stopped。总力战尚未进场，按用户要求等待检查完再继续。

遇到类似初始化问题，先取得一次当前客户端日志。正常退出游戏后，可手动执行（Steam 路径按实际位置替换）：

```powershell
& 'D:\Steam\steam.exe' -applaunch 3557620 -logFile 'D:\ba-total-assault\.local\client-current.log'
```

这仍由 Steam 启动游戏，保留它的 `-steam` 参数，只额外保存 Unity 日志。不要仅因报错就重置满配存档；先区分安全初始化阶段与账号数据加载阶段。原始日志不要公开上传。

与上游 `max` 命令不同，此工具从实际表读取上限；装备沿合法升阶链选择末级，专武不进入 `Unlock=false` 的预留星级。`ConstCommon` 属于客户端 `FlatData` 命名空间，原始 getter 和解密 getter 成对，布尔字段只有公开 getter；工具按当前 metadata 的公开字段顺序读取所需常量，并与等级表交叉核对。这解决了直接使用上游常量模型时的字段错位。

完成 Prepare、ReadKey 且已启动过服务器初始化数据库后，编译：

```powershell
dotnet publish .\tools\max-profile\max-profile.csproj -c Release -o .\.local\max-profile
```

先退出游戏，读取当前账号 ID，再生成计划和执行副本回归。以下示例假设服务器是本套 `.local/server`，密钥是 `.local/private/exceldb-key.txt`：

```powershell
$uid = (Invoke-RestMethod 'http://127.0.0.1:5000/api/admin/account/selected').selectedAccountId
dotnet .\.local\max-profile\max-profile.dll .\.local\server .\.local\private\exceldb-key.txt $uid .\.local\profile plan
dotnet .\.local\max-profile\max-profile.dll .\.local\server .\.local\private\exceldb-key.txt $uid .\.local\profile test
dotnet .\.local\max-profile\max-profile.dll .\.local\server .\.local\private\exceldb-key.txt $uid .\.local\profile apply
dotnet .\.local\max-profile\max-profile.dll .\.local\server .\.local\private\exceldb-key.txt $uid .\.local\profile check
```

每一步必须返回成功才继续。`plan` 只读取表并输出计划；`test` 用 SQLite 在线备份 API 创建独立存档副本，在副本连续应用两次，验证完整角色/武器/装备绑定、所有上限、重复执行后逻辑数据一致、其他账号与货币数据不变；`apply` 再备份实际数据库，在单一事务中写入并校验后提交；`check` 只读复核。应用完成后从 Steam 重新进入游戏刷新显示。

备份 `before-max-*.sqlite3` 和详细计划保存在指定输出目录，包含个人存档或游戏数据，不要上传。恢复需要先关闭游戏并停止服务端，保留当前数据库及 sidecar 文件，再用需要的完整备份恢复数据库；不要在服务运行时覆盖数据库。脱敏结果见 [`reports/max-profile-2026-11-29.json`](reports/max-profile-2026-11-29.json)。

## 与上游的差异和证据

服务端补丁顺序：

1. [`patches/shittim-steam-480345-sdk.patch`](patches/shittim-steam-480345-sdk.patch)：480345 平台配置、Toy SDK 响应适配和 `--skip-client-patches` 启动模式，含对应测试。
2. [`patches/shittim-steam-480345-ims-identity.patch`](patches/shittim-steam-480345-ims-identity.patch)：IMS 身份和本地会话链一致性修复，含对应测试。

部署层：[`setup.ps1`](setup.ps1)、[`tools/configure-local.cjs`](tools/configure-local.cjs)、[`tools/apply-gateway-key.cjs`](tools/apply-gateway-key.cjs)、[`tools/set-game-proxy-exception.ps1`](tools/set-game-proxy-exception.ps1)、[`tools/route-game-services.py`](tools/route-game-services.py)。运行时不需要 Frida；之前临时的只读观察工具仅用于定位 5001，没有纳入启动链。

本机实际大厅记录：[`reports/2026-11-29/lobby-login-verified.json`](reports/2026-11-29/lobby-login-verified.json)。自动化部署工具的验收范围见 [`reports/portable-kit-validation.json`](reports/portable-kit-validation.json)。旧 `tools/check-*.mjs` 是此前本机诊断脚本，可能包含固定路径或模拟登录；新部署使用 `setup.ps1 -Phase Check`。

代理机制参考官方文档：[Local Capture](https://docs.mitmproxy.org/stable/concepts/modes/)、[mitmproxy 证书](https://docs.mitmproxy.org/stable/concepts/certificates/)。
# 代理接管失败的更新说明（2026-11-29）

如果日志出现 `redirect daemon exited prematurely`，即使服务器和 mitmdump 主进程仍在，也不能认为游戏流量已被接管。启动器现在检查属于本实例的 `windows-redirector.exe` 子进程，并要求新启动时稳定存活 5 秒；检查失败会阻止继续请求 Steam 启动游戏。进程健康仍不代表已经验证实际登录流量或大厅。

已有解压版请先正常关闭游戏和启动器，把仓库 `portable-kit` 中以下文件更新到原工具目录的相同位置，保留 `.local`、账号、证书及配置：`setup.ps1`、`tools/desktop-worker.ps1`、`tools/proxy-health.ps1`、`tools/collect-proxy-diagnostics.ps1`、`Collect-Proxy-Diagnostics.cmd`。不要新建一个空目录后只复制这几个脚本运行。

重新启动会为代理开启进程级 `RUST_BACKTRACE=1`。仍失败时双击 `Collect-Proxy-Diagnostics.cmd`，输出位于 `.local/diagnostics/proxy-时间.zip`。诊断读取相关进程、驱动、代理日志及限定范围的 Windows 错误记录；不会关闭 VPN、修改全局代理或关闭系统安全功能。部分系统日志可能需要管理员权限，读取失败会记录为 unavailable。

本补丁修复漏检并补充诊断；尚未证明已解决反馈电脑上接管子进程退出的底层原因。源码更新不会自动替换以前下载的 ZIP。

