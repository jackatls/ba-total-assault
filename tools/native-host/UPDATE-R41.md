# R41 运动被动的跨角色计算与原生复测

2026-12-13，在 optimization/native-update-r38 的 adfbf91 上继续。盖布拉 TM 固定轴，种子 371，单进程亲和性为逻辑核 10，每场完整推进 7200 帧、接受 52 次 EX。离线 worker 未加载 BlueArchive.exe 或 UnityPlayer，仍需要已授权的 480345 运行时与数据。客户端在另一项任务中保留，未给 worker 提供战斗状态。

**结论是保留 R40。** R41 增加 344,066 次快速路径命中，实际总耗时没有稳定下降。两次对照的 8 个相邻进程对中有 4 对更快。按第二批中位数，距 50 ms 单核目标仍约 26 倍。本轮不更换默认或搜索配置。

| 批次 | 配置 | 热跑数 | 含观测和维护的中位数 ms | 范围 ms | 含控制计算中位数 ms |
|---|---|---:|---:|---:|---:|
| 复现 | host | 6 | 1337.257 | 1276.172–1566.699 | 1266.756 |
| 复现 | R40 both | 6 | 1271.112 | 1198.564–1323.362 | 1206.432 |
| 交错 | R40 both | 16 | 1395.208 | 1250.189–1537.410 | 1301.991 |
| 交错 | R41 | 16 | 1341.448 | 1250.145–1666.000 | 1270.933 |
| 反序复测 | R40 both | 20 | 1299.626 | 1225.724–1654.744 | 1228.798 |
| 反序复测 | R41 | 20 | 1327.147 | 1188.895–1500.633 | 1248.584 |

全部 20 次冷跑和 84 次热跑保留在[原始计时摘要](evidence/r41-series.json)。每进程第一局冷跑，热跑仍从头建立战斗。统计沿用 R40，计时从 Begin 后开始，含控制、输入、13 个观测点、压缩日志、根释放和局后 GC，排除初始化和加载。两个正式批次分别少用 3.85% 和多用 2.12%。首批部分时段同时进行 GPU 训练，复测时训练已结束，另一逻辑核仍在做逐帧对照。没有把多进程吞吐换算为单局提速。两批的组间差值都小于同组波动。

## 正确性范围

- [原生对照](evidence/r41-equivalence.json)使用既有 R40 原版日志，重新核对原版、输入、关卡、辅助库指纹与新结果。371 全部 7201 个观测点一致。盖布拉 609 共 6245 帧、39 次 EX，210 点一致。932 共 7200 帧、50 次 EX，241 点一致。黑白 HC 314159 共 3588 帧、3 次 EX，121 点一致。后三组步长 30。相同观察不能证明未观测的隐藏状态或所有 Boss 等价。
- [逐次对照](PASSIVE-R41.md)中 917,368 次处理器调用全部执行原版。862,466 次可预测项的实例字段差异为零。回调前没有修改原始对象。三种编译配置均跑过边界组合。影子库不计入热跑。
- 固定轴计时每 600 帧核对一次状态，另核对输入和接受明细。三项摘要和 R40 历史记录相同。控制采样不作为逐帧等价证明。

## 复跑

从仓库根目录运行。保留原工作区，计时输出使用全新目录。沿用 R40 原生基线前先核验索引。重编环境可能导致 DLL 内容哈希变化，原始记录以本次文件摘要为准。

```powershell
$t='tools/native-host'
$local=Join-Path (Split-Path -Parent (Get-Location).Path) 'ba-total-assault/.local'
$out="$local/r41-replay"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$zig="$local/native-build-tools/ziglang/zig.exe"
$old="$out/passive2.dll"
$new="$out/passive41.dll"
& $zig cc -O3 -Wall -Wextra -Werror -shared -target x86_64-windows-gnu "$t/native-passive-r40.c" -o $old
& $zig cc -O3 -Wall -Wextra -Werror -shared -target x86_64-windows-gnu "$t/native-passive-r41.c" -o $new
$common=@('--game',"$local/all-raid-runtime-01",'--data-dir',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--cpu','10','--casts','52','--passive-r40',$old,'--passive-r41',$new)
python -B "$t/benchmark-update-series.py" @common --repeat 4 --output "$out/baseline" --order both host host both
python -B "$t/benchmark-update-series.py" @common --repeat 5 --output "$out/compare" --order both r41 r41 both r41 both both r41
python -B "$t/benchmark-update-series.py" @common --repeat 6 --output "$out/confirm" --order r41 both both r41 both r41 r41 both
python -B "$t/summarize-r41.py" --results $out --r40 $old --r41 $new --evidence "$out/rebuilt.json"
python -B "$t/replay-equivalence-r41.py" --local-root $local --cpu 6 --output "$out/eq" --passive $new --expected-sha256 ((Get-FileHash -LiteralPath $new -Algorithm SHA256).Hash.ToLowerInvariant())
```

没有本地游戏文件也可运行 `python -B tools/native-host/summarize-r41.py` 和 `python -B -m unittest discover -s tools/native-host -p "test_*.py"` 检查已提交证据。
