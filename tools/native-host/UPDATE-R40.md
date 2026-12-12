# R40 单核原生 Update 和跨实体计算

2026-12-12 从 `optimization/native-update-r38` 的 `49c4114d` 出发。目标仍是盖布拉 TM 单局 7,200 帧热跑不超过 50 ms。两个批次的合并版本实测分别为 **1,255.673 ms 和 1,358.718 ms**。尚需约 25.1 至 27.2 倍提速。保持现有默认值，以下选项仅供对照。

## 计时方法

Windows Server 2022，Python 3.13.17，Zig 0.15.2，逻辑核 10，子进程亲和性掩码 1024。固定关卡 1122107、种子 371 和[同一条 52 EX 轴](examples/geburah-torment-best-axis.json)。每个进程的第一局归为冷跑，后续各局使用已加载的数据和运行时重新建立战斗。没有跨局复用状态、跳帧或并行对局。每局均实际推进 7,200 次 Update。独立 worker 未加载 BlueArchive.exe 或 UnityPlayer，仍依赖授权的离线 480345 运行时、数据、元数据和辅助库。后台客户端用于另一个采集任务，没有向 worker 提供状态。

计时沿用 [R38](UPDATE-R38.md) 的 battle_with_observation 加局末维护。包含出牌、接受轮询、初始及每 600 帧的观测、压缩日志、根释放和延迟 GC 维护。排除加载和 Begin 前的准备。逐帧对照与采样计时分开。另一个逻辑核在部分时段运行等价验证，机器还有后台负载。结论按同批对照，保留全部慢样本。

| 批次与配置 | 热跑数 | 总耗时中位数 ms | 范围 ms | 含控制的计算中位数 ms | 其余耗时中位数 ms |
| --- | ---: | ---: | ---: | ---: | ---: |
| 先复现 legacy | 6 | 1434.176 | 1387.229–1600.697 | 1339.2 | 96.5 |
| 先复现 host | 6 | 1316.281 | 1259.834–1404.335 | 1246.0 | 69.1 |
| 四组 host | 12 | 1335.785 | 1211.616–1421.777 | 1262.2 | 68.1 |
| 四组 observe | 12 | 1295.192 | 1243.217–1434.049 | 1233.3 | 65.9 |
| 四组 passive | 12 | 1282.665 | 1241.349–1316.830 | 1202.5 | 73.8 |
| 四组 both | 12 | **1255.673** | 1194.256–1363.395 | 1189.4 | 66.2 |
| 复测 host | 16 | 1403.939 | 1338.814–1510.818 | 1334.3 | 79.0 |
| 复测 both | 16 | **1358.718** | 1248.383–1479.442 | 1284.1 | 74.4 |

分项先逐局计算再独立取中位数。四组实验按四个不同顺序轮换，每臂每个进程 3 次热跑，both 在 3/4 轮快于 host，所有热跑中位数下降 6.00%。较早的第一个区组慢了 53.166 ms。第二批交错复测每进程 4 次热跑，4/4 对均快于 host，中位数下降 3.22%。两批分布都有交叠。合并入口后另跑 2 个进程各一冷一热，仅作命令回归。[124 份报告的摘要和哈希](evidence/r40-series.json)含全部样本。四个实验的输入、接受记录和解压后状态哈希均相同。

## 实现和未采用路线

- observe 从 host 出发。每局按运行时实际类与属性顺序缓存方法和字段的读取计划，缓存枚举器元数据，仍逐次取值、装箱和管理根。输入日志首次提交时打开，每次追加均刷新。默认行为不变。
- passive 从 host 出发。按原生遍历顺序执行，识别空回调、未触发分支与可证明不产生回调的静止区间。仅在同一被动处理器的一段只读逻辑中复用队友中心，遇到可能改变状态的原生调用即作废。float32 的成员累加次序保持不变。详见[实现、失败尝试和限制](PASSIVE-R40.md)。
- both 同时启用两项。影子对照中 917,368 次原生回调全部执行，518,400 次可优化路径逐次比对处理器实例字段，差异为零。没有递归比对所有被引用对象。计数与影子库都排除在计时之外。
- 第一版依赖完全相同的泛型接口，所有中心读取回退。第二版核对运行时的协变枚举器槽，14,522 次实际计算、129,478 次局部复用。没有沿用 R38 会错选目标的候选集合缓存，也未启用变慢的 224 容量树遍历。
- [历史阶段计数与独占开销](phase-report-r40.md)单独保存。两批 both 扣掉所有含控制的计算后，其余耗时中位数仍为 66.2 和 74.4 ms。达到 50 ms 还需要同时压缩观测、GC 和 Update 中的多条路径。历史探针的毫秒数不能直接套用到这里。下一轮可先对跨实体重复的目标筛选和光环规则做只读依赖审计，逐调用对照候选及其顺序，避免缓存动态命中结果。

## 原生等价对照

| 对照场景 | 种子 | 更新数 | EX | 一致观测点 | 伤害 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 盖布拉 TM | 371 | 7200 | 52 | 7201/7201 逐帧 | 32651415 |
| 盖布拉 TM | 609 | 6245 | 39 | 210/210 每 30 帧及终局 | 8649368 |
| 盖布拉 TM | 932 | 7200 | 50 | 241/241 每 30 帧及终局 | 6682153 |
| 黑白 HC | 314159 | 3588 | 3 | 121/121 每 30 帧及终局 | 2534649 |

本轮在 CPU 6 单独核验原版和 both。记录含手牌、费用、技能、Buff、队列、支援和 Boss 状态等，逐帧指这些已记录值。四条轴及终止条件独立，技能历史索引回退均为零。主轴解压逐帧 SHA-256 为 `c5c6f464fb4ff5704c6a75f28978506964dc0288ed87689f4164e7cdc94cf0fc`。不能由此推断全部角色、Boss、客户端新版或任意隐藏状态完全相同。

[八组原始对照索引](evidence/r40-equivalence.json)还包括 host。371 第一次完整记录在第 6806 帧触发延迟 GC 内存上限，记录失败。原版和候选重跑改用正常 GC，未提高内存上限。该种子 host 另引用旧 R38 的完整记录，核对了 12 个库和所有逐帧内容，旧记录没有亲和性信息。其他三个种子使用延迟 GC。

搜索入口用同一个 worker 连续切换两个 seed 609 的程序，原版和 both 分别跑一遍。两组各接受 39 和 21 次 EX，终止于 6245 和 4666 帧。出牌、控制、输入、程序事件、检查点、展开轴、终局和目标值逐一核对。raid-progress 值为 465.12 和 241.92，属于本地搜索目标。没有进行算法排名或官方成绩换算。程序、完整输入帧和接受帧见 r40-series.json 的 search 数组。

## 复跑

仓库根目录下执行。假设授权的离线依赖仍在相邻 ba-total-assault 的 .local。更换机器时修改路径和可用逻辑核。summarize-r40.py 对本次证据特意要求逻辑核 10。所有输出目录均须为新目录。

```powershell
$t = 'tools/native-host'
$local = Join-Path (Split-Path -Parent (Get-Location).Path) 'ba-total-assault/.local'
$out = "$local/r40-next"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$zig = "$local/native-build-tools/ziglang/zig.exe"
$helpers = "$local/geburah-effect-compaction-01/offline-release/runtime"
$dll = "$out/passive2.dll"
& $zig cc -O3 -Wall -Wextra -Werror -shared -target x86_64-windows-gnu "$t/native-passive-r40.c" -o $dll
$common = @('--game', "$local/all-raid-runtime-01", '--data-dir', "$local/geburah-tm-data-02",
            '--fixture', "$local/geburah-tm-fixture-01.json", '--helpers', $helpers,
            '--cpu', '10', '--casts', '52', '--passive-r40', $dll)
python -B "$t/benchmark-update-series.py" @common --repeat 4 --output "$out/base" --order host legacy legacy host
python -B "$t/benchmark-update-series.py" @common --repeat 4 --output "$out/factorial" --order host observe both passive observe passive host both passive both observe host both host passive observe
python -B "$t/benchmark-update-series.py" @common --repeat 5 --output "$out/confirm" --order both host host both host both both host
python -B "$t/benchmark-update-series.py" @common --repeat 2 --output "$out/final-cli" --order host both
python -B "$t/run-suite-r40.py" --local-root $local --cpu 6 --output "$out/suite" --candidate custom --experimental-passive-scan $dll --experimental-fast-observation
$ev = Get-Content "$t/evidence/r40-series.json" -Raw -Encoding UTF8 | ConvertFrom-Json
ConvertTo-Json -InputObject @($ev.search | ForEach-Object { $_.program.genome }) -Depth 20 | Set-Content "$out/programs.json" -Encoding UTF8
foreach ($arm in @('native','both')) {
    python -B "$t/search-native.py" --game "$local/all-raid-runtime-01" --data "$local/geburah-tm-data-02" --fixture "$local/geburah-tm-fixture-01.json" --seed 609 --workers 1 --checkpoint 600 --genomes "$out/programs.json" --engine native-direct --defer-native-gc --objective raid-progress --helpers $helpers --update-profile $arm --passive-r40 $dll --output "$out/search-$arm"
}
python -B "$t/summarize-r40.py" --results $out --evidence "$out/rebuilt.json"
```

只核对提交中的证据、边界和回归可执行下列命令。原始本机路径和游戏数据不进仓库。

```powershell
python -B "$t/summarize-r40.py"
python -B "$t/phase-budget-r40.py" --check
python -B -m unittest discover -s $t -p 'test_*.py'
python -B "$t/test-native-input.py"
python -B "$t/test-filter-data.py"
```
