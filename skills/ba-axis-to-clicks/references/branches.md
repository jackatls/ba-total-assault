# 回溯、分叉与假设验证

这些接口运行游戏原有逻辑，不是重新实现一套伤害公式。保留原副本作为基线；最多同时两个副本，测试下一分支前删除旧分支，不删除基线。

本页的 fork/snapshot 作用于模拟副本。真实 Windows 键鼠回放的回退使用另存修订轴、正常重开并重放；不能拿模拟副本当成桌面 Unity 的任意帧读档。参见 [windows-replay.md](windows-replay.md)。

## 从已执行的某帧修改后续操作

1. `sim fork <baseline-id> 4700`：使用基线的不可变开局配置和已接受输入重建到第 4700 帧。4700 帧本身的输入尚未执行。
2. 从原计划生成 `tail.json`，只保留 `atFrame >= 4700` 的步骤，再显式修改其中的时机或目标；不要修改已发生的前缀。比较分支时可设 `requireWin:false`。
3. `sim continue <branch-id> tail.json`：继续到结局。若尾轴包含当前帧之前的动作，会拒绝执行，避免重复消费技能。
4. `sim snapshot <id> state.json --effects`，用 `sim diff a.json b.json` 比较相同逻辑帧的对象、卡牌、费用及已观察效果。要比较中间帧，使用另外一次 fork 重建到该帧；不要拿不同时刻的数据作同帧对齐结论。

## 修改开局条件

`patches.json` 示例（先从 `sim state` 读取基线真正的种子，替换 expected）：

```json
[{"path":["RandomSeed"],"expected":119,"value":158}]
```

`sim fork <baseline-id> 0 patches.json` 后再 `sim run <branch-id> plan.json`。若 fork 到非零帧，工具会重放原先已解析的坐标与目标输入；新世界线中目标消失或卡牌不可用时可能失败，这是需要处理的分歧，不能默默跳过。

可写范围是起始 `BattleSetting` 中受支持的标量字段及嵌套列表对象。每项提供 `path`、`expected`、`value`；整数宽度、类型及原值均会校验。Int64 用十进制字符串。实际路径通过 `sim inspect` 的 `setting` 根定位，不能凭空猜属性名。修改养成/初始 HP 的实验要明确标为假设，不能当正常配置的录像复现。

## 观察机制与解释差异

`sim objects <id>` 读取各类对象及护盾/临时 HP；`sim buffs <id> [entityId]` 读取常见运行效果。`sim effects <id> <entityId> options.json` 支持：

```json
{"allFields":true,"global":false,"depth":32,"nodes":8000,"budgetMs":500,"totalBudgetMs":2000}
```

输出 `manifest` 给出已选字段及类型，`unselectedFields` 列出未选字段。要追查一个容器，可把选项换成 `{"fields":["实际字段名"],"expandDefinitions":true,"budgetMs":1000,"totalBudgetMs":1500}`。默认把版本化数据定义作为引用，保留运行时效果与条件状态；需要机制定义时展开。所有输出的 `coverage.gaps` 都要检查，不能因字段读取预算用尽就推断没有 Buff。

优先比较首次分歧：输入接受帧→目标/方向→卡牌与费用→对象与效果→最终伤害。保留每次假设改动和结果，勿一次改多个变量然后声称找到了唯一原因。

限制：fork 是从开局重演，snapshot 是观察文件，不是跨进程读档；当前不支持在任意帧直接写入任意 Buff、随机数内部状态或事件队列。世界状态的全部字段等价也未验证。需要此类能力时先扩展接口并测试，不要用初始属性修改冒充瞬时世界线编辑。
