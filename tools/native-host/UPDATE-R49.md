# R49　整局计时与编译版状态读取

2026-12-15，基于 6c077be。单核完整热跑仍需约 26 倍提速。保留 R40 both 作为固定对照，reader49 作为后续候选。默认运行和已分发的程序不变。[逐局计时、四条回归与评分证据](evidence/r49-reader.json) 可运行 `python -B summarize-r49.py` 复算。

## 两轮独立进程对照

原生离线 480345，Windows Server 2022，CPython 3.13.17，逻辑核 10，盖布拉 TM 1122107，371，原定 52 次 EX，7200 帧。每局新建战斗，Begin 后至推进、观测、写出、释放临时根与赛后维护结束。首局冷跑单列，不含启动及战斗初始化。未加载 BA 客户端与 UnityPlayer。部分时段逻辑核 6 在跑等价性核验。保留 12 次冷跑与 52 次热跑，包含慢样本。

| 顺序 | 观测间隔 | 每种热跑局数 | R40 both 中位 ms | reader49 中位 ms | 整局耗时减少 |
|---|---:|---:|---:|---:|---:|
| 候选、对照、对照、候选 | 600 | 10 | 1386.022 | 1331.601 | 3.926% |
| 对照、候选、候选、对照 | 600 | 10 | 1346.395 | 1312.803 | 2.495% |
| 对照、候选、候选、对照 | 30 | 6 | 2317.910 | 1607.604 | 30.644% |

每 30 帧只做了一批，用于检查高频观测，不能代替正式计时。各进程首局按上表顺序分别为 1422.174、1501.131、1448.929、1429.243 ms，1453.755、1389.151、1424.818、1471.668 ms，以及 2410.712、1705.866、1749.876、2527.002 ms。

正式两批观测及其他宿主开销中位数分别从 59.673、58.645 ms 降到 23.085、22.124 ms。候选含维护的非计算部分逐局取差后为 43.639、41.300 ms，已经占去大部分 50 ms 预算。含控制的计算从 1306.813、1267.828 ms 变为 1281.011、1272.300 ms。分项单独取中位数。本次没有改变原生 Update，计算部分的波动不能作为更新逻辑提速证据。

## 实现与核验

在 R46 的观测范围内，使用 Cython 编译的 CPython 扩展直接调用原 IL2CPP 运行时公开接口。逐个执行属性、字段、枚举器和标量解码，保持读取顺序、类型及序列化方式。仅缓存类型与方法元数据。每次离开状态读取范围都还原原观察器和回收状态，控制器、战斗推进和 GC 策略不变。出现未支持的读取或原生异常则终止该次实验。扩展限本机 Windows x64 CPython 3.13 构建，其他平台未验证。

每 600 帧时每局 13 次观测、6744 个临时读取，另有 4805 个正常根句柄释放。每 30 帧时共 241 次观测、124914 个临时读取。正式与高频各自匹配 R46 同间隔的观测、输入和接受记录哈希。主轴逐帧核验另跑，30,984,915 个临时读取，与 R46 完全一致。该次核验含观测的推进用时 107.095 秒，R46 历史记录 239.945 秒，跨批单次诊断不用于正式速度比较。

| 场景和种子 | 更新帧 | EX | 核验点 | 终局伤害 | 原生与候选的搜索进度分 |
|---|---:|---:|---:|---:|---:|
| 盖布拉 371 | 7200 | 52 | 7201 | 32651415 | 1754.64 |
| 盖布拉 609 | 6245 | 39 | 210 | 8649368 | 465.12 |
| 盖布拉 932 | 7200 | 50 | 241 | 6682153 | 359.28 |
| 黑白 314159 | 3588 | 3 | 121 | 2534649 | 10812 |

与已固定哈希的原版日志比较。首行逐帧，后三行每 30 帧和末帧。记录的初始牌、费用、RNG、Buff、队列、Boss、输入、接受记录及解压后的观测字节一致。这里只验证记录字段与这些输入，未证明全部隐状态和其他 Boss 等价。终局另核对摘要、战斗与 Boss 字段，按 [raid-progress](search_objective.py) 复算。该值用于搜索，不能作为官方排行榜分数。主轴的 EndType 为 TimeOut，Winner 为 Group02，即使 IsPlayerWin 为真也不算通关。

## 下一轮定位

R45 六次热跑中 4615 个原生批次指令位置样本里，光环的 Update、ProcessHit、FindCollideTargets、ApplyAbility 四个函数自身合计 16 个，目标筛选六处合计 53 个，协程 Update 与 LateUpdate 两处合计 191 个。位置采样不包含下层调用时间。R48 的光环与筛选分别占 18.72% 和 17.16% 的分配采样，包含下层调用而且有重叠。[历史阶段计时](phase-report-r40.md) 中 FindTargets 含子调用约占该次战斗 13%。这三种统计不能换算。后续要量化 Update 多阶段共用的分配与调度开销，避免按分配量重写整段筛选或缓存最终命中列表。

## 复现和回退

在 tools/native-host 下按 [R45](UPDATE-R45.md) 设置 $local、$zig、$old、$common，使用空的输出目录和已有的 r40-eq 原版记录。Zig 0.15.2。构建时安装 Cython，运行扩展无需安装 Cython。

```powershell
$out="$local/r49-replay"
python -B -m pip install --target "$out/builddeps" --only-binary=:all: Cython==3.1.6
$env:PYTHONPATH="$out/builddeps"
python -B build-checkpoint49.py --out "$out/bin" --zig $zig
python -B benchmark-update-series.py @common --reader-r49 "$out/bin/checkpoint49.dll" --repeat 6 --output "$out/compare" --order reader49 both both reader49
python -B benchmark-update-series.py @common --reader-r49 "$out/bin/checkpoint49.dll" --repeat 6 --output "$out/confirm" --order both reader49 reader49 both
python -B benchmark-update-series.py @common --reader-r49 "$out/bin/checkpoint49.dll" --repeat 4 --checkpoint 30 --output "$out/frequent" --order both reader49 reader49 both
python -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --borrow-r46 --reader-r49 "$out/bin/checkpoint49.dll" --reader-sha256 ((Get-FileHash -LiteralPath "$out/bin/checkpoint49.dll").Hash)
python -B summarize-r49.py --results $out --write "$out/rebuilt.json"
```

回退只需在系列测试选择 both，直接调用时去掉 --experimental-borrow-r46 和 --experimental-reader-r49。构建输出独立保存，无需覆盖原 DLL。
