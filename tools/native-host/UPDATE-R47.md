# R47　原生运行时分配统计与内容哈希

2026-12-15，基于 bb6a808。沿用 480345、Windows Server 2022、Python 3.13.17、盖布拉 TM 1122107、种子 371、固定 52 EX、7200 帧。**暂不替换 R40 both。** [实测、诊断、四条回放和哈希](evidence/r47-hash.json) 可用 `python -B summarize-r47.py` 复算。

## 用原生分配回调核对开销

独立诊断在逻辑核 8。通过运行时的 profiler 接口只统计当前线程在 native batch 内收到的托管分配事件。按实际类型汇总次数和 object_get_size 返回的大小。不会保留对象本身。每组一冷两热，同组热跑的全量类型表指纹相同。R40 诊断复用 R46 的对照命令，R47 使用本轮命令；复跑脚本从本轮的同配置对照读取。配套探针与计时进程分离。

| 每局热跑 | R40 both | R47 | 差额 |
|---|---:|---:|---:|
| 回调记录的对象总数 | 2,714,685 | 2,524,229 | 190,456 |
| 对象大小合计，字节 | 180,550,086 | 167,996,960 | 12,553,126 |
| Byte 数组个数 | 195,273 | 52,431 | 142,842 |
| XXHash64 对象个数 | 47,808 | 194 | 47,614 |

这些大小未包含对齐与分配器元数据，也不等于进程峰值。其余分配仍多，不能从对象数直接推断耗时。两个先后顺序的计时批中，采样私有内存中位数约从 511 MB 降至 494 MB。

## 实现与验证

仅在已核验的独立运行时上启用。两个纯函数分别把字符串或字节数组转为固定初始状态的 64 位哈希。每局清空容量 512 的表，用输入种类、长度和不超过 256 字节的完整内容比对。表地址冲突时只有全部字节一致才能复用。未命中先调用原生函数，处理正常返回后保存值，字节数组另检查内容未变。表中不存托管指针或战斗状态。其他线程、空值、超长输入均交给原生逻辑。适用前提是独立单线程推进、稳定的运行时编码和同次调用内无并发写入。

- 真实轴两局影子检查，每局 47,614 次字符串命中均重新执行原生函数，无不同。每局 194 次未命中及 6 次旁路。实际战斗没有走字节数组重载；独立调用测试另核对 12 种字符串、15 种缓冲区和 40 次原地变更，包括边界、空值及非 ASCII。未改变取帧、输入或随机数。
- 原生对照覆盖 371 的 7,201 个逐帧观测及 609、932、黑白 314159 的 210、241、121 个采样点。记录的手牌、RNG、费用、队列、Buff、支援、Boss、输入和接受记录均相符。371 为 52 次 EX 和伤害 32,651,415。覆盖限于记录字段。
- 补充发现 Zig 的优化编译会定义 NDEBUG。R45 最初的独立 C 自测未强制开启断言，因此不能仅凭那次退出码认定比较执行。已将 R45、R47 的测试编译分支都改为强制开启断言并重跑通过。R45 的生产库、实战日志和逐帧对照不受这个测试编译问题影响。

## 整局计时与交替实验

固定逻辑核 10，每 600 帧观测。整局包括 Begin 后控制、所有原生帧、快照、观测、记录及维护。每进程首局单列，两个正式批共 8 次冷跑和 40 次热跑，保留慢样本。

| 每组 10 次热跑 | R40 中位 ms | R47 中位 ms | 候选相对变化 |
|---|---:|---:|---:|
| R47 先 | 1330.522 | 1381.186 | 慢 3.808% |
| R40 先 | 1343.153 | 1339.045 | 快 0.306% |

为减少进程间机器状态变化，另用一个进程跑一冷、32 热。A 为原函数转发，B 开 R46，C 开 R47，D 两项都开。按 ABDC、BCAD、CDBA、DACB 顺序及其反序运行，每局从头新建战斗。所有组均保留哈希分派入口，A 与正式 R40 不同，不能拼到正式数据。A、B、C、D 整局中位数为 1458.782、1466.514、1440.433、1398.259 ms。八组四局的配对里 D 均比 A 快，配对差值中位 58.945 ms。组合仍需独立进程反序和单独的逐帧回归。

## 复跑

在 tools/native-host 中沿用 [R45](UPDATE-R45.md) 的 $local、$zig、$old 和 $common。使用新的输出目录。检查编译、测试和每步返回值。回退使用 both。

```powershell
$out="$local/r47-main"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
& $zig cc -O3 -Wall -Wextra -Werror -target x86_64-windows-gnu -shared native-hash-r47.c -o "$out/hash47.dll"
& $zig cc -O3 -Wall -Wextra -Werror -target x86_64-windows-gnu -DTEST_R47 native-hash-r47.c -o "$out/hash-test.exe"
& "$out/hash-test.exe"
python -B check-hash-r47.py --game "$local/all-raid-runtime-01" --hash-r47 "$out/hash47.dll" --output "$out/overloads.json"
python -B benchmark-update-series.py @common --hash-r47 "$out/hash47.dll" --repeat 6 --output "$out/compare" --order hash47 both both hash47
python -B benchmark-update-series.py @common --hash-r47 "$out/hash47.dll" --repeat 6 --output "$out/confirm" --order both hash47 hash47 both
python -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --hash-r47 "$out/hash47.dll" --hash-sha256 ((Get-FileHash -LiteralPath "$out/hash47.dll").Hash)
python -B shadow-r47.py --root $out
python -B crossover-r47.py --root $out
python -B profile-allocation-r47.py --zig $zig --baseline "$out/compare" --arm both --out "$local/r47-alloc"
python -B profile-allocation-r47.py --zig $zig --baseline "$out/compare" --arm hash47 --out "$out/memo-alloc"
python -B summarize-r47.py --results $out --write "$out/rebuilt.json"
```
