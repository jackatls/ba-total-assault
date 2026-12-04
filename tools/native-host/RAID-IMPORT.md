# 总力战资源批量缓存与盖布拉 TM

全部 Boss 的最高难度以及大决战、制约解除决战接通进度见
[全 Boss 验证记录](VALIDATION.md)。下文保留先前总力战导出和盖布拉实测边界。

客户端正常登录大厅后，再启动控制桥。`simulation.create` 提供明确的
`raidStage` 时，现在可直接调用原生 `BattleSettingFactory.CreateSingleRaid`
创建隔离战斗，无需先进入真实战斗；已有真实战斗仍必须暂停或结束。
这不会提交战斗结算，也不支持任意帧内存快照。

```powershell
node portable-kit/tools/ba-control/control.cjs start
tools/native-host/import-raid-assets.ps1 -Client $env:BA_GAME_DIRECTORY -Output .local/raid-import
```

此命令不会启动游戏或改变分辨率。它读取原生 `RaidData.stageDic` 和
`GroundData.dic` 的 getter，收集所有列出的阶段、网格和 NodeLayer，
加上安装包中的全部角色 RootMotion 曲线及共享 ObstacleData。原始内容通过
`TableService.LoadBytes` 导出，每项记录大小和 SHA256。重复运行会核对已有文件，
重试失败项；校验不一致或未登记的已有文件会报错，不覆盖原文件。
客户端版本改变后使用新的输出目录，不能跨版本复用缓存。

2026-12-04 本机实际导出 167 个总力战关卡、167 个 Ground、515 项资源，
共 46,068,593 字节，失败项为零。原生清单有 22 个 Boss/地形组合字符串；
这个数不是独立 Boss 数量。本轮范围是总力战表，未覆盖大决战和世界 Boss 表。

**场景缓存不等于可运行的完整战斗依赖。** 阵容养成、角色/敌人/召唤物表、
技能逻辑缓存以及动态加载分支仍需提取并原生对照。特别是仅创建开场就导出缓存
可能遗漏稍后出生的对象：盖布拉本轮缺过冰块被动技能缓存，后台在 900 帧后失败；
完成原生参考战斗再捕获 repository 缓存，才跑完整场。不能将这种缺项填零。

## 盖布拉 TM 的当前验证

- 原生关卡 `1122107`，Ground `212200007`，时限 7200 个 30 Hz 逻辑帧。
- 六人：偶像玛丽 `10105`、真纪 `10007`、偶像樱子 `10106`、偶像美弥
  `16016`、泳装白子 `20027`、皋月 `20040`。沿用账号现有养成；完整账号快照、
  初始设置及依赖只存本地，不提交仓库。初始牌使用原生设置与随机种子。
- 原生创建参数：[geburah-torment-create.json](examples/geburah-torment-create.json)。
  数据选择：[geburah-torment-selections.json](examples/geburah-torment-selections.json)。
  选择配置适用于本次已记录练度，不是所有队伍的通用依赖闭包。
- 种子 371、无手动 EX：原生隔离战斗和纯后台均在 3103 帧结束，结果为队伍倒下。
  3104 个逐帧状态、9 组观测字段全部匹配：战斗时钟/结果、实体、手牌、技能消耗、
  Buff、RNG/队列及已覆盖的场景对象。只排除进程内 SkillCardUniqueId。
- 后台加载原始 GameAssembly、baselib、metadata；该进程未加载
  `BlueArchive.exe` 或 `UnityPlayer.dll`。这不是实际游戏画面的整场对照，
  也不是全部隐藏状态/渲染回调等价证明；带 EX 和留出种子需另外验证。

逐帧参考与后台输出完成后，可流式检查，不改动原始轨迹：

```powershell
python tools/native-host/compare-frame-reference.py .local/reference .local/background --output .local/comparison.json
```

证据摘要：[20261204-raid-import-geburah.json](evidence/20261204-raid-import-geburah.json)。
