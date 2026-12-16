# 跨 Boss 出牌回归与 B 站实战片段

2026-12-16，Windows x64，离线客户端数据 1.96.480345，种子 371。按模式和 Boss 去重后，28 组中 27 组带 EX 到自然终局。31 场完整用例全部核对了原生、R83 和 R85 的 2195 个观察点。6 组使用 B 站资料中的 8 笔出牌，其余只有单牌冒烟。EN0013 仅匹配前 300 帧。完整实战轴与多阶段覆盖仍待补齐。

| 模式 | 不同 Boss | 至少一笔 EX 到终局 | 其中有实战资料的组数 |
|---|---:|---:|---:|
| 总力战 | 14 | 13 | 3 |
| 大决战 | 11 | 11 | 2 |
| 制约解除决战 | 3 | 3 | 1 |

[原生与 R85 记录](evidence/r85-bosses.json)　[保留的 R83 比对](evidence/r85-retained.json)　[视频出处](evidence/r85-sources.json)　[重演入口](replay_boss_routes_r85.py)

## 这些结果验证了什么

按[关卡档案](evidence/20261204-highest-background-after-dependencies.json)中的模式与 Boss 组名首段建表。同一模式内不同装甲或地形只计算一次。优先有原生对照的最高难度，难度相同则优先较长的原生参考。已有档案的对照是无手动 EX 的战斗。此次有 EX 的原版对照来自重新运行的独立 native-direct。没有启动客户端。本批独立进程只检查正确性。

25 场通用单牌、6 场实战片段衍生用例都从开场跑到队伍倒下。每 30 帧和终局对照解压后的完整检查点、指令、原生实际出牌帧、伤害和结算。原生、R85 与 R83 三条路径使用同一计划和初始设置。共 31 个完整计划、33 次 EX。战斗实际更新逐帧执行。没有新测通关、多人队接力、所有地形、所有技能或全程逐帧等价。主速度基准和 7201 点等价记录见 [R85](UPDATE-R85.md)。

## 真实出牌依据

前三条来源用直连读取的作品简介，另两条复用 P1 已有原片分析。时刻和费用均属于所选片段。机器读数未做人审。未使用来源分数作为仿真成绩。保留原阵容面板，只取同角色在相应 Boss 的费用提示，不把缺少的角色映射成其他人。角色在各自的原生队伍 ID 中核对。需换初手时，仅在初始配置副本中填入允许的选牌列表，开局由引擎实际发牌，并校验手牌顺序。

| 来源 | 取用的动作 | 主机输入帧 → 原生接受帧 | 终局帧 | 差异与范围 |
|---|---|---|---:|---|
| [盖布拉 P1 第二队](https://www.bilibili.com/video/BV17GyWBBEb4/) | 3.6 费偶像玛丽、9.9 费泳装白子、9.9 费皋月 | 248→250、496→497、588→589 | 2850 | 1122108。只取前三笔。原队后续需要制服明日奈，当前队伍没有该角色。没有还原上一队的战况。 |
| [霍德 P1](https://www.bilibili.com/video/BV1NqYQzRETc/) | 第一根柱期间 5 费真纪 | 357→359 | 3479 | 68。参考是市街 TM，测试为市街 Lunatic，未复现此前的控场。 |
| [霍德 P1](https://www.bilibili.com/video/BV1NqYQzRETc/) | 同一笔 5 费真纪 | 372→374 | 3824 | 2073407。跨模式复用，室内弹力甲。 |
| [市街主教 P1](https://www.bilibili.com/video/BV1MQSvBuEKJ/) | 5 费泳装白子 | 357→358 | 3992 | 2041207。按黄甲的费用提示，难度不同，未强制原视频钟面时间。 |
| [市街大蛇 P1](https://www.bilibili.com/video/BV1k4AczeEoG/) | 原帧 163，3.5 费泳装白子 | 268→269 | 1550 | 1007。机读第二笔。没有上一笔露营晴，费用相同，时间不同。 |
| [赛特 P1](https://www.bilibili.com/video/BV1CryczuECT/) | 原帧 343，3.8 费泳装白子 | 196→197 | 2603 | 124 层十人五槽。机读来源为 112 层。 |

[记录器](record_cost_axis_r85.py) 首次运行在原生提交入口等到当前费用达到提示值。照常检查手牌、存活、冷却和实际费用。用原生自动瞄准，请求不绕过冷却，未开启战斗 AUTO。随后固定完整原始输入和提交帧，再用标准进程分别跑原版和加速版，校验两者和首次录制的观察点及实际出牌。视频中的手动目标、鼠标位置、成本变化前的操作序列尚未覆盖。现有 BV1N8gG6BEw1 识别结果与这批六人队没有相同出牌人，未拿它替代大蛇参考。

## 单牌冒烟和失败路线

通用输入取当前已冻结盖布拉计划第一笔偶像美弥。用该场景旧空轴中 3.6 费两侧的相邻采样估算合法帧，固定后交给两套引擎。最初照搬主轴第 165 帧在大蛇费用不足，另两场初始化缺少场景叠加数据。已从对应历史清单恢复场景依赖。角色表中 16016 是偶像美弥，10105 才是偶像玛丽。此处所有美弥输入都只算冒烟。

| 原生组 | 关卡 | 实际接受帧 | 终局帧 | 检查点 |
|---|---:|---:|---:|---:|
| Binah | 8 | 276 | 950 | 33 |
| Chesed_Outdoor | 1017 | 276 | 1171 | 41 |
| EN0005 | 88 | 276 | 2052 | 70 |
| EN0006 | 1111408 | 276 | 3168 | 107 |
| EN0010 | 1122108 | 250 | 2903 | 98 |
| EN0022 | 1141308 | 276 | 554 | 20 |
| Goz | 78 | 276 | 1072 | 37 |
| Hieronymus_Street | 1038 | 276 | 2634 | 89 |
| HoverCraft | 1102208 | 276 | 1132 | 39 |
| Kaitenger_Street | 1048 | 276 | 1188 | 41 |
| Perorozilla_Outdoor | 1058 | 276 | 1666 | 57 |
| ShiroKuro | 27 | 276 | 1721 | 59 |
| Binah_Outdoor_ElasticArmor | 2012407 | 276 | 1550 | 53 |
| Chesed_Outdoor_HeavyArmor | 2032207 | 276 | 1171 | 41 |
| EN0005_Indoor_HeavyArmor | 2093207 | 276 | 2053 | 70 |
| EN0006_Street_ElasticArmor | 2111407 | 276 | 2684 | 91 |
| Goz_Outdoor_LightArmor | 2082107 | 276 | 1881 | 64 |
| Hieronymus_Street_ElasticArmor | 2041407 | 276 | 3235 | 109 |
| HoverCraft_Outdoor_ElasticArmor | 2102407 | 276 | 1146 | 40 |
| Kaitenger_Outdoor_ElasticArmor | 2052407 | 276 | 1262 | 44 |
| Perorozilla_Outdoor_HeavyArmor | 2062207 | 276 | 3745 | 126 |
| ShiroKuro_Indoor_ElasticArmor | 2023407 | 276 | 1721 | 59 |
| EN0008 | 124 | 191 | 2603 | 88 |
| EN0009 | 10124 | 191 | 1308 | 45 |
| EN0011 | 30124 | 191 | 1624 | 56 |

- 68 与 2073407 使用美弥时，未加速原版在最后一次 660 帧采样后退出，关闭场地视觉方向仍失败。上表没有计入这两场。前述两条真纪用例跑到自然终局，美弥触发的故障仍需解决。
- 1131408 在第 274 帧请求美弥，276 帧接受。另建限长测试，三条路径均只到 300 帧，共 11 点，均标记未完成。完整测试在 300 帧检查点后遇到缺失的原生技能数据源。
- [查询诊断](absent_data_r85.py) 仅在隔离进程对照旧客户端原始 TryGetValue 查询。已有 EN0013BlueCorePassive03 无记录的证据。按完整键匹配这一条后，下一次查询是 EN0013RedCorePassive03，缺少同版本实测。保留原查询失败，未按名称或颜色推定。该诊断没有用于任何通过的测试或计时。无需重新触发故障即可复查归档。

## 复现

只核验公开记录需要 Python 3.13 和仓库文件。在 tools/native-host 执行以下命令。

```powershell
python.exe -B bilibili_sources_r85.py
python.exe -B verify_boss_routes_r85.py
python.exe -B replay_boss_routes_r85.py
python.exe -B -m unittest test_boss_routes_r85
```

实际复跑需本地 480345 运行时、历史场景配置和依赖，以及 R83 的 1007 原始命令和辅助库。下面的命令从归档的固定帧计划重建输入，不依赖视频或识别模型。可用 --stage 1122108 1007 等筛选。每套新库用新目录。所有用例默认单进程顺序执行，本次复查分 5 组独立执行，未统计速度。partial 组预期限长退出，只校验未完成状态和已有观察点。

```powershell
$local='C:/bawork/ba-total-assault/.local'
python.exe -B replay_boss_routes_r85.py --local $local --directory repeat-stock --native
python.exe -B replay_boss_routes_r85.py --local $local --directory repeat-r83
python.exe -B replay_boss_routes_r85.py --local $local --directory repeat-r85 --library "$local/r85-keys/fast85.dll"
```

重新取证还需要旧零输入观察文件、场景配置、原始 P1 分析和 R85 构建目录。原始诊断、来源和计划留在 r85-keys，保留版复跑在 r85-recheck。新的原生计时实验必须与这些核验分开执行。
