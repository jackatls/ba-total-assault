# R59　跨阶段原生内存分配

2026-12-16，基于 7d8956f。独立对照四批，每版 48 局热跑，中位数分别为 R58 的 1173.134 与 R59 的 1157.271 ms，耗时减少 1.352%。四批中有 2 批中位数更低。R59 全部 72 局热跑中位数 1159.236 ms，12 局冷跑中位数 1261.303 ms。仍需约 23.2 倍提速才能达到单核整局 50 ms。默认 native 不变。[完整计时与等价摘要](evidence/r59-pools.json) 和 [复算入口](summarize-r59.py)。

## 独立进程计时

Windows Server 2022，CPython 3.13.17 x64，Zig 0.15.2，离线运行时 480345。未加载 BlueArchive.exe 或 UnityPlayer.dll。固定逻辑核 10，盖布拉 TM 1122107，种子 371，[原轴 52 EX](examples/geburah-torment-best-axis.json)。每局独立建战，完成 7200 次原生更新和快照弹出。计时含原生计算、控制、初始及每 600 帧的 13 次观测、日志压缩和赛后维护。按现有口径排除启动、装载、初始创建及报告落盘。逐帧校验、分配探针和 CPU 采样均独立运行。

每行 A 为指定对照，B 为 pools59。每个字母代表一个新进程。第一局冷跑，后六局全计入热跑。每行每版各 12 局热跑，合计 24 冷、144 热，单位 ms。首两行包含 R40 后的累计改进。isolate 和 reverse 单测 R59，最后两行是预先安排的重复验证。负值表示耗时增加。

| 批次 | A | 顺序 | 冷跑按进程排列 | 各进程热跑中位数 | A 热跑 | B 热跑 | 耗时减少 |
|---|---|---|---|---|---:|---:|---:|
| compare | both | BAAB | 1213.1 / 1426.6 / 1478.9 / 1244.1 | 1122.0 / 1342.1 / 1365.9 / 1153.6 | 1356.063 | 1139.595 | 15.963% |
| confirm | both | ABBA | 1445.4 / 1295.8 / 1439.9 / 1444.4 | 1352.2 / 1173.5 / 1161.1 / 1346.8 | 1348.899 | 1168.553 | 13.370% |
| isolate | filters58 | ABBA | 1274.9 / 1212.5 / 1244.7 / 1290.7 | 1168.1 / 1132.9 / 1148.9 / 1207.6 | 1188.226 | 1138.764 | 4.163% |
| reverse | filters58 | BAAB | 1281.4 / 1223.2 / 1347.6 / 1271.4 | 1165.7 / 1138.8 / 1179.6 / 1173.8 | 1159.071 | 1171.235 | -1.049% |
| isolate2 | filters58 | ABBA | 1303.9 / 1275.6 / 1285.4 / 1309.1 | 1220.7 / 1186.3 / 1174.1 / 1160.0 | 1172.844 | 1178.296 | -0.465% |
| reverse2 | filters58 | BAAB | 1240.5 / 1271.7 / 1239.1 / 1251.2 | 1137.2 / 1174.5 / 1141.6 / 1153.4 | 1158.564 | 1144.511 | 1.213% |

| 各列独立取中位数 | 整局 | 原生计算含控制 | 观测等其余耗时 | 赛后 GC | 整局范围 |
|---|---:|---:|---:|---:|---:|
| filters58 直接对照 48 局 | 1173.134 | 1134.299 | 21.664 | 17.646 | 1133.613–1235.492 |
| pools59 直接对照 48 局 | 1157.271 | 1114.396 | 22.516 | 18.942 | 1125.588–1213.740 |
| pools59 全部 72 局 | 1159.236 | 1116.006 | 22.264 | 18.737 | 1116.648–1249.802 |

## 进程内复查

[R59 单独开关](pair-pools-r59.py) 在两次启动时分别以 A 和 B 冷跑，随后依次执行四轮 ABBA 或 BAAB，每轮四局都重新建战。A 在建战前恢复三个原生入口，B 使用新分配路径，切换后先验证代码再进入战斗。两组在同一进程内共享已加载的运行时、堆状态和类初始化，单独列出，不并入上表。

| 执行顺序 | 冷跑 | filters58 热跑中位数 | pools59 热跑中位数 |
|---|---:|---:|---:|
| A 冷，ABBA × 4 | 1233.731 | 1146.224 | 1126.176 |
| B 冷，BAAB × 4 | 1319.164 | 1214.452 | 1193.086 |
| 合并每版 16 局 | — | 1182.878 | 1159.103 |

按相邻的 AB 或 BA 配对，16 对均为 R59 用时更少。独立进程四批合并的耗时减少 1.352%，其中前两批合并为 1176.206 与 1151.308 ms，后两批合并为 1165.021 与 1163.779 ms。汇总中位数受进程间波动影响。进程内交替每局都写入并校验三个入口，R58 对照也会加载未启用的实验库。

## 原生分配器变更

R58 的 9537 个热跑原生 CPU 样本中，有 1347 个栈经过两个主要小对象分配方法。其中 588 个采样时在 ntdll。这个过程横跨实体、被动、角色、协程、效果和汇总。R57 在每次补货时逐节点寻找第 16 项，使用时再访问这些节点。该版本四批只赢一批。R59 从 R58 出发，尝试只沿链表向前消费一次，同时覆盖数组所用的两个底层分配入口。

- [绑定与作用域](native_pools_r59.py) 核对独立运行时、元数据、原生方法与三个入口字节，复用 R55 已校验的页标记窗口。仅运行于批次所属线程。每批最多 600 帧，且原生 GC 已延后。关闭时先结清分配统计和归还空闲块，再恢复原生 GC。原版、R57 和计数模式与正式 R59 分开运行。
- [C 实现](native-pools-r59.c) 在原生分配锁内摘下已有空闲链表。无引用、普通引用扫描和指定类型扫描分别管理，大小从原表读取。仅处理 16 至 256 字节申请。每次只消耗独立空闲块，保留原生对象计数、初始化、页标记和通知。类状态未就绪、终结器、特殊布局、未知大小、空表等退回原方法。其他线程继续走原生分配，不持锁调用战斗代码。
- 离开批次时将未用部分归还原表。仅当公共表同时已补货才遍历剩余尾部并接回新节点。消耗字节按本线程累加，取新链表、走本地入口的慢路径或结束该批次时在锁内结算。批次内的全局分配字节计数可能滞后，其他线程看到的空闲块和指针地址也可能改变。尚未证明内部 GC 时序和任意并发场景均一致。禁止据此扩展到在线游戏和其他运行时版本。

[边界检查](test-pools-r59.c) 开启断言，覆盖 6000 个对象、14 次底层申请、111 次批次开关、其他线程、部分消费、清零和原生回退。模拟归还前公共链表已有新节点，核对顺序和归还后的末尾。合计补充 218 次，归还 194 条剩余链，结算 616448 字节。[Python 测试](test_pools_r59.py) 复查异常退出时批次先于 GC 关闭、禁用与计数错误。

[计数版](count-pools-r59.py) 使用逻辑核 8 独立重放，实际消耗与入账字节在各局结束时相符。下表的走新路径次数合并对象和底层申请，底层申请不等于对象个数。归还列按链表计，合并指归还时公共链表已有新节点。

| 局 | 走新路径 | 对象入口 | 底层入口 | 取表 | 归还 | 合并 | 消耗字节 | 入账字节 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 冷 | 2301847 | 1681254 | 620593 | 48439 | 3251 | 181 | 171134320 | 171134320 |
| 热 1 | 2300302 | 1680450 | 619852 | 48681 | 3265 | 178 | 171029600 | 171029600 |
| 热 2 | 2300106 | 1680324 | 619782 | 48913 | 3281 | 179 | 171010800 | 171010800 |

## 等价范围

对照 R40 原生记录的回放固定在核 6。关闭诊断后逐次核对解压后的状态字节、输入、实际出牌、终局和评分。盖布拉 371 第 0 帧三个空槽，第 1 帧依次为 10007、20040、16016，余牌与手牌在两版均一致，末帧超时，伤害 32651415。下表为仓库 raid-progress 评分。609、932 和黑白仅对照每 30 帧与末帧，未验证所有 Boss 或未导出的内部状态。

| 场景 | 更新帧 | EX | 对照点 | 评分 |
|---|---:|---:|---:|---:|
| 盖布拉 371 | 7200 | 52 | 7201 逐帧 | 1754.64 |
| 盖布拉 609 | 6245 | 39 | 210 | 465.12 |
| 盖布拉 932 | 7200 | 50 | 241 | 359.28 |
| 黑白 314159 | 3588 | 3 | 121 | 10812 |

搜索用 5933 生成 4 套随机程序，分别在 1709、20261215、82703 上与默认 native 配对。核 10 单进程依次回放，观测间隔 600 帧，保留末帧。12 对的输入、事件、实际技能、展开轴、状态、终局和得分相符。单版 296 笔出牌，12 对有效。

使用 [R56 探针](UPDATE-R56.md) 在核 8 分别重放 R58 与 R59 各 1 冷 2 热。按原生更新序号、归一化类标识和大小逐笔生成顺序摘要并比对，冷对冷、热对热均一致。每版冷跑 2611145 次，177850554 字节。每局热跑 2587138 次，176468582 字节。这个检查覆盖原生分配回调可见的对象，不校验堆地址和对象释放顺序。

## 整局的时间分布

额外核对每局加载、初始化和赛后内存记录，重新从磁盘读取每份正式报告、输入和全部观测记录。下表的扩展计时逐局加入设置恢复、数据加载与战斗初始化后取中位数，不含进程启动和最后的报告写盘。样本数沿用独立进程不同批次各自的全部热跑。内存列为进程私有字节的采样值，不能证明不存在长期累积。

| 配置 | 热跑局数 | 加载 ms | 初始化 ms | 扩展计时 ms | 采样峰值 MiB | 回收后最高 MiB |
|---|---:|---:|---:|---:|---:|---:|
| both | 24 | 25.769 | 67.066 | 1443.376 | 487.500 | 487.500 |
| filters58 | 48 | 25.632 | 65.866 | 1260.289 | 485.309 | 485.309 |
| pools59 | 72 | 25.907 | 67.184 | 1249.491 | 486.672 | 486.191 |

逐局用正式总时间减去计算时间，R59 的观测、日志等宿主工作与维护耗时合计中位数为 41.532 ms，范围 35.469 至 50.042 ms。已有 1 局仅这部分超过 50 ms。即使只考虑其余局次，留给 7200 次更新和出牌控制的时间也很有限。

独立的 TSC 探针在核 8 每版运行 1 冷 4 热。按每局状态查询、Update、PopSnapshot 的计数总和计算，Update 占比热跑中位数分别为 R58 的 99.1891% 和 R59 的 99.1916%。计数包含探针和调度干扰，未换算成正式毫秒数。

## 跨阶段 CPU 采样

R58 由已归档路径复核哈希，R59 另采 1 冷 14 热。只汇总热跑。首行是原有对象、数组、两个底层分配方法栈及 R59 模块自身的并集。其余七行只统计该并集外的样本。按 R53 外层阶段分组，各行互斥，合计为各版原生批次样本数。

| 采样位置 | filters58 | pools59 |
|---|---:|---:|
| 分配相关并集 | 1804 / 9537（18.92%） | 1500 / 9291（16.14%） |
| 实体 | 3095 / 9537（32.45%） | 3063 / 9291（32.97%） |
| 效果 | 1132 / 9537（11.87%） | 1078 / 9291（11.60%） |
| 角色 | 780 / 9537（8.18%） | 837 / 9291（9.01%） |
| 被动 | 676 / 9537（7.09%） | 724 / 9291（7.79%） |
| 协程 | 664 / 9537（6.96%） | 653 / 9291（7.03%） |
| 汇总 | 144 / 9537（1.51%） | 166 / 9291（1.79%） |
| 阶段未定 | 1242 / 9537（13.02%） | 1270 / 9291（13.67%） |

原有两个底层分配栈中的系统库样本从 588 变为 185，R59 模块自身有 677 个样本。调用栈只记录原生库的方法，系统库内部的采样可能丢掉经实验库转入的调用方。各版本系统库全部样本分别为 648 与 271。这些是采样分布，不能直接当作时间收益或锁竞争次数。

按采样时的模块和地址桶计数，从高到低累计。R59 的 1173 个桶中，前 70 个覆盖一半样本，前 314 个覆盖八成，前 749 个覆盖九成五。没有展开信息的叶函数可能按邻近地址聚合，这些数字只反映开销分散程度。

## 本轮判断

R59 在同进程交替的两种顺序都降低了热跑中位数。最小的相邻差只有 0.093 ms，独立进程还有两批反向结果。保留 pools59 供实验，并保留 filters58 对照。减少原生锁路径的样本只改善了一小部分开销。改造后的分配库仍有成本，单靠分配优化无法满足单核 50 ms 目标。

下一步在相同轨迹上分别拆解原生 Update 与观测维护。原生侧优先核查多处共同的容器遍历、接口调用和对象创建，以及哪些阶段确实能证明输入未变。宿主侧核查观测、压缩和临时对象释放，保留每个要求的观测点和赛后维护。继续保留逐帧对照，禁止跳过原生推进或复用旧战斗。

## 复现与恢复

在 tools/native-host 执行 `python -B summarize-r59.py` 可从仓库证据重新计算。完整采集需要 [R58](UPDATE-R58.md) 的本地 helper、原始 compare 和 cpu 目录、R40 参考回放与离线场景。$local 和 $py 按本机实际安装路径设置。旧 CPU 路径按历史哈希核验，不可用另一批采样直接替换。原始诊断、工作目录和游戏文件保留在本机。

恢复时结束该工作进程。搜索改用 `--update-profile filters58` 并去掉 `--pools-r59`，回放同步去掉 `--pools-sha256`。直接运行去掉 `--experimental-pools-r59`。默认 native 不启用任何实验。磁盘上的游戏库未改变。

```powershell
$local='C:/bawork/ba-total-assault/.local'
$zig="$local/native-build-tools/ziglang/zig.exe"
$old="$local/r41-main/passive2.dll"
$common=@('--game',"$local/all-raid-runtime-01",'--data-dir',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--cpu','10','--casts','52','--passive-r40',$old)
$py=(Get-Command python.exe).Source
$out="$local/r59-repeat"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$cc=@('cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing','-target','x86_64-windows-gnu')
& $zig @cc -shared native-pools-r59.c -o "$out/pools59.dll"
if($LASTEXITCODE){throw 'build r59'}
& $zig @cc -shared -DBA_POOL_TRACE native-pools-r59.c -o "$out/trace59.dll"
if($LASTEXITCODE){throw 'trace r59'}
& $zig @cc -UNDEBUG test-pools-r59.c -o "$out/test-pools.exe"
if($LASTEXITCODE){throw 'test build'}
& "$out/test-pools.exe" | Set-Content -Encoding Ascii -LiteralPath "$out/edges.json"
if($LASTEXITCODE){throw 'test failed'}
Get-Content "$out/edges.json"
& $py -B count-pools-r59.py --baseline "$local/r58-main/compare" --out "$out/count" --trace "$out/trace59.dll"
if($LASTEXITCODE){throw 'counters'}
& $py -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --query-r51 "$local/r51-main/query51.dll" --query-sha256 ((Get-FileHash -LiteralPath "$local/r51-main/query51.dll").Hash) --borrow-r46 --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --reader-sha256 ((Get-FileHash -LiteralPath "$local/r49-main/bin/checkpoint49.dll").Hash) --steps-r54 "$local/r54-v2/steps54.dll" --steps-sha256 ((Get-FileHash -LiteralPath "$local/r54-v2/steps54.dll").Hash) --marks-r55 --filters-r58 "$local/r58-main/live/filters58.dll" --filters-sha256 ((Get-FileHash -LiteralPath "$local/r58-main/live/filters58.dll").Hash) --pools-r59 "$out/pools59.dll" --pools-sha256 ((Get-FileHash -LiteralPath "$out/pools59.dll").Hash)
if($LASTEXITCODE){throw 'replay'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$out/pools59.dll" --repeat 7 --output "$out/compare" --order pools59 both both pools59
if($LASTEXITCODE){throw 'bench'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$out/pools59.dll" --repeat 7 --output "$out/confirm" --order both pools59 pools59 both
if($LASTEXITCODE){throw 'confirm'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$out/pools59.dll" --repeat 7 --output "$out/isolate" --order filters58 pools59 pools59 filters58
if($LASTEXITCODE){throw 'isolate'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$out/pools59.dll" --repeat 7 --output "$out/reverse" --order pools59 filters58 filters58 pools59
if($LASTEXITCODE){throw 'reverse'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$out/pools59.dll" --repeat 7 --output "$out/isolate2" --order filters58 pools59 pools59 filters58
if($LASTEXITCODE){throw 'isolate2'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$local/r58-main/live/filters58.dll" --pools-r59 "$out/pools59.dll" --repeat 7 --output "$out/reverse2" --order pools59 filters58 filters58 pools59
if($LASTEXITCODE){throw 'reverse2'}
$sargs=@('--game',"$local/all-raid-runtime-01",'--data',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--workers','1','--seeds','1709','20261215','82703','--count','4','--checkpoint','600','--objective','raid-progress','--method','batch','--search-seed','5933','--defer-native-gc')
$opts=@('--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--passive-r40',$old,'--query-r51',"$local/r51-main/query51.dll",'--reader-r49',"$local/r49-main/bin/checkpoint49.dll",'--steps-r54',"$local/r54-v2/steps54.dll",'--filters-r58',"$local/r58-main/live/filters58.dll",'--pools-r59',"$out/pools59.dll")
$current = Get-Process -Id $PID
$prev=$current.ProcessorAffinity
try {
$current.ProcessorAffinity=[IntPtr]1024
& $py -B search-native.py @sargs --update-profile pools59 @opts --output "$out/search-pools"
if($LASTEXITCODE){throw "pools59"}
& $py -B search-native.py @sargs --update-profile native --output "$out/search-native"
if($LASTEXITCODE){throw "native"}
} finally { $current.ProcessorAffinity=$prev }
& $py -B profile-allocation-r47.py --frames --zig $zig --baseline "$out/isolate" --arm filters58 --out "$out/reference"
if($LASTEXITCODE){throw 'R58 census'}
& $py -B profile-allocation-r47.py --frames --zig $zig --baseline "$out/compare" --arm pools59 --out "$out/census"
if($LASTEXITCODE){throw 'R59 census'}
& $py -B sample-cpu-r45.py --paths --zig $zig --baseline "$out/compare" --out "$out/cpu" --repeat 15
if($LASTEXITCODE){throw 'cpu'}
& $py -B pair-pools-r59.py --baseline "$out/compare" --out "$out/pair"
if($LASTEXITCODE){throw 'pair'}
& $py -B count-pools-r59.py --baseline "$out/isolate" --ticks --out "$out/ticks"
if($LASTEXITCODE){throw 'scope timings'}
& $py -B summarize-r59.py --results $out --baseline "$local/r58-main" --write "$out/recomputed.json"
if($LASTEXITCODE){throw 'audit'}
& $py -B summarize-r59.py
```
