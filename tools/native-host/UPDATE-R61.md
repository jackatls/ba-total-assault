# R61　战斗属性字典的实时查询

2026-12-16，基于 ba1812d。独立对照四批，R60 和 R61 每版 48 局热跑，中位数分别为 1122.187 与 1125.811 ms，R61 耗时增加 0.323%。四批中有 3 批中位数更低。R61 全部 72 局热跑中位数 1126.247 ms，12 局冷跑中位数 1224.5001 ms。仍需约 22.5 倍提速才能达到单核整局 50 ms。默认 native 不变。[完整计时与等价摘要](evidence/r61-stats.json) 和 [复算入口](summarize-r61.py)。

## 独立进程计时

Windows Server 2022，CPython 3.13.17 x64，Zig 0.15.2，离线运行时 480345。未加载 BlueArchive.exe 或 UnityPlayer.dll。固定逻辑核 10，盖布拉 TM 1122107，种子 371，[原轴 52 EX](examples/geburah-torment-best-axis.json)。每局独立建战，完成 7200 次原生更新和快照弹出。计时含原生计算、控制、初始及每 600 帧的 13 次观测、日志压缩和赛后维护。按现有口径排除启动、装载、初始创建及报告落盘。逐帧校验、分配探针和 CPU 采样均独立运行。

每行 A 为指定对照，B 为 stats61。每个字母代表一个新进程。第一局冷跑，后六局全计入热跑。每行每版各 12 局热跑，合计 24 冷、144 热，单位 ms。首两行包含 R40 后的累计改进。isolate 和 reverse 单测 R61，最后两行是预先安排的重复验证。负值表示耗时增加。

| 批次 | A | 顺序 | 冷跑按进程排列 | 各进程热跑中位数 | A 热跑 | B 热跑 | 耗时减少 |
|---|---|---|---|---|---:|---:|---:|
| compare | both | BAAB | 1268.7 / 1513.3 / 1505.7 / 1255.0 | 1170.4 / 1401.6 / 1405.8 / 1156.0 | 1402.803 | 1158.542 | 17.412% |
| confirm | both | ABBA | 1462.8 / 1219.5 / 1215.2 / 1452.4 | 1356.8 / 1121.2 / 1116.1 / 1401.2 | 1360.356 | 1119.461 | 17.708% |
| isolate | control60 | ABBA | 1331.6 / 1265.5 / 1223.1 / 1210.4 | 1214.8 / 1148.1 / 1112.6 / 1110.0 | 1142.070 | 1132.106 | 0.872% |
| reverse | control60 | BAAB | 1188.6 / 1206.2 / 1207.9 / 1255.4 | 1095.5 / 1099.7 / 1102.9 / 1167.8 | 1101.223 | 1132.868 | -2.874% |
| isolate2 | control60 | ABBA | 1262.9 / 1186.0 / 1184.8 / 1181.2 | 1166.2 / 1086.4 / 1111.0 / 1086.8 | 1123.210 | 1092.261 | 2.755% |
| reverse2 | control60 | BAAB | 1234.7 / 1234.1 / 1225.6 / 1225.9 | 1140.7 / 1132.4 / 1149.5 / 1126.6 | 1138.974 | 1135.787 | 0.280% |

| 各列独立取中位数 | 整局 | 原生计算含控制 | 观测等其余耗时 | 赛后 GC | 整局范围 |
|---|---:|---:|---:|---:|---:|
| control60 直接对照 48 局 | 1122.187 | 1084.417 | 17.682 | 17.759 | 1080.657–1234.787 |
| stats61 直接对照 48 局 | 1125.811 | 1089.308 | 17.742 | 18.726 | 1082.808–1186.897 |
| stats61 全部 72 局 | 1126.247 | 1089.308 | 17.766 | 19.054 | 1082.808–1186.897 |

固定轴的完整成本没有稳定改善。前两批直接对照合并后 R60 与 R61 分别为 1109.529、1132.868 ms，后两批分别为 1138.974、1125.811 ms。进程启动间的波动会影响很小的单项收益。保留 R60 作为既有对照，stats61 仅供实验。

## 属性读取

R60 的采样中有 193 / 8953 个原生批次样本落在两个调用方下的同一字典读取中，约 2.16%。核对离线运行时中已初始化的闭合泛型后，确认两处读取的是 `Dictionary<FlatData.StatType,System.Int64>`。哈希取枚举的低 31 位，相等性比较用全部 32 位。值是有符号的 64 位属性，零值和键不存在需要分开。

[查询代码](native-stats-r61.c) 和 [加载器](native_stats_r61.py) 只作用于经散列与调用点校验的独立构建 480345。初次成功命中前走原生，核对泛型方法、默认比较器、枚举转换与整型哈希入口。继续按桶和冲突链的实际顺序读取，保留默认比较器发布时的内存屏障。只记方法和类型元数据地址，每次都重新读取字典、桶、条目和数值。其他线程、自定义比较器、长度异常、越界或成环均回到原路径。没有缓存战斗状态、目标或查询值。未修改游戏磁盘文件。

[边界测试](test-stats-r61.c) 验证 100000 次查找，50000 次命中，另外验证覆盖、删除后重插、同哈希不同符号位、空表、失效比较器和异常链。累计走过 2104367 条冲突链链接，其中 222314 次遇到同哈希不同键。这里是数据结构测试，所有战斗性能数字独立来自真实原生工作进程。

[逐次对照](check-stats-r61.py) 用逻辑核 8 的另一份诊断库，对每次走新路径的查询同时调用原函数，比较命中布尔值和输出的八个字节，向战斗返回原结果。下表中命中与未命中只统计新路径。前三局观测间隔为 600 帧，其余沿用各自对照频率。计时版无计数器和双算。

| 场景 | 调用 | 初始化 | 其他回退 | 命中 | 未命中 | 不符 |
|---|---:|---:|---:|---:|---:|---:|
| 371 冷 | 191182 | 1 | 0 | 185633 | 5548 | 0 |
| 371 热 1 | 191182 | 0 | 0 | 185634 | 5548 | 0 |
| 371 热 2 | 191182 | 0 | 0 | 185634 | 5548 | 0 |
| 609 | 165665 | 1 | 0 | 161016 | 4648 | 0 |
| 932 | 185481 | 1 | 0 | 180314 | 5166 | 0 |
| 314159 | 64463 | 1 | 0 | 62128 | 2334 | 0 |
| 合计 | 989155 | 4 | 0 | 960359 | 28792 | 0 |

## 同进程复测

[进程内对照](pair-stats-r61.py) 分两次启动。A 和 B 共享同一运行时与辅助库，每局在建战前写回并核对两个入口，A 使用原生调用，B 使用新查询。每局重新建战，先冷跑一次，然后逐对比较相邻的 AB 或 BA。结果单列，不并入上方独立进程计时。

| 顺序 | 冷跑 ms | control60 热跑中位 ms | stats61 热跑中位 ms | 耗时减少对数 |
|---|---:|---:|---:|---:|
| A 冷，ABBA × 4 | 1206.381 | 1124.204 | 1121.638 | 5/8 |
| B 冷，BAAB × 4 | 1236.257 | 1142.213 | 1139.453 | 7/8 |
| 合并 | — | 1137.820 | 1135.445 | 12/16 |

## 等价核验

在逻辑核 6 的独立任务中执行 [原版对照](replay-equivalence-r41.py)。比较原生观测记录的解压字节、初始和逐帧状态、输入与实际使用记录、终局及 raid-progress 评分。另核对 R60 的依赖和结果。盖布拉 371 第 0 帧三格为空，第 1 帧依次为 10007、20040、16016，余牌顺序一致。原生 7200 次 Update 和快照弹出全部执行，出牌、延迟伤害和 Buff 的推进方式保持不变。最终伤害 32651415，超时。其余三条仅每 30 帧及末帧核验。未验证全部内部状态、其他 Boss 与任意运行时。

| 场景 | 帧数 | EX | 核对点 | 搜索评分 |
|---|---:|---:|---:|---:|
| 盖布拉 371 | 7200 | 52 | 7201 | 1754.64 |
| 盖布拉 609 | 6245 | 39 | 210 | 465.12 |
| 盖布拉 932 | 7200 | 50 | 241 | 359.28 |
| 白黑 314159 | 3588 | 3 | 121 | 10812 |

随机种子 6143 生成 4 个出牌程序，分别在种子 1709、20261215、82703 执行。逻辑核 10，单工作进程，依次跑 stats61、native、control60。三版 12 组的程序、事件、检查点、输入、实际出牌、终局与评分相符。每版实际出牌 289 次，合法 11 组。第 5405 帧终局时尚未接受的输入保留为无效。搜索用时仅供参考，长度 3112 至 7200 帧，未反序复测。R60 和 R61 首局分别为 874.882 与 874.126 ms，其余 11 局中位数 1005.161 与 1025.599 ms，新路径在 1 对中更快。

## 原生采样与分配

单独使用逻辑核 8，每次启动的冷跑不并入热跑。每版各四局热跑做 [分项诊断](diagnose-control-r60.py)。原生批次包括页标记和分配表维护。TSC 百分比只在状态查询、Update、PopSnapshot 三项计数之间计算，不能用作完整战斗的用时占比。

| 诊断中位数 | control60 | stats61 |
|---|---:|---:|
| 出牌与控制循环 ms | 27.864 | 26.733 |
| 原生批次 ms | 1071.113 | 1056.253 |
| 状态读取 ms | 7.408 | 7.232 |
| 输入日志 ms | 5.960 | 5.576 |
| 状态编码写出 ms | 4.262 | 4.125 |
| 赛后 GC ms | 16.497 | 17.322 |
| 三项中 Update 占比 % | 99.169 | 99.155 |

R61 原生批次每局热跑分配 2587138 条、载荷 176468582 字节。冷启动与 R60 冷启动的分配记录相符，两局热跑逐帧分配序列与 R60 热跑相符。诊断只覆盖原生推进中记录到的对象，不含控制器本身。

### 属性查找实际覆盖

比较两版各 14 局热跑原生批次调用栈。R60 用上轮原始路径，先核对归档哈希。单次计数为采样命中，不能解释为方法调用次数。下表区分只有一处属性读取的调用方，以及存在两处读取的调用方。最后一列为前两项连同新库指令样本的并集。

| 版本 | 样本总数 | 单读调用方下的原查找 | 重读调用方下的原查找 | 新库 | 并集占比 |
|---|---:|---:|---:|---:|---:|
| control60 | 8953 | 134 | 59 | 0 | 2.16% |
| stats61 | 8750 | 0 | 53 | 99 | 1.74% |

**保留的失败和遗漏**　这两处替换没有覆盖两个调用方下的所有查询。复查原方法发现，第二个调用方在检查属性非零后重新读取管理器和同一属性，再用于除法计算。R61 只替换第一次读取，第二次仍走原生。两条路径的单独执行次数不能从这个采样表推得。禁止直接复用上次返回值，必须先约束可能发生的改写、比较器行为和初始化。即使这个方法的开销全部消失，单凭这部分也远不足以达到目标。

### 下一步优先处理哪些阶段

按栈归类，R61 的 8750 个热跑样本中 7172 个命中至少一个已列分组，1578 个未命中。每行统计包含该路径的样本。仅本组表示没有同时命中其他列出的组。分配交集已经包含在总计内，不能跨行相加。锚点与交集组合见 [复算脚本](summarize-r61.py) 和证据。这里的效果结算和实体处理都是指定分支，并未覆盖所有相关代码。

| 分组 | 含该路径 | 比例 | 仅本组 | 与分配交集 |
|---|---:|---:|---:|---:|
| 光环和目标筛选 | 1439 | 16.45% | 1110 | 318 |
| 效果结算分支 | 1208 | 13.81% | 989 | 205 |
| 被动更新 | 781 | 8.93% | 626 | 153 |
| 协程 | 1010 | 11.54% | 810 | 99 |
| 行为树 | 505 | 5.77% | 451 | 51 |
| 弹道 | 562 | 6.42% | 397 | 165 |
| 位置中心 | 250 | 2.86% | 250 | 0 |
| 实体处理分支 | 1013 | 11.58% | 784 | 155 |
| 支援处理 | 410 | 4.69% | 363 | 28 |
| 内存分配 | 1280 | 14.63% | 123 | — |

另用 [分配栈探针](allocation-r48.c) 按平均约 1/256 概率独立采样，核对每局的完整类型表。两局热跑共 20093 条分配栈，其中 4995 条含光环或目标筛选。按栈同时出现的情况分开计数，只有光环 2369 条，只有目标查询 1489 条，两者都有 1137 条。样本数不等于该方法耗时，不能据此直接声称提速。

| 光环或目标筛选下的分配类型 | 样本 |
|---|---:|
| `MX.Logic.BattleEntities.Aura.<>c__DisplayClass93_1` | 315 |
| `MX.Logic.BattleEntities.Aura.<>c__DisplayClass93_0` | 285 |
| `MX.Logic.BattleEntities.Aura.<>c__DisplayClass91_0` | 270 |
| `System.Collections.Generic.List<MX.Logic.BattleEntities.BattleEntity>` | 258 |
| `System.Collections.Generic.List.Enumerator<MX.Logic.Data.LogicEffectValue>` | 246 |
| `System.Predicate<MX.Logic.Skills.LogicEffects.LogicEffect>` | 244 |
| `MX.Logic.BattleEntities.BattleEntity[]` | 235 |
| `MX.Logic.BattleEntities.?.<>c__DisplayClass42_0` | 233 |
| `System.Predicate<MX.Logic.BattleEntities.DotAbility>` | 231 |

### 结论和后续

样本中 4995 条涉及光环或目标查询。闭包对象 1991 条，Predicate、Func、Action 委托合计 1417 条，共占这组样本的 68.23%。按栈中首个战斗逻辑方法归类，Aura.ApplyAbility 附近有 600 条闭包、244 条委托和 246 条枚举器样本。这个分支的直接开销和它调用的筛选开销可能重叠。下一步先测该方法中已证明不外泄的短生命周期对象，并核对调用顺序、提前退出、过期和回调修改列表的情况。R52 在模板方法中减少对象后未稳定提速，不能仅凭数量选择版本。

独立进程的两轮直接对照结论相反，随机轴热跑中也只有 1/11 对耗时更少。保留 R60，R61 实验不默认启用。R61 计入数据装载与建战的热跑中位数为 1219.690 ms。正式热跑中计算以外的时间中位数为 37.711 ms。按这个量级，距离单核完整 50 ms 还需同时减少控制、观测、赛后回收和绝大部分原生更新成本。

## 恢复与复现

退出该独立进程即撤销实验。搜索改为 `--update-profile control60` 并去掉 `--stats-r61`，回放去掉 `--stats-r61` 和 `--stats-sha256`，直接运行去掉 `--experimental-stats-r61`。保持默认 native 或另开原版工作进程也可回退。

在 tools/native-host 运行 `python -B summarize-r61.py` 用仓库摘要复算。R60 与 R61 共用 [整局、回放和搜索验收逻辑](audit_control_series.py)，版本分别核验探针和依赖。已经从 R60 原始文件重新构建出与原归档逐项一致的结果。100 项 Python 测试和 R45 至 R61 归档复算通过。[反例测试](test_stats_r61.py) 要求计时混入诊断版、错用采样来源、事件和评分证据改变等情况被检出。

完整复跑需准备 [R60](UPDATE-R60.md) 已验证的本地依赖、R40 原生回放、相同离线运行时、Zig、Python 3.13 x64 和 r60-main/cpu 的原始采样路径。后者与仓库 R60 记录按哈希核对，不能用另一批随机采样冒充。若只需新计时和逐帧核验，不依赖上轮 CPU 栈原件。本次日志在本机 r61-main。以下命令按本地路径调整后在新目录执行。

```powershell
$local='C:/bawork/ba-total-assault/.local'
$zig="$local/native-build-tools/ziglang/zig.exe"
$old="$local/r41-main/passive2.dll"
$common=@('--game',"$local/all-raid-runtime-01",'--data-dir',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--cpu','10','--casts','52','--passive-r40',$old)
$py=(Get-Command python.exe).Source
$out="$local/r61-repeat"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
New-Item -ItemType Directory "$out/live" -ErrorAction Stop|Out-Null
$cc=@('cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing','-target','x86_64-windows-gnu')
& $zig @cc -shared native-stats-r61.c -o "$out/live/stats61.dll"
if($LASTEXITCODE){throw 'build r61'}
& $zig @cc -shared -DBA_STATS_SHADOW native-stats-r61.c -o "$out/live/trace61.dll"
if($LASTEXITCODE){throw 'trace r61'}
$cc=@('cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing','-target','x86_64-windows-gnu')
& $zig @cc test-stats-r61.c -o "$out/live/test-stats.exe"
if($LASTEXITCODE){throw 'build edge test'}
& "$out/live/test-stats.exe" | Out-File -Encoding ascii "$out/edges.json"
if($LASTEXITCODE){throw 'stat map test'}
Get-Content -LiteralPath "$out/edges.json"
& $py -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --query-r51 "$local/r51-main/query51.dll" --query-sha256 ((Get-FileHash -LiteralPath "$local/r51-main/query51.dll").Hash) --borrow-r46 --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --reader-sha256 ((Get-FileHash -LiteralPath "$local/r49-main/bin/checkpoint49.dll").Hash) --steps-r54 "$local/r54-v2/steps54.dll" --steps-sha256 ((Get-FileHash -LiteralPath "$local/r54-v2/steps54.dll").Hash) --marks-r55 --filters-r58 "$local/r58-main/live/filters58.dll" --filters-sha256 ((Get-FileHash -LiteralPath "$local/r58-main/live/filters58.dll").Hash) --pools-r59 "$local/r59-main/pools59.dll" --pools-sha256 ((Get-FileHash -LiteralPath "$local/r59-main/pools59.dll").Hash) --control-r60 --stats-r61 "$out/live/stats61.dll" --stats-sha256 ((Get-FileHash -LiteralPath "$out/live/stats61.dll").Hash)
if($LASTEXITCODE){throw 'equivalence'}
if(!(Get-Content "$out/eq/evidence.json" -Raw|ConvertFrom-Json).matched){throw 'bad eq'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$local/r59-main/pools59.dll" --stats-r61 "$out/live/stats61.dll" --repeat 7 --output "$out/compare" --order stats61 both both stats61
if($LASTEXITCODE){throw 'bench'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$local/r59-main/pools59.dll" --stats-r61 "$out/live/stats61.dll" --repeat 7 --output "$out/confirm" --order both stats61 stats61 both
if($LASTEXITCODE){throw 'confirm'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$local/r59-main/pools59.dll" --stats-r61 "$out/live/stats61.dll" --repeat 7 --output "$out/isolate" --order control60 stats61 stats61 control60
if($LASTEXITCODE){throw 'isolate'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$local/r59-main/pools59.dll" --stats-r61 "$out/live/stats61.dll" --repeat 7 --output "$out/reverse" --order stats61 control60 control60 stats61
if($LASTEXITCODE){throw 'reverse'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$local/r59-main/pools59.dll" --stats-r61 "$out/live/stats61.dll" --repeat 7 --output "$out/isolate2" --order control60 stats61 stats61 control60
if($LASTEXITCODE){throw 'isolate2'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$local/r59-main/pools59.dll" --stats-r61 "$out/live/stats61.dll" --repeat 7 --output "$out/reverse2" --order stats61 control60 control60 stats61
if($LASTEXITCODE){throw 'reverse2'}
$sargs=@('--game',"$local/all-raid-runtime-01",'--data',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--workers','1','--seeds','1709','20261215','82703','--count','4','--checkpoint','600','--objective','raid-progress','--method','batch','--search-seed','6143','--defer-native-gc')
$opts=@('--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--passive-r40',$old,'--query-r51',"$local/r51-main/query51.dll",'--reader-r49',"$local/r49-main/bin/checkpoint49.dll",'--steps-r54',"$local/r54-v2/steps54.dll",'--filters-r58',"$local/r58-main/live/filters58.dll",'--pools-r59',"$local/r59-main/pools59.dll")
$current = Get-Process -Id $PID
$prev=$current.ProcessorAffinity
try {
$current.ProcessorAffinity=[IntPtr]1024
& $py -B search-native.py @sargs --update-profile stats61 @opts --stats-r61 "$out/live/stats61.dll" --output "$out/search-stats"
if($LASTEXITCODE){throw "stats61"}
& $py -B search-native.py @sargs --update-profile native --output "$out/search-native"
if($LASTEXITCODE){throw "native"}
} finally { $current.ProcessorAffinity=$prev }
$sargs=@('--game',"$local/all-raid-runtime-01",'--data',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--workers','1','--seeds','1709','20261215','82703','--count','4','--checkpoint','600','--objective','raid-progress','--method','batch','--search-seed','6143','--defer-native-gc')
$opts=@('--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--passive-r40',$old,'--query-r51',"$local/r51-main/query51.dll",'--reader-r49',"$local/r49-main/bin/checkpoint49.dll",'--steps-r54',"$local/r54-v2/steps54.dll",'--filters-r58',"$local/r58-main/live/filters58.dll",'--pools-r59',"$local/r59-main/pools59.dll")
$current = Get-Process -Id $PID
$prev=$current.ProcessorAffinity
try {
$current.ProcessorAffinity=[IntPtr]1024
& $py -B search-native.py @sargs --update-profile control60 @opts --output "$out/search-control"
if($LASTEXITCODE){throw "control60"}
} finally { $current.ProcessorAffinity=$prev }
& $py -B profile-allocation-r47.py --frames --zig $zig --baseline "$out/compare" --arm stats61 --out "$out/census"
if($LASTEXITCODE){throw 'R61 census'}
& $py -B sample-cpu-r45.py --paths --zig $zig --baseline "$out/compare" --out "$out/cpu" --repeat 15
if($LASTEXITCODE){throw 'cpu'}
& $py -B pair-stats-r61.py --baseline "$out/compare" --out "$out/pair"
if($LASTEXITCODE){throw 'pair'}
& $py -B check-stats-r61.py --baseline "$out/isolate" --trace "$out/live/trace61.dll" --out "$out/pilot"
if($LASTEXITCODE){throw 'R61 pilot'}
& $py -B check-stats-r61.py --replay "$out/eq" --trace "$out/live/trace61.dll" --out "$out/shadow"
if($LASTEXITCODE){throw 'R61 shadows'}
& $py -B diagnose-control-r60.py --arms control60 stats61 --baseline "$out/isolate" --out "$out/ticks"
if($LASTEXITCODE){throw 'diagnose'}
& $py -B profile-allocation-r47.py --paths --zig $zig --baseline "$out/compare" --arm stats61 --out "$out/calls"
if($LASTEXITCODE){throw 'R61 paths'}
& $py -B summarize-r61.py --results $out --write "$out/r61-stats.json"
if($LASTEXITCODE){throw 'audit'}
& $py -B -m unittest discover -s . -p 'test*.py'
```
