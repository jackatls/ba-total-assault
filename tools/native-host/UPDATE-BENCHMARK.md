# 原生 Battle.Update 单局优化

2026-12-12 的[单核复测、跨实体实验和复跑命令](UPDATE-R38.md)记录了同一逻辑核上每组 12 次热跑。历史配置为 1,542.794 ms，宿主优化组合为 1,282.260 ms，加入实体批处理为 1,322.080 ms。独立探针中的原生 Update 计数只下降约 2%。50 ms 目标仍未达到。

## 实体规则改写实验

同一条盖布拉 TM 轴的原生阶段探针测得 `Battle.Update` 共 2,075.97 ms，其中 `ProcessEntityUpdate` 占 1,000.12 ms。即使将整个实体阶段的耗时降为零，同一探针下其余阶段仍约 1,076 ms。50 ms 相当于每个逻辑帧平均 6.94 µs。

| 实验 | 对照热跑中位数 | 实验热跑中位数 |
| --- | ---: | ---: |
| 合并角色候选规则分发 | 2,332.222 ms | 2,377.987 ms |
| 空目标约束直接比较 | 2,325.341 ms | 2,339.344 ms |

每项实验的每组各有 6 次无探针热跑和 2 次冷跑，保留相同的 600 帧计时观测间隔。两项实验分别通过 241 个含 RNG、Buff、队列和 Boss 状态的采样点对照。空约束直接比较让分配探针少记录 147,782 次托管分配，计时组未复现单局加速。这两项实验保存在本地证据目录。发布运行路径继续采用已验证的组合优化。[原始日志指纹与计时样本](evidence/20261204-geburah-entity-rewrite.json)

固定场景为盖布拉 TM，关卡 1122107。种子为 371，战斗含 7,200 个逻辑帧与 52 次原生 EX 输入。对照路径与优化路径使用相同的原生 `Update` 和 `PopSnapshot` 调用顺序。每次热跑都恢复完整初始配置并新建一场战斗，共用已载入的数据。

## 状态查询快路径

`StatusProcessor.HasStatus` 原版先分配捕获查询参数的对象。若快捷集合中无命中，还会构造查询委托并调用 `MatchesAny`。优化在两项查询的原生元数据初始化完成后读取当前集合。快捷集合与状态列表同时为空时，按两段原生查询的空集合行为返回 false。非空集合、空指针和首次元数据初始化均进入原版。参数为零时沿用原版的 false 返回值。

优化依赖对应版本的对象布局，由 DLL 和元数据 SHA-256 与方法入口指令共同校验。入口改动只存在于选择启用的独立 worker 内存。省略参数即可运行完整原版路径。Windows x64 的 Zig 0.15.2 可离线构建辅助 DLL。

## 等价范围

全帧对照记录初始帧和随后 7,200 帧，保留卡池、出牌、双方 Buff、PRNG 完整状态、逻辑时钟、延迟效果及命令队列图、Boss 阶段与 Groggy 字段。等预算计时使用相同的 600 帧观测间隔与日志格式。原始 JSONL 以 gzip 无损保存，因此计时组和验证组都可以逐项回读。

对照覆盖本场景实际走到的路径。盖布拉在这条轴内保持阶段 0，最终伤害为 32,651,415，Boss 剩余血量约 75.63%。其他阶段和未采集的客户端状态仍需单独验证。

## 首轮实测

| 同预算热跑中位数 | 原版 | 空状态查询快路径 |
| --- | ---: | ---: |
| 含观测的单局耗时 | 2,730.0 ms | 2,628.6 ms |
| 计算及控制调用耗时 | 2,627.1 ms | 2,526.0 ms |
| 终局进程私有内存 | 253.4 MiB | 261.1 MiB |

每组 6 次热跑，另含各 2 次冷跑。优化组单局中位数减少 3.72%，仍高于 ≤50 ms 目标。分配探针记录到两处查询分配各减少 353,354 次，合计 706,708 次。全帧 7,201 个状态一致，离线包复跑的 241 个采样点也与客户端参考一致。 [测量数据与日志指纹](evidence/20261204-geburah-status-update.json)

## 复现

以下 PowerShell 命令在仓库根目录运行。变量指向本机已有的原生运行时、盖布拉数据和引擎配置。

```powershell
$py = 'C:/Program Files/Python313/python.exe'
$zig = '.local/native-build-tools/ziglang/zig.exe'
$run = '.local/geburah-status-reproduction'
$runtime = '.local/all-raid-runtime-01'
$data = '.local/geburah-tm-data-02'
$fixture = '.local/geburah-tm-fixture-01.json'
$axis = 'tools/native-host/examples/geburah-torment-best-axis.json'
$helper = "$run/ba-status-query.dll"

& $py tools/native-host/build-native-loop.py --zig $zig --output $helper --status-query
$common = @('--game', $runtime, '--data-dir', $data, '--fixture', $fixture, '--plan', $axis,
    '--seed', '371', '--engine', 'native-direct', '--ground-visual-directions',
    '--release-observation-roots', '--release-battle-roots', '--compress-checkpoints')
$full = @('--checkpoint-frames', '1', '--buffs', '--internals', '--support', '--queues',
    '--boss-state', '--timeout-seconds', '1800')
& $py tools/native-host/run-battle.py @common @full --output "$run/base-full"
& $py tools/native-host/run-battle.py @common @full --output "$run/status-full" --experimental-status-query $helper
& $py tools/native-host/compare-update.py "$run/base-full" "$run/status-full" --frames 7200 --casts 52 --output "$run/frame-comparison.json"

foreach ($case in @('A1', 'B1', 'B2', 'A2')) {
    $variant = @()
    if ($case.StartsWith('B')) { $variant = @('--experimental-status-query', $helper) }
    & $py tools/native-host/run-battle.py @common @variant --output "$run/bench-$case" --checkpoint-frames 600 --repeat 4
    if ($LASTEXITCODE -ne 0) { throw "Benchmark $case failed" }
}
& $py tools/native-host/benchmark-report.py --reference "$run/bench-A1/run-001/checkpoints.jsonl.gz" --runs "$run/bench-A1" "$run/bench-B1" "$run/bench-B2" "$run/bench-A2" --output "$run/equal-budget.json"
```

若需要用独立离线包运行，用 `pack.py create` 的 `--status-query` 参数随包收入辅助 DLL 及其构建出处。随后在 `run.cmd` 上用 `--experimental-status-query` 显式启用。包可同时运行两条路径。

```powershell
& $py tools/native-host/pack.py create --runtime $runtime --data-dir $data --fixture $fixture --plan $axis --output "$run/pack" --bundle-python --link-local-inputs --status-query $helper
& "$run/pack/run.cmd" --output "$run/offline-status" --seed 371 --ground-visual-directions --release-observation-roots --release-battle-roots --experimental-status-query --checkpoint-frames 30 --buffs --internals --support --queues --boss-state --compress-checkpoints
```

## 延迟创建协程闭包

原生协程更新的三个调用点会在读取迭代器的当前值之前先创建等待闭包。当结果为 null 或类型不匹配时，闭包随即丢弃。启用 `--experimental-coroutine-closures` 后，原生迭代器照常运行。非空且类型匹配时，原版分配器、写屏障、委托与等待查询仍运行。原版类型检查中重复计算的祖先比较合为一次。入口校验原生库、metadata 和六段指令，改动仅作用于独立 worker 的内存。

在盖布拉固定轴中，三个调用点合计去掉 1,951,872 次闭包分配。另一次诊断在完整 EX 轴的最后一次出牌被接受后，为三个调用点各提供一次真实托管 `WaitForCoroutine` 对象。两条路径均走到三次原生委托分配，25 个状态采样点和 52 次出牌记录一致。该诊断与固定轴耗时测试独立。

| 同批等预算热跑中位数 | 原版 | 状态查询 | 协程闭包 | 两项合用 |
| --- | ---: | ---: | ---: | ---: |
| 含观测的单局耗时 | 2,704.9 ms | 2,716.4 ms | 2,616.2 ms | 2,505.3 ms |
| 计算及控制调用耗时 | 2,605.0 ms | 2,614.0 ms | 2,510.4 ms | 2,405.5 ms |
| 终局进程私有内存 | 253.2 MiB | 261.3 MiB | 261.8 MiB | 259.8 MiB |

按原版、状态查询、协程、组合、组合、协程、状态查询、原版顺序运行。每种配置记录 2 次冷跑和 6 次热跑，沿用同一观察配置。协程单独缩短 3.28%，组合缩短 7.38%。状态查询单独在这批测量中与原版相差约 11.5 ms，显示其独立收益随测量批次波动。 [原始测量值、逐帧验证与文件指纹](evidence/20261204-geburah-coroutine-allocation.json)

原版、协程单项、两项合用的逐帧日志解压后逐字节一致。另用原生计时探针对每个配置做 4 次热跑，组合组在 `Battle.Update` 内的计数器中位数减少 6.16%。

复现时给协程组加 `--experimental-coroutine-closures`，组合组再加 `--experimental-status-query $helper`。新创建的离线包可直接启用协程优化，部署时沿用自带的 Python。

## 位置中心的列表枚举

`HeroService.CalcPositionCenter` 的第一段枚举在函数内完成。通用接口返回的列表枚举器原本需要装箱。启用后，仅对已初始化且布局吻合的原生 `List<T>.Enumerator` 使用一次调用内的栈空间。原生初始化、前进、取值、释放、列表版本检查、位置过滤及浮点计算保持原顺序。其余虚方法仍按原版分派。新增的 Win64 调用帧登记了异常展开信息。

固定轴上的 246,652 次这类装箱全部消除。诊断还向原生方法分别传入正常列表、数组、空引用和含空元素的列表。原版与优化版返回相同的坐标、相同的空引用结果和相同的托管异常，异常后的数组计算和本场余下回放也一致。

| 同批等预算热跑中位数 | 原版 | 状态与协程 | 位置中心 | 三项合用 |
| --- | ---: | ---: | ---: | ---: |
| 含观测的单局耗时 | 2,733.95 ms | 2,506.47 ms | 2,658.77 ms | 2,439.61 ms |
| 终局进程私有内存 | 253.13 MiB | 259.38 MiB | 260.96 MiB | 259.55 MiB |

每种配置各有 6 次热跑和 2 次冷跑。位置中心单项减少 2.75%，加入之前的两项优化后再减少 2.67%。三项合用较本批原版减少 10.77%。原版、位置中心单项和三项合用的 7,201 条逐帧日志解压后逐字节一致。 [完整测量数据和日志指纹](evidence/20261204-geburah-position-center.json)

独立的原生计时探针测了原版和三项合用各 4 次热跑。组合版在 `Battle.Update` 内的计数器中位数减少 8.55%。

另对组合版测试已有的 `--defer-native-gc`。每种配置还各有 4 次热跑，计入战斗结束后的强制回收，单局中位数从 2,484.46 ms 降到 2,086.74 ms，终局私有内存中位数从约 259 MiB 升到 624 MiB。离线包的 241 个完整字段采样点通过对照。上表三项原生更新优化的测量沿用默认 GC。

使用现有 Zig 构建位置中心辅助库，给原有复现命令加 `--experimental-position-center $center`。打包时加入 `--position-center $center`，打包后的 `run.cmd` 可用不带路径的 `--experimental-position-center` 启用。

```powershell
$center = "$run/ba-position-center.dll"
& $py tools/native-host/build-native-loop.py --zig $zig --output $center --position-center
```

## 被动技能的生成计划

`PassiveSkillSpawner.Update` 每帧推进生成器自己的计数，按当前数据检查是否有技能实体应生成，再处理过期。启用 `--experimental-passive-schedule` 后，扫描读取当轮原生列表中的触发帧。只在全部条目都与当前计数不匹配时结束该次生成查询。匹配、尚未初始化和异常布局继续走原版。计数、原版生成顺序、重复触发帧和过期处理仍由原生代码执行。

两份探针都记录了 149,134 次生成查询和 5,307 次实际生成调用。原生 `List.get_Item` 调用从 265,751 次降到 15,016 次。另对缺少数据、缺少计划、空计划和缺少底层数组的输入做了诊断，原版和优化版的返回值、异常类型以及异常后的空计划查询一致。

| 同批等预算热跑中位数 | 原版 | 前三项合用 | 被动生成单项 | 四项合用 |
| --- | ---: | ---: | ---: | ---: |
| 含观测的单局耗时 | 2,650.69 ms | 2,482.81 ms | 2,679.35 ms | 2,296.47 ms |
| 终局进程私有内存 | 253.92 MiB | 259.45 MiB | 256.26 MiB | 259.12 MiB |

每种配置运行 6 次热跑和 2 次冷跑。四项合用比本批原版缩短 13.36%，较前三项合用缩短 7.51%。被动生成单项在这批测量中增加了约 29 ms 的单局耗时。 [采样、每局耗时与原始日志指纹](evidence/20261204-geburah-passive-schedule.json)

两条优化路径的 7,201 条逐帧日志均与原版逐字节一致。保持默认 GC 时，原生计时探针测得四项合用的 `Battle.Update` 内部计数器中位数比前三项合用低 5.86%。另测延迟 GC 并计入赛后回收，前三项和四项合用的中位数分别为 2,059 ms 和 2,085 ms，四项合用的采样峰值私有内存中位数约 624 MiB。离线包的默认和延迟 GC 路径均通过 241 个完整字段采样点对照。

在既有复现命令中添加 `--experimental-passive-schedule $schedule` 即可开启。打包时添加 `--passive-schedule $schedule`，打包后的 `run.cmd` 用不带路径的 `--experimental-passive-schedule` 启用。

```powershell
$schedule = "$run/ba-passive-schedule.dll"
& $py tools/native-host/build-native-loop.py --zig $zig --output $schedule --passive-schedule
```

## 直接读取当前状态列表

新版 `--status-query` 辅助库扩展了空列表路径。它先按原版调用快捷集合的 `Contains`，再按原顺序读取状态列表的当前状态值和过期标志。原生零值判定、提前命中、空引用和数组越界按原版行为执行。尚未完成原生初始化的查询经原入口继续执行。原版路径和旧辅助库仍可用于对照。

在固定轴上，旧辅助库还会创建 344,736 个查询闭包和 344,736 个委托。新版在这两处的分配探针计数均为零。另通过了 14 个原生路径用例，包括快捷集合在列表缺失时提前命中、过期状态包含和过滤、先匹配再遇空条目、数组越界，以及异常展开后的再次查询。

| 同批等预算热跑中位数 | 原版 | 旧状态查询与另外三项 | 新状态查询单项 | 新状态查询与另外三项 |
| --- | ---: | ---: | ---: | ---: |
| 含观测的单局耗时 | 2,642.946 ms | 2,438.250 ms | 2,451.256 ms | 2,303.833 ms |
| 终局进程私有内存 | 254.271 MiB | 258.176 MiB | 257.705 MiB | 280.660 MiB |

每种配置运行 6 次热跑和 2 次冷跑。单项耗时较原版减少 7.25%。其他三项保持相同时，更新状态查询使单局耗时减少 5.51%，终局私有内存中位数增加约 22.5 MiB。 [原始测量、路径验证和日志指纹](evidence/20261204-geburah-direct-status.json)

原生计时探针的单局 `Battle.Update` 计数中位数较旧组合减少 7.13%。

状态单项和新版组合的 7,201 条记录解压后均与原版逐字节一致。组合版采用延迟 GC 时，计入赛后回收的中位数为 2,031 ms，同批旧状态查询组合为 2,083 ms。采样峰值私有内存的中位数从约 623 MiB 降到 567 MiB。新离线包的默认 GC 和延迟 GC 路径各通过了 241 点对照。

按已插桩调用的嵌套关系分摊时间后，当前组合的 `Battle.Update` 单局诊断约 2,074 ms。实体更新约占 898 ms，约 43%；剩余约 1,176 ms 分布在角色处理、主动与被动技能、协程和其他原生工作。上述插桩时间用于定位重写范围；热跑基准取未插桩的重复运行。

在实体更新的单独诊断中，光环、角色和追踪弹更新是耗时靠前的子过程。它们与原生分派、生成查询和道具处理共同消耗了这一阶段的预算。 [实体阶段的细分数据](evidence/20261204-geburah-direct-status.json)

## 到期清理与被动表达式

到期清理在两个已核对的调用点识别空的免疫和状态移除队列。调用方本来就把空引用当作无移除记录处理，因此空路径可以省掉结果集合和后续枚举。三处持续伤害调用点在两个原生列表都为空且委托已初始化时结束清理。非空队列继续使用原生处理，装备、状态应用及过期事件的顺序由原生代码维护。

二元表达式对逻辑运算和关系运算直接调用原生 AST 节点的 `Accept`，省去每次求值的闭包和两个委托。求值沿用左右操作数顺序、短路条件、原生类型转换和比较，以及结果装箱和写屏障。其他运算和初始化中的访问器继续走原入口。

| 同批等预算热跑中位数 | 原版 | 先前四项 | 加到期清理 | 再加二元表达式 |
| --- | ---: | ---: | ---: | ---: |
| 含观测的单局耗时 | 2,726.850 ms | 2,315.291 ms | 2,298.031 ms | 2,210.572 ms |
| 终局进程私有内存 | 252.87 MiB | 281.75 MiB | 286.73 MiB | 275.69 MiB |

各配置的 6 次热跑和 2 次冷跑使用同样的输入与观测间隔。两项合用相对先前组合缩短 4.52%，相对同批原版缩短 18.93%。另测原生更新时间计数器，两项合用比先前组合减少 5.23%。

到期清理的探针少记录 265,606 次托管分配。再开启二元表达式后少记录 167,265 次托管分配，原生函数节点访问和比较各保持 48,559 次。两份 7,201 帧记录均通过原版逐字段对照，52 次 EX 全部接受，终局伤害都是 32,651,415。离线包复跑通过 241 个完整状态采样点。 [原始日志指纹与测量](evidence/20261204-geburah-expiry-expression.json)

单独比较延迟 GC 配置时，计入赛后回收的热跑中位数由 2,021.634 ms 降至 1,997.104 ms，采样峰值私有内存中位数由 565.57 MiB 降至 532.90 MiB。这组计时使用与默认 GC 相同的观测间隔和运行次数，离线包的延迟 GC 复跑亦通过 241 点对照。

用相同版本的 Zig 离线构建两个辅助库。

```powershell
$expiry = "$run/ba-expiry.dll"
$binary = "$run/ba-binary-expression.dll"
& $py tools/native-host/build-native-loop.py --zig $zig --output $expiry --expiry
& $py tools/native-host/build-native-loop.py --zig $zig --output $binary --binary-expression
```

给工作进程添加 `--experimental-expiry $expiry --experimental-binary-expression $binary` 即可启用两项改写，两项可以单独验证。打包时添加 `--expiry $expiry --binary-expression $binary`，包内 `run.cmd` 使用不带路径的 `--experimental-expiry --experimental-binary-expression`。

## 有符号整数比较与实体遍历

新版二元表达式辅助库在取得两个原生操作数后检查它们的运行时类。同宽的装箱 `Int32` 和 `Int64` 直接按原值比较。混合宽度要求两个值都能用 `Int32` 表示，使原生选择任一宽度的比较结果相同。其他类型、可能溢出的值和初始化阶段使用原生比较。AST 操作数求值、回调和结果写入沿用原顺序。

`Battle.ProcessEntityUpdate` 的九处排序字典遍历检查当前树根和元素数。已初始化的值集合在树根为空且元素数为零时直接进入原生遍历结束分支。待处理实体列表的两处标志写入仍经过原生指令。非空字典沿用原生枚举器。

| 同批等预算热跑中位数 | 上一版组合 | 整数比较 | 再加实体遍历 |
| --- | ---: | ---: | ---: |
| 默认 GC 单局耗时 | 2,236.273 ms | 2,196.157 ms | 2,136.424 ms |
| 默认 GC 终局进程私有内存 | 281.020 MiB | 274.877 MiB | 276.213 MiB |
| 延迟 GC 单局耗时，含赛后回收 | 2,001.037 ms | 1,970.428 ms | 1,917.969 ms |
| 延迟 GC 采样峰值私有内存 | 533.94 MiB | 532.79 MiB | 532.16 MiB |

每组 6 次热跑和 2 次冷跑，计时采用相同的 600 帧观测间隔。两项合用把默认 GC 的单局中位数缩短 4.46%，延迟 GC 缩短 4.15%，原生 `Battle.Update` 的计数器中位数减少 4.89%。整数比较单项在另一批默认 GC 测量中由 2,194.119 ms 增至 2,215.054 ms。

探针记录的原生通用比较由 48,559 次降至 1 次，排序字典枚举器由 64,925 次降至 25,185 次。两项合用减少 176,596 次托管分配。 [基准样本和原始日志指纹](evidence/20261204-geburah-integral-entity.json)

整数比较单项、两项合用和两项合用加延迟 GC 各通过 7,201 条逐帧对照，52 次 EX 全部接受。延迟 GC 全帧验证的采样峰值私有内存约 1,346 MiB。离线包的默认与延迟 GC 两次复跑各通过 241 点对照。另用原生比较器核对了 12 组有符号整数输入，覆盖负数、两种位宽的极值和混合位宽回退。

使用当前源码重新构建 `--binary-expression` 辅助库。用以下命令离线构建实体遍历辅助库，然后向工作进程传入 `--experimental-entity-traversal $traversal`。打包时添加 `--entity-traversal $traversal`，包内用不带路径的 `--experimental-entity-traversal` 启用。

```powershell
$traversal = "$run/ba-entity-traversal.dll"
& $py tools/native-host/build-native-loop.py --zig $zig --output $traversal --entity-traversal
```

## 非空实体树的遍历

新版实体遍历辅助库也处理九处已经初始化的非空 `TreeSet`。它按原生顺序压入左侧分支，每次回调前从当前节点读取实体，并调用该位置原有的直接或虚方法。它在每次前进前检查集合版本，版本变化时进入原生枚举器的异常路径。值集合初始化和其他布局继续由原版处理。

| 同批等预算热跑中位数 | 仅优化空集合 | 也遍历非空集合 |
| --- | ---: | ---: |
| 默认 GC 单局耗时 | 2,113.799 ms | 2,109.602 ms |
| 默认 GC 终局进程私有内存 | 273.89 MiB | 275.52 MiB |
| 延迟 GC 单局耗时，含赛后回收 | 1,893.651 ms | 1,849.416 ms |
| 延迟 GC 采样峰值私有内存 | 524.43 MiB | 517.59 MiB |

每组 6 次热跑和 2 次冷跑，计时采用相同的 600 帧观测间隔。延迟 GC 的单局中位数缩短 2.34%，原生 `Battle.Update` 的计数器中位数减少 6.51%。探针记录的原生 `MoveNext` 调用由 214,007 次降至 134 次，托管分配减少 50,102 次。 [原始计时样本与日志指纹](evidence/20261204-geburah-live-tree.json)

默认和延迟 GC 各完成一次 7,201 条逐帧记录的原版对照，52 次 EX 全部接受。离线包的两种配置各复跑一次并通过 241 点对照。

用相同的 `--entity-traversal` 构建命令编译新版辅助库。工作进程和离线包沿用上节的启动参数。

## 被动技能条目遍历

在原生 `PassiveSkillProcessor.UpdateAdd` 完成后，辅助库按当前字典条目顺序访问每个被动技能，并按原列表顺序调用原生处理器。字典和列表的版本变化使用原生异常路径。每次访问仍推进当前技能的帧计数和冷却计数，需要处理触发标记时调用原生 `PassiveSkill.Update`。

| 同批等预算热跑中位数 | 已启用实体树遍历 | 加被动技能遍历 |
| --- | ---: | ---: |
| 默认 GC 单局耗时 | 2,066.999 ms | 2,068.873 ms |
| 默认 GC 终局进程私有内存 | 277.38 MiB | 279.49 MiB |
| 延迟 GC 单局耗时，含赛后回收 | 1,886.149 ms | 1,848.526 ms |
| 延迟 GC 采样峰值私有内存 | 516.20 MiB | 517.31 MiB |

各配置运行 6 次热跑和 2 次冷跑，计时采用相同的 600 帧观测间隔。延迟 GC 的热跑中位数缩短 1.99%，原生 `Battle.Update` 计数器中位数减少 5.43%。探针记录的被动技能更新和两类迭代器调用合计减少 3,931,873 次。 [测量数据与日志指纹](evidence/20261204-geburah-passive-scan.json)

默认 GC 和延迟 GC 各完成 7,201 条逐帧记录对照，52 次 EX 全部接受。正式离线包两种配置各完成一次 241 点对照。正式和原型辅助库的执行、数据和异常展开段一致。

```powershell
$passiveScan = "$run/ba-passive-scan.dll"
& $py tools/native-host/build-native-loop.py --zig $zig --output $passiveScan --passive-scan
```

向工作进程传入 `--experimental-passive-scan $passiveScan` 启用。打包时添加 `--passive-scan $passiveScan`，包内用不带路径的 `--experimental-passive-scan`。

## 光环命中的角色现有效果查询

`Aura.ApplyAbility` 的指定调用点查询角色的四组现有效果。辅助库在原生类型和方法布局符合预期时，按原组别和列表顺序读取当前数组。它保留原生匹配委托、首次命中的短路，以及每次前进前的列表版本检查。匹配结果继续由 `Aura.ApplyAbility` 用于决定是否应用效果。其他类型和原生初始化阶段沿用原调用。

| 同批等预算热跑中位数 | 对照版本 | 直接扫描效果列表 |
| --- | ---: | ---: |
| 默认 GC 单局耗时 | 2,009.887 ms | 2,012.951 ms |
| 默认 GC 终局进程私有内存 | 284.13 MiB | 272.80 MiB |
| 延迟 GC 单局耗时，含赛后回收 | 1,795.511 ms | 1,776.296 ms |
| 延迟 GC 采样峰值私有内存 | 514.02 MiB | 497.96 MiB |

各配置使用 ABBA 顺序运行 6 次热跑和 2 次冷跑，计时观测间隔均为 600 帧。延迟 GC 的热跑中位数缩短 1.07%，默认 GC 的耗时在这批样本中基本持平。另行插桩记录了 32,434 次原生光环效果应用和 171,028 次减少的托管对象分配。[计时样本、逐帧记录与指纹](evidence/20261204-geburah-aura-effect-scan.json)

正式构建的两种 GC 配置各推进 7,200 逻辑帧，52 次 EX 均接受，解压后的 7,201 条状态记录与原版逐字节一致。使用包内 Python 从临时目录复跑，两种配置各通过 241 点对照。种子 609 下固定轴在对照路径遇到卡牌未就绪，另用该种子执行无 EX 回合，105 个状态采样点与关闭辅助库时一致。

碰撞过滤原型复用原生列表的数组，按顺序调用相同的碰撞判断。原型少分配 9,914 个托管对象，默认 GC 和延迟 GC 两组整局中位数分别增加了约 28 ms 和 14 ms。保留该试验的数据供后续比较。

```powershell
$auraEffectScan = "$run/ba-aura-effect-scan.dll"
& $py tools/native-host/build-native-loop.py --zig $zig --output $auraEffectScan --aura-effect-scan
```

向工作进程传入 `--experimental-aura-effect-scan $auraEffectScan` 启用。打包时添加 `--aura-effect-scan $auraEffectScan`，包内用 `--experimental-aura-effect-scan`。

复用现有辅助库及其构建清单时，打包会校验源码字节的 SHA-256。换行格式发生变化后，可用当前源码重新编译对应的辅助库。

## 命中时的效果计数条件

追踪弹命中链会依次检查六个原生条件。已初始化的空过滤器直接返回原方法的缺省布尔值。已核对的效果种类条件按原顺序读取效果列表，用原生 `HashSet.Contains` 匹配种类，并按原有的有符号上下限和匹配模式得出结果。列表版本变化和数组边界沿用原生异常。其他启用的过滤器和初始化路径由原方法处理。

| 同批等预算热跑中位数 | 已启用光环效果查询 | 加效果计数条件 |
| --- | ---: | ---: |
| 默认 GC 单局耗时 | 2,101.392 ms | 2,011.581 ms |
| 默认 GC 终局进程私有内存 | 276.31 MiB | 275.20 MiB |
| 延迟 GC 单局耗时，含赛后回收 | 1,844.353 ms | 1,784.327 ms |
| 延迟 GC 采样峰值私有内存 | 501.71 MiB | 501.70 MiB |

采用 ABBA 顺序，每组 6 次热跑和 2 次冷跑，观测间隔为 600 帧。默认 GC 和延迟 GC 的中位数分别缩短 4.27% 和 3.25%。另行采集的 `Battle.Update` 原生计数器中位数减少 2.55%。插桩记录的托管对象分配减少 87,297 次。六个调用点各对照 12,472 次原生返回值，未出现差异。[计时、返回值对照与原始日志索引](evidence/20261204-geburah-effect-constraints.json)

默认和延迟 GC 各通过 7,201 条逐帧状态对照，解压后的记录与原版逐字节一致，52 次 EX 全部接受。两种配置都用包内 Python 从临时目录离线复跑，各通过 241 个状态采样点。

```powershell
$constraints = "$run/ba-effect-constraints.dll"
& $py tools/native-host/build-native-loop.py --zig $zig --output $constraints --effect-constraints
```

向工作进程传入 `--experimental-effect-constraints $constraints`。打包时添加 `--effect-constraints $constraints`，运行包时用 `--experimental-effect-constraints`。

## 延后创建效果到期动作

`EffectProcessor.LateUpdate` 先在原生栈帧保留捕获的引用。进入实际需要到期动作的分支时，辅助库用原生分配接口、写屏障和委托构造器创建闭包与动作。原生枚举、效果回调和列表版本检查继续按原顺序执行。该路径需显式启用。

| 正式构建的热跑中位数 | 已启用效果计数条件 | 加延后创建到期动作 |
| --- | ---: | ---: |
| 默认 GC 单局耗时 | 1,957.901 ms | 2,012.072 ms |
| 默认 GC 终局进程私有内存 | 275.60 MiB | 276.37 MiB |
| 延迟 GC 单局耗时，含赛后回收 | 1,782.509 ms | 1,764.807 ms |
| 延迟 GC 采样峰值私有内存 | 501.14 MiB | 500.95 MiB |

采用 ABBA 顺序，每组 6 次热跑和 2 次冷跑，计时观测间隔为 600 帧。正式构建在延迟 GC 下缩短 0.99%，默认 GC 的中位数增加 2.77%。独立的原生计时对照中，`Battle.Update` 的 TSC 计数中位数增加 1.86%，两组计时的变化方向不同。原型的延迟 GC 测量为 1,832.480 → 1,740.023 ms。另一次原型插桩记录显示，72,966 次 `LateUpdate` 只在 178 次实际使用时创建闭包，整局少了 72,788 次托管分配。[测量与日志索引](evidence/20261204-geburah-late-expiry.json)

正式构建两种 GC 配置各完成 7,200 逻辑帧和 52 次 EX，解压后的 7,201 条记录与原版逐字节一致。两种配置均用包内 Python 从临时目录离线复跑，各通过 241 个状态采样点。

```powershell
$lateExpiry = "$run/ba-late-expiry.dll"
& $py tools/native-host/build-native-loop.py --zig $zig --output $lateExpiry --late-expiry
```

向工作进程传入 `--experimental-late-expiry $lateExpiry`。打包时添加 `--late-expiry $lateExpiry`，运行包时用 `--experimental-late-expiry`。

## 缺失技能槽直接判定

角色和支援角色的两处原生查询会先按角色构造临时技能键。已完成原生初始化且采用默认比较器时，辅助库直接检查当前字典底层短数组。若不存在对应槽位，这次查询必然未命中。遇到可能命中、自定义比较器或未识别的布局时，继续使用原类型的方法和原生查询。辅助库在每次调用读取当前条目。

| 同批等预算热跑中位数 | 先前组合 | 加缺失技能槽判定 |
| --- | ---: | ---: |
| 默认 GC 单局耗时 | 2,054.191 ms | 2,026.987 ms |
| 默认 GC 终局进程私有内存 | 275.252 MiB | 275.873 MiB |
| 延迟 GC 单局耗时，含赛后回收 | 1,864.384 ms | 1,795.784 ms |
| 延迟 GC 采样峰值私有内存 | 502.090 MiB | 484.520 MiB |

每组各有 6 次热跑和 2 次冷跑，按 A1、B1、B2、A2 顺序进行，采用相同的 600 帧观察间隔。两种 GC 配置的中位数分别降低 1.32% 和 3.68%，单局样本存在明显重叠。原型分配诊断在两个调用点合计少记录 206,010 次技能键分配。另测延迟 GC 配置的原生 `Battle.Update` TSC 计数，中位数由 4,172,989,032 降至 4,011,527,008，减少 3.87%。

正式辅助库的默认和延迟 GC 样本均通过 7,201 条逐帧逐字段对照，解压后的记录与原版逐字节一致，52 次 EX 全部接受，终局伤害为 32,651,415。两种配置在独立离线包中各通过 241 个完整字段采样点。Boss 在固定轴上处于阶段 0。[逐帧摘要、计时样本和原始日志指纹](evidence/20261204-geburah-skill-miss.json)

```powershell
$skillMiss = "$run/ba-skill-miss.dll"
& $py tools/native-host/build-native-loop.py --zig $zig --output $skillMiss --skill-miss
```

工作进程使用 `--experimental-skill-miss $skillMiss`。打包时加 `--skill-miss $skillMiss`，包内 `run.cmd` 使用不带路径的 `--experimental-skill-miss`。

## 当前版本的原生阶段预算

在固定轴与延迟 GC 下，原生阶段探针累计测得 `Battle.Update` 为 1,605.41 ms。以下数值按已插桩调用栈分摊，在各阶段扣除其他已列阶段的子调用。

| 阶段 | 诊断耗时 |
| --- | ---: |
| 实体更新 | 634.25 ms |
| 被动技能 | 256.21 ms |
| 效果处理 | 210.05 ms |
| 协程更新 | 161.23 ms |
| 角色更新 | 140.35 ms |
| 摘要和事件 | 24.82 ms |
| 其他工作及探针开销 | 178.50 ms |

按这次探针的时间分布，将实体阶段耗时按零估算后仍有 971.16 ms。50 ms 分给 7,200 帧，每帧约有 6.94 微秒。主要候选是跨实体、被动技能和效果的连续数据布局，以及在依赖和回调顺序允许的情况下合并同帧的遍历。阶段级改造需单独量出分配、调度和数据布局的代价，并用同一套逐帧记录验证。

未插桩的延迟 GC 热跑中，优化组的记录耗时与计算及控制调用耗时之差的中位数为 106.39 ms。若端到端也设 50 ms 目标，需单独优化相同观测预算下的读取和编码。分段探针只用于定位，单局成绩使用上表的未插桩重复热跑。[阶段计数及原始日志指纹](evidence/20261204-geburah-skill-miss.json)

## 协程列表清理

`BattleCoroutineManager.Update` 和 `LateUpdate` 各有两次原生清理。两类清理分别读取当前协程取消标记和待移除列表。辅助库在原调用位置直接扫描底层数组。待移除列表仅在原生默认比较器及各条目的 `Object.Equals` 确认为引用比较时，直接比较当次调用中的对象身份。识别失败时执行原生 `RemoveAll`。命中后按原顺序压紧，沿用原生写屏障、清空区间及版本更新。队列处理、迭代器推进与原生回调仍在原顺序执行。

固定轴的四处清理各执行 7,200 次。调用探针记录到的两种标记委托调用共 1,959,451 次，协程阶段的原生 `ObjectEqualityComparer.IndexOf` 调用共 379,321 次。启用后这三处计数均为零，专用清理执行 28,800 次。四个清理点的活动列表和待移除列表从原版到优化版的 28,800 对摘要一致，涵盖顺序、计数、集合版本、协程剩余等待值及取消标记。

| 等预算热跑中位数 | 先前组合 | 加协程列表清理 |
| --- | ---: | ---: |
| 默认 GC 单局耗时 | 2,083.371 ms | 2,083.979 ms |
| 默认 GC 终局进程私有内存 | 275.832 MiB | 275.660 MiB |
| 延迟 GC 单局耗时，含赛后回收 | 1,901.197 ms | 1,789.717 ms |
| 延迟 GC 采样峰值私有内存 | 500.344 MiB | 501.234 MiB |

每组 6 次热跑、2 次冷跑，按 A1、B1、B2、A2 顺序执行，观察间隔均为 600 帧。延迟 GC 热跑中位数降低 5.86%，独立的原生 `Battle.Update` TSC 计数降低 4.11%。默认 GC 样本中位数相差 0.608 ms。

默认和延迟 GC 各通过 7,201 条逐帧记录，记录解压后与原版逐字节一致。52 次 EX 全部接受，终局伤害均为 32,651,415，固定轴的 Boss 路径处于阶段 0。独立离线包的两种 GC 配置各通过 241 个完整字段采样点。[原始日志指纹、队列摘要和计时样本](evidence/20261204-geburah-coroutine-cleanup.json)

```powershell
$coroutineCleanup = "$run/ba-coroutine-cleanup.dll"
& $py tools/native-host/build-native-loop.py --zig $zig --output $coroutineCleanup --coroutine-cleanup
```

工作进程使用 `--experimental-coroutine-cleanup $coroutineCleanup`。打包时加 `--coroutine-cleanup $coroutineCleanup`，包内的 `run.cmd` 使用不带路径的 `--experimental-coroutine-cleanup`。

## 效果列表压缩与支援效果副本

效果处理器和支援效果在原有清理位置直接读取当前列表。已确认的原生谓词依次判断过期标记、支援技能到期帧或群组状态。辅助库保留元素的相对顺序，调用原生写屏障和数组清空，并仅在实际移除时更新列表长度与版本。布局或谓词不符合识别条件，以及原生谓词会抛异常的输入，继续走原生清理。

支援效果有一轮需要按清理前的列表顺序发出回调。该轮把同样的引用复制到本次调用的栈上，沿用原生条件、到期记录构造与事件加入顺序。探针在 41,582 次支援更新中记录到 41,580 次栈上复制和 2 次原生构造。三组的清理前后列表与 904 个通知的顺序一致。四处清理点的原生谓词调用由 708,290 次降至 3 次。

| 等预算热跑中位数 | 先前组合 | 效果压缩 | 加支援效果副本 |
| --- | ---: | ---: | ---: |
| 默认 GC 单局耗时 | 2,119.969 ms | 2,079.608 ms | 2,043.978 ms |
| 默认 GC 终局进程私有内存 | 275.584 MiB | 277.002 MiB | 276.289 MiB |
| 延迟 GC 单局耗时，含赛后回收 | 1,831.733 ms | 1,852.804 ms | 1,856.367 ms |
| 延迟 GC 采样峰值私有内存 | 500.563 MiB | 501.871 MiB | 486.521 MiB |
| 延迟 GC 原生 `Battle.Update` TSC 计数 | 4,086,958,893 | 4,062,817,785 | 4,197,179,280 |

每种配置 6 次热跑和 2 次冷跑，按 A1、B1、C1、C2、B2、A2 顺序运行，观察间隔保持 600 帧。默认 GC 两项合用降低 3.58%。延迟 GC 两项合用的采样峰值私有内存降低 14.04 MiB，单局耗时增加 1.34%，原生 TSC 计数增加 2.70%。

效果压缩及两项合用分别在默认和延迟 GC 配置中复验。四组各通过 7,201 条逐帧对照，解压后的原始记录与原版逐字节一致。52 次 EX 全部接受，终局伤害均为 32,651,415，固定轴的 Boss 处于阶段 0。离线包中两种 GC 配置各复验 241 个完整字段采样点。[原始日志指纹、支援顺序和计时样本](evidence/20261204-geburah-effect-compaction.json)

```powershell
$effectCompaction = "$run/ba-effect-compaction.dll"
& $py tools/native-host/build-native-loop.py --zig $zig --output $effectCompaction --effect-compaction
```

工作进程用 `--experimental-effect-compaction $effectCompaction`。加 `--experimental-support-effect-snapshot` 启用临时副本。打包时传入 `--effect-compaction $effectCompaction`，包内 `run.cmd` 使用不带路径的 `--experimental-effect-compaction`。
