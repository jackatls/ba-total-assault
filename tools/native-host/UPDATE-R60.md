# R60　出牌前的原生读取与整局分项计时

2026-12-16，基于 346c5bc。独立对照四批，每版 48 局热跑，R59 与 R60 中位数分别为 1148.061 与 1145.182 ms，耗时减少 0.251%。四批中有 2 批中位数更低。R60 全部 72 局热跑中位数 1131.560 ms，12 局冷跑中位数 1219.1035 ms。仍需约 22.6 倍提速才能达到单核整局 50 ms。默认 native 不变。[完整计时与等价摘要](evidence/r60-control.json) 和 [复算入口](summarize-r60.py)。

## 独立进程计时

Windows Server 2022，CPython 3.13.17 x64，Zig 0.15.2，离线运行时 480345。未加载 BlueArchive.exe 或 UnityPlayer.dll。固定逻辑核 10，盖布拉 TM 1122107，种子 371，[原轴 52 EX](examples/geburah-torment-best-axis.json)。每局独立建战，完成 7200 次原生更新和快照弹出。计时含原生计算、控制、初始及每 600 帧的 13 次观测、日志压缩和赛后维护。按现有口径排除启动、装载、初始创建及报告落盘。逐帧校验、分配探针和 CPU 采样均独立运行。

每行 A 为指定对照，B 为 control60。每个字母代表一个新进程。第一局冷跑，后六局全计入热跑。每行每版各 12 局热跑，合计 24 冷、144 热，单位 ms。首两行包含 R40 后的累计改进。isolate 和 reverse 用于隔离 R60 的改动，最后两行是预先安排的重复验证。负值表示耗时增加。

| 批次 | A | 顺序 | 冷跑按进程排列 | 各进程热跑中位数 | A 热跑 | B 热跑 | 耗时减少 |
|---|---|---|---|---|---:|---:|---:|
| compare | both | BAAB | 1209.4 / 1437.3 / 1459.6 / 1226.4 | 1114.8 / 1329.9 / 1375.0 / 1143.1 | 1353.841 | 1118.856 | 17.357% |
| confirm | both | ABBA | 1424.6 / 1238.6 / 1197.3 / 1423.0 | 1333.7 / 1150.6 / 1097.5 / 1328.3 | 1330.108 | 1117.425 | 15.990% |
| isolate | pools59 | ABBA | 1221.1 / 1194.0 / 1189.2 / 1236.4 | 1129.2 / 1097.5 / 1098.3 / 1131.6 | 1131.607 | 1098.339 | 2.940% |
| reverse | pools59 | BAAB | 1190.8 / 1299.4 / 1288.3 / 1262.0 | 1100.6 / 1188.4 / 1199.8 / 1159.7 | 1193.613 | 1131.642 | 5.192% |
| isolate2 | pools59 | ABBA | 1233.6 / 1277.4 / 1211.8 / 1238.4 | 1143.2 / 1174.9 / 1129.5 / 1154.3 | 1146.920 | 1147.670 | -0.065% |
| reverse2 | pools59 | BAAB | 1263.6 / 1295.4 / 1231.9 / 1276.0 | 1180.2 / 1204.8 / 1142.9 / 1187.2 | 1170.820 | 1182.085 | -0.962% |

| 各列独立取中位数 | 整局 | 原生计算含控制 | 观测等其余耗时 | 赛后 GC | 整局范围 |
|---|---:|---:|---:|---:|---:|
| pools59 直接对照 48 局 | 1148.061 | 1108.389 | 22.092 | 18.653 | 1119.128–1213.558 |
| control60 直接对照 48 局 | 1145.182 | 1109.188 | 17.484 | 18.276 | 1087.320–1198.362 |
| control60 全部 72 局 | 1131.560 | 1095.802 | 17.484 | 18.276 | 1086.221–1198.362 |

前两批直接对照合并后，每版 24 局热跑，R59 与 R60 为 1158.099、1101.963 ms。后两批分别是 1148.061、1176.880 ms，方向翻转。未证明在独立进程中单局延迟稳定下降。R60 热跑若同时计入报告所列的数据装载与建战时间，中位数为 1223.482 ms。正式热跑中记录到的最高私有内存为 510750720 字节。

## R60 做了什么

R59 在观测点已经有编译版读取器，但提交出牌时仍用 Python 逐个调用原生接口、保留对象再释放。先用 cProfile 跑三局 R59 定位，随后加入 [控制读取作用域](control_reads_r60.py)。不新增 DLL，不缓存费用、手牌或任意帧战斗状态。

- [主循环](run-battle.py) 在 Update 前短暂复用 R49 的读取代码。观测和控制各有独立的实例与计数，缓存仅含类型和方法等元数据。每次都读取当前手牌、所有者、费用及技能记录。每局 148 个批次，编译路径读到 4701 个非空返回值。热跑时观测结束需要释放的引用从 4805 降到 104。另有 520 次调用保留原路径，包含提交和设置操作。
- 作用域内确认原生 GC 暂停，退出时包括异常路径都恢复原来的查询方式。在逐帧、未整局延后回收的配置下，控制作用域自行暂停及恢复 GC。提交仍由原生方法处理，接受时点仍按最新技能记录确认。状态、费用、手牌、输入目标、更新与弹出快照的顺序不变。初始牌、重叠、延迟与 Buff 由原逻辑推进。
- 启用 R60 且整局延迟回收时，每局只绑定一次 Windows 进程内存查询函数。每个检查点依然重新读取内存值，1.5 GiB 限制不变。两项更改一同计入 R60 对照，单项开销见诊断。原生 Update 的实现与 R59 相同。
- R60 仍为离线、单线程控制的实验入口。不能跨作用域保留借来的对象指针，未验证其他运行时、扩展控制器和并发回调。校验失败直接退出。旧配置仍可运行。

## 同进程复测

[交替测试](pair-control-r60.py) 只对隔离副本切换每一局的控制器开关。所有辅助库、进程和已装载数据不变，每局重新建战。A 为 pools59，B 为 control60。每个进程先跑表中指定的冷局，再按给定顺序跑 16 局。按相邻 AB 或 BA 比较，共 16/16 对 R60 耗时更少。只作辅助判断，不并入独立进程计时。

| 顺序 | 冷跑 | A 热跑中位数 | B 热跑中位数 |
|---|---:|---:|---:|
| A 冷，ABBA × 4 | 1214.251 | 1153.572 | 1128.323 |
| B 冷，BAAB × 4 | 1205.867 | 1160.666 | 1128.376 |
| 合并每版 16 局 | — | 1159.250 | 1128.376 |

## 等价性

在逻辑核 6 独立执行 [原生回放对照](replay-equivalence-r41.py)。以固定 R40 原生记录为准，核对状态解压字节、输入、实际出牌、终局与仓库 raid-progress 评分。另对照 R59 的依赖哈希、出牌、得分输入与回放结果。371 第 0 帧手牌三格皆空，第 1 帧依次为 10007、20040、16016，余牌次序与基准一致，7200 帧结束时未击破，伤害 32651415。609、932 和白黑只对照每 30 帧及末帧。没有证明其他 Boss、所有种子或全部内部状态等价。

| 场景 | 更新帧 | EX | 对照点 | 编译读取次数 | 评分 |
|---|---:|---:|---:|---:|---:|
| 盖布拉 371 | 7200 | 52 | 7201 | 39911 | 1754.64 |
| 盖布拉 609 | 6245 | 39 | 210 | 4472 | 465.12 |
| 盖布拉 932 | 7200 | 50 | 241 | 5634 | 359.28 |
| 白黑 314159 | 3588 | 3 | 121 | 1030 | 10812 |

另以随机种子 6037 生成四个出牌程序，各跑战斗种子 1709、20261215 和 82703。单工作进程，逻辑核 10，三版 native、pools59、control60 逐组比较程序事件、输入、检查点、实际出牌、终局和原生评分。12 组均一致，合法 8 组，未通过合法性检查 4 组，单侧实际出牌总计 360 次。3 组超出接受期限，1 组先结束战斗。复查发现沿用上一轮的汇总脚本只接受超时。现在读取原始拒绝事件，按 [控制器](search_controller.py) 的等待期限和终局帧核验。程序 1、种子 1709 在第 5755 帧提交，5776 帧终局前未得到接受，三版结果一致。仍计为无效。

### 控制查询密集的搜索

下表只用于判断这项优化是否值得接入搜索。战斗实际长度 4050 至 7200 帧，R60 每局读取 28966 至 84516 次。各版本只跑了一批，执行顺序为 R60、native、R59，中间有其他独立诊断。两版同种子配对，冷跑单列，热跑 11 对全都更快。计时含观测和 GC。样本很少，未做第二轮反序，不能折算为固定轴提速或搜索成绩改善。

| 版本 | 首局 ms | 其余 11 局中位数 ms |
|---|---:|---:|
| pools59 | 1828.013 | 1511.413 |
| control60 | 1339.740 | 1191.273 |

## 执行时间花在哪里

[分项计时](diagnose-control-r60.py) 只在隔离副本插入计时，逻辑核 8，各一局冷跑、四局热跑。下表各行独立取热跑中位数，单位 ms。控制合计由计算总时长减去批次调用得到。批次计时含计数器开销。观测其余项包括日志关闭和缓冲写出等。正式计时未启用这些探针。

| 阶段 | pools59 | control60 |
|---|---:|---:|
| 检查和提交 52 次出牌 | 27.172 | 11.754 |
| 轮询 137 次 | 6.119 | 2.230 |
| 写入 52 条输入 | 4.799 | 4.556 |
| 其余控制循环 | 10.869 | 5.799 |
| 控制合计，含上述四项 | 49.137 | 24.340 |
| 原生批次调用，含页标记与分配表维护 | 1069.731 | 1045.497 |
| 13 次状态读取 | 7.443 | 7.106 |
| 13 次状态编码和写入 | 4.059 | 4.069 |
| 13 次观测引用释放 | 2.941 | 0.210 |
| 12 次内存检查 | 2.091 | 0.214 |
| 战斗引用释放 | 1.533 | 1.521 |
| 观测其余耗时及上下文开关 | 3.903 | 4.072 |
| 战后 GC | 16.645 | 16.770 |

在原生批次内部，按状态查询、Update 和 PopSnapshot 三项 TSC 计数合计为分母，Update 占比中位数分别为 99.12% 和 99.18%。此比例不含控制、观测与 GC。独立正式计时 72 局热跑中，计算之外的耗时中位数为 36.977 ms，范围 31.432 至 50.802 ms。按这个中位数，计算和出牌控制合计只剩约 13.023 ms 预算。

单独复测逐帧分配流，冷局与 R59 冷局一致，两局热跑各 2587138 条，合计每局 176468582 字节。帧号、顺序、类别与大小的记录摘要和 R59 热跑一致。覆盖原生批次内的已观测分配，未覆盖外部控制器与 GC 内部状态。

对 R60 另做一冷、十四热的批次 CPU 采样。热跑 8953 个样本。先将 R59 分配入口及辅助库样本归入分配一栏，剩余按调用栈识别目标和光环、被动、协程、行为树、弹道和位置中心。多条路径共现单独分组，合计不重计。other 包含没有落在这些路径上的其余样本。采样比例只用于定位后续工作。

| 采样组 | 样本 | 比例 |
|---|---:|---:|
| other | 3615 | 40.38% |
| allocator | 1446 | 16.15% |
| target | 1113 | 12.43% |
| routine | 976 | 10.90% |
| passive | 694 | 7.75% |
| behavior | 479 | 5.35% |
| projectile | 413 | 4.61% |
| center | 210 | 2.35% |
| target+behavior | 6 | 0.07% |
| routine+behavior | 1 | 0.01% |

## 判断与恢复

- 相同进程下能测到控制开销降低。在不同进程之间，收益仍会被运行波动淹没。固定轴热跑距 50 ms 约 22.6 倍。后续以 pools59 和 control60 分别校准控制开销，用固定轴单核整局决定是否保留原生改动。
- 原生批次耗时仍约一秒。优先对照跨实体的目标收集、效果遍历与分配，量出每次查询需要变化的输入、分支与对象生命周期。之前的键冲突和单独优化模板未提速都保留为限制条件。不得复用最终目标或跳过原生更新。
- 同进程的第二种起始顺序曾在打包时因 A 没有 control_r60 字段而失败。修复为显式记录空值，使用 `pair-control-r60.py --collect` 核验两个隔离脚本、原始输出、顺序与进程，并重新汇总全部 34 局，未替换测量值。
- 结束实验进程即可恢复。搜索用 `--update-profile pools59`，回放去掉 `--control-r60`，直接运行去掉 `--experimental-control-r60`。默认 native 不加载实验库。磁盘上的游戏 DLL 没有改变。

## 复现

在 tools/native-host 执行 `python -B summarize-r60.py` 可从已提交证据复算，包含每局冷、热时间和搜索结果。下方命令用于新采集。需具备 [R59](UPDATE-R59.md) 的本地辅助库、R40 固定参考回放、原版离线场景数据、Python 3.13 x64 环境与 Zig。先按本机调整路径，使用空目录和已核对的辅助库。R60 原始日志保存在本机 r60-main 下。仓库只提交代码、复现说明和脱敏的汇总与哈希。

```powershell
$local='C:/bawork/ba-total-assault/.local'
$zig="$local/native-build-tools/ziglang/zig.exe"
$old="$local/r41-main/passive2.dll"
$common=@('--game',"$local/all-raid-runtime-01",'--data-dir',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--cpu','10','--casts','52','--passive-r40',$old)
$py=(Get-Command python.exe).Source
$out="$local/r60-repeat"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
& $py -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --query-r51 "$local/r51-main/query51.dll" --query-sha256 ((Get-FileHash -LiteralPath "$local/r51-main/query51.dll").Hash) --borrow-r46 --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --reader-sha256 ((Get-FileHash -LiteralPath "$local/r49-main/bin/checkpoint49.dll").Hash) --steps-r54 "$local/r54-v2/steps54.dll" --steps-sha256 ((Get-FileHash -LiteralPath "$local/r54-v2/steps54.dll").Hash) --marks-r55 --filters-r58 "$local/r58-main/live/filters58.dll" --filters-sha256 ((Get-FileHash -LiteralPath "$local/r58-main/live/filters58.dll").Hash) --pools-r59 "$local/r59-main/pools59.dll" --pools-sha256 ((Get-FileHash -LiteralPath "$local/r59-main/pools59.dll").Hash) --control-r60
if($LASTEXITCODE){throw 'equivalence'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$local/r59-main/pools59.dll" --repeat 7 --output "$out/compare" --order control60 both both control60
if($LASTEXITCODE){throw 'bench'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$local/r59-main/pools59.dll" --repeat 7 --output "$out/confirm" --order both control60 control60 both
if($LASTEXITCODE){throw 'confirm'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$local/r59-main/pools59.dll" --repeat 7 --output "$out/isolate" --order pools59 control60 control60 pools59
if($LASTEXITCODE){throw 'isolate'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$local/r59-main/pools59.dll" --repeat 7 --output "$out/reverse" --order control60 pools59 pools59 control60
if($LASTEXITCODE){throw 'reverse'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$local/r59-main/pools59.dll" --repeat 7 --output "$out/isolate2" --order pools59 control60 control60 pools59
if($LASTEXITCODE){throw 'isolate2'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$local/r59-main/pools59.dll" --repeat 7 --output "$out/reverse2" --order control60 pools59 pools59 control60
if($LASTEXITCODE){throw 'reverse2'}
$sargs=@('--game',"$local/all-raid-runtime-01",'--data',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--workers','1','--seeds','1709','20261215','82703','--count','4','--checkpoint','600','--objective','raid-progress','--method','batch','--search-seed','6037','--defer-native-gc')
$opts=@('--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--passive-r40',$old,'--query-r51',"$local/r51-main/query51.dll",'--reader-r49',"$local/r49-main/bin/checkpoint49.dll",'--steps-r54',"$local/r54-v2/steps54.dll",'--filters-r58',"$local/r58-main/live/filters58.dll",'--pools-r59',"$local/r59-main/pools59.dll")
$current = Get-Process -Id $PID
$prev=$current.ProcessorAffinity
try {
$current.ProcessorAffinity=[IntPtr]1024
& $py -B search-native.py @sargs --update-profile control60 @opts --output "$out/search-control"
if($LASTEXITCODE){throw "control60"}
& $py -B search-native.py @sargs --update-profile native --output "$out/search-native"
if($LASTEXITCODE){throw "native"}
} finally { $current.ProcessorAffinity=$prev }
& $py -B profile-allocation-r47.py --frames --zig $zig --baseline "$out/compare" --arm control60 --out "$out/census"
if($LASTEXITCODE){throw 'R60 census'}
& $py -B sample-cpu-r45.py --paths --zig $zig --baseline "$out/compare" --out "$out/cpu" --repeat 15
if($LASTEXITCODE){throw 'cpu'}
& $py -B pair-control-r60.py --baseline "$out/compare" --out "$out/pair"
if($LASTEXITCODE){throw 'pair'}
& $py -B diagnose-control-r60.py --baseline "$out/isolate" --out "$out/ticks"
if($LASTEXITCODE){throw 'diagnose'}
$sargs=@('--game',"$local/all-raid-runtime-01",'--data',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--workers','1','--seeds','1709','20261215','82703','--count','4','--checkpoint','600','--objective','raid-progress','--method','batch','--search-seed','6037','--defer-native-gc')
$opts=@('--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--passive-r40',$old,'--query-r51',"$local/r51-main/query51.dll",'--reader-r49',"$local/r49-main/bin/checkpoint49.dll",'--steps-r54',"$local/r54-v2/steps54.dll",'--filters-r58',"$local/r58-main/live/filters58.dll",'--pools-r59',"$local/r59-main/pools59.dll")
$current = Get-Process -Id $PID
$prev=$current.ProcessorAffinity
try {
$current.ProcessorAffinity=[IntPtr]1024
& $py -B search-native.py @sargs --update-profile pools59 @opts --output "$out/search-pools"
if($LASTEXITCODE){throw "pools59"}
} finally { $current.ProcessorAffinity=$prev }
& $py -B summarize-r60.py --results $out --write "$out/r60-control.json"
if($LASTEXITCODE){throw 'audit'}
& $py -B -m unittest discover -s . -p 'test*.py'
```
