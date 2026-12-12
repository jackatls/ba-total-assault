# 盖布拉 TM 单局延迟复测

2026-12-12 从 `feature/native-update-latency` 的 `729898a9` 建立独立工作树，实验源代码为 `e67607ae`。目标是单个逻辑核执行一场新的 7,200 帧战斗，热跑不超过 50 ms。当前推荐实验组合为 `host`，保持默认原版入口不变。未使用此前战斗的结果、前缀、预生成状态、并行对局或跳帧。

## 实测结果

Windows Server 2022，CPython 3.13.17，Zig 0.15.2，x64。固定关卡 1122107，[相同的 52 次 EX](examples/geburah-torment-best-axis.json)，种子 371。子进程报告亲和性掩码 1024，即逻辑处理器 10。每个进程依次跑 4 局，第一局只记冷跑，每组 4 个进程共 12 次热跑。每次都恢复初始配置并新建战斗，复用已加载的运行时和数据。保留全部慢样本。

| 同批配置 | 热跑中位数 ms | 范围 ms | 含控制调用的计算中位数 ms | 单独探针 Update TSC 中位数 |
| --- | ---: | ---: | ---: | ---: |
| legacy，历史延迟 GC 配置 | 1542.794 | 1467.022–1741.684 | 1438.136 | 3,247,470,113.5 |
| host，补齐旧开关并优化宿主 | **1282.260** | 1230.676–1461.490 | 1215.822 | 3,181,855,232 |
| batch，host 加 224 容量实体批处理 | 1322.080 | 1243.317–1488.155 | 1251.891 | 3,205,666,713.5 |

热跑计时从 Begin 后的 ready 开始，包含每 600 帧一次的完整基础观测、出牌确认、压缩日志、释放根和局末 GC 维护，即 `battle_with_observation + maintenance_ms`。排除 DLL 装载、数据加载、创建初始状态和报告落盘。初始帧加 12 个采样点用于计时一致性检查。每帧的强校验另跑，不能和计时组混算。

[每局原始测量值、命令开关、二进制哈希和报告指纹](evidence/r38-update-series.json)包含两批探索与主实验。旧文档中的 1831.733 ms 是另一次运行。第一次按历史 A 的实际开关复跑，6 次热跑中位数为 1593.562 ms。旧脚本按 `--output` 截断参数会丢掉该参数后面的开关。本次显式枚举各组参数并校验所有时序日志、输入和实际接受记录的哈希。第一次只补回协程清理为 1626.598 ms，再补缺失技能槽为 1549.901 ms。两项开关没有在所有批次稳定胜出。

主实验 `host` 相对同批 `legacy` 减少 16.89%，约 1.20 倍。单独的 `native-profile` 使用相同的三个配置，每组 2 次冷跑和 6 次热跑，顺序为 legacy、host、batch、batch、host、legacy。该探针保留每次原生 Update 和 PopSnapshot，记录 TSC 计数，其中 Update 分别下降 2.02% 和 1.29%，样本重叠。TSC 受调度与探针影响，不能直接换算成耗时。额外开启实体批处理后整局比 host 慢 3.11%，因此仍是实验选项。较早的 128 容量探索组出现过相反排序和两次超过 8 秒的原版慢样本，见原始记录，不能据此选择性报告最快组。

当前热跑仍需约 25.65 倍加速才能到达 50 ms。即使完全去掉 host 组的记录和局末 GC，含控制调用的计算中位数仍超过 1.2 秒。6.94 微秒每帧的预算需要同时缩减多个原生阶段。优先测量角色、光环筛选、投射物、被动和效果处理各自的独占开销，保持动态筛选、回调、队列和 RNG 的先后关系。现有实验没有证明任何一个单阶段改写可以独自达到目标。

## 建立对照

- `native` 使用原版战斗函数和原生批量循环，延迟 GC 与其他组相同。生产默认的 `run-battle.py` 不会自动打开实验开关。
- `legacy` 对应历史计时 A，使用协程闭包和 [update_profiles.py](update_profiles.py) 中 BASE 的十个辅助库。没有打开效果压缩或支援副本。
- `cleanup` 在 legacy 上打开协程清理，`combined` 再打开缺失技能槽检查，`indexed` 再打开成本记录的索引读取。
- `host` 在 indexed 上增加每局独立的 IL2CPP 类型、字段及方法查找缓存，键包括实际类、方法名和参数个数。所有战斗数值均重新读取。确认技能时重取当下的原生 List，读取长度，只在严格新增一条时读取对应条目。非 List 类型回到完整枚举，每个检查点仍枚举全部历史。多条意外新增、错角色、超时均保留原先的失败条件。
- `batch` 在 host 上替换实体遍历库。九个阶段各自缓存有序树的整数位置，跨帧不保存节点或实体指针。从实时根重新收集节点，按原中序读取当前实体和方法，版本、节点数或形状变化时重建。超出容量、缺失初始化或未知集合保留旧遍历。被动生成器仅在当前帧不匹配且加一后仍未到期的内部帧直接推进计数，初始化、命中、到期和溢出边界继续走原生方法。依赖受校验版本、单线程和原生集合版本契约。

另用计数版在两局中各记录到 64,800 次阶段遍历，包含 39,740 次空树、19,248 次复用、5,803 次重建、9 次回退，具体回退原因未区分。188,822 次实体调度中有 149,134 次被动生成器更新，其中 134,855 次跳过未触发的调度调用，计数推进照常执行。每局重置一次，没有版本异常和形状错误。减少回调次数未等比例减少耗时。计数版报告标为诊断，计时器拒绝它。

**已否决的缓存键**。对原生候选筛选记录按阵营、初始结果数和有序实体 ID 复用最近一次结果，在 20,146 次命中中有 212 次错误，其中 13 次连数量也相同。83 个不同的键中有 28 个出现过多种真实输出。不能把实体集合稳定当成目标不变。[离线审计](audit-candidate-cache.py)和[反例计数](evidence/r38-candidate-cache.json)保留了首个错误位置和轨迹指纹。

## 等价核验范围

[逐场核验、数据表及输入哈希、异常和计数](evidence/r38-update-equivalence.json)均来自独立离线宿主。各 worker 加载原版 GameAssembly、元数据、战斗表和辅助库。它们没有加载 BlueArchive.exe 或 UnityPlayer.dll。机器上另有运行的游戏客户端，不能据此声称本次关掉了客户端。结果仅适用于本地固定运行时。未打包游戏文件。

| 种子 | 轴来源 | 实际帧数 | 真实输入 | 核对状态数 | 伤害 |
| --- | --- | ---: | ---: | ---: | ---: |
| 371 | 原固定轴 | 7200 | 52 | 7201，逐帧 | 32,651,415 |
| 609 | [历史 003](examples/r38/geburah-torment-holdout-003-seed-609.json) | 6245 | 39 | 210，每 30 帧及末帧 | 8,649,368 |
| 932 | [历史 004](examples/r38/geburah-torment-holdout-004-seed-932.json) | 7200 | 50 | 241，每 30 帧及末帧 | 6,682,153 |

371 的旧原版逐帧底稿、host、128 容量实验和 224 容量实验解压后的 SHA-256 均为 `c5c6f464fb4ff5704c6a75f28978506964dc0288ed87689f4164e7cdc94cf0fc`。核对了实体、初始手牌和牌堆、费用、状态、Buff、支援、时钟、完整 RNG 数组、命令和延迟效果队列、Boss 状态与 52 次输入。该局在第 7,200 帧超时，Boss 处于阶段 0，余血约 75.63%。没有验证该轴未触发的阶段，也没有声称任意隐藏状态可恢复。

371 精确轴直接改成 609 或 932 时，原版在录制帧手牌未就绪，两个失败均保留。额外验证使用各自历史搜索已接受的完整输入，保留原始帧和 30 帧接受窗。609 在 6,245 帧团灭。三条轴的索引读取分别为 137、104、130 次，均未退回枚举。

另在 8、17、27、47、1007、1017、1027、1048、1122108 九个关卡以无 EX、种子 371 的原版与 224 实验组每 30 帧对照，共 574 个状态一致。覆盖范围限于这些场景的实际终止帧。搜索入口以同一 worker 连续执行两条种子 609 的真实出牌程序，分别接受 39 和 21 次，程序事件、检查点、输入、接受记录和终局均与原版匹配。没有将这两局用作等预算的优化器排名。

## 复跑

在仓库根目录运行。需要本机授权的相同离线数据、夹具、运行时和已构建的辅助库。以下路径按本机布局设置，换机器时调整 `$local`、`$zig` 和 `$helpers`。选择可用的单个逻辑核，输出目录必须为新目录。

```powershell
$py = 'C:\Program Files\Python313\python.exe'
$local = Join-Path (Split-Path -Parent (Get-Location).Path) 'ba-total-assault\.local'
$zig = "$local/native-build-tools/ziglang/zig.exe"
$helpers = "$local/geburah-effect-compaction-01/offline-release/runtime"
$t = 'tools/native-host'
$out = "$local/r38-new-reproduction"
$dll = "$out/ba-entity-batch.dll"
& $py -B "$t/build-native-loop.py" --zig $zig --output $dll --entity-batch --entity-capacity 224
$common = @('--game', "$local/all-raid-runtime-01", '--data-dir', "$local/geburah-tm-data-02",
            '--fixture', "$local/geburah-tm-fixture-01.json", '--helpers', $helpers,
            '--entity-batch', $dll, '--cpu', '10')
& $py -B "$t/benchmark-update-series.py" @common --casts 52 --repeat 4 --output "$out/timing" --order legacy batch host host batch legacy batch legacy host host legacy batch
& $py -B "$t/benchmark-update-series.py" @common --casts 52 --repeat 1 --checkpoint 1 --rich --output "$out/full" --order native host batch
& $py -B "$t/verify-update-suite.py" --pair "$out/full/01-native" "$out/full/02-host" --pair "$out/full/01-native" "$out/full/03-batch" --require-full --require-indexed --require-seeds 371 --frames 7200 --casts 52 --output "$out/full-check.json"
& $py -B "$t/benchmark-update-series.py" @common --seed 609 --frames 6245 --casts 39 --repeat 1 --checkpoint 30 --rich --plan "$t/examples/r38/geburah-torment-holdout-003-seed-609.json" --output "$out/s609" --order native host batch
& $py -B "$t/benchmark-update-series.py" @common --seed 932 --frames 7200 --casts 50 --repeat 1 --checkpoint 30 --rich --plan "$t/examples/r38/geburah-torment-holdout-004-seed-932.json" --output "$out/s932" --order native host batch
```

生成的每个 `*.command.json` 都是完整命令数组，运行目录含 manifest、原始输入、检查点、配置、报告和 GC 文件。另测 TSC 时将数组中 `--engine` 后的值换成 `native-profile` 并改用新输出目录。实体计数用 `--entity-batch --entity-capacity 224 --entity-counters` 编译另一份 DLL，传给 `run-battle.py` 的 `--experimental-entity-traversal`。计数记录在每局 `report.entity_batch`。

`search-native.py` 使用 `--update-profile host --helpers <目录> --defer-native-gc` 复用推荐组合。要试验批处理，改用 `--update-profile batch` 并加 `--entity-batch <DLL>`。同一持久工作进程不能中途交换运行时、战斗数据或辅助库配置。默认 `native` 不启用优化。

```powershell
& $py -B -m unittest discover -s $t -p 'test_*.py'
& $py -B "$t/test-native-input.py"
& $py -B "$t/test-filter-data.py"
& $zig cc -O3 -Wall -Wextra -Werror -fsanitize=undefined -fsanitize-trap=undefined -DBA_BATCH_CAPACITY=224 "$t/test-native-entity-batch.c" -o "$out/boundaries.exe"
& "$out/boundaries.exe"
```

35 项 Python 测试通过。C 边界测试在容量 128、192、224、255 均通过，0 和 256 被拒绝。单测用于检查数据结构、边界与验证器的拒绝条件，实战证据来自上面的原生运行。
