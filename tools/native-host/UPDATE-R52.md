# R52　四类效果模板查询的整局对照

2026-12-15，基于 60b82b9。**保留 joint51，templates52 仅供实验。** 与 joint51 直接对照的四批独立进程热跑中位数均未改善。合并同口径的 48 对热跑，各自中位数 1231.844 和 1263.739 ms。joint51 到单核每局 50 ms 仍差约 24.6 倍。[完整记录](evidence/r52-templates.json) 可用 `python -B summarize-r52.py` 复算。每组相同字段保存在 constants，逐局耗时、报告哈希与冷暖标记保存在 rows。

## 实测

Windows Server 2022，CPython 3.13.17 x64，Zig 0.15.2，独立运行时 480345。未加载游戏 EXE 或 UnityPlayer。盖布拉 TM 1122107，种子 371，固定 52 EX。逻辑核 10，原生推进 7200 帧，按原顺序完成 Update 和 PopSnapshot。每 600 帧及起点记录状态，共 13 点。沿用 R40 的整局计时，包含推进、观测、输入、日志和结尾维护，启动和装载另计。冷跑指每个新工作进程的首局。每行四进程，各冷跑 1 局、热跑 6 局，每版 12 局热跑，共 24 局冷跑、144 局热跑。完整保留全部样本。

下表 A 为本行对照，B 为 templates52。单位 ms。耗时减少按两组热跑中位数计算，负数代表变慢。

| 批次 | A | 顺序 | 冷跑，按进程顺序 | A 热跑 | B 热跑 | 耗时减少 |
|---|---|---|---|---:|---:|---:|
| compare | R40 both | BAAB | 1314.802 / 1475.829 / 1478.074 / 1340.637 | 1398.016 | 1226.540 | 12.266% |
| confirm | R40 both | ABBA | 1492.934 / 1379.501 / 1345.614 / 1495.337 | 1409.011 | 1252.942 | 11.076% |
| isolate | R51 joint51 | ABBA | 1317.691 / 1376.244 / 1379.363 / 1316.394 | 1232.404 | 1276.469 | −3.576% |
| reverse | R51 joint51 | BAAB | 1382.995 / 1373.838 / 1304.490 / 1375.273 | 1249.671 | 1268.166 | −1.480% |
| isolate2 | R51 joint51 | ABBA | 1324.774 / 1358.656 / 1401.675 / 1376.676 | 1256.962 | 1259.076 | −0.168% |
| reverse2 | R51 joint51 | BAAB | 1373.548 / 1312.872 / 1372.541 / 1306.967 | 1219.500 | 1245.299 | −2.116% |

前几批测量期间其他核有诊断和回放。追加的 isolate2、reverse2 期间未同时安排其他仿真。R40 对照包含 R49 观测和 R51 查询的累计收益。判断本次模板改动只用后四批。独立进程间波动大，不能把微小差距当成可靠的绝对代价。

| 后四批的热跑 | 原生计算中位数 | 观测等其余耗时中位数 | 赛后 GC 中位数 | 整局范围 |
|---|---:|---:|---:|---:|
| joint51 | 1192.744 | 21.766 | 17.704 | 1213.389–1320.315 |
| templates52 | 1218.572 | 23.812 | 21.302 | 1205.553–1357.979 |

各列分别取中位数，不能直接相加。即使完全消除原生计算之外的耗时，距离 50 ms 仍远。下一步优先测量 joint51 下多个阶段共用的候选筛选、光环与实体遍历。禁止用已知输入复用最终选中目标。

## 同进程诊断与分配

为区分进程差异，另编译可切换的诊断库。每局重新创建战斗，A 经同一分派入口调用原查询，B 走直接扫描。先跑一局 A 冷跑 1410.598 ms，之后 ABBA、BAAB 连续六轮。两边各 24 局热跑，中位数 1305.678 和 1282.094 ms。12 个四局块中 B 均值全部较低，差 21.667–41.555 ms。该实验两边都带额外分派，A 的回调路径与独立 joint51 有区别，两边还共享进程内的分配与 GC 历史。因此独立进程的实测仍决定是否采用。分派库和双算库均被正式计时和搜索入口拒绝。

另在逻辑核 8 跟踪每个配置的首局和两局热跑。热跑每局托管分配由 2,714,685 个、180,550,086 字节降至 2,508,677 个、164,893,478 字节。两次逐类差分相同，四类闭包合计减少 103,004 个，每个 24 字节。另四类谓词委托合计减少 103,004 个，每个 128 字节。合计减少 15,656,608 字节，按跟踪器报告的对象大小相加。未将该数字解释成内存峰值或节省的毫秒数。

## 实现和边界

- 在 joint51 上新增四个 HasLogicEffectTemplateId 查询入口。校验离线镜像、方法、类型和字段布局。按当前列表顺序读取，按原开关过滤过期项，命中即停止。状态结果直接存放在持有者内部，其余对象按引用取值。持续伤害可能对应多个模板，仍用原生 DotAbility.HasTemplateId 和原集合比较器。初始化、异常布局或空引用回原方法。未跨调用缓存列表、角色或结果。
- C 随机容器测试覆盖 100,000 个输入。另在实际原生集合上比较原方法、双算版与直接版，四类各 19 项，含过期切换、清空、重复、64 位高字、多个模板、空元素前命中、遇空抛错及后续可用性。76 项一致。容器检查单独计数。
- 逻辑核 8 的原生整局双算首局 102,996 次比较，8 次绕回初始化。两局热跑各 103,004 次比较，均无差异。主轴只有持续伤害模板有命中，未触发跳过过期项。其他分支单独用上述集合验证。加入诊断开关后重新编译到独立目录，两份 DLL 的完整哈希发生变化，两份 .text 分别与首测相同。重新执行集合检查和三局双算，结果和计数相同。正式记录保留实际运行的二进制哈希。

## 原生回放与搜索

按 [R40 原生参考](evidence/r40-equivalence.json) 另在核 6 对照。输入、接受记录、记录的手牌、费用、RNG、Buff、队列、Boss 状态及最终评分输入匹配。主轴从初始状态到第 7200 帧共 7201 点，另三局每 30 帧和末帧。主轴超时，表中分数以 raid-progress 计算，属于搜索目标。未观测的内部状态、其他战斗和平台尚未证明等价。

| 场景及种子 | 更新帧 | EX | 观测点 | 伤害 | 搜索进度分 |
|---|---:|---:|---:|---:|---:|
| 盖布拉 371 | 7200 | 52 | 7201 | 32651415 | 1754.64 |
| 盖布拉 609 | 6245 | 39 | 210 | 8649368 | 465.12 |
| 盖布拉 932 | 7200 | 50 | 241 | 6682153 | 359.28 |
| 黑白 314159 | 3588 | 3 | 121 | 2534649 | 10812 |

另外用种子 5271 生成 4 条随机循环程序，每条用种子 1709、20261215、82703 在 native 和 templates52 上各跑一次。每版共接受 332 次 EX，12 对的展开轴、事件、观测、输入、接受记录、最终状态、拒绝原因与评分相同。其中 9 对有效，另 3 对均超出原生出牌接受期限，双方均为 −1。按程序从 0 编号，失败的是程序 1 在 20261215 和程序 2 在 20261215、82703。完整程序、展开轴和失败帧在证据的 search 字段。仅测 batch 路径，局长随战斗变化。

## 复跑和回退

在 tools/native-host 下使用已有离线材料与 r40-eq 原始对照。需先完成 [R49 编译观测](UPDATE-R49.md) 和 [R51 的 compare-joint](UPDATE-R51.md)，使用相同的 R40、R49、R51 二进制依赖以核对归档哈希。根据本机实际位置调整 $local、$py 和各依赖路径。新建输出目录，单独执行每条命令，出错立即停止。只复算归档时直接运行 `python -B summarize-r52.py`，无需原生环境。

```powershell
$local='C:/bawork/ba-total-assault/.local'
$zig="$local/native-build-tools/ziglang/zig.exe"
$old="$local/r41-main/passive2.dll"
$common=@('--game',"$local/all-raid-runtime-01",'--data-dir',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--cpu','10','--casts','52','--passive-r40',$old)
$py=(Get-Command python.exe).Source
$out="$local/r52-replay"
New-Item -ItemType Directory -Path $out -ErrorAction Stop
$cc=@('cc','-O3','-Wall','-Wextra','-Werror','-target','x86_64-windows-gnu','native-templates-r52.c')
& $zig @cc -DBA_TEMPLATES_TEST -o "$out/test52.exe"
if($LASTEXITCODE){throw 'test build'}
& "$out/test52.exe"
if($LASTEXITCODE){throw 'test run'}
& $zig @cc -shared -DBA_TEMPLATES_CHECK -o "$out/check52.dll"
if($LASTEXITCODE){throw 'shadow build'}
& $zig @cc -shared -o "$out/templates52.dll"
if($LASTEXITCODE){throw 'timed build'}
Get-FileHash -LiteralPath "$out/templates52.dll","$out/check52.dll"|ForEach-Object {$_.Hash}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --templates-r52 "$out/templates52.dll" --repeat 7 --output "$out/compare" --order templates52 both both templates52
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --templates-r52 "$out/templates52.dll" --repeat 7 --output "$out/confirm" --order both templates52 templates52 both
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --templates-r52 "$out/templates52.dll" --repeat 7 --output "$out/isolate" --order joint51 templates52 templates52 joint51
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --templates-r52 "$out/templates52.dll" --repeat 7 --output "$out/reverse" --order templates52 joint51 joint51 templates52
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --templates-r52 "$out/templates52.dll" --repeat 7 --output "$out/isolate2" --order joint51 templates52 templates52 joint51
if($LASTEXITCODE){throw "isolate2"}
& $py -B benchmark-update-series.py @common --query-r51 "$local/r51-main/query51.dll" --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --templates-r52 "$out/templates52.dll" --repeat 7 --output "$out/reverse2" --order templates52 joint51 joint51 templates52
& $py -B probe-templates-r52.py --game "$local/all-raid-runtime-01" --out $out --baseline "$local/r51-main/compare-joint"
& $py -B replay-equivalence-r41.py --local-root $local --cpu 6 --output "$out/eq" --passive $old --expected-sha256 ((Get-FileHash -LiteralPath $old).Hash) --query-r51 "$local/r51-main/query51.dll" --query-sha256 ((Get-FileHash -LiteralPath "$local/r51-main/query51.dll").Hash) --borrow-r46 --reader-r49 "$local/r49-main/bin/checkpoint49.dll" --reader-sha256 ((Get-FileHash -LiteralPath "$local/r49-main/bin/checkpoint49.dll").Hash) --templates-r52 "$out/templates52.dll" --templates-sha256 ((Get-FileHash -LiteralPath "$out/templates52.dll").Hash)
& $py -B profile-allocation-r47.py --paths --zig $zig --baseline "$local/r51-main/compare-joint" --arm joint51 --out "$out/alloc51"
& $py -B profile-allocation-r47.py --paths --zig $zig --baseline "$out/compare" --arm templates52 --out "$out/alloc52"
& $py -B crossover-r52.py --root $out --zig $zig
$sargs=@('--game',"$local/all-raid-runtime-01",'--data',"$local/geburah-tm-data-02",'--fixture',"$local/geburah-tm-fixture-01.json",'--workers','1','--seeds','1709','20261215','82703','--count','4','--checkpoint','600','--objective','raid-progress','--method','batch','--search-seed','5271','--defer-native-gc')
$opts=@('--helpers',"$local/geburah-effect-compaction-01/offline-release/runtime",'--passive-r40',$old,'--query-r51',"$local/r51-main/query51.dll",'--reader-r49',"$local/r49-main/bin/checkpoint49.dll",'--templates-r52',"$out/templates52.dll")
$current = Get-Process -Id $PID
$prev=$current.ProcessorAffinity
try {
$current.ProcessorAffinity=[IntPtr]1024
& $py -B search-native.py @sargs --update-profile templates52 @opts --output "$out/search-templates"
if($LASTEXITCODE){throw "templates52"}
& $py -B search-native.py @sargs --update-profile native --output "$out/search-native"
if($LASTEXITCODE){throw "native"}
} finally { $current.ProcessorAffinity=$prev }
& $py -B summarize-r52.py --results $out --write "$out/rebuilt.json"
```

回退到 joint51 时新开工作进程、去掉 --templates-r52 并将 --update-profile 改为 joint51。进一步回到 both 时去掉 --reader-r49、--query-r51，保留 --helpers、--passive-r40。未优化的 native 仍为搜索默认配置。
