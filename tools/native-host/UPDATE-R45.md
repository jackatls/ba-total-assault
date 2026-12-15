# R45　跨阶段检查重复的内存页标记

2026-12-15，基于 4010584。目标仍是单核、盖布拉 TM 7200 帧完整热跑 50 ms 以内。**继续保留 R40 both，实验结果不足以替换默认路径。** [完整计时、采样摘要和回归指纹](evidence/r45-dirty.json) 可用 `python -B summarize-r45.py` 离线复算。

## 整局

Windows Server 2022，Python 3.13.17，固定 480345 运行时，关卡 1122107、种子 371、[原始 52 次 EX](examples/geburah-torment-best-axis.json)。独立进程单逻辑核 10，进程首局单列。完整时间包含 Begin 后的推进、操作、每 600 帧观测、记录、释放根和赛后 GC。所有 12 次冷跑与 52 次热跑均保留。13 点日志、操作字节及接受序列的哈希一致。

| 顺序 | 每组热跑数 | R40 both 整局中位 ms | 对照或候选 ms | 候选降幅 |
|---|---:|---:|---:|---:|
| both / host / host / both | 6 | 1360.608 | 1476.056 | — |
| dirty45 / both / both / dirty45 | 10 | 1397.724 | 1383.888 | 0.990% |
| both / dirty45 / dirty45 / both | 10 | 1402.590 | 1389.193 | 0.955% |

含控制的计算中位数分别从 1315.761 和 1317.220 ms 降至 1306.764 和 1310.599 ms。第二批回收维护中位数为 26.055 对 18.054 ms。各项独立取中位数。两组范围重叠，另核同期执行逐帧核验，不能把全部变化归于标记合并。即使去掉全部计算，宿主工作（不含维护）本轮仍约 60 ms。整局目标约需 28 倍提速。

## 定位与实施

独立诊断进程在核 8 上采样自身调用线程的指令位置。只在计时之外做此操作，不读其他进程。六次热跑在原生批次范围内共 4615 个样本，其中 GameAssembly 4040，协程 Update 和 LateUpdate 入口所属函数各 60、131。362 个在 GC 脏页标记的原子循环附近，占 7.844%。有展开表的函数按入口归组，其余位置按 64 字节分桶，后者可能包含相邻代码。采样含暂停、调度偏差与探针成本，不能直接换算为耗时或承诺降幅。另有 424 个批次外样本，覆盖 Python 控制、观测和日志，不含赛后回收。

R45 在指定离线运行时校验镜像、元数据、标记函数和进程后启用。保留开关、原生页映射、当前位图、首次标记和冲突重试。在当前线程持有的延迟回收区间内，若重新读取的位已经置位，省略相同的原子写回。其他线程与区间外使用原先的比较交换逻辑。每个批次退出时撤销资格。正常 GC 的逐帧诊断仅在单次推进期间延迟回收，随后恢复，和无优化时的细粒度 GC 时机有差异。全局内存序、未观测状态及其他版本没有普遍等价证明。只在实验入口使用，不修改游戏安装文件。

## 验证

C 测试共 150 万对标记，覆盖重复、页号碰撞、清空、未开启和开启。单元测试 56 项通过。实际回放核对 R40 归档的无优化原生日志。371 逐帧 7201 点、52 EX、总伤害 32,651,415。609 共 6245 帧、39 EX、210 点，932 共 7200 帧、50 EX、241 点，黑白 314159 共 3588 帧、3 EX、121 点。后三条每 30 帧及末帧取样。观测字节、输入、接受记录全部相同，包含已记录的 RNG、手牌、费用、队列、支援、Buff 和 Boss 状态。伤害为日志字段，未另行计算排行榜分数。

## 在 tools/native-host 复跑

本机原始输入与 R44 相同，须使用空输出目录。构建后确认两个编译命令和测试成功。回退使用 `both`，无需更新发布包。

```powershell
$local='C:/bawork/ba-total-assault/.local'
$out="$local/r45-replay"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$zig="$local/native-build-tools/ziglang/zig.exe"
$old="$local/r41-main/passive2.dll"
& $zig cc -O3 -Wall -Wextra -Werror -target x86_64-windows-gnu -shared native-dirty-r45.c -o "$out/dirty45.dll"
& $zig cc -O3 -Wall -Wextra -Werror -target x86_64-windows-gnu -DBA_TEST_DIRTY native-dirty-r45.c -o "$out/dirty-test.exe"
& "$out/dirty-test.exe"
$common=@('--game',"$local/all-raid-runtime-01",'--data-dir',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--cpu','10','--casts','52','--passive-r40',$old)
python -B benchmark-update-series.py @common --repeat 4 --output "$out/baseline" --order both host host both
python -B sample-cpu-r45.py --zig $zig --baseline "$out/baseline" --out "$out/sample"
python -B benchmark-update-series.py @common --dirty-r45 "$out/dirty45.dll" --repeat 6 --output "$out/compare" --order dirty45 both both dirty45
python -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --dirty-r45 "$out/dirty45.dll" --dirty-sha256 ((Get-FileHash -LiteralPath "$out/dirty45.dll").Hash)
python -B benchmark-update-series.py @common --dirty-r45 "$out/dirty45.dll" --repeat 6 --output "$out/confirm" --order both dirty45 dirty45 both
python -B summarize-r45.py --results $out --write "$out/rebuilt.json"
```
