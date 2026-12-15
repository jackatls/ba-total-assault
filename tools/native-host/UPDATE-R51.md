# R51　按实时集合查询状态与阵营

2026-12-15，基于 0ed0383。开发分支新增两个可选配置，保留原版及 R40 both。Windows Server 2022，CPython 3.13.17，Zig 0.15.2，固定 480345 原生离线运行时。**未达单核 50 ms**。[可复算证据](evidence/r51-queries.json) 包括 112 次计时、原生对照、对象用例、随机出牌程序及按种子展开的完整轴。运行 `python -B summarize-r51.py` 复算。

## 固定轴实测

盖布拉 TM 1122107，种子 371，[52 次 EX](examples/geburah-torment-best-axis.json)，每局 7200 帧，每 600 帧观测。工作进程仅逻辑核 10，独立重建战斗，未加载 BA.exe 和 UnityPlayer。Begin 后推进、操作、状态观测、日志及赛后维护计入整局，加载与初始化在计时区间外。每进程 7 局，第一局冷跑，其余全保留，每行两种配置各 12 局热跑。另核有逐帧核验、诊断，主机负载可能变化。

| 配置 | 顺序 | R40 both 整局中位 ms | 候选整局中位 ms | 候选热跑范围 ms | 耗时减少 |
|---|---|---:|---:|---:|---:|
| query51 | 候选先 | 1357.555 | 1257.754 | 1248.502–1283.872 | 7.352% |
| query51 | 对照先 | 1390.427 | 1297.852 | 1272.684–1320.040 | 6.658% |
| joint51 | 候选先 | 1403.401 | 1271.489 | 1224.724–1302.626 | 9.399% |
| joint51 | 对照先 | 1356.597 | 1237.132 | 1221.756–1273.328 | 8.806% |

候选先按候选、对照、对照、候选启动进程，对照先顺序相反。各行 4 次冷跑按实际顺序列出，单位毫秒。

| 配置 | 顺序 | 第一次 | 第二次 | 第三次 | 第四次 |
|---|---|---:|---:|---:|---:|
| query51 | 候选先 | 1361.31 | 1501.14 | 1450.31 | 1350.81 |
| query51 | 对照先 | 1440.06 | 1384.36 | 1459.14 | 1515.47 |
| joint51 | 候选先 | 1393.28 | 1499.91 | 1482.91 | 1344.55 |
| joint51 | 对照先 | 1461.79 | 1333.76 | 1324.24 | 1429.69 |

query51 仅换原生状态查询辅助库。两轮含控制的计算中位数从 1282.87、1308.64 ms 降到 1183.33、1212.62 ms。joint51 还使用 [R49 编译读取](UPDATE-R49.md)。其含控制计算从 1319.63、1280.02 ms 降至 1227.21、1198.13 ms，观测与其他宿主开销从 61.22、60.21 ms 降至 22.86、21.54 ms，另有维护 19.07、17.40 ms。分项独立取中位数。两个候选分别与同批 R40 比，不能直接用跨批差值判断两者优劣。两批 joint51 中位数仍为目标的 25.43 和 24.74 倍。

## 查询的适用条件

[R50 采样](UPDATE-R50.md) 显示目标选择涉及多层重复查询。R51 将两处只读操作改为针对已核查的枚举集合类型直接取值。前提是单线程独立推进、可信且一致的托管集合。装载时核对引擎、元数据、相关方法及展开信息，验证两个枚举都是 32 位以及容器具体类型。若引擎版本或布局不匹配，拒绝启用。原始文件不变。

- 角色存活、能否被选中及其他状态查询进入原有 StatusProcessor 快速路径时，每次按当前顺序读取 HeroStatus 列表，不再经通用比较器逐级分发。列表未命中时继续既有持有者与过期检查。
- 阵营查询的两个 GroupTag 字典原本分别执行 ContainsKey 和索引读取。现在对各字典只查一次当前桶和碰撞链，仍按原方法计算两个掩码与目标的交集。自定义比较器、异常容量或链、初始化前及首次调用保留原查询。没有用实体编号、帧号或之前的目标预测这次结果。
- 状态与阵营两个查询均读当次调用的对象。没有持有跨帧的托管对象，也没有变动帧率、初始牌、攻击、技能、Buff、延迟或清理时机。

## 核验范围

独立影子版每次执行新实现后都执行原查询，返回原值。两局热跑每局对照 304544 次列表查询、154563 次阵营查询，均无差异，未把探针时间计入速度。该轴的快捷列表查询全部未命中。另用三套独立运行时进程构造真实托管集合，原版、影子版、正式候选逐项比较 208 个状态用例和 1700 个阵营用例，含命中、缺失、冲突、负键、改值、删除、重插和清空。独立 C 测试另做 100000 次随机容器检查和异常回退测试。

两个正式候选各与已固定哈希的未优化原生日志对照 4 条回放。检查输入、实际接受的出牌、解压后的观测序列、终局字段以及 [raid-progress](search_objective.py) 搜索评分。主轴逐帧核验，另三条每 30 帧和末帧核验。包括已记录的手牌、费用、RNG、Buff、队列和 Boss 状态。未观测的内部状态、其他场景和平台不作等价结论。

| 场景及种子 | 更新帧 | EX | 观测点 | 伤害 | 搜索进度分 |
|---|---:|---:|---:|---:|---:|
| 盖布拉 371 | 7200 | 52 | 7201 | 32651415 | 1754.64 |
| 盖布拉 609 | 6245 | 39 | 210 | 8649368 | 465.12 |
| 盖布拉 932 | 7200 | 50 | 241 | 6682153 | 359.28 |
| 黑白 314159 | 3588 | 3 | 121 | 2534649 | 10812 |

主轴为超时，搜索进度分不能代表官方排行榜成绩。额外在 search-native.py 的单工作进程入口用搜索种子 20261215 随机生成 4 条程序，分别在战斗种子 1709、20261215 下用 native 和 joint51 重跑。8 对均有效，合计 171 笔出牌，观测、程序事件、输入、展开轴、实际接受记录、最终状态和评分相符。仅运行 batch 路径，每 600 帧及末帧观测，局长不同，未拿搜索吞吐代替整局速度。没有进行 ALNS 大规模寻优。

## 在已有离线环境重新运行

在 tools/native-host 下使用 [R45](UPDATE-R45.md) 的 $local、$old、$common、$zig 和原生 r40-eq 记录。先按 [R49](UPDATE-R49.md) 构建 checkpoint49.dll，并按实际位置调整下列路径。$py 为 CPython 3.13 x64。最后两条搜索命令使用单工作进程，建议在单独的 PowerShell 会话运行，结束时恢复会话亲和性。

```powershell
$out="$local/r51-replay"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$cc=@('cc','-O3','-Wall','-Wextra','-Werror','-target','x86_64-windows-gnu','native-query-r51.c')
& $zig @cc -DBA_QUERY_TEST -o "$out/test51.exe"
if($LASTEXITCODE){throw 'test build'}
& "$out/test51.exe"
if($LASTEXITCODE){throw 'test run'}
& $zig @cc -shared -DBA_QUERY_SHADOW -o "$out/check51.dll"
if($LASTEXITCODE){throw 'shadow build'}
& $zig @cc -shared -o "$out/query51.dll"
if($LASTEXITCODE){throw 'timed build'}
Get-FileHash -LiteralPath "$out/query51.dll","$out/check51.dll"|ForEach-Object {$_.Hash}
& $py -B benchmark-update-series.py @common --query-r51 "$out/query51.dll" --repeat 7 --output "$out/compare" --order query51 both both query51
& $py -B benchmark-update-series.py @common --query-r51 "$out/query51.dll" --repeat 7 --output "$out/confirm" --order both query51 query51 both
& $py -B benchmark-update-series.py @common --query-r51 "$out/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --repeat 7 --output "$out/compare-joint" --order joint51 both both joint51
& $py -B benchmark-update-series.py @common --query-r51 "$out/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --repeat 7 --output "$out/confirm-joint" --order both joint51 joint51 both
& $py -B probe-query-r51.py --game "$local/all-raid-runtime-01" --out $out --baseline "$out/confirm"
& $py -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --query-r51 "$out/query51.dll" --query-sha256 ((Get-FileHash -LiteralPath "$out/query51.dll").Hash)
& $py -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq-joint" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --query-r51 "$out/query51.dll" --query-sha256 ((Get-FileHash -LiteralPath "$out/query51.dll").Hash) --borrow-r46 --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --reader-sha256 ((Get-FileHash -LiteralPath "$local/r49-main/bin/checkpoint49.dll").Hash)
$sargs=@('--game',"$local/all-raid-runtime-01",'--data',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--workers','1','--seeds','1709','20261215','--count','4','--checkpoint','600','--objective','raid-progress','--method','batch','--search-seed','20261215','--defer-native-gc')
$opts=@('--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--passive-r40',$old,'--query-r51',"$out/query51.dll",'--reader-r49',"$local/r49-main/bin/checkpoint49.dll")
$current = Get-Process -Id $PID
$prev=$current.ProcessorAffinity
try {
$current.ProcessorAffinity=[IntPtr]1024
& $py -B search-native.py @sargs --update-profile joint51 @opts --output "$out/search-joint"
if($LASTEXITCODE){throw "joint"}
& $py -B search-native.py @sargs --update-profile native --output "$out/search-native"
if($LASTEXITCODE){throw "native"}
} finally { $current.ProcessorAffinity=$prev }
& $py -B summarize-r51.py --results $out --write "$out/rebuilt.json"
```

回退时将搜索配置改为 both 并去掉 --query-r51 和 --reader-r49，保留 --helpers 和 --passive-r40。使用 native 可回到未优化的原生入口。不能在同一持久进程内更换运行时配置。

下一步候选为几个效果处理器共用的模板查询。R48 保留的 21088 个分配事件样本中有 1290 个经过角色的 HasLogicEffectTemplateId，包含谓词和闭包。需分别验证命中短路、过期、空列表和不同效果类型，不能把分配比例换算成耗时。
