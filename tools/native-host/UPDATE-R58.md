# R58　原生目标筛选的逐项核对与计时

2026-12-16，基于 70cbd39。**独立进程对照两批更快，两批更慢。** 独立对照四批，每版 48 局热跑，中位数分别为 marks55 的 1210.333 与 filters58 的 1186.199 ms。R58 全部 72 局热跑中位数 1167.335 ms，12 局冷跑中位数 1258.924 ms。仍需约 23.3 倍提速才能达到单核整局 50 ms。默认 native 不变。[完整计时与等价摘要](evidence/r58-filters.json) 和 [复算入口](summarize-r58.py)。

## 独立进程计时

Windows Server 2022，CPython 3.13.17 x64，Zig 0.15.2，离线运行时 480345。未加载 BlueArchive.exe 或 UnityPlayer.dll。固定逻辑核 10，盖布拉 TM 1122107，种子 371，[原轴 52 EX](examples/geburah-torment-best-axis.json)。每局独立建战，完成 7200 次原生更新和快照弹出。计时含原生计算、控制、初始及每 600 帧的 13 次观测、日志压缩和赛后维护。按现有口径排除启动、装载、初始创建及报告落盘。逐帧校验、分配探针和 CPU 采样均独立运行。

每行 A 为指定对照，B 为 filters58。每个字母代表一个新进程。第一局冷跑，后六局全计入热跑。每行每版各 12 局热跑，合计 24 冷、144 热，单位 ms。首两行包含 R40 后的累计改进。isolate 和 reverse 单测 R58，最后两行是预先安排的重复验证。负值表示耗时增加。

| 批次 | A | 顺序 | 冷跑按进程排列 | 各进程热跑中位数 | A 热跑 | B 热跑 | 耗时减少 |
|---|---|---|---|---|---:|---:|---:|
| compare | both | BAAB | 1241.3 / 1443.0 / 1483.4 / 1265.2 | 1151.0 / 1349.0 / 1375.8 / 1161.3 | 1359.104 | 1154.586 | 15.048% |
| confirm | both | ABBA | 1426.4 / 1250.1 / 1240.0 / 1489.8 | 1334.1 / 1152.1 / 1145.8 / 1386.3 | 1358.881 | 1147.201 | 15.578% |
| isolate | marks55 | ABBA | 1274.5 / 1228.0 / 1244.7 / 1249.7 | 1208.6 / 1143.1 / 1147.9 / 1167.7 | 1173.863 | 1145.045 | 2.455% |
| reverse | marks55 | BAAB | 1286.4 / 1320.0 / 1268.4 / 1306.6 | 1193.9 / 1211.6 / 1179.4 / 1199.5 | 1195.743 | 1196.675 | -0.078% |
| isolate2 | marks55 | ABBA | 1254.4 / 1303.1 / 1294.1 / 1332.6 | 1155.1 / 1195.9 / 1200.8 / 1213.7 | 1183.055 | 1197.835 | -1.249% |
| reverse2 | marks55 | BAAB | 1252.7 / 1327.1 / 1357.4 / 1293.7 | 1170.7 / 1236.4 / 1227.7 / 1190.1 | 1231.804 | 1186.199 | 3.702% |

| 各列独立取中位数 | 整局 | 原生计算含控制 | 观测等其余耗时 | 赛后 GC | 整局范围 |
|---|---:|---:|---:|---:|---:|
| marks55 直接对照 48 局 | 1210.333 | 1163.541 | 22.759 | 18.227 | 1145.792–1277.028 |
| filters58 直接对照 48 局 | 1186.199 | 1141.803 | 23.396 | 19.747 | 1125.730–1241.696 |
| filters58 全部 72 局 | 1167.335 | 1128.759 | 21.993 | 18.059 | 1125.730–1241.696 |

## 进程内复查

[R58 单独开关](pair-filters-r58.py) 在两次启动时分别以 A 和 B 冷跑，随后依次执行四轮 ABBA 或 BAAB，每轮四局都重新建战。A 在建战前恢复完整原方法，B 使用新筛选路径，切换后先验证代码再进入战斗。两组在同一进程内共享已加载的运行时、堆状态和类初始化，单独列出，不并入上表。

| 执行顺序 | 冷跑 | marks55 热跑中位数 | filters58 热跑中位数 |
|---|---:|---:|---:|
| A 冷，ABBA × 4 | 1291.772 | 1207.079 | 1192.079 |
| B 冷，BAAB × 4 | 1320.464 | 1183.623 | 1167.277 |
| 合并每版 16 局 | — | 1190.872 | 1182.762 |

按相邻的 AB 或 BA 配对，16 对中 14 对 R58 用时更少。独立进程四批合并的耗时减少 1.994%，其中前两批合并为 1183.035 与 1167.921 ms，后两批合并为 1217.125 与 1191.373 ms。汇总中位数受进程间波动影响。

## 改了哪段原生计算

[独立运行时](native_filters_r58.py) 限定 Windows x64 离线构建 480345，沿用 R55 的页标记和 R54 的协程遍历。加载时核对原生库、元数据、整个 IsMatch 方法与数组长度读取函数。R57 的分配实验和 R52 的模板实验均未启用。此处只改候选判定的一段，未改帧率、抽卡、出牌、技能重叠、延迟、Buff、随机数推进和快照处理。

[筛选代码](native-filters-r58.c) 保留开头两项和末尾两项原生判断。中间 11 项按原顺序集中判断，首次遇到各项时执行原方法，任一拒绝立即停止。后续只省去能从实时参数证明没有限制的检查。成对的标量必须完全等于当前原生默认值，含集合的条件还需当前与默认集合均为空，额外选项也需相等。两项由模式开关控制的条件仅在关闭时直接通过。其余情况仍调用相同方法，按值复制参数。不保存候选、列表、长度、比较结果或战斗状态。

早期仅认可空指针的诊断版，单局热跑只直接通过 384610 项，另有 320545 项集合指针非空。识别简单列表后通过 512175 项，剩下三类集合使用数组长度读取。最终只认可相同接口的直接计数方法或已核对的一维无额外边界数组，每次重读长度和边界。缓存仅含运行时类信息和方法初始化标记。类未初始化、模式有差异、集合非空、访问方法未知或数组结构不符时都执行原方法。前两版只用于定位原因，未进入计时。

[独立 C 测试](test-filters-r58.c) 的 13328 次调用覆盖 2048 种开关组合、所有首个失败位置、值参数隔离、长度及默认值变化、未知接口和非标准数组。测试显式开启断言。[Python 测试](test_filters_r58.py) 还核对分支落点和计数守恒。[诊断脚本](check-filters-r58.py) 即使判断可以直接通过也实际调用原方法，检查原始返回值和拒绝后的下一项调用次数。计数版不得参与正式测速。

## 正确性

表中“原生”表示非计数版本实际需要调用的判断，包括各项首次调用，拒绝是其中的子集。计数版在逻辑核 8 单独重放，所有项都调用原方法。固定轴的 3 局使用每 600 帧观测，另外三条沿用原回放的每 30 帧和末帧观测。

| 场景 | 判定数 | 可直接通过 | 需原生 | 拒绝 | 结果不符 |
|---|---:|---:|---:|---:|---:|
| 371 冷 | 705155 | 704469 | 686 | 55 | 0 |
| 371 热 1 | 705155 | 704480 | 675 | 55 | 0 |
| 371 热 2 | 705155 | 704480 | 675 | 55 | 0 |
| 609 | 565498 | 564904 | 594 | 48 | 0 |
| 932 | 673167 | 672515 | 652 | 55 | 0 |
| 黑白 314159 | 119042 | 119031 | 11 | 0 | 0 |

关闭计数后，逻辑核 6 对照 R40 原生记录。核对解压后的可见状态、输入、实际技能序列、终局和评分输入。下表是仓库 raid-progress 搜索评分，371 以超时结束，伤害 32651415。单独核对了原生和 R58 的前两帧完整卡牌状态。第 0 帧手中三个槽均为空，第 1 帧按槽位顺序发出 10007、20040、16016，余牌顺序一致。609、932 和黑白只核查采样点，未穷举未导出的内部字段、全部角色或全部 Boss。

| 关卡与种子 | 帧数 | EX | 对照点 | 评分 |
|---|---:|---:|---:|---:|
| 盖布拉 371 | 7200 | 52 | 7201 逐帧 | 1754.64 |
| 盖布拉 609 | 6245 | 39 | 210 | 465.12 |
| 盖布拉 932 | 7200 | 50 | 241 | 359.28 |
| 黑白 314159 | 3588 | 3 | 121 | 10812 |

搜索使用随机种子 5811，生成 4 套程序，分别在 1709、20261215 和 82703 上进行原生与 R58 两版重放，逻辑核 10 单工作进程。12 对均有效，单版合计 364 次出牌。每对的输入、事件、展开轴、观测状态、最终结果和评分匹配。每 600 帧和末帧采样，未用于测量固定轴耗时。

## 分配和 CPU

独立探针在逻辑核 8 记录 1 冷 2 热的分配和另 1 冷 14 热的原生调用栈。R55 的对照取自已有的原始记录，核对归档哈希。热跑每局托管分配从 2714685 次降至 2587138 次，载荷从 180550086 降至 176468582 字节。按类别比较只少了 PersonalityIdConstraint 与 TagConstraint 两种闭包，分别减少 64111 和 63436 次。计数版统计整局筛选次数，分配探针只计原生推进窗口，两种计数范围不同。

| 热跑调用栈 | marks55 | filters58 |
|---|---:|---:|
| 实体阶段 | 4109 / 9241（44.46%） | 4149 / 9537（43.50%） |
| 效果阶段 | 1226 / 9241（13.27%） | 1367 / 9537（14.33%） |
| 角色阶段 | 825 / 9241（8.93%） | 885 / 9537（9.28%） |
| 被动阶段 | 899 / 9241（9.73%） | 918 / 9537（9.63%） |
| 协程阶段 | 728 / 9241（7.88%） | 731 / 9537（7.66%） |
| 汇总阶段 | 186 / 9241（2.01%） | 158 / 9537（1.66%） |
| 阶段未定 | 1268 / 9241（13.72%） | 1329 / 9537（13.94%） |
| 光环或目标选择 | 1667 / 9241（18.04%） | 1629 / 9537（17.08%） |
| IsMatch 或 R58 库 | 753 / 9241（8.15%） | 625 / 9537（6.55%） |
| 原生前置判断 | 477 / 9241（5.16%） | 510 / 9537（5.35%） |
| 分配或页标记 | 1752 / 9241（18.96%） | 1890 / 9537（19.82%） |
| 协程含启动 | 1100 / 9241（11.90%） | 1130 / 9537（11.85%） |

前七行按最外层阶段互斥归类。后五行是有交叠的调用栈，沿用 [R53](UPDATE-R53.md) 的分配调用方和阶段集合。R58 库自身有 78 个热跑样本，已并入 IsMatch。采样占比不能直接折算成节省的毫秒。

## 取舍和下一步

保留 filters58 作为可选实验候选，保留 marks55 直接对照。两种顺序的进程内结果均有改善，但独立进程并未稳定胜出。单核目标未达成。按本批热跑的中位数，观测等其余耗时与赛后维护分别约 22 和 18 ms，原生计算含控制约 1129 ms。只继续削减一个筛选函数无法填平差距。下一步按实体、效果、被动和协程分析共同重复的工作，核查运行时调用次数和可省掉的范围。保留每帧原生更新、当帧读写顺序和全部非默认分支，避免重复 R52 和 R57 的失败路线。

## 恢复与复现

重开离线工作进程，将搜索的 `--update-profile` 改回 `marks55`，去掉 `--filters-r58`。回放同时去掉 `--filters-sha256`，直接运行则去掉 `--experimental-filters-r58`。未修改本地游戏文件。默认仍为原版 `native`。

归档复算在 tools/native-host 运行 `python -B summarize-r58.py`。复跑使用 Windows x64、CPython 3.13、Zig 和 [R55](UPDATE-R55.md) 的本地依赖及 R40 原生参照，按实际路径设置 $local 和 $py。下方最后一步汇总新结果还需要本批对照用的原始 R55 compare、cpu55 和 alloc55 记录，严格核对历史哈希。新采的 CPU 样本有波动，不能替代原始 R55 记录。公开仓库只提交去除本地路径的证据摘要、源码和命令。

```powershell
$local='C:/bawork/ba-total-assault/.local'
$zig="$local/native-build-tools/ziglang/zig.exe"
$old="$local/r41-main/passive2.dll"
$common=@('--game',"$local/all-raid-runtime-01",'--data-dir',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--cpu','10','--casts','52','--passive-r40',$old)
$py=(Get-Command python.exe).Source
$out="$local/r58-repeat"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
New-Item -ItemType Directory "$out/live" -ErrorAction Stop|Out-Null
$cc=@('cc','-O3','-Wall','-Wextra','-Werror','-fno-strict-aliasing','-target','x86_64-windows-gnu')
& $zig @cc -shared native-filters-r58.c -o "$out/live/filters58.dll"
if($LASTEXITCODE){throw 'build r58'}
& $zig @cc -shared -DBA_FILTER_TRACE native-filters-r58.c -o "$out/live/trace58.dll"
if($LASTEXITCODE){throw 'trace r58'}
& $zig @cc -UNDEBUG test-filters-r58.c -o "$out/test-filters.exe"
if($LASTEXITCODE){throw 'test build'}
& "$out/test-filters.exe" | Set-Content -Encoding Ascii -LiteralPath "$out/edges.json"
if($LASTEXITCODE){throw 'test failed'}
Get-Content "$out/edges.json"
& $py -B check-filters-r58.py --baseline "$local/r55-main/compare" --out "$out/live/count" --trace "$out/live/trace58.dll"
if($LASTEXITCODE){throw 'shadow r58'}
& $py -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --query-r51 "$local/r51-main/query51.dll" --query-sha256 ((Get-FileHash -LiteralPath "$local/r51-main/query51.dll").Hash) --borrow-r46 --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --reader-sha256 ((Get-FileHash -LiteralPath "$local/r49-main/bin/checkpoint49.dll").Hash) --steps-r54 "$local/r54-v2/steps54.dll" --steps-sha256 ((Get-FileHash -LiteralPath "$local/r54-v2/steps54.dll").Hash) --marks-r55 --filters-r58 "$out/live/filters58.dll" --filters-sha256 ((Get-FileHash -LiteralPath "$out/live/filters58.dll").Hash)
if($LASTEXITCODE){throw 'replay'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$out/live/filters58.dll" --repeat 7 --output "$out/compare" --order filters58 both both filters58
if($LASTEXITCODE){throw 'bench'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$out/live/filters58.dll" --repeat 7 --output "$out/confirm" --order both filters58 filters58 both
if($LASTEXITCODE){throw 'confirm'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$out/live/filters58.dll" --repeat 7 --output "$out/isolate" --order marks55 filters58 filters58 marks55
if($LASTEXITCODE){throw 'isolate'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$out/live/filters58.dll" --repeat 7 --output "$out/reverse" --order filters58 marks55 marks55 filters58
if($LASTEXITCODE){throw 'reverse'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$out/live/filters58.dll" --repeat 7 --output "$out/isolate2" --order marks55 filters58 filters58 marks55
if($LASTEXITCODE){throw 'isolate2'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --filters-r58 "$out/live/filters58.dll" --repeat 7 --output "$out/reverse2" --order filters58 marks55 marks55 filters58
if($LASTEXITCODE){throw 'reverse2'}
$sargs=@('--game',"$local/all-raid-runtime-01",'--data',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--workers','1','--seeds','1709','20261215','82703','--count','4','--checkpoint','600','--objective','raid-progress','--method','batch','--search-seed','5811','--defer-native-gc')
$opts=@('--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--passive-r40',$old,'--query-r51',"$local/r51-main/query51.dll",'--reader-r49',"$local/r49-main/bin/checkpoint49.dll",'--steps-r54',"$local/r54-v2/steps54.dll",'--filters-r58',"$out/live/filters58.dll")
$current = Get-Process -Id $PID
$prev=$current.ProcessorAffinity
try {
$current.ProcessorAffinity=[IntPtr]1024
& $py -B search-native.py @sargs --update-profile filters58 @opts --output "$out/search-filters"
if($LASTEXITCODE){throw "filters58"}
& $py -B search-native.py @sargs --update-profile native --output "$out/search-native"
if($LASTEXITCODE){throw "native"}
} finally { $current.ProcessorAffinity=$prev }
& $py -B profile-allocation-r47.py --paths --zig $zig --baseline "$out/compare" --arm filters58 --out "$out/alloc"
if($LASTEXITCODE){throw 'census'}
& $py -B sample-cpu-r45.py --paths --zig $zig --baseline "$out/compare" --out "$out/cpu" --repeat 15
if($LASTEXITCODE){throw 'cpu'}
& $py -B check-filters-r58.py --replay "$out/eq" --out "$out/extra" --trace "$out/live/trace58.dll"
if($LASTEXITCODE){throw 'extra predicates'}
& $py -B pair-filters-r58.py --baseline "$out/compare" --out "$out/pair"
if($LASTEXITCODE){throw 'pair'}
& $py -B summarize-r58.py --results $out --baseline "$local/r55-main" --write "$out/recomputed.json"
if($LASTEXITCODE){throw 'audit'}
& $py -B summarize-r58.py
```
