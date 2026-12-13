# R43　离线仿真高频观测时复用枚举名称

2026-12-13，盖布拉 TM 1122107，种子 371，固定 52 EX，单核 10。仅用于授权的 480345 离线运行时和原场景数据。保持原生 Update、时序、观测频率和回合结束判定。计时基线与候选使用同一份当前源码，均在同一宿主上重跑。

每次读取当前装箱的整数值。仅对成功经过原路径、基础类型和字节数校验的枚举，在本局内按运行时类型和值复用原标签。未见过的值照常读取，未能确认的类型走原路径。启用需显式指定 `--experimental-enum-labels live`。仅比较时用 `shadow`，此时返回原值。不得用影子模式计时。R40 和 R42 的既有启动方式均保留。

## [原始结果摘要和哈希](evidence/r43-enums.json)

两批正反顺序，16 个独立进程，逐进程去掉首次冷启动，保留 40 个热跑。每个步长单独核对输入、接受顺序和观测状态哈希。下表给出每个配置的整局毫秒中位数，包含观测和 GC 维护。

| 观测步长 | 同批对照 | 各自热跑数 | 对照 | R43 | 变化 |
|---|---|---:|---:|---:|---:|
| 600 | R40 both | 12 | 1317.899 | 1358.403 | 慢 3.07% |
| 30 | R42 history | 8 | 2110.302 | 1914.894 | 快 9.26% |

每 30 帧观测时，第一批由 2241.331 降到 1917.519，反序由 2039.917 降到 1886.157。逐局扣除计算和 GC 的剩余开销中位数由 736.228 降到 596.199。两组的计算中位数也相差约 67 ms，期间另有模型实验或打包，不能把整个差值归给观测优化。普通搜索每 600 帧观测时，计算外开销由 51.816 降到 47.446，但两批整局都慢。继续用 R40，单核 50 ms 尚未达到。

影子模式两局各比较 8,801 次，均无差异。另用逻辑核 6 和常规 GC 逐帧比对，包含随机状态、Buff、支援、队列、Boss 状态。7,201 个状态一致，3,196,694 次名称复用、147 次首次读取、零类型回退。此次覆盖一个关卡和种子。其他关卡、版本与轴未复验。

## 复跑

采用 [R41](UPDATE-R41.md) 中的 `$t`、`$local`、`$common`，选择新目录 `$out`。定时与逐帧任务分开执行，使用独立 PowerShell 进程设置亲和性。

```powershell
python -B "$t/benchmark-update-series.py" @common --repeat 4 --output "$out/hot600" --order both enums enums both
python -B "$t/benchmark-update-series.py" @common --repeat 3 --checkpoint 30 --output "$out/hot30" --order enums history history enums
python -B "$t/benchmark-update-series.py" @common --repeat 4 --output "$out/confirm600" --order enums both both enums
python -B "$t/benchmark-update-series.py" @common --repeat 3 --checkpoint 30 --output "$out/confirm30" --order history enums enums history
$a=Get-Content -LiteralPath "$out/hot600/01-both.command.json" -Raw | ConvertFrom-Json
$a=$a[3..($a.Length-1)]
$a[[array]::IndexOf($a,'--repeat')+1]='2'
$a[[array]::IndexOf($a,'--checkpoint-frames')+1]='30'
$a[[array]::IndexOf($a,'--output')+1]="$out/diagnose"
(Get-Process -Id $PID).ProcessorAffinity=[intptr]1024
python -B "$t/run-battle.py" @a --experimental-history live --experimental-enum-labels shadow
$a[[array]::IndexOf($a,'--repeat')+1]='1'
$a[[array]::IndexOf($a,'--checkpoint-frames')+1]='1'
$a[[array]::IndexOf($a,'--output')+1]="$out/eq"
$a=@($a|Where-Object {$_ -ne '--defer-native-gc'})
(Get-Process -Id $PID).ProcessorAffinity=[intptr]64
python -B "$t/run-battle.py" @a --experimental-history live --experimental-enum-labels live --internals --buffs --support --queues --boss-state
python -B "$t/verify-update-suite.py" --pair "$local/r40-eq/full-02/371/native" "$out/eq" --frames 7200 --casts 52 --require-seeds 371 --require-full --require-indexed --output "$out/proof.json"
python -B "$t/enum-evidence-r43.py" "$out" "$out/rebuilt.json"
```
