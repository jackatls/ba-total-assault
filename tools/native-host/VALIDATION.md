# 全 Boss 原生验证进度

当前目标是总力战、大决战和制约解除决战全部 Boss 接通，优先每个
Boss／地形／装甲组合的最高难度；存在 Lunatic 时测试 Lunatic。
低难度仍逐项保留待验证状态，不能从最高难度的结果自动推定通过。

## 2026-12-04 实际运行

| 模式 | 原生关卡数 | 最高难度组合 | 本轮已完成的原生参考 |
| --- | ---: | ---: | --- |
| 总力战 | 167 | 22 | 22 组无手动 EX，均到达队伍倒下结局；重演已对照 |
| 大决战 | 504 | 72 | 57 组到终局，14 组缺原生赛季映射，1 组缺原生场地 |
| 制约解除决战 | 744 | 6 | 6 组均为 124 层，十人编队，无手动 EX，均到达队伍倒下结局 |

本轮固定种子为 371。所有原生逻辑帧均执行，每 30 帧及终局观察一次，
对照字段为 battle、logicState、entities、summary、cards、skillUses、buffs、internals。
总力战重演仅排除跨战斗自增的 SkillCardUniqueId。
无手动 EX 的参考队伍以倒下结束。多阶段、全部召唤物及 EX 机制需要额外用例。
之前盖布拉 TM 的独立后台验证继续保留，见 [RAID-IMPORT.md](RAID-IMPORT.md)
与 [SEARCH.md](SEARCH.md)，不能用它代替这批最高难度验证。

格里高利首次在第 30 帧因观察器的 80 ms Buff 读取预算中止。显式提高到
1000 ms 后完整读取并跑到原生结局；没有省略 Buff、改战斗逻辑或把失败轨迹算作通过。

制约解除决战通过原始 `BattleSettingFactory.CreateMultiFloorRaid` 创建，
层数修正、初始牌、六前排四支援的战斗设置由原引擎生成。
测试编队见 [validation-multifloor-formation.json](examples/validation-multifloor-formation.json)，
使用账号已有 CharacterDB，完整初始设置和面板保存在本地 fixture。
创建时临时使用原生 EchelonDB／EchelonListObject，结束后在 finally 中恢复原账号编队对象，
不提交服务端编队或结算。这支队伍用于接口验证，不是优化后的赛特通关队。

## 原生数据缺口

大决战表有 504 条、497 个不同 GroundId，但原生 GroundData 只能读到其中 490 个。
`Goz_Indoor_ElasticArmor` 的 `6083401`～`6083407` 缺失，覆盖 Normal～Torment。
导出的清单保持全部 504 条，明确标记 `complete:false` 和 `missingGroundIds`，
最高难度计划中的该组保持 `missing_native_ground`。没有换用其他装甲场景。

制约解除决战全部 744 条对应 114 个 Ground；其共享场景和 RootMotion
实际导出 101 项、5,583,853 字节，无缺项。资源导出不等于依赖闭包或战斗等价。
大决战原厂创建还会读取赛季和装甲目标。适配器使用原生 `RaidData.GetRaidSeasonInfo`
和 `EliminateRaidObject.GetEchelonType`，只在同步创建期间使用临时赛季及编队对象。
缺少原生赛季映射的组保留错误，缺少 Ground 的组继续标记 `missing_native_ground`。

## 独立后台首轮

总力战最高难度 22 组全部尝试。8 组达到原生终局并通过 434 对检查点，
市街比纳达到终局但在第 60 帧的随机序列出现首个差异，13 组执行失败。
制约解除决战 6 组的首次后台运行均失败，124 层样本追到开局被动效果读取缺项。
各组进程退出状态、终局帧、对照字段和实际耗时见
[后台首轮记录](evidence/20261204-highest-background-first-pass.json)。

补齐原生依赖后的最新对照有总力战 **21/22**、大决战 **57/72**、制约解除决战 **6/6**
组通过，共 6,118 对检查点一致。大决战有原生参考的 57 组均通过，15 组仍缺原生赛季映射或场地。
制约解除六组均为 124 层，使用示例十人队和账号原有面板。详见
[最高难度当前记录](evidence/20261204-highest-background-after-dependencies.json)。

客户端退出后，以共享后台数据重跑市街比纳、大决战室内切赛德和制约解除 31124，
三组共 152 对检查点再次一致。后台进程的模块记录确认没有加载 `BlueArchive.exe` 或 `UnityPlayer.dll`。

大决战后台批次覆盖这 72 个计划项。15 组的 815 对检查点一致，8 组完成但有差异，
34 组执行失败，其余 15 组缺原生参考。制约解除补上各场景的效果缓存和原生等级表后，
6 组中 4 组达到终局但存在差异。逐组结果见
[大决战与制约解除批次记录](evidence/20261204-grand-and-floor-first-pass.json)。

市街比纳的细追踪在第 32 帧找到第一次不同的随机调用。客户端的角色周期检查消耗一次
随机数，后台在相同帧没有该调用。行为表按 `CharacterExcel.ExternalBTId` 导入后，
该用例和制约解除的相关用例达到相同的随机序列及终局。

`simulation groundSkillDependencies` 从原生场地事件读取场地技能和施放者。
读取角色服装时使用 `CostumeGroupId`，读取技能列表时使用 `CharacterSkillListGroupId`。
十人队额外的专武和爱用品选择见 [124 层成长补充](examples/validation-multifloor-growth-selections.json)。
`exportSkillLogic` 按已观察的键从原生仓库获取实际记录，原生返回无记录时保留缺项。
总力战 EN0013 的 `EN0013BlueCorePassive03` 在客户端正常返回无记录，后台仍会在 SQLite 查询回退处失败。
单独的原厂连接器实验能以只读方式打开安装目录中的同一份数据库文件，实际查询返回
`SQLiteException: file is not a database`，因此没有将该组计为通过。

部分场景会在开局预加载尚未登场的召唤物。导入时需要查原始场地使用的
出生模板，实际出现在战斗观察中的单位只覆盖其中一部分。
原生效果数据库还会淘汰缓存记录。批次可在每个参考场景完成后立即保存所选
依赖，再用该场景的数据覆盖共享目录中的同名缓存文件。

## 可复现流程

先正常登录小窗大厅，再启动控制桥。修改 agent 后重启控制桥；参考录制器会核对
已加载 agent 的 SHA256，并保存实际源码、输入轴、种子、初始设置及全部观察检查点。

```powershell
node tools/native-host/capture-raid-catalog.cjs .local/raid.json raid
node tools/native-host/capture-raid-catalog.cjs .local/eliminate.json eliminate
node tools/native-host/capture-raid-catalog.cjs .local/floors.json multifloor
python tools/native-host/plan-raid-validation.py .local/raid.json .local/raid-plan.json
python tools/native-host/plan-raid-validation.py .local/floors.json .local/floor-plan.json
node tools/native-host/capture-raid-suite.cjs .local/raid-plan.json .local/raid-reference raid
node tools/native-host/capture-raid-suite.cjs .local/floor-plan.json .local/floor-reference multifloor tools/native-host/examples/validation-multifloor-formation.json
python tools/native-host/run-raid-validation.py --references .local/raid-reference --runtime .local/runtime --data-dir .local/data --output .local/raid-background
```

参考批次默认选择每组最高难度。可追加 `--stage 关卡ID` 指定一个关卡，包括较低难度，
或追加 `--all-difficulties` 按清单逐项录制。每次使用新的输出目录。

在仓库根目录运行下面的命令，可将三张原生关卡清单和实际后台记录对齐。
对每个已通过的关卡，工具检查本地的种子、关卡 ID、终局帧、观察范围和进程报告。

```powershell
python tools/native-host/audit-raid-coverage.py --plans .local/all-raid-validation-plan-01.json .local/all-eliminate-validation-plan-01.json .local/all-multifloor-validation-plan-01.json --evidence tools/native-host/evidence/20261204-highest-background-after-dependencies.json --output .local/all-native-stage-coverage-20261204.json
```

本次审计覆盖全部 1,415 个计划项，确认 84 项已有后台对照。还有 1,309 项待运行，
15 项最高难度缺原生参考，6 个较低难度场景缺场地，1 项已有参考但后台失败。

有缺失 Ground 的清单仍会保存，但导出命令返回非零。资产规划默认拒绝缺项；
只有显式 `--allow-missing-grounds` 才导出可用部分，同时报告所有缺失 ID。
原生参考批次逐项记录失败，不会因为前一项出错跳过后面 Boss，也不会自动标记后台通过。
可在编队文件后传入 `capture-dependencies.cjs` 使用的选择文件，按关保存缓存。
后台批次复用参考的输入轴和采样间隔，保存每组的进程日志与首个观察差异。
可显式传入 `--workers 4` 运行四个独立后台进程，每个进程从场景的初始设置开始。

剩余工作包括补齐独立后台依赖和逐组对照，验证第二阶段及 EX 输入，以及留出种子上的同预算搜索。
