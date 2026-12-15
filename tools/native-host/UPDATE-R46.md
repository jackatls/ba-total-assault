# R46　缩短临时观测对象的生命周期

2026-12-15。基于 5a33f16。固定 480345 离线引擎和 R40 both，本轮没有启用 R45。关卡 1122107，种子 371，固定 52 EX，7200 帧，单逻辑核 10。记录每进程首局和全部热跑，包括慢样本。[全部结果和逐局指纹](evidence/r46-checkpoints.json) 可用 `python -B summarize-r46.py` 复算。

## 实测

| 观测间隔 | 各组热跑 | R40 整局中位 ms | R46 整局中位 ms | R40 观测等 ms | R46 观测等 ms |
|---|---:|---:|---:|---:|---:|
| 600，候选先跑 | 10 | 1454.724 | 1335.298 | 62.741 | 45.890 |
| 600，反序 | 10 | 1347.981 | 1352.723 | 59.030 | 46.981 |
| 30，原版先跑 | 6 | 2300.976 | 2057.256 | 942.703 | 701.874 |

整局为 Begin 后推进、出牌、观测、日志、临时根释放和维护。观测等时间用逐局总时间扣除含控制的计算及赛后 GC，再取中位数。第一批含控制的计算中位数相差 101.422 ms，候选未改变推进实现。反序整局慢 0.352%，不能把第一批的 8.21% 全部归给候选。测试期间另核在跑逐帧校验。普通搜索不改默认值。

观测间隔 600 时，每局省去 6744 次临时句柄创建和释放，另有 4805 次按原逻辑释放。间隔 30 时省去 124914 次，剩余 5919 次。高频观测单批整局少 10.592%，还需反序验证。该批使用 R40 both 作对照，未经跨版本最优比较。

## 安全条件及验证

只在 `--experimental-borrow-r46` 下为一次状态读取建立独立的观察器视图。真实对象保持有效期间读取，原控制器、运行时和持久句柄不变。进入和退出时检查 GC 状态。无外层延迟的诊断在观测期间临时延迟回收，异常退出时同样还原。观测结果只包含已解码的普通值，严禁将本地对象指针带出读取。原生 GC 的具体时机和分配地址不作等价保证。

60 项单测通过。独立原版核验逐帧 7201 点、52 EX、伤害 32,651,415，另有 609、932 和黑白 314159 三组每 30 帧及末帧核验各 210、241 和 121 点。输入、接受记录、解压观测字节均匹配。覆盖日志字段，未验证未记录的内部状态。

## 复跑

在 tools/native-host 下沿用 [R45 的输入参数](UPDATE-R45.md)，使用空的 $out 目录。使用 R40 的 passive2.dll。取消实验仅需选择 both。

```powershell
python -B benchmark-update-series.py @common --repeat 6 --output "$out/compare" --order borrow46 both both borrow46
python -B benchmark-update-series.py @common --repeat 6 --output "$out/confirm" --order both borrow46 borrow46 both
python -B benchmark-update-series.py @common --repeat 4 --checkpoint 30 --output "$out/frequent" --order both borrow46 borrow46 both
python -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --borrow-r46
python -B summarize-r46.py --results $out --write "$out/rebuilt.json"
```
