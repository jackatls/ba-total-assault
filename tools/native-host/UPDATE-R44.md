# R44　实体遍历时直接检查被动调度

2026-12-15，基于 `optimization/native-update-r38` 的 36a7f83。[当前目标](SIMULATOR-GOAL.md) 是盖布拉 TM 单核单局 7200 帧热跑 50 毫秒以内。**保留 R40 both，R44 暂不接入搜索。** [全部分组结果、证据和指纹](evidence/r44-live.json) 可离线复算。

## 计时

Windows Server 2022，原生 480345 离线运行时，Python 3.13.17，关卡 1122107，固定种子 371 和 [52 EX 轴](examples/geburah-torment-best-axis.json)。工作进程亲和性 1024，单逻辑核 10。未加载 BlueArchive.exe 或 UnityPlayer。每个进程重新开始多局战斗，第一局冷跑。计时覆盖 Begin 后的全部更新、出牌、每 600 帧观测、日志和局末维护。保留 12 次冷跑及全部 44 次热跑。计时组 13 点的解压日志、输入和接受技能记录的 SHA-256 分别一致。

| 同批整局中位数，毫秒 | 各组热跑 | R40 both | 对照或候选 | 候选相对 R40 |
|---|---:|---:|---:|---:|
| 复现，与 host 比 | 6 | 1373.378 | 1456.929 | — |
| stream44 / both / both / stream44 | 8 | 1331.666 | 1358.110 | 慢 1.99% |
| both / stream44 / stream44 / both | 8 | 1363.512 | 1382.775 | 慢 1.41% |

单独看含控制的计算，第一批 1254.307 对 1281.199，第二批 1287.201 对 1300.434 毫秒。跨批波动不可忽略。没有测到足以支持更新默认路径的提速。

## 实验与限制

R38 同时使用树结构计划和调度快速路径。R44 单独检查后者。保留 R40 现场树遍历、顺序、回调、版本校验和被动处理器，每次重读当下的触发列表。仅对已识别的调度器，确认本帧不会触发并且计数递增后仍在有效期内，直接递增计数。首次更新、触发帧、到期、越界和不清楚的状态交回原版。没有跨帧、跨实体或跨局缓存战斗结果。测试用本地结构检查这些边界，实际耗时和对照都使用原生战斗。

固定原版日志重新核验。371 种子逐帧 7201 个观测点完全一致，伤害 32,651,415。609 种子 6245 帧 39 EX、210 点，932 种子 7200 帧 50 EX、241 点，黑白 314159 种子 3588 帧 3 EX、121 点。后三条每 30 帧采样。输入、接受出牌、解压观测字节一致。覆盖手牌、费用、随机状态、队列、Buff、支援、Boss 等已记录字段，不能外推到未观测状态。

独立诊断在逻辑核 8 各跑四局。每局九个实体阶段各 7200 次，复核采样结果和计时组相同。按每局阶段 TSC 与 Update TSC 比值再取三次热跑中位数，原路径占 34.202%，候选占 34.064%。最大的是索引 3，分别为 12.394% 和 12.339%。探针包括调用和调度开销，不能折算成正式毫秒数据。**下一步应量化实体阶段以外的约三分之二**，同时评估剩余原生被动、效果处理、协程和控制开销。即使在算术上完全消除本次覆盖的阶段，距离 50 毫秒仍很远。

## 复跑

已提交的证据只需执行 `python -B tools/native-host/summarize-r44.py`。原机重跑使用本仓库根目录、已授权的旧运行时、R40 的原版日志、固定的 passive2.dll 和 Zig。使用全新输出目录。原版对照索引来自 [R40](evidence/r40-equivalence.json)。探针脚本在自己的输出目录复制驱动，只对诊断副本增加计数读取。

```powershell
$t='tools/native-host'
$local=Join-Path (Split-Path -Parent (Get-Location).Path) 'ba-total-assault/.local'
$out="$local/r44-replay"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$zig="$local/native-build-tools/ziglang/zig.exe"
$old="$local/r41-main/passive2.dll"
$new="$out/stream44.dll"
& $zig cc -O3 -Wall -Wextra -Werror -shared -target x86_64-windows-gnu "$t/native-entity-r44.c" -o $new
& $zig cc -O3 -Wall -Wextra -Werror -DTEST_LIVE_R44 "$t/test-native-entity-batch.c" -o "$out/test-live.exe"
& "$out/test-live.exe"
$common=@('--game',"$local/all-raid-runtime-01",'--data-dir',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--cpu','10','--casts','52','--passive-r40',$old)
python -B "$t/benchmark-update-series.py" @common --repeat 4 --output "$out/baseline" --order both host host both
python -B "$t/benchmark-update-series.py" @common --entity-r44 $new --repeat 5 --output "$out/compare" --order stream44 both both stream44
python -B "$t/replay-equivalence-r41.py" --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --entity-r44 $new --entity-sha256 ((Get-FileHash -LiteralPath $new).Hash)
python -B "$t/profile-entity-r44.py" --zig $zig --results $out
python -B "$t/benchmark-update-series.py" @common --entity-r44 $new --repeat 5 --output "$out/confirm" --order both stream44 stream44 both
python -B "$t/summarize-r44.py" --results $out --write "$out/rebuilt.json"
```

回退只需继续选择 `both` 并保留原辅助库。未更换发布文件。
