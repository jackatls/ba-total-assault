# R48　合并观测和内容哈希，并定位原生更新分配

2026-12-15。基于 b81e763。Windows Server 2022，Python 3.13.17，原生离线 480345。**保留 R40 both。** [可复算数据](evidence/r48-combined.json) 与 [R47 诊断基线](evidence/r47-hash.json) 一起使用，运行 `python -B summarize-r48.py`。

## 整局对照

R46 临时观测对象和 R47 纯函数哈希复用一起开启。逻辑核 10，1122107，371，固定 52 EX 轴，7200 帧，每 600 帧观测。每个进程新建八局，首局在证据内标为冷跑，全部样本保留。每批每个配置 14 局热跑。总耗时从 Begin 后到完整推进、读状态、记录及赛后维护结束。

| 进程顺序 | R40 中位 ms | R48 中位 ms | R48 变化 |
|---|---:|---:|---:|
| 组合 / 对照 / 对照 / 组合 | 1369.607 | 1345.750 | 快 1.742% |
| 对照 / 组合 / 组合 / 对照 | 1349.842 | 1352.240 | 慢 0.178% |

R48 的观测等开销从 60.382、58.892 ms 降至 47.692、47.620 ms，赛后维护另为 20.381、19.625 ms。含控制的计算从 1291.142、1275.770 ms 变为 1276.307、1283.305 ms。各列独立取中位数。原先同进程四路交替的收益未稳定复现。其他逻辑核在部分时段有逐帧验证或诊断。单局仍需约 27 倍提速。未使用快照复用、删帧或多实例吞吐换算。

四条与未优化原生日志的对照均通过。主轴 371 的 7201 个逐帧观测点与 52 次出牌记录一致，伤害 32,651,415。盖布拉 609、932 和黑白 314159 各 210、241、121 个观测点，每 30 帧及末帧核对。核验输入、出牌、已记录的手牌、费用、RNG、队列、支援、Buff 和 Boss 等字段。未对未观测的内部状态及其他 Boss 作等价结论。

## 分配来自哪里

抽样只在 R40 both 诊断进程执行，逻辑核 8，每次 replay 重新初始化诊断伪随机数，独立于游戏 RNG。每次收到托管分配回调时以约 1/256 的概率取当前线程调用栈，最多 48 层，按模块内的函数入口归组。两局热跑共抽样 21,088 次。原生推进的分配次数、对象大小合计及解压观测与 R47 基线核对。原路径识别覆盖率以是否回溯到 Battle.Update 计为 99.99%。这是分配事件的分布，不能当成墙钟时间或分配字节占比。

| 最外层已知阶段 | 分配样本占比 |
|---|---:|
| 实体更新 | 59.90% |
| 被动 | 14.75% |
| 效果 | 12.68% |
| 角色 | 5.29% |
| 其他含未识别 | 4.28% |
| 协程 | 2.74% |
| 摘要和事件 | 0.36% |

另外按栈上是否出现某方法做包含式计数。光环更新 18.72%，目标搜索 17.16%，目标投射物更新 14.13%，表达式求值 10.75%。同一事件可在多项中出现，禁止相加。下阶段应以原生结果为对照，量出光环与筛选循环的主要临时对象、分支和回调次数。优先消除重复构造。保留当前帧的目标、位置、死亡和施法状态，不复用目标搜索的最终选择。

## 复跑

从 tools/native-host 执行，沿用 [R45 参数](UPDATE-R45.md) 和 [R47 编译的辅助库](UPDATE-R47.md)。使用空目录并复核当前二进制摘要。复算归档证据无需运行时。取消实验选择 both，无需更换任何安装文件。

```powershell
$out="$local/r48-main"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
python -B benchmark-update-series.py @common --hash-r47 "$local/r47-main/hash47.dll" --repeat 8 --output "$out/compare" --order combined48 both both combined48
python -B benchmark-update-series.py @common --hash-r47 "$local/r47-main/hash47.dll" --repeat 8 --output "$out/confirm" --order both combined48 combined48 both
python -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --hash-r47 "$local/r47-main/hash47.dll" --hash-sha256 ((Get-FileHash -LiteralPath "$local/r47-main/hash47.dll").Hash) --borrow-r46
python -B profile-allocation-r47.py --paths --zig $zig --baseline "$out/compare" --arm both --out "$out/paths"
python -B summarize-r48.py --results $out --write "$out/rebuilt.json"
```
