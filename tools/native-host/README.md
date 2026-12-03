# 原生后台运行时：提取与验证实验

## 2026-12-03 的两个目标

1. 抽离可脱离 `BlueArchive.exe` 运行的纯后台程序，保留原生战斗计算和本场所需数据；通过原生对照后再称为等价模拟器。
2. 在等价基础上尽可能加速。测量冷启动、初始化、逐帧计算、观测和总耗时；优化必须通过同配置、同种子对照及未参与优化的种子验证。

阶段代码及时提交到 `feature/raid-axis-control`。本地提取的客户端二进制、游戏资产、初始配置、会话信息和密钥保留在被忽略的 `.local/`，不随源码发布。

## 当前边界

已在 Windows Server 2022、Python 3.13.17 上单独加载原始 `GameAssembly.dll`、`baselib.dll` 和 metadata，初始化 IL2CPP。这个 Python 进程不加载 `BlueArchive.exe` 或 `UnityPlayer.dll`。唯一已补充的 Unity 环境接口是 `Application.dataPath`，返回本地数据目录；没有替换战斗、随机数、时钟、伤害或技能算法。

**独立后台已经跑通首场原生战斗，完整等价与极致加速目标尚未完成。** 2026-12-04 的 Binah Hardcore、种子 876、无手动 EX 测试在第 3021 帧 Clear，与客户端基线相同；12 个检查点的 `battle`、`logicState`、`entities`、`summary` 精确一致。此结论尚不包含完整隐藏状态、逐帧 Buff、初始牌、实际出牌、UI 输入和留出种子验证。已经恢复真实开局配置并逐字段回读：245 个节点、1,023 个字段、821 个标量、49 个数组通过。恢复配置不等于恢复任意帧快照。

目前已调用原生代码加载本场关卡网格、节点层、阶段和障碍物资源，并从运行中的客户端导出角色、武器、阵型、战斗常量等所需数据。部分小表暂时完整保留，**尚未证明依赖集合最小**。新 Boss 使用同一原生引擎和相应数据闭包，但仍需单独验证机制覆盖，不能根据 Binah 的结果推断全部 Boss 等价。

数据仓库仅调用构造器是不够的：未加载的原生仓库可能返回空值，导致机制被静默跳过。后台启动必须调用原生文件仓库的 `Load` 并检查 `LoadComplete`，后续还要核对所有缺失查找与原客户端是否一致。缺失依赖不能补成零值或空实现。

## 首场独立后台对照记录

本机证据位于 `.local/native-standalone-13/`：`stdout.jsonl`、`stderr.log`、`process.json`、`checkpoints.jsonl`、`report.json`、`comparison.json`。参照 `.local/native-baseline-20261203-01/run-a.jsonl`，12 个检查点全部通过上述四组字段对照。当前耗时为数据加载/恢复 7513.20 ms、战斗初始化 175.36 ms、含 Python 调用的推进 869.48 ms、推进加检查点观测 1332.06 ms。该局模拟时间 100.7 秒，**不是四分钟完整局，也不是已优化的纯原生批处理基准**。

中间失败结果保留：缺失星级成长、潜能、属性限制表时，开局属性偏低；缺失技能弹种映射时，属性已经一致，但伤害偏低，最终 5400 帧超时。补入原始数据后，3021 帧通关结果及检查点一致。没有调整公式或把结果补到目标值。

恢复器按字段的声明类型区分值类型和装箱对象引用。普通字典通过原生 `Clear`/`Add` 重建并逐键回读，避免直接沿用另一个进程的哈希桶；Excel 查询索引通过原生 `Cache` 重建。部分潜能/技能表目前整体导出，后续必须缩小到本场实际查询闭包，不能声称已取得最小依赖。

```powershell
python tools/native-host/run-battle.py --game .local/native-host-runtime --fixture .local/native-initial-setting.json --data-dir .local/native-data-rows --output .local/new-standalone-run
python tools/native-host/compare-checkpoints.py .local/native-baseline-20261203-01/run-a.jsonl .local/new-standalone-run/checkpoints.jsonl --output .local/new-standalone-run/comparison.json
```

输出目录必须为新目录，防止覆盖历史记录。`run-battle.py` 当前只跑无手动 EX 轴；`capture-stat-checkpoints.cjs` 对照客户端内 0/300/600 帧的原生当前属性，不等于完整状态验证。

## 已实际运行的客户端内基线

下表来自原客户端进程中的隔离原生 `Battle`，不是后台程序成绩。客户端 1.96.480345，Binah Hardcore，种子 876，关卡数据 201200004，逻辑 30 帧/秒；前排 16019/16008/16007/16004，支援 26016/26011。原生私服的本次 StageId 为 `4`。

| 轴 | 两次结束帧 | 原生计算耗时 | 含控制与观测耗时 |
| --- | --- | --- | --- |
| 不手动出 EX | 3021 / 3021，Clear | 555 / 563 ms | 1903.1362 / 1820.7102 ms |
| 三次 EX | 2755 / 2755，Clear | 570 / 574 ms | 1624 / 1637 ms |

无 EX 的 12 个观测检查点一致。三次 EX 的原生接受帧均为 348、702、1102，最终观测一致。检查点一致不等于隐藏状态、完整逐帧状态或真实鼠标操作等价，也没有证明最优分数。当前未做留出种子验证。

可复现入口：`native-baseline.cjs`、`native-cast-check.cjs`。本机原始记录位于 `.local/native-baseline-20261203-01/` 和 `.local/native-cast-20261203-01/`，包含配置、种子、输入轴、观测、原生技能消耗和差异记录。

## 工具与用法

必须使用 SHA256 匹配 `acbf539cc78af4652dbc08af0ec7db081c4aa50635fb0c3ab9f6cc3016b4ded9` 的本机原始 DLL。`restore-setting.py` 使用 Python 标准库；静态调用分析另需 Capstone，动态跟踪另需 Frida Node 模块（通过 `BA_FRIDA_MODULE` 指定）。

```powershell
# 运行中的原客户端必须暂停。sim ID 以实际输出为准。
node portable-kit/tools/ba-control/control.cjs sim create
node portable-kit/tools/ba-control/control.cjs sim export-initial sim-1 .local/initial.json
node portable-kit/tools/ba-control/control.cjs data inventory
node portable-kit/tools/ba-control/control.cjs data export-row .local/selection.json .local/row.json

# 不启动客户端 EXE；runtime 是本地 DLL、metadata 和所需资源目录。
python tools/native-host/restore-setting.py --game .local/native-host-runtime --fixture .local/initial.json --stage restore
python tools/native-host/restore-setting.py --game .local/native-host-runtime --fixture .local/initial.json --data-dir .local/native-data-rows --stage initialize
```

`selection.json` 例如 `{"service":"MX.Data.GroundData","field":"dic","key":"201200004"}`。`export-field` 导出最多 256 行的小表，可用 `where.Item1` 等筛选元组键；`export-value` 保存字段值；`export-asset` 通过原生 `TableService.LoadBytes` 导出已确认的关卡/战斗资源。`capture-dependencies.cjs` 顺序执行选择配置并记录文件哈希。

`inspect-pe.py` 检查 PE 导入/导出；`probe-runtime.py` 检查隔离加载；`analyze-native.py` 只分析本地直接调用，不能表示完整动态依赖；`trace-dependencies.cjs` 只附加它自己创建的后台子进程。诊断 RVAs 仅适用于上述哈希，跟踪开销不能混入性能成绩。

## 等价验收与加速顺序

- 同一初始配置、阵容、装备、种子和完整输入序列，对照开局选牌、洗牌、补牌、费用、随机消耗、位置、行动、Buff、延迟伤害、召唤物、阶段切换、Boss 机制及结算；报告首个分歧，不只比较最终血量。
- 分开记录逻辑帧率、渲染目标/实测帧率、时间倍率、子弹时间、Unity 画面尺寸、Win32 客户区尺寸、DPI、焦点和输入后端。2026-12-03 后续读取曾出现逻辑 30 FPS、渲染目标 32 FPS、Unity 1024×768 与实际客户区 1008×729 不一致；不能沿用旧坐标或据此声称跨分辨率等价。保持用户可聊天的窗口，不为测试强制全屏。
- 先验证原生 `ReceiveInput` 的逻辑轨迹，再在客户端验证真实操作落帧、补牌动画和目标坐标；分别标注覆盖范围。
- 正确性通过后，依次实测减少跨语言调用、原生批量逐帧推进、减少观测开销、复用只读数据。每项优化保留前后结果；多实例、状态快照和跳帧均须独立证明可用及等价，不能默认支持。
- 最终保存代码版本、数据清单及哈希、配置、训练/留出种子、完整时间轴、冷/热耗时与复现差异。客户端内基线、独立后台基线和加速后台成绩分别列出。

源码回归：2026-12-03 `node --test --test-isolation=none portable-kit/tools/ba-control/*.test.cjs` 实测 48 项通过。这些测试不能替代上述真实客户端与后台对照。
