# Windows 离线换队

## 在另一台机器补齐学生数据

已装好离线程序时，下载 [BA-Team-270-bank.zip](data/BA-Team-270-bank.zip)，解压到一个新目录。顶层是 `bank/`，从中可直接看到 `profiles.db`、`10122/` 和 `compressed/`。保留原目录，避免混用不同版本。用 `--bank` 指向这个新目录里的 `bank`。压缩包为 29,125,273 字节，SHA-256 为 `87300dec2d4c55e707ff77f11859dec8636093383a9be30f608ff0e6fa018ced`。内含 270 位学生的技能依赖、冻结战斗面板和关联数据，版本限制见下文。

新克隆此分支时，在仓库根目录用 Python 3.11 或更高版本运行以下命令。

```powershell
python -B tools/native-host/roster.py . --list
```

优先使用明确传入的 `--bank`，其后依次查找原采集目录 `.local/team-expansion-01/captured` 和根目录 `bank`。均不存在时，程序校验分支中的压缩包，解压并核对面板及 270 人清单，最后将完整目录放入 `.local/team-expansion-01/captured`。不会覆盖已有采集。自行解压时，263 人各自放在 `compressed/<ID>.zip`，另 7 人是展开的数字目录。

只有学生包时，`--list` 可列出 270 人。跑局还需要已有的 `.local/private-release/BA-Offline-Windows-x64-20261204.zip`，SHA-256 为 `efd60dace04b2096d0ac7a109715a0ef1211821694a92fcf4559706b1d62efc8`。该运行库未随学生包上传。已有完整 BA-Team 目录时，可把下面的点号换成 BA-Team 路径。

```powershell
python -B tools/native-host/roster.py . --scene raid-8 --replace 10007 10122 --plan tools/native-host/examples/roster-mika-second.json --output runs/mika-second
```

泳装未花的 `skillIndex` 写在 `steps` 的每个步骤中，和 `card`、`nativeInput` 同级。初始状态选 0 [直接攻击](examples/roster-mika-attack.json)，选 1 切换。切换后的下一次使用可以选 0 [攻击](examples/roster-mika-second.json)，也可选 1 [解除](examples/roster-mika-cancel.json)。编号依赖当前卡牌状态，其他学生的选项需查看各自的技能数据。

基于 `release/native-host-offline-20261204` 的 `d9149fc`。旧包里 85 个场景共用了两套队伍，合计 10 个不同学生。场景数量不能说明可换队的人数。新入口另读冻结的账号战斗面板和原生依赖库。

## 直接使用本机独立目录

双击 `Start.cmd`。回车试跑泳装未花，选 2 或 3 试切换后的攻击或解除，选 4 输入自己的队伍。查 `students.txt` 和 `scenes.txt`，按场景的真实队伍长度填写，先前排再后排。可以再选 1 至 3 张首选手牌。留空沿用原场景的原生起手逻辑。可拖入计划 JSON，空计划不主动提交 EX。运行结果在 `runs` 下按时间分开。

在独立目录用 PowerShell 可直接复跑。每次选择未使用的输出目录。

```powershell
.\Run.cmd --list
.\Run.cmd --scene raid-8 --replace 10007 10122 --plan examples/roster-mika-attack.json --repeat 2 --output runs/attack
.\Run.cmd --scene raid-8 --replace 10007 10122 --plan examples/roster-mika-second.json --output runs/second
.\Run.cmd --scene raid-8 --replace 10007 10122 --plan examples/roster-mika-cancel.json --output runs/cancel
.\Run.cmd --scene raid-8 --replace 10007 10122 --replace 20040 20008 --opening 10122 20008 16016 --plan examples/roster-mika-attack.json --output runs/opening
.\Run.cmd --scene multifloor-31124 --replace 10007 10122 --output runs/ten
```

`--replace 旧ID 新ID` 按原队伍一次性换人，允许交换。拒绝重复成员、错排、缺档或冲突的数据。不会把原成员的旧出牌计划套在新队上。首选卡通过战斗初始化时的 TeamSetting 传给原生逻辑。最终手牌看检查点中的 `cards.hand`。换队后手牌、费用、存活时间都可能改变，原始输入帧不满足时会报错。

多选卡在步骤中显式指定从零开始的 `skillIndex`。例子使用自动选目标和第 280、450 帧的原始输入。原生侧自行判断可用费用与接受时机。默认不替搜索控制器猜选项。队伍、技能等级、装备和依赖摘要见 `team.json`，场景、种子和计划摘要见 `scenario.json`。每局保存 `report.json`、`numeric-logs.json`、`checkpoints.jsonl.gz` 和输入记录。完成一局可能是败北或超时。

## 本机结果与边界

2026-12-22 最终包 [逐人 EX 结果](evidence/20261222-roster-ex.json) 为 270/270。每人单独跑一局，合计 757,696 帧。原生接受记录中 270 笔的角色均匹配，等级均为 5，实际费用范围 0 到 9。手牌按输入时刻核对，零费也必须有原生接受记录。该测试只验证初次 EX 的一条路径，未验证全部目标和伤害数值。

|场景|输入帧|独立局数|通过|
|---|---:|---:|---:|
|raid-geburah-tm-52ex|600|231|231|
|raid-8|400|35|35|
|raid-8|560|2|2|
|raid-8|320|1|1|
|raid-17|670|1|1|

独立 ZIP 在本机解压到另一个带空格的目录后，用内置 Python 经 Run.cmd 复跑切换再攻击。950 帧结束，两个技能记录、逐人统计与原安装目录一致。未在第二台机器复跑。

- [48 局逐队复核](evidence/20261222-roster.json)覆盖此账号 270 人。盖布拉 TM 1122107，种子 371，不主动释放 EX，600 帧记一次状态。逐局要求原生终局、实际成员与请求一致、未加载原游戏 EXE 或 UnityPlayer。
- [逐人 EX 计划](examples/roster-ex-matrix.json)使用多组场景和输入时机。每人独立开局，检查手牌、角色、技能接受记录、扣费和终局。只测每人至少一条输入，默认选项 0。首次统一使用第 600 帧时通过 223 人，39 人在该时刻不具备输入条件，8 人触发真实依赖缺失。保留失败日志，按真实手牌与费用选择其他可用窗口，用原生表补齐依赖后再测。不同场景数据不能合并成同场景通过率。
- 泳装未花是 10122，角色内部名 CH0294。直接攻击在第 282 帧扣 3 费，原生记录 EX 实际伤害 22,097。相同计划两次共各 950 帧，33 个状态检查点和逐人日志一致。切换再攻击分别扣 1、4，切换再解除分别扣 1、0。第 2 次卡的等级原样保留。大决战 2012207 与十人制约解除 31124 也做了换队试跑。
- 原版盖布拉队伍使用原 52 步计划跑满 7,200 帧，241 个检查点完整 JSON 与旧包一致。检查点采样间隔 30 帧，不能据此声称每帧都比较过。
- 本次基础运行库为 1.96.480345，补档来自 1.96.485453 的原生服务。验证的是这个冻结组合。尚未逐一对照新客户端每帧的数值、全部多段或选项、所有队伍与全部 Boss 组合。现有档案仅适用本机面板，潜能三个值均为 25。未验证的面板会中止。没有用其他服的近似表补缺。

## 从已有私有材料重建

源码独立提交。运行库、原表、账号字段、客户端会话及生成包都保存在本机。需要原始离线包 `.local/private-release/BA-Offline-Windows-x64-20261204.zip`，SHA-256 固定为 `efd60dace04b2096d0ac7a109715a0ef1211821694a92fcf4559706b1d62efc8`。下例在本分支的 `tools/native-host` 下执行，`$checkout` 指向有本机私有资料的工作目录。使用正常模式的 Python 3.13。

```powershell
$checkout = 'C:\bawork\ba-total-assault'
$bank = "$checkout\.local\team-expansion-01\captured"
$package = 'C:\bawork\BA-Team-new'
python -B package_roster.py $checkout $bank $package
python -B verify_bank.py $package "$package\bank" .\private-results
python -B verify_roster_ex.py $package .\private-ex --matrix examples/roster-ex-matrix.json --workers 2
```

`verify_bank.py` 可用 `--ids` 分组，重跑同目录会跳过已通过的学生。更新数据后须换新输出目录。逐人矩阵在新进程中独立跑局，共用只读场景文件，默认串行。增加 worker 需要足够内存。覆盖矩阵固定了已测的场景和输入，不能当作新场景泛化验证。完整对照用 `roster_evidence.py 包目录 单项测试目录 原版检查点文件 输出JSON 分组结果目录...`。单项测试目录名和检查内容见脚本。

## 重新采集时

此步骤才需要已授权的本机控制会话和私服数据库。控制端使用本分支的 `runtime-data.js`。另需已有的 `.local/geburah-tm-account-roster.json` 和 `.local/geburah-offline-v5/scenario/fixture.json`。使用全新目录，避免跨版本拼接。

```powershell
$bank = "$checkout\.local\new-student-bank"
python -B roster_profiles.py $checkout $bank
python -B roster_items.py $checkout "$bank\items"
python -B archive_students.py $checkout $bank
python -B summon_rows.py $checkout $bank
python -B additional_effects.py $checkout $bank --levels
python -B roster_entities.py $checkout $bank "$bank\dynamic\entityStats"
python -B trace_effects.py $checkout $bank observed --groups-file examples/roster-observed-groups.json
```

运行时动态请求可从独立宿主的依赖跟踪发现。用 `trace_effects.py $checkout $bank 名称 跟踪文件...` 收集候选组，或通过 `--group` 指定已观察到的组。此次还用到公开的查询清单 [observed-groups](examples/roster-observed-groups.json)。只读原生返回，记录缺失，切勿填造同名或低等级效果。部分字段本来就是空引用，`team.json` 中的 missing 只报告查询情况。

早期故障包括技能缓存容量不足导致行被淘汰、逗号分隔的嵌套组、累计效果的二次触发、掩体和屏障的属性、以及并发退出时的 DLL 锁。当前实现按实际库存注册效果并核对数量。原生表确认不存在的等级使用原生索引验证未命中。往缓存直接塞空值会错误地返回命中，已弃用。运行时文件独立暂存，避免 DLL 跨任务锁定。

### 多选 EX 等级复核

换队构建时，`student_team.py` 从各形态的 `CharacterSkillListExcel` 和 `SelectExSkillActionDAO` 联合取得多选入口和子槽。新加入的学生沿用自己的 EX 等级，保留已有值。原始场景未换人的部分不动。旧版已生成的编队需要重新构建。

仅检查牌面等级和出牌日志会漏掉子技能等级错误。可用 `python -B -m unittest test_roster` 检查跨形态映射，再核对 `team.json` 的 skills、输入的 skillIndex 和原生 effect_lookup。实测水着未花 10122 的两种形态覆盖槽 11 至 16，EX 5 级时攻击效果 `CH0294_Ex02_Effect01` 按 5 级加载。该验证未覆盖所有多选角色和客户端版本。
