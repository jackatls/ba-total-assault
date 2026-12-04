# 全 Boss 原生验证进度

当前目标是总力战、大决战和制约解除决战全部 Boss 接通，优先每个
Boss／地形／装甲组合的最高难度；存在 Lunatic 时测试 Lunatic。
低难度仍逐项保留待验证状态，不能从最高难度的结果自动推定通过。

## 2026-12-04 实际运行

| 模式 | 原生关卡数 | 最高难度组合 | 本轮已完成的原生参考 |
| --- | ---: | ---: | --- |
| 总力战 | 167 | 22 | 22 组无手动 EX，均到达队伍倒下结局；重演已对照 |
| 大决战 | 504 | 72 | 原生创建入口仍报错，尚未完成战斗 |
| 制约解除决战 | 744 | 6 | 6 组均为 124 层，十人编队，无手动 EX，均到达队伍倒下结局 |

本轮固定种子为 371。所有原生逻辑帧均执行，每 30 帧及终局观察一次，
对照字段为 battle、logicState、entities、summary、cards、skillUses、buffs、internals。
总力战重演仅排除跨战斗自增的 SkillCardUniqueId。
**这些是客户端内隔离原引擎参考；尚未完成这 28 组的独立后台对照。**
队伍倒下不代表通关，也不证明多阶段、全部召唤物或 EX 机制已经覆盖。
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
大决战可用场景的资产导出与原生创建错误仍需独立核对。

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
```

有缺失 Ground 的清单仍会保存，但导出命令返回非零。资产规划默认拒绝缺项；
只有显式 `--allow-missing-grounds` 才导出可用部分，同时报告所有缺失 ID。
原生参考批次逐项记录失败，不会因为前一项出错跳过后面 Boss，也不会自动标记后台通过。

后续仍需：大决战原生创建、独立后台依赖和逐项对照、第二阶段及 EX 输入覆盖、
留出种子、同预算搜索与批量加速评估。缺少这些证据时目标保持未完成。
