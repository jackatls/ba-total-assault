# R42 实时读取原生出牌历史

固定使用 R40 both 的计算路径。R41 的运动被动优化未混入。第一次遇到某条历史的运行时类型时，照旧读取并校验实例字段、偏移、类型、字节数、边界和顺序。只为符合要求的原始数值字段建立读法。下一次通过仍被运行时持有的对象读取当前值，不复用历史内容。遇到未知类型、静态字段、重叠、异常宽度或第一条结果不一致就回到装箱读取。技能扣费、接受、出牌控制、游戏 Update、观测步长和 GC 均未改变。仅在显式启用时使用。

## 单核实测

盖布拉 TM 371 固定 52 EX 轴，7200 帧，逻辑核 10。以整局开始后总时间加 GC 维护为准，沿用 [R41](UPDATE-R41.md) 的独立 worker 和冷跑排除方式。比较每种观测步长的同批结果。[逐局证据](evidence/r42-history.json) 包含 8 个进程、8 次冷跑、24 次热跑，诊断和逐帧等价另列。

| 观测步长 | 读取方式 | 热跑数 | 整局中位数 ms | 计算外、不含 GC 的中位数 ms | 释放的临时根中位数 |
|---|---|---:|---:|---:|---:|
| 600 | R40 | 8 | 1290.034 | 52.71 | 11549 |
| 600 | live | 8 | 1304.855 | 48.78 | 10089 |
| 30 | R40 | 4 | 2310.231 | 883.08 | 130833 |
| 30 | live | 4 | 2036.277 | 719.28 | 107653 |

- 每 600 帧观测的常用配置下，计算外时间下降 3.93 ms，整局慢了 1.15%。保留 R40。
- 每 30 帧观测时，计算外时间下降 163.8 ms，整局快了 11.86%。该批含控制的计算时间本身也有约 104 ms 差异，期间另一逻辑核开始逐帧复核。不能把整局差值全部归因于读取改动。
- 在额外两局步长 30 的 shadow 诊断中，每局 5795 次直接读取都与装箱字段一致，未回退。热跑中分别用了 101.34 ms 和 14.61 ms。计时仅覆盖历史条目的字段解码，无枚举、根释放与 GC。影子路径只采用原版结果。
- 完整对照另用普通 GC、逻辑核 6、逐帧记录。与原版 7201 个状态、输入和接受顺序全部一致，171,684 次直接读取，无回退。包含完整观测的逐帧核验一局耗时 236.83 秒，未纳入热跑。只覆盖本轮场景和已观测字段。高频对照可以选用 live，常规搜索没有默认切换。

## 复跑

在有授权离线运行时和 R40 原始对照的 Windows 机器，从 R41 命令建立相同的 `$t`、`$local`、`$common`、`$out`、`$old`。文件夹必须是新目录。使用独立的 PowerShell 进程复跑，避免改变已有终端的亲和性。下面复用计时组生成的参数重建影子和全帧任务。

```powershell
python -B "$t/benchmark-update-series.py" @common --repeat 5 --output "$out/history600" --order both history history both
python -B "$t/benchmark-update-series.py" @common --repeat 3 --checkpoint 30 --output "$out/history30" --order history both both history
$argv42=Get-Content -LiteralPath "$out/history600/01-both.command.json" -Raw | ConvertFrom-Json
$argv42=$argv42[3..($argv42.Length-1)]
$argv42[[array]::IndexOf($argv42,'--repeat')+1]='2'
$argv42[[array]::IndexOf($argv42,'--checkpoint-frames')+1]='30'
$argv42[[array]::IndexOf($argv42,'--output')+1]="$out/diagnose42"
(Get-Process -Id $PID).ProcessorAffinity=[intptr]1024
python -B "$t/run-battle.py" @argv42 --experimental-history shadow
$argv42[[array]::IndexOf($argv42,'--repeat')+1]='1'
$argv42[[array]::IndexOf($argv42,'--checkpoint-frames')+1]='1'
$argv42[[array]::IndexOf($argv42,'--output')+1]="$out/eq42"
$argv42=@($argv42 | Where-Object {$_ -ne '--defer-native-gc'})
# 仅在子 PowerShell 进程内设置亲和性。退出后自动恢复。
(Get-Process -Id $PID).ProcessorAffinity=[intptr]64
python -B "$t/run-battle.py" @argv42 --experimental-history live --internals --buffs --support --queues --boss-state
python -B "$t/verify-update-suite.py" --pair "$local/r40-eq/full-02/371/native" "$out/eq42" --frames 7200 --casts 52 --require-seeds 371 --require-full --require-indexed --output "$out/proof42.json"
python -B "$t/history-evidence-r42.py" --results $out --evidence "$out/rebuilt.json"
```

原始日志复核以本次 R40 DLL 哈希为准。新编译的库可能改变摘要，需要重新记录其来源。同库对照请用相同的辅助库目录。仅检验已提交数据时运行 `python -B tools/native-host/history-evidence-r42.py`。
