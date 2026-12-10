# 本地实战控制 CLI（开发中）

2026-12-10：新增 Steam 1.96.485453 的实验私服采集适配，已进真实 Binah 战斗；新版仿真等价尚未验证。版本校验、小窗连接、公告关闭、实测结果及剩余限制见 [485453 适配说明](../../../tools/CLIENT-485453.md)。

脱离游戏 EXE 的后台提取实验、2026-12-03 两个目标及实测边界见 [原生后台运行时](../../../tools/native-host/README.md)。独立后台已跑通 Binah 与白黑双阶段原生战斗：白黑两种子的三次 EX、角色/牌组、Buff/支援、RNG/时钟、延迟载荷，以及所选场上对象/击退字段已逐帧对照。原始 RootMotion 曲线属于必要战斗依赖，新增资源加载哈希审计能检出它的缺失。全部隐藏状态、UI 输入条件及极致加速尚未完成。

后续开发位于 `feature/raid-axis-control`，包含模拟器与加速、真实键鼠、视觉识别和调轴 skill。私服搭建与启动器后续在 `master` 维护。最新未完成项和已选 HP 模型见 [BRANCH-STATUS.md](BRANCH-STATUS.md)。

控制正在运行的 Steam 1.96.480345 私服客户端。战斗、伤害、费用、抽牌与目标判定仍由游戏计算。当前支持的客户端由 `native.cjs` 中的 GameAssembly 哈希限定。

真实 Windows 键鼠与截图倒计时回放参见 [WINDOWS-REPLAY.md](WINDOWS-REPLAY.md)。该路径与下文游戏内输入是不同后端；当前检查点尚未验证完整转场和 62 步回放。

## 开发环境运行

需要 Node.js 和 Frida Node 模块（本机实测 Node 26.13.1、Frida 17.28.1）。可以用 `BA_FRIDA_MODULE` 指定模块路径，用 `BA_GAME_DIRECTORY` 指定游戏目录；未指定游戏目录时读取启动器配置。源码包不包含 Node/Frida 运行库；这不是旧启动器 ZIP 的免安装替代品。

```powershell
node control.cjs start
node control.cjs battle
node control.cjs ui
node control.cjs call roster
node control.cjs cast cast.json
node control.cjs run plan.json trace.jsonl
node control.cjs release
node control.cjs stop
```

`start` 启动后台控制桥；`stop` 卸载控制桥，不关闭游戏或私服。`release` 释放虚拟输入，让用户恢复操作。运行轴时 Ctrl+C 会取消执行并释放输入。控制桥只监听 `127.0.0.1:47834`，本机令牌保存在 `.local/ba-control/session.json`，不要分享该文件。

## 轴文件

```json
{
  "schemaVersion": 1,
  "stageId": "1122106",
  "maxStartFrame": 100,
  "timeoutMs": 600000,
  "requireWin": true,
  "pauseOnFailure": true,
  "start": {
    "uiSuffix": "/UIPause/Center/Popup/RaidSet/Btn_Retry",
    "confirmUiSuffix": "/UIPopup_System/Center/Popup/Btn_2/Btn_Ok"
  },
  "steps": [
    {
      "atFrame": 113,
      "latestFrame": 173,
      "card": { "characterId": "10105" },
      "target": { "entityName": "EN0010_Heater_Outdoor_LightArmor_Insane" }
    }
  ]
}
```

这是格式示例，只有一个动作，不是通关轴。准备好队伍与起手牌后，在暂停菜单执行带 `start` 的轴。省略 `start` 时，只接受已经开始、尚未超过 `maxStartFrame` 的战斗。

`atFrame` 是开始尝试的逻辑帧；`latestFrame` 是实际生效的最晚帧。当前采用轮询与原生鼠标输入，存在若干帧延迟，不承诺精确到单帧。等待灰牌或补牌只发生在该时间窗口内，超时明确报错，不修改费用或强制释放。命中原生技能使用事件才记为接受；点击送达本身不算成功。

目标支持 `entityId`、精确 `entityName`、`self: true`、`boss: true`、`enemy: true`、`world: {x,y,z}` 或 `screen: {x,y}`。Boss 选择排除普通召唤物；存在多个符合目标时拒绝猜测。`self` 指释放角色的实际位置，不能用于没有场上实体的支援角色。

轨迹包含计划、初始快照、周期状态、每次技能的实际帧和费用，以及失败原因或客户端结局。输出 `settlementVerified: false` 表示尚未核对服务端结算，不能据此声称存档已入账。重试后的战斗使用新的标识，不能把上一局事件当作当前局的成功。

## 当前验证边界

新增只读 `inputaudit` 接口（`start/stop/status/result/current`），用于核对真实 UI 的逻辑帧、Unity 帧、子弹时间及原生技能输入字段。完整记录工具为 `tools/native-host/capture-input-audit.cjs`，用法和未完成项见[真实 UI 输入诊断](../../../tools/native-host/README.md#真实-ui-输入诊断尚未完成等价验证)。`current` 读取卡牌保存的输入，不代表调用前入参。录制器会检查实际加载的 agent 源码哈希，改过源码后必须重启控制桥。

UI 相机暂时不存在时，卡牌观察返回 `pointError`，保留逻辑状态与已接受事件；控制器仍拒绝点击该卡。观察成功与输入可用是分别检查的条件。

已实测后台界面点击、拖动、搜索编队、起手选择、技能选择与目标点击、暂停和返回大厅。未覆盖所有键盘、文本输入与自定义 UI 控件。`settext` 使用游戏 UIInput 的值设置入口，供搜索框使用；尚未验证所有输入框类型。

战斗快照能读取角色、Boss、炉子、手牌状态及补牌队列；对象集合和 Buff 完整性仍在补齐。`coverage.complete` 保持 false。视频轴识别结果需人工核对；使用不同装备、羁绊或随机种子时，不保证复现相同伤害和分数。

```powershell
node --test --test-isolation=none host.test.cjs cast.test.cjs timeline.test.cjs simulation.test.cjs collections.test.cjs compile-axis.test.cjs
```

## 独立原引擎演算、回溯与分支（实验接口）

隔离演算支持八字段 `nativeInput` 原始输入，并在 fork 时优先重放已记录的原始字段。它与便捷 `target` 互斥，要求精确提交帧，且不能用于真实 UI 轴。格式、实测范围和独立后台结果见[原始技能输入重演](../../../tools/native-host/README.md#原始技能输入重演)。客户端内三 EX 原始输入完整战斗已与独立后台通过同配置的 3589 帧六组字段对照；真实 UI 的 Tomoe 调用前入参也已捕获并对应到接受事件。两项实验尚未连接成真实 UI 到后台的整场对照，详见[后续实测](../../../tools/native-host/README.md#后续实测真实调用前入参与无客户端进程运行)。

这条路径在正在运行的游戏进程内深拷贝 `BattleSetting`，创建独立的原游戏 `Battle`，连续执行原生 `Update`。角色被动、Buff、费用、伤害、卡牌等仍由游戏计算。它尚未替代正常 Unity 画面操作，也不是无需游戏进程的独立服务器。副本不绑定正在显示的战斗，不向服务端提交结算。创建副本时，真实战斗必须暂停或已在结果页。

2026-11-29 本机验证（Steam 1.96.480345，Binah Hardcore）：

- 无手动 EX：5400 个逻辑帧（180 秒）两次实际演算耗时 506 / 638 ms；每 300 帧的已观测状态一致。
- 七次手动 EX：最初验证约 1373 ms 算完 3050 帧并取得原生 `Clear`；减少往返后的正式 CLI 实测约 624 ms 算完 3049 帧，约 163 倍。两次输入等待策略不同，不是同一轴的结果一致性证明。速度均只计演算命令，不包含启动游戏和创建副本。
- 回溯通过相同初始设置、种子及已记录输入重演实现：重演至第 955 帧约 243 ms，该次已观测血量、位置、动作、费用、卡牌和技能费用记录相同。
- 第 955 帧重复重演的已映射 Buff 列表一致；第 300 帧确实读取到水白给予前排的 `RegenCost` 增益及来源、持续时间。
- 后续扩展后 40 项自动测试通过，另有上述真实客户端演算验证。原画面状态在隔离演算前后观测一致。

这些是特定队伍与版本的测量，不代表所有 Boss、技能或 UI 时序已验证一致。不能以逻辑副本里可用的牌，直接推断画面中的牌已经结束补牌动画。

在本目录执行（副本 ID 以实际输出为准）：

```powershell
node control.cjs sim create examples/simulation-new-raid.json
node control.cjs sim advance sim-1 300
node control.cjs sim diagnose sim-1 20027
node control.cjs sim buffs sim-1
node control.cjs sim input sim-1 examples/simulation-input.json
node control.cjs sim advance sim-1 600
node control.cjs sim snapshot sim-1 before.json
node control.cjs sim fork sim-1 400
node control.cjs sim advance sim-2 600
node control.cjs sim snapshot sim-2 after.json
node control.cjs sim diff before.json after.json
node control.cjs sim drop sim-2
node control.cjs sim drop sim-1
```

`simulation-new-raid.json` 明确请求清除副本中继承的此前多刀伤害。正常 `sim create` 不带选项时保留它，不能把已击败 Boss 的当前设置当成满血开局。这个选项不修改服务端进度。

`sim run <id> <plan.json>` 在第 0 帧运行现有轴格式中的 `steps`，`card` 目前必须指定 `characterId`；原轴的 UI `start` 不执行。引擎内逐帧等到逻辑可用，再提交 `ReceiveInput`，以原生 `SkillCostSummary.CostUseSnapshots` 记录确认实际释放及消耗。`submitted: true` 本身不表示生效。结局以原生 summary 的 `Clear` 与胜方判断，不单独依据 `IsPlayerWin`。

`sim fork` 保留原副本，从不可变初始模板重建另一副本，重放目标帧之前的输入。目标帧自身的输入尚未执行；重放保留当时解析出的世界坐标与目标实体，不重新自动挑选目标。最多同时保留两个副本，退出控制桥或游戏后副本失效。`snapshot` 是观察记录，不能脱离原会话独立读档。

`sim fork <id> <frame> <patches.json>` 可改分支的初始设置；见 `simulation-patch.json`。路径是属性名与列表下标，覆盖 `BattleSetting` 深层的可写标量字段，例如种子、队伍等级、Raid 初始 HP。每项必须提供准确的 `expected` 前值，类型不符或字段不支持时拒绝。Int64 使用十进制字符串。这不等于在指定帧直接改当前血量、Buff 或事件队列；中途修改接口尚未实现。

`sim inspect <id> <options.json>` 可展开内部字段图，选项如：

```json
{
  "root": "entity",
  "entityId": 16777217,
  "fields": ["<statProcessor>k__BackingField"],
  "limits": { "depth": 4, "nodes": 300, "items": 100 }
}
```

其他根为 `battle`、`setting`、`cards`。字段名随版本变化；截断、无法读取与排除项不可当作不存在。`sim buffs <id> [entityId]` 提供运行中的属性增益、状态与 DoT 的已映射字段；`StackSameEffectCount` 保留原字段含义，不能直接当作当前叠层数。

`sim objects <id>` 覆盖角色、支援、光环、投射物、场地效果、障碍物等 13 类注册集合，以及护盾、临时 HP、行动锁与击退状态。`sim effects <id> [entityId] [options.json]` 展开效果容器和触发条件，支持 `allFields`、`fields`、`expandDefinitions`、`global`、`depth`、`nodes`、`budgetMs`、`totalBudgetMs`。默认不重复展开版本化技能定义。可用 `manifest` 与 `unselectedFields` 追查尚未选择的字段；预算截断显示在 `coverage.gaps`。全世界完整性仍未证明，`coverage.complete` 保持 false。对象中保留的效果引用也不自动代表效果当前生效，应结合当前处理器、到期标记及实际属性判断。

`sim snapshot` 现在同时采集常见 Buff 和世界对象；加 `--effects` 可采集效果容器图。`sim diff` 会比较附带的这些观察。收集不完整的两个快照相等，仍不代表全部世界状态相等。

`sim continue <id> <tail.json>` 从已有分支继续；尾轴的每个 `atFrame` 必须不早于当前帧。不自动跳过旧动作。用 `sim fork` 重建到目标帧后再继续，便于修改后续时机或目标。创建或分叉仍要求游戏保留一个暂停/结束的真实战斗；离开战斗到编队后，先准备一个暂停的战斗再操作。

## 盖布拉轴与 AI skill

`examples/geburah-events.json` 是 62 步剩余时间轴；`examples/geburah-mapping.json` 指定目标和调整，`examples/geburah-replay.json` 可直接用于重放。只要求回放、不要求打赢时使用 `requireWin:false`。这轮真实 UI 已接受全部 62 次操作，结局为 TimeOut、Boss 剩余 8,690,372 HP；不是原视频伤害的完全复现。原生结算字段显示该场超时的 `IsPlayerWin` 仍为 true，现已改成检查 summary 的 Clear/胜方和 Boss 存活状态。

```powershell
node compile-axis.cjs examples/geburah-events.json examples/geburah-mapping.json compiled.json
node control.cjs run examples/geburah-replay.json replay.jsonl
```

先准备对应的六人队伍、起手牌，并停在暂停菜单。skill 源码位于仓库 `skills/ba-axis-to-clicks`，包含从已有轴编译、世界线假设、诊断和验证流程。回放/分叉实测详见仓库 `portable-kit/reports/cli-replay-20261129.md`。

待完成：与正常画面相同输入下的结果对照、全部效果/对象及触发条件的观察覆盖、精确 UI 可操作时机、任意战斗中数值修改、跨进程保存恢复。当前观察字段相同不代表整个隐藏世界状态已证明相同。
