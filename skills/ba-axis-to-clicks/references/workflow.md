# 文件与命令

用工具包内的 Node 或已安装 Node。下文 `$Node` 为 node.exe，`$Control` 为 ba-control/control.cjs，`$Compiler` 为同目录 compile-axis.cjs，均使用绝对路径；设置当前目录为输出文件所在目录。

`events.json` 可以直接采用 BA-Video-to-Text 的完整结果（含 `events`），或规范化输入：

```json
{"events":[{"characterId":"10105","remaining":"03:56.233"},{"characterId":"20027","remaining":232.367}]}
```

`mapping.json` 示例仅演示盖布拉 Insane 的前两步；完整轴需填写全部角色和个别技能的目标覆盖：

```json
{
  "stageId":"1122106", "durationSeconds":240, "logicFps":30,
  "windowFrames":60,
  "targets": {
    "10105":{"entityName":"EN0010_Heater_Outdoor_LightArmor_Insane"},
    "20027":{"boss":true},
    "16016":{"self":true}
  },
  "overrides":{},
  "start":{
    "uiSuffix":"/UIPause/Center/Popup/RaidSet/Btn_Retry",
    "confirmUiSuffix":"/UIPopup_System/Center/Popup/Btn_2/Btn_Ok"
  }
}
```

`overrides` 用零起始事件序号索引，可写 `target`、`windowFrames`、`reason`。需要打柱的步骤应来自机制与运行状态核对，不要给所有水白子统一改成打柱。

```powershell
& $Node $Compiler events.json mapping.json plan.json
& $Node $Control battle
& $Node $Control sim create new-attempt.json
# 从上一步取得实际 id，不能假定固定 sim-1。
& $Node $Control sim run <id> plan.json
& $Node $Control sim objects <id>
& $Node $Control sim effects <id> <entityId>
& $Node $Control sim diagnose <id> <characterId>
& $Node $Control sim fork <id> <frame>
& $Node $Control sim drop <id>
# 初始界面须与 plan.start 一致；这里是战斗暂停菜单。
& $Node $Control run plan.json replay.jsonl
& $Node $Control release
```

`new-attempt.json` 可为 `{"resetRaidDamage":true}`，仅适用于新的一刀验证；多刀续战用 `{}` 保留当前战斗模板的累计伤害。创建推演要求真实战斗暂停，避免复制过程中状态变化。

轴的推演从第 0 帧开始。`fork` 通过起始配置、种子与已接受输入重建某帧，不是任意瞬时存档恢复；其对象观察覆盖仍需看 `coverage`。画面中的卡牌动画/输入时延还需要真实 UI 重放验证。

结果日志 `cast` 含实际接受帧和原生使用事件；`complete` 应有 `won:true` 和最终结果状态。输出中的 `settlementVerified:false` 不能改写成已完成服务端结算，需另外点击结果界面并核对。
