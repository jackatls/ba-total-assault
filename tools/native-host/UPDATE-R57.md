# R57　小对象批量领取的独立对照

2026-12-15，基于 3953360。**保留 marks55 作为实验基线，reserve57 未能稳定胜出。** 独立对照四批，每版 48 局热跑，中位数分别为 1199.888 与 1201.378 ms。R57 全部 72 局热跑中位数 1201.378 ms，12 局冷跑中位数 1293.773 ms。仍需约 24.0 倍提速才能达到单核整局 50 ms。默认 native 不变。[完整计时与等价摘要](evidence/r57-reserve.json) 和 [复算入口](summarize-r57.py)。

## 独立进程计时

Windows Server 2022，CPython 3.13.17 x64，Zig 0.15.2，离线运行时 480345。未加载 BlueArchive.exe 或 UnityPlayer.dll。固定逻辑核 10，盖布拉 TM 1122107，种子 371，[原轴 52 EX](examples/geburah-torment-best-axis.json)。每局独立建战，完成 7200 次原生更新和快照弹出。计时含原生计算、控制、初始及每 600 帧的 13 次观测、日志压缩和赛后维护。按现有口径排除启动、装载、初始创建及报告落盘。逐帧校验、分配探针和 CPU 采样均独立运行。

每行 A 为指定对照，B 为 reserve57。每个字母代表一个新进程。第一局冷跑，后六局全计入热跑。每行每版各 12 局热跑，合计 24 冷、144 热，单位 ms。首两行包含 R40 后的累计改进。isolate 和 reverse 单测 R57，最后两行是观察到波动后的追加验证。负值表示耗时增加。

| 批次 | A | 顺序 | 冷跑按进程排列 | 各进程热跑中位数 | A 热跑 | B 热跑 | 耗时减少 |
|---|---|---|---|---|---:|---:|---:|
| compare | both | BAAB | 1258.3 / 1421.7 / 1476.2 / 1288.2 | 1159.0 / 1336.7 / 1381.6 / 1187.2 | 1357.555 | 1172.269 | 13.648% |
| confirm | both | ABBA | 1503.4 / 1330.0 / 1348.5 / 1447.1 | 1396.0 / 1233.4 / 1243.3 / 1349.0 | 1366.445 | 1237.378 | 9.445% |
| isolate | marks55 | ABBA | 1260.7 / 1310.4 / 1288.4 / 1347.4 | 1166.0 / 1219.6 / 1192.8 / 1312.7 | 1203.687 | 1205.440 | -0.146% |
| reverse | marks55 | BAAB | 1279.2 / 1310.4 / 1300.8 / 1369.1 | 1184.0 / 1233.1 / 1205.0 / 1614.1 | 1214.569 | 1334.783 | -9.898% |
| isolate2 | marks55 | ABBA | 1256.4 / 1243.7 / 1334.2 / 1307.1 | 1153.0 / 1159.2 / 1219.5 / 1216.1 | 1194.027 | 1188.575 | 0.457% |
| reverse2 | marks55 | BAAB | 1274.3 / 1256.8 / 1369.7 / 1299.2 | 1174.4 / 1173.6 / 1193.2 / 1206.8 | 1182.534 | 1192.424 | -0.836% |

| 各列独立取中位数 | 整局 | 原生计算含控制 | 观测等其余耗时 | 赛后 GC | 整局范围 |
|---|---:|---:|---:|---:|---:|
| marks55 直接对照 48 局 | 1199.888 | 1154.977 | 23.555 | 20.617 | 1144.230–1327.472 |
| reserve57 直接对照 48 局 | 1201.378 | 1161.585 | 22.065 | 18.418 | 1145.228–1921.501 |
| reserve57 全部 72 局 | 1201.378 | 1161.585 | 22.138 | 18.560 | 1145.228–1921.501 |

第一组直接正反序各自都慢，合并 24 局中位数却显示 marks55 为 1214.569 ms，reserve57 为 1205.440 ms。两批样本分布不同，简单混合会改变相对顺序。慢至 1921.501 ms 的一局也保留。追加正反序每版 24 局的合并中位数为 1182.534 和 1192.424 ms。不能将汇总中位数的差值解释为可重复的单局收益。

## 同进程敏感性检查

[单独的开关试验](pair-reserve-r57.py) 新开两个进程，A 关闭领取窗口，B 开启。首局分别为 A、B，冷跑 1263.002、1257.615 ms。随后分别重复四轮 ABBA 和 BAAB，每局新建战斗，保留相同原生输入与检查。两个进程分别测得 A / B 热跑中位数 1179.274 / 1172.227 ms 和 1195.060 / 1176.900 ms。合并每种 16 局，A 为 1189.918 ms，B 为 1174.880 ms。A 仍经过已安装的入口再转回原生创建，这会额外增加转发成本。该结果与完全独立的两版有差别，不并入上表。

## 路径和限制

[R56 的逐笔记录](UPDATE-R56.md) 中，同一更新里相同类型和大小的申请经常间隔出现。本次直接试验跨调用方的原生空闲块领取。目标是减少反复进入分配器临界区的次数，保留每笔申请和对象身份的独立性。仅在用户指定的离线构建、单工作进程内启用。

- [绑定](native_reserve_r57.py) 检查离线镜像、元数据、入口和两个分配方法，与 [R55](native_marks_r55.py) 的两个校验位置配套。磁盘运行时不变。窗口由所有者线程开启，原生 GC 已延后。按每个推进批次开启和关闭，单次上限 600 帧。逐帧对照每次推进临时延后 GC，结束后恢复。
- [C 实现](native-reserve-r57.c) 只为已完成类初始化且不需要终结器的受支持类型领取新块。按原生类别及大小表分开管理，持原分配锁从原空闲链表摘取至多 16 个。每次申请消耗独立空闲块，沿用类型写入、页标记或无引用对象清零、原生对象计数及分配通知。未初始化类型、可空值特殊处理、终结器、未知描述符、超限尺寸、空链表和其他线程回原始入口。
- 领取时计入原生累计字节，退出时持同一把锁把未使用的尾段接回，冲减多计字节。Python 异常路径先处理余块，再关闭页标记范围及恢复 GC。尚未证明异步 GC、重入和多线程共享堆的等价性。窗口中分配统计可能暂时偏高，其他申请看到的空闲链表也可能不同。没有验证对象地址或 GC 内部时序一致。控制实验和正式计时均不能证明任意 Boss 或任意构建都等价。

## 原生回归与独立诊断

逻辑核 6 与固定的 [R40 记录](evidence/r40-equivalence.json) 比对初始牌、费用、接受的出牌、可见队列、Buff、随机数状态、Boss 及最终评分输入。每次运行只加载独立运行时。关卡 1122107 的种子 371 在第 7200 帧超时。其他三条每 30 帧及最后一帧采样。

| 场景及种子 | 更新帧 | EX | 观测点 | 伤害 | raid-progress |
|---|---:|---:|---:|---:|---:|
| 盖布拉 371 | 7200 | 52 | 7201 | 32651415 | 1754.64 |
| 盖布拉 609 | 6245 | 39 | 210 | 8649368 | 465.12 |
| 盖布拉 932 | 7200 | 50 | 241 | 6682153 | 359.28 |
| 黑白 314159 | 3588 | 3 | 121 | 2534649 | 10812 |

搜索种子 5716，4 条随机程序，每条分别在 1709、20261215、82703 下用 native 和 reserve57 单进程 batch 重演。每版共 294 次接受。12 对实际输入、事件、展开轴、观察到的状态、最终结果和评分匹配。10 对有效。零起编号的程序 2 在 1709 第 6639 帧、20261215 第 3861 帧均超过出牌期限，双方均为 −1。搜索每 600 帧和末帧采样，不用于推算固定轴延迟。

[诊断库](count-reserve-r57.py) 使用逻辑核 8，1 冷 2 热，统计 148 个窗口内流经这个入口的请求。计数不含从其他入口创建的对象。每局领取、消耗、归还的块数与字节数均平衡。另用生产库和 R56 逐笔探针执行 1 冷 2 热，类型、大小和更新序号的规范化顺序摘要与 R55 分别匹配。两局热跑各 2714685 次托管分配，载荷合计 180550086 字节。

| 轮次 | 请求 | 走新路径 | 原生回退 | 批量领取操作 | 归还块数 | 归还字节 |
|---|---:|---:|---:|---:|---:|---:|
| 冷 | 1863540 | 1807463 | 56077 | 126526 | 13863 | 1368832 |
| 热 1 | 1862766 | 1806671 | 56095 | 126457 | 13821 | 1365008 |
| 热 2 | 1862766 | 1806557 | 56209 | 126582 | 13640 | 1369680 |

[独立 C 测试](test-reserve-r57.c) 覆盖两类空闲链表、12 种大小、9 种领用长度、完整消耗与部分归还、空表回退、其他线程和元数据拒绝。6000 个对象，480 次领取，归还 1152 块，最终记账 616000 字节。编译测试时显式取消 Zig 优化模式的 NDEBUG，避免断言被移除。[Python 测试](test_reserve_r57.py) 核查异常清理顺序、GC 作用范围和计数一致性。

## 开销转移

R55 的 9241 个原生 CPU 样本里，两个小对象分配调用栈共 1203 个，其中 621 个处在系统模块。本次独立采样共 9703 个热跑样本，原始两个路径余下 718 个，其中 263 个在系统模块。新库自身占 611 个，428 个在对象创建入口，170 个在领取空闲块的函数。以上是不同进程的栈采样，采样率、栈归属和时间会波动，不可直接相加折算成节省的毫秒。系统模块占比下降与减少锁调用相容，无法据此证明原先存在锁竞争。新路径仍要遍历空闲块、写入对象和更新统计。下一轮从 marks55 出发，优先测量光环与目标选择里反复创建列表及筛选委托的调用方，避免重做 R52 的模板查询替换。

## 恢复与复现

新建进程，将 --update-profile 改回 marks55 并去掉 --reserve-r57。直接运行时去掉 --experimental-reserve-r57。独立回放再去掉 --reserve-sha256。原始 native 仍是默认配置。单独重算归档可在 tools/native-host 执行 `python -B summarize-r57.py`。重新采集需要 [R55](UPDATE-R55.md) 的依赖和 compare 目录、R40 原生对照及离线场景。按实际安装路径设置 $local 与 $py。计数库只进入独立诊断，基准和搜索拒绝计数版本。

```powershell
$local='C:/bawork/ba-total-assault/.local'
$zig="$local/native-build-tools/ziglang/zig.exe"
$old="$local/r41-main/passive2.dll"
$common=@('--game',"$local/all-raid-runtime-01",'--data-dir',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--cpu','10','--casts','52','--passive-r40',$old)
$py=(Get-Command python.exe).Source
$out="$local/r57-repeat"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$cc=@('cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing','-target','x86_64-windows-gnu')
& $zig @cc -shared native-reserve-r57.c -o "$out/reserve57.dll"
if($LASTEXITCODE){throw 'build r57'}
& $zig @cc -shared -DBA_RESERVE_TRACE native-reserve-r57.c -o "$out/trace57.dll"
if($LASTEXITCODE){throw 'trace r57'}
& $zig @cc -UNDEBUG test-reserve-r57.c -o "$out/test-reserve.exe"
if($LASTEXITCODE){throw 'test build'}
& "$out/test-reserve.exe" | Set-Content -Encoding ASCII "$out/edges.json"
if($LASTEXITCODE){throw 'edge tests'}
Get-Content "$out/edges.json"
& $py -B count-reserve-r57.py --baseline "$local/r55-main/compare" --out "$out/count" --trace "$out/trace57.dll"
if($LASTEXITCODE){throw 'counts'}
& $py -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --query-r51 "$local/r51-main/query51.dll" --query-sha256 ((Get-FileHash -LiteralPath "$local/r51-main/query51.dll").Hash) --borrow-r46 --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --reader-sha256 ((Get-FileHash -LiteralPath "$local/r49-main/bin/checkpoint49.dll").Hash) --steps-r54 "$local/r54-v2/steps54.dll" --steps-sha256 ((Get-FileHash -LiteralPath "$local/r54-v2/steps54.dll").Hash) --marks-r55 --reserve-r57 "$out/reserve57.dll" --reserve-sha256 ((Get-FileHash -LiteralPath "$out/reserve57.dll").Hash)
if($LASTEXITCODE){throw 'equivalence'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --reserve-r57 "$out/reserve57.dll" --repeat 7 --output "$out/compare" --order reserve57 both both reserve57
if($LASTEXITCODE){throw 'bench'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --reserve-r57 "$out/reserve57.dll" --repeat 7 --output "$out/confirm" --order both reserve57 reserve57 both
if($LASTEXITCODE){throw 'confirm'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --reserve-r57 "$out/reserve57.dll" --repeat 7 --output "$out/isolate" --order marks55 reserve57 reserve57 marks55
if($LASTEXITCODE){throw 'isolate'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --reserve-r57 "$out/reserve57.dll" --repeat 7 --output "$out/reverse" --order reserve57 marks55 marks55 reserve57
if($LASTEXITCODE){throw 'reverse'}
$sargs=@('--game',"$local/all-raid-runtime-01",'--data',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--workers','1','--seeds','1709','20261215','82703','--count','4','--checkpoint','600','--objective','raid-progress','--method','batch','--search-seed','5716','--defer-native-gc')
$opts=@('--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--passive-r40',$old,'--query-r51',"$local/r51-main/query51.dll",'--reader-r49',"$local/r49-main/bin/checkpoint49.dll",'--steps-r54',"$local/r54-v2/steps54.dll",'--reserve-r57',"$out/reserve57.dll")
$current = Get-Process -Id $PID
$prev=$current.ProcessorAffinity
try {
$current.ProcessorAffinity=[IntPtr]1024
& $py -B search-native.py @sargs --update-profile reserve57 @opts --output "$out/search-reserve"
if($LASTEXITCODE){throw "reserve57"}
& $py -B search-native.py @sargs --update-profile native --output "$out/search-native"
if($LASTEXITCODE){throw "native"}
} finally { $current.ProcessorAffinity=$prev }
& $py -B profile-allocation-r47.py --frames --zig $zig --baseline "$out/compare" --arm reserve57 --out "$out/census"
if($LASTEXITCODE){throw 'census'}
& $py -B sample-cpu-r45.py --paths --zig $zig --baseline "$out/compare" --out "$out/cpu" --repeat 15
if($LASTEXITCODE){throw 'cpu'}
& $py -B pair-reserve-r57.py --baseline "$out/compare" --out "$out/pair"
if($LASTEXITCODE){throw 'pair'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --reserve-r57 "$out/reserve57.dll" --repeat 7 --output "$out/isolate2" --order marks55 reserve57 reserve57 marks55
if($LASTEXITCODE){throw 'isolate2'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --reserve-r57 "$out/reserve57.dll" --repeat 7 --output "$out/reverse2" --order reserve57 marks55 marks55 reserve57
if($LASTEXITCODE){throw 'reverse2'}
& $py -B summarize-r57.py --results $out --write "$out/recomputed.json"
if($LASTEXITCODE){throw 'audit'}
& $py -B summarize-r57.py
```
