# R54　原生协程倒序遍历与等待调度

2026-12-15，基于 31dab0e。**将 steps54 作为下一轮候选，保留 joint51 直接对照和默认 native。** 直接对照每版 48 局热跑，中位数从 1276.517 降至 1202.155 ms，耗时减少 5.825%。四批里三批更快、第一批慢 0.952%。进程间波动明显，不能保证每次都有相同收益。距离单核整局 50 ms 还需约 24 倍提速。[证据和全部样本](evidence/r54-steps.json) 与 [复算入口](summarize-r54.py)。

## 整局计时

Windows Server 2022，CPython 3.13.17 x64，Zig 0.15.2，离线运行时 480345。未加载 BlueArchive.exe 或 UnityPlayer.dll。单工作线程固定逻辑核 10，关卡 1122107，种子 371，[52 EX 原轴](examples/geburah-torment-best-axis.json)。每局新建战斗，逐帧执行 7200 次原生更新和快照弹出。从 Begin 后 ready 开始，计入观测、出牌、压缩日志、释放根与赛后维护。排除进程启动、装载、初始创建和报告落盘。每 600 帧及初始帧共 13 点，仅用于正式计时。逐帧强校验单独运行。

每行四个全新进程，首局列为冷跑，余下各六局全部列入热跑。合计 24 局冷跑、144 局热跑，顺序中 A 为该行对照，B 为 steps54。单位 ms。各进程中位数用于展示进程间波动，最后三列使用每版该批全部 12 局热跑。保留所有慢样本。R51 直接对照含两组正反序，未把 R40 的累计改进归于本次。

| 批次 | A | 顺序 | 冷跑，按顺序 | 各进程热跑中位数 | A 热跑 | B 热跑 | 耗时减少 |
|---|---|---|---|---|---:|---:|---:|
| compare | both | BAAB | 1294.4 / 1448.6 / 1433.6 / 1321.5 | 1194.3 / 1344.5 / 1343.9 / 1191.4 | 1344.295 | 1192.131 | 11.319% |
| confirm | both | ABBA | 1475.4 / 1327.0 / 1329.8 / 1428.9 | 1368.6 / 1227.8 / 1221.6 / 1338.1 | 1352.998 | 1224.509 | 9.497% |
| isolate | joint51 | ABBA | 1324.7 / 1273.6 / 1403.5 / 1478.8 | 1226.7 / 1284.5 / 1267.7 / 1305.9 | 1262.050 | 1274.066 | -0.952% |
| reverse | joint51 | BAAB | 1276.5 / 1374.8 / 1368.3 / 1281.0 | 1186.2 / 1276.7 / 1262.4 / 1185.3 | 1268.333 | 1186.158 | 6.479% |
| isolate2 | joint51 | ABBA | 1365.7 / 1348.1 / 1305.5 / 1426.3 | 1274.0 / 1255.0 / 1198.6 / 1360.4 | 1318.331 | 1222.870 | 7.241% |
| reverse2 | joint51 | BAAB | 1313.2 / 1391.6 / 1357.3 / 1286.0 | 1207.6 / 1369.5 / 1252.1 / 1194.8 | 1305.292 | 1202.670 | 7.862% |

| 仅直接对照四批 | 整局中位数 | 原生计算含控制调用 | 观测等其余耗时 | 赛后 GC | 整局范围 |
|---|---:|---:|---:|---:|---:|
| joint51 | 1276.517 | 1230.657 | 23.305 | 19.974 | 1221.733–1388.863 |
| steps54 | 1202.155 | 1160.549 | 21.550 | 16.970 | 1177.202–1342.785 |

各列单独取中位数，不能相加。R54 两轮对 R40 都更快，直接对 R51 的改善方向有一次反转，仍需在后续不同批次观察。诊断增强后重编计时库，.text 与实测版本的 SHA-256 均为 `4e1af8f790a5c33684c35d6c8cbbec6d87506aace21dcfc5e2c21d1723794d87`。证据保留实测 DLL 的完整哈希。

## 实现与回退

[实现](native-steps-r54.c) 只处理原生协程管理器 Update 和 LateUpdate 中倒序访问活动列表的部分。初始化、取消清理、依赖查询、完成后的待删除列表、版本变化、缩容和异常处理仍使用原始路径。StartCoroutine 和技能实体创建没有改动。

- [安装器](native_steps_r54.py) 限制离线运行时，核对镜像、元数据、两个完整方法和展开记录。每次从管理器重新读取活动列表、索引、条目和等待值。循环沿用原来的起始下标及倒序，新增协程不会让本轮循环重新从列表末端开始。每次都按原始的阶段检查与等待计数决定是否执行。
- 只有 IEnumerator 接口槽和 Current 入口确认为单次读字段并返回时才合并读取。按运行时类型保存不可变的方法表位置，不保存协程对象、Current 结果、战斗状态或目标。继续执行原生 MoveNext，返回后重新读取条目和当前值。位置或类型不符合条件、依赖等待或推进后迭代器改变时，交回原生对应位置。
- **失败记录** 初版在固定回放上匹配，但强制回退在准备阶段触发访问异常。恢复第一条原生读取时，寄存器中应保存协程条目，初版留下了返回结构的地址。第二版直接返回条目，另传索引与继续位置。旧接口被拒绝。下列数据全部由第二版重新生成。
- 生产版与诊断版分开编译。计时和搜索只接受第二版非诊断库。回退时新建进程，将 --update-profile 改成 joint51，去掉 --steps-r54。还可去掉 --reader-r49 和 --query-r51 选 both。native 仍为未优化的搜索默认入口。

## 等价性

独立核验使用逻辑核 6 的未计时回放。与 [R40 原生记录](evidence/r40-equivalence.json) 对照初始及每帧观测、输入、实际接受记录、可见手牌和费用、RNG、Buff、队列、最终战斗与 Boss 评分输入。主轴 7201 点，其他三条每 30 帧及末帧。分数按 raid-progress 复算，主轴超时。

| 场景和种子 | 更新帧 | EX | 观测点 | 伤害 | 搜索进度分 |
|---|---:|---:|---:|---:|---:|
| 盖布拉 371 | 7200 | 52 | 7201 | 32651415 | 1754.64 |
| 盖布拉 609 | 6245 | 39 | 210 | 8649368 | 465.12 |
| 盖布拉 932 | 7200 | 50 | 241 | 6682153 | 359.28 |
| 黑白 314159 | 3588 | 3 | 121 | 2534649 | 10812 |

[诊断](probe-steps-r54.py) 在核 8 分别运行 joint51 原循环、steps54 循环和主动交回原生的 steps54 循环，每组一冷两热。每轮记录了 28802 次清理调用，包含常规 7200 × 4 以外的两次。比较同轮次的全部边界摘要，三组相符。摘要覆盖清理前后的列表长度、版本、元素顺序、剩余等待、取消标记、可识别迭代器的方法、当前等待类型及移除数。摘要不能区分所有内部字段、相同类型的同值实例或不可见的调度状态。不同轮次列表版本等字段可能不同，不混淆同轮对应关系。

| 每局步骤 | 普通更新 | 帧末更新 |
|---|---:|---:|
| 访问条目 | 979296 | 979606 |
| 属于另一阶段 | 909175 | 70112 |
| 仅减等待计数 | 2 | 0 |
| 原生 MoveNext | 70119 | 909494 |
| 其中已完成 | 6853 | 168 |
| Current 读取与原方法逐次比对 | 1042562 | 1888932 |
| 差异 | 0 | 0 |

固定轴在正常模式未触发依赖等待回退。另一个诊断库按访问序号每七次移交一次，按已经执行的推进调用序号每五次尝试一次后移交，已结束的迭代器按原规则移除。合计每局推进前 279842 次、推进后 166738 次。每次恢复均使用本次原生状态，不回放既有结果。边界、观测和输入相符。此开关不参与测速。

[原生集合检查](check-steps-r54.py) 独立创建实际管理器、已完成的原生枚举器和三种托管等待对象，34 次调度覆盖空队列、完成、普通等待、帧末等待、依赖解除、已取消、混合顺序和负等待值。原版与第二版逐步骤的活动列表顺序、剩余等待、待移除数量和版本相同。该检查只验证集合行为。

另从搜索种子 5409 随机生成 4 条程序，用战斗种子 1709、20261215、82703 分别在 native 与 steps54 中运行。每版 403 次实际出牌。12 对观测、事件、输入、实际接受、展开轴、最终状态和搜索评分匹配，10 对有效。种子 1709 下从零编号的程序 1 和 3 分别在帧 1721、5837 超出出牌接受期限，双方均为 −1。每 600 帧及末帧观测，仅覆盖单工作进程 batch 入口。没有用随机局长或吞吐折算正式延迟。未对其他平台、所有 Boss 和每个内部状态作等价保证。

## 余下的性能问题

在每局 979613 次 MoveNext 中，同一个共享实现出现了 856774 次。对 [R53](UPDATE-R53.md) 原始调用链按同一方法去重，joint51 下命中 273 / 11460 个 CPU 样本，约 2.38%。这个比例来自前一版的原生批次。缓存结果或跳过回调可能破坏实际状态和时序。仅做这个函数的局部优化无法解释如何达到单局 50 ms，需要继续测量多阶段共用的遍历和分配。

## 复跑

先准备 [R49](UPDATE-R49.md) 编译观测库、[R51](UPDATE-R51.md) 查询库、[R52](UPDATE-R52.md) 的 isolate2 基准命令和 r40-eq 原版对照。使用与 R51 归档一致的依赖校验哈希。最后一步可选的 --r53 用于核对原始调用链，没有 R53 目录时可省略这组参数。以下在 tools/native-host 下使用已有离线环境，按实际路径设置 $local 和 $py。新建独立输出目录，每条命令出错即停。

```powershell
$local='C:/bawork/ba-total-assault/.local'
$zig="$local/native-build-tools/ziglang/zig.exe"
$old="$local/r41-main/passive2.dll"
$common=@('--game',"$local/all-raid-runtime-01",'--data-dir',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--cpu','10','--casts','52','--passive-r40',$old)
$py=(Get-Command python.exe).Source
$out="$local/r54-replay"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$cc=@('cc','-O3','-Wall','-Wextra','-Werror','-target','x86_64-windows-gnu','native-steps-r54.c')
& $zig @cc -shared -o "$out/steps54.dll"
if($LASTEXITCODE){throw 'timed build'}
& $py -B check-steps-r54.py --game "$local/all-raid-runtime-01" --cleanup "$local/geburah-effect-compaction-01/offline-release/runtime/ba-coroutine-cleanup.dll" --root $out
New-Item -ItemType Directory -Path "$out/probe" -ErrorAction Stop|Out-Null
$cc=@('cc','-O3','-Wall','-Wextra','-Werror','-target','x86_64-windows-gnu','native-steps-r54.c')
& $zig @cc -shared -DBA_STEP_TRACE -o "$out/probe/trace54.dll"
if($LASTEXITCODE){throw 'diagnostic build'}
$cc=@('cc','-O3','-Wall','-Wextra','-Werror','-target','x86_64-windows-gnu','native-steps-r54.c')
& $zig @cc -shared -DBA_STEP_TRACE -DBA_STEP_HANDOFF -o "$out/probe/handoff54.dll"
if ($LASTEXITCODE){throw 'handoff test build'}
& $py -B probe-steps-r54.py --root "$out/probe" --baseline "$local/r52-main/isolate2"
& $py -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --query-r51 "$local/r51-main/query51.dll" --query-sha256 ((Get-FileHash -LiteralPath "$local/r51-main/query51.dll").Hash) --borrow-r46 --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --reader-sha256 ((Get-FileHash -LiteralPath "$local/r49-main/bin/checkpoint49.dll").Hash) --steps-r54 "$out/steps54.dll" --steps-sha256 ((Get-FileHash -LiteralPath "$out/steps54.dll").Hash)
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$out/steps54.dll" --repeat 7 --output "$out/compare" --order steps54 both both steps54
if($LASTEXITCODE){throw 'bench54'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$out/steps54.dll" --repeat 7 --output "$out/confirm" --order both steps54 steps54 both
if($LASTEXITCODE){throw 'confirm54'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$out/steps54.dll" --repeat 7 --output "$out/isolate" --order joint51 steps54 steps54 joint51
if($LASTEXITCODE){throw 'isolate54'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$out/steps54.dll" --repeat 7 --output "$out/reverse" --order steps54 joint51 joint51 steps54
if($LASTEXITCODE){throw 'reverse54'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$out/steps54.dll" --repeat 7 --output "$out/isolate2" --order joint51 steps54 steps54 joint51
if($LASTEXITCODE){throw 'isolate2'}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --steps-r54 "$out/steps54.dll" --repeat 7 --output "$out/reverse2" --order steps54 joint51 joint51 steps54
if($LASTEXITCODE){throw 'reverse2'}
$sargs=@('--game',"$local/all-raid-runtime-01",'--data',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--workers','1','--seeds','1709','20261215','82703','--count','4','--checkpoint','600','--objective','raid-progress','--method','batch','--search-seed','5409','--defer-native-gc')
$opts=@('--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--passive-r40',$old,'--query-r51',"$local/r51-main/query51.dll",'--reader-r49',"$local/r49-main/bin/checkpoint49.dll",'--steps-r54',"$out/steps54.dll")
$current = Get-Process -Id $PID
$prev=$current.ProcessorAffinity
try {
$current.ProcessorAffinity=[IntPtr]1024
& $py -B search-native.py @sargs --update-profile steps54 @opts --output "$out/search-steps"
if($LASTEXITCODE){throw "steps54"}
& $py -B search-native.py @sargs --update-profile native --output "$out/search-native"
if($LASTEXITCODE){throw "native"}
} finally { $current.ProcessorAffinity=$prev }
& $py -B summarize-r54.py --results $out --r53 "$local/r53-main" --write "$out/rebuilt.json"
```

只复查归档时执行 `python -B summarize-r54.py`。原始日志、诊断二进制和运行时留在本地。归档含逐局计时、各个配置的输入与输出指纹、队列统计、逐步集合结果以及随机程序的完整展开轴。
