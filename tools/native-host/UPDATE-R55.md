# R55　原生页标记和小对象分配

2026-12-15，基于 4d7e616。单核完整热跑 48 局中位数 **1169.104 ms**，距 50 ms 还需约 23.4 倍提速。仅计算与上版同时跑的两批，每版 24 局热跑，steps54 为 1206.245 ms，marks55 为 1165.821 ms，耗时减少 **3.351%**。继续保留 marks55 作为实验候选，默认仍为 native。[全部样本和校验摘要](evidence/r55-marks.json) 可用 [汇总程序](summarize-r55.py) 离线复算。

## 整局计时

Windows Server 2022，CPython 3.13.17 x64，Zig 0.15.2，独立运行时 480345。未加载 BlueArchive.exe 和 UnityPlayer.dll。逻辑核 10，单进程顺序执行，关卡 1122107，种子 371，[原轴 52 次 EX](examples/geburah-torment-best-axis.json)。每局独立创建战斗，执行 7200 次原生更新及快照弹出。按 R40 定义从 Begin 后 ready 开始，计入原生计算、观测、控制、日志压缩和赛后维护。进程启动、库装载、初始创建和报告落盘未计入。计时用初始帧与每 600 帧共 13 点，逐帧比对单独执行。

A 为表中对照，B 为 marks55。每个字母代表一个新进程，第一局列为冷跑，后六局为热跑。合计 16 冷、96 热。每行 A、B 各 12 局热跑，包含慢样本，单位 ms。前两行包含以前多轮的改进，后两行单独测量 R55 增量。

| 批次 | A | 顺序 | 冷跑按进程排列 | 各进程热跑中位数 | A 热跑 | B 热跑 | 耗时减少 |
|---|---|---|---|---|---:|---:|---:|
| compare | both | BAAB | 1256.4 / 1501.7 / 1488.5 / 1259.3 | 1157.7 / 1404.3 / 1394.2 / 1177.4 | 1400.133 | 1164.335 | 16.841% |
| confirm | both | ABBA | 1476.9 / 1275.9 / 1276.0 / 1464.5 | 1356.2 / 1180.4 / 1223.9 / 1352.6 | 1355.510 | 1186.839 | 12.443% |
| isolate | steps54 | ABBA | 1306.3 / 1262.0 / 1260.2 / 1303.2 | 1214.4 / 1166.9 / 1153.1 / 1203.8 | 1207.729 | 1159.348 | 4.006% |
| reverse | steps54 | BAAB | 1267.3 / 1290.4 / 1300.5 / 1302.8 | 1165.3 / 1196.8 / 1223.2 / 1204.9 | 1204.441 | 1182.724 | 1.803% |

| 配置 | 热跑数 | 整局中位数 | 原生计算含控制调用 | 观测等其余耗时 | 赛后 GC | 整局范围 |
|---|---:|---:|---:|---:|---:|---:|
| steps54 直接对照 | 24 | 1206.245 | 1167.385 | 21.849 | 17.160 | 1190.270–1225.191 |
| marks55 直接对照 | 24 | 1165.821 | 1125.341 | 21.350 | 18.368 | 1150.802–1233.519 |
| marks55 全部 | 48 | 1169.104 | 1126.911 | 21.499 | 17.727 | 1142.582–1311.996 |

各列独立取中位数，不能相加。直接反序的最后一个进程比一组对照慢。赛后 GC 中位数增加约 1.2 ms，整体改进有限。即使完全去掉观测与赛后 GC，原生部分仍超过一秒。

## 改动、限制和恢复

[R45](UPDATE-R45.md) 用外部调用处理通用写入，只改善约 1%，没有覆盖分配器的内联路径。[R55](native_marks_r55.py) 在独立进程内验证运行时和两个完整方法的哈希，在原位置处理通用写入与类型化小对象分配的页标记，保留地址、索引、掩码计算与原始位图。每次重读位图。只有本次原生推进所在的线程栈、GC 已延后且位已置上时才略过重复写入。第一次置位、其他线程和窗口外执行原子 OR。窗口外也使用原子 OR，原版使用比较交换循环。

单次最多 600 帧，退出及异常均关闭范围。逐帧检验中每次推进临时延后 GC，随后恢复。设置检查、位图测试和窗口限制不能证明所有并发清页、写入顺序和不可见内部状态均等价，尤其无法证明 GC 内部时序完全相同。未在其他版本或多人同时操作同一运行时的条件下验证。与 R45 互斥。恢复时结束实验工作进程，在新进程中将搜索配置改回 steps54，去掉原始命令中的 --experimental-marks-r55 或回放命令中的 --marks-r55。默认 native 不传实验库。磁盘上的原生运行时不变。

## 等价性和边界检查

在逻辑核 6 上和 [R40 原生记录](evidence/r40-equivalence.json) 独立对照，初始手牌、可见状态、出牌记录、计划、运行时数据、最终 Boss 状态及得分输入匹配。主轴超时，进度分使用 raid-progress 复算。其余三条按每 30 帧及末帧采样，未覆盖相邻采样间的所有状态。

| 场景与种子 | 更新帧 | EX | 观测点 | 伤害 | 搜索进度分 |
|---|---:|---:|---:|---:|---:|
| 盖布拉 371 | 7200 | 52 | 7201 | 32651415 | 1754.64 |
| 盖布拉 609 | 6245 | 39 | 210 | 8649368 | 465.12 |
| 盖布拉 932 | 7200 | 50 | 241 | 6682153 | 359.28 |
| 黑白 314159 | 3588 | 3 | 121 | 2534649 | 10812 |

另在逻辑核 10 用随机种子 5513 生成 4 条程序，战斗种子为 1709、20261215、82703。独立运行 native 和 marks55，每版 272 次实际出牌。12 对原生输入、事件、接受、展开轴、状态记录、最终状态和评分一致。10 对有效，零起编号的程序 3 在 20261215 的第 4782 帧与 82703 的第 2626 帧超出出牌接受期限，两版都为 −1。搜索按每 600 帧及末帧采样，测试单工作进程 batch，未用吞吐量估算固定轴速度。

[独立位图测试](check-marks-r55.py) 对两个位置各运行计时版和计数版，每种 24060 次本线程调用与 1024 次其他线程调用。覆盖重复页、别名、首尾位、清零再标记、窗口外和多线程写同一字的不同位。位图与逐次参考结果一致。每个计数版命中 8021 次重复，其他线程没有触发省略。另有 [范围及异常测试](test_marks_r55.py)。这些只验证局部操作，不能代替上表的战斗回放。

## 共享开销

逻辑核 8，独立诊断进程，不参与延迟统计。[重复标记计数](count-marks-r55.py) 每局 148 个推进窗口，冷跑通用写入和分配路径分别省略 9098925、1655519 次重复操作。两次热跑分别为 9049715 / 1632421、9049633 / 1632285。页布局影响重复次数。两版热跑均分配 2714685 个托管对象，765 种类型，记录的大小之和 180550086 字节，各类型统计的 SHA-256 相同。此次未降低分配量。

每版抽样一冷十四热，仅汇总热跑的原生批次，采样库和分配探针分别核对 .text 哈希。沿用 R53 的栈分类。各行可能重叠，不能相加或直接当作耗时改善。

| 热跑采样 | steps54 | marks55 |
|---|---:|---:|
| 原生总样本 | 10149 | 9241 |
| 实体更新 | 4655 | 4109 |
| 光环或目标筛选 | 1942 | 1667 |
| 小对象分配的两个调用路径，去重 | 1409 | 1203 |
| 其中落在 ntdll 模块 | 622 | 621 |
| 普通页标记附近两个相邻 64 字节区间 | 867 | 100 |
| 协程启动或推进 | 1122 | 1100 |

页标记指令布局改变，不能仅按 R53 的单个采样区间推算收益。两个分配路径占新样本 13.02%，其中系统模块采样不能单独证明锁等待。下一步在原生分配器和调用方分别测量对象申请、临时列表与谓词重复构造。保留独立原生对照，禁止跳过战斗回调和跨帧复用最终目标。

## 复算与复跑

已有归档直接运行 `python -B summarize-r55.py`。重新采集需要 [R54](UPDATE-R54.md) 的第二版计时库和同版依赖、R40 的对照目录及离线场景。汇总会核对归档库的完整 SHA-256。下列命令在 tools/native-host 执行，按本机路径填写 $local 与 $py。原诊断使用 R54 的 compare 第一项；下列步骤改用本次直接对照中的同一配置。每项均保留原始报告和日志，复跑输出另存。

```powershell
$local='C:/bawork/ba-total-assault/.local'
$zig="$local/native-build-tools/ziglang/zig.exe"
$old="$local/r41-main/passive2.dll"
$common=@('--game',"$local/all-raid-runtime-01",'--data-dir',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--cpu','10','--casts','52','--passive-r40',$old)
$py=(Get-Command python.exe).Source
$out="$local/r55-repeat"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
& $py -B check-marks-r55.py --output "$out/tests.json"
if($LASTEXITCODE){throw 'mark checks'}
& $py -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --query-r51 "$local/r51-main/query51.dll" --query-sha256 ((Get-FileHash -LiteralPath "$local/r51-main/query51.dll").Hash) --borrow-r46 --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --reader-sha256 ((Get-FileHash -LiteralPath "$local/r49-main/bin/checkpoint49.dll").Hash) --steps-r54 "$local/r54-v2/steps54.dll" --steps-sha256 ((Get-FileHash -LiteralPath "$local/r54-v2/steps54.dll").Hash) --marks-r55
if($LASTEXITCODE){throw 'equivalence'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --repeat 7 --output "$out/compare" --order marks55 both both marks55
if($LASTEXITCODE){throw 'bench'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --repeat 7 --output "$out/confirm" --order both marks55 marks55 both
if($LASTEXITCODE){throw 'confirm'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --repeat 7 --output "$out/isolate" --order steps54 marks55 marks55 steps54
if($LASTEXITCODE){throw 'isolate'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$local/r54-v2/steps54.dll" --repeat 7 --output "$out/reverse" --order marks55 steps54 steps54 marks55
if($LASTEXITCODE){throw 'reverse'}
& $py -B sample-cpu-r45.py --paths --zig $zig --baseline "$out/isolate" --out "$out/cpu" --repeat 15
if($LASTEXITCODE){throw 'cpu'}
& $py -B profile-allocation-r47.py --paths --zig $zig --baseline "$out/isolate" --arm steps54 --out "$out/alloc"
if($LASTEXITCODE){throw 'allocation'}
& $py -B sample-cpu-r45.py --paths --zig $zig --baseline "$out/compare" --out "$out/cpu55" --repeat 15
if($LASTEXITCODE){throw 'cpu'}
& $py -B profile-allocation-r47.py --paths --zig $zig --baseline "$out/compare" --arm marks55 --out "$out/alloc55"
if($LASTEXITCODE){throw 'allocation'}
& $py -B count-marks-r55.py --baseline "$out/isolate" --out "$out/count"
if($LASTEXITCODE){throw 'counters'}
$sargs=@('--game',"$local/all-raid-runtime-01",'--data',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--workers','1','--seeds','1709','20261215','82703','--count','4','--checkpoint','600','--objective','raid-progress','--method','batch','--search-seed','5513','--defer-native-gc')
$opts=@('--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--passive-r40',$old,'--query-r51',"$local/r51-main/query51.dll",'--reader-r49',"$local/r49-main/bin/checkpoint49.dll",'--steps-r54',"$local/r54-v2/steps54.dll")
$current = Get-Process -Id $PID
$prev=$current.ProcessorAffinity
try {
$current.ProcessorAffinity=[IntPtr]1024
& $py -B search-native.py @sargs --update-profile marks55 @opts --output "$out/search-marks"
if($LASTEXITCODE){throw "marks55"}
& $py -B search-native.py @sargs --update-profile native --output "$out/search-native"
if($LASTEXITCODE){throw "native"}
} finally { $current.ProcessorAffinity=$prev }
& $py -B summarize-r55.py --results $out --write "$out/recomputed.json"
& $py -B summarize-r55.py
```
