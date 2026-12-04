# BA 调轴 CLI

给一条不完整的手写轴或一段录像，用原生仿真补齐，再生成有释放对象、时机窗口和跨种子证据的脚本。项目内的 .agents/skills/ba-axis/SKILL.md 提供 AI 调轴流程。

## 启动

Windows x64 上解压此前的 [通用离线包](https://github.com/jackatls/ba-offline-simulator/releases/tag/offline-20261204)。以下命令在本项目或插件根目录运行。CLI 使用离线包自带 Python、场景快照和原生运行时。默认采用原版战斗路径。

~~~powershell
$pack = 'D:\BA-Offline-Windows-x64-20261204'
$py = Join-Path $pack 'python\python.exe'
$cli = 'tools\axis-cli\ba_axis.py'
& $py -B -X utf8 $cli --pack $pack doctor
& $py -B -X utf8 $cli --pack $pack show --scene raid-geburah-tm-52ex
~~~

### 从玩家的半条轴开始

~~~json
{
  "steps": [
    {"characterId":"16016", "atFrame":165},
    {"window":[270,320]},
    {"characterId":"10105", "window":[340,380],
     "targetCandidates":[{"characterId":"10007"},{"characterId":"16016"}]}
  ]
}
~~~

省略的角色从当前场景已采集编队找候选。省略的帧由前后记录约束。搜索优先试有证据的参考帧。对必须卡帧的动作使用 atFrame 和 lockFrame，指定帧无法提交就报告失败。带原生显式目标载荷的历史输入在记录的逻辑帧提交。场景决定真实阵容，没记下动作的角色也可以参加搜索。更换阵容时选择相应场景快照。

target 或 targetCandidates 支持 "auto"、{"self":true}、{"boss":true}、{"characterId":"10007"}、{"entityName":"原生物体名"} 和 {"world":{"x":0,"y":0,"z":0}}。实体名和编队角色必须在提交帧唯一解析。友好名称可以用顶层 names 指定，例如 {"10007":"真纪"}。证据报告里的释放对象对应原生提交目标；自动寻敌的实际对象和所有命中需要额外观测。

### 用 handoff 的视频初始化

适配 [handoff 的 Windows Desktop 分支](https://github.com/jackatls/ba-throw-e2e-handoff/tree/codex/windows-desktop-port/apps/total_assault_video_to_text_windows)，接口取自提交 8d272207bdd7741517179fedfbe9164cc34605b2。有软件输出的结果文件时直接导入；已有 Desktop jar 和模型时可调用它的无界面识别入口。

~~~powershell
& $py -B -X utf8 $cli --pack $pack init-video --scene raid-geburah-tm-52ex --input desktop-result.json --segment 0 --output draft.json
& $py -B -X utf8 $cli --pack $pack init-video --scene raid-geburah-tm-52ex --video fight.mp4 --desktop-jar desktop-all.jar --models runtime\models --segment 0 --output draft.json
& $py -B -X utf8 $cli --pack $pack init-video --scene raid-geburah-tm-52ex --bvid BV1shnG6AEiE --part 1 --desktop-jar desktop-all.jar --models runtime\models --segment 0 --output draft.json
~~~

含多场战斗时，按从零计数的 --segment 选择。若同一刀被转场切成多段，确认编队与倒计时连续后可写 --segment 1 --segment 2，按原片顺序合并，并在复核文件中写 "segments": [1, 2]。--clock 可以提供 [[视频帧, 逻辑帧], ...]，锚点之间插值，并用 HUD 倒计时读数兜底。输出是可修改的时间窗口。未识别角色及不可靠读数仍保留为待摸动作。角色置信度、录像位置、费用、血量和重定向识别结果作为证据，供 AI 复查。

### 结合原画面改轴并复测

先取得同一场录像的 Desktop 结果。回看编队页、首个能确认的出牌目标，以及转场前后第一张牌。把原画面能确认的差异写成复核文件，用同场景和同种子重跑原轴与修订轴。起手与动作可分别修改，便于定位原因。输入录像时可用 --video 或 --bvid 直接调用 Desktop。已有识别报告时可用 --input。

如果旧轴动作顺序已分叉，用 init-video --review 重建初稿，动作编号为 video-001 等，复核后再 tune 或 verify。技能接受时点自动对齐需要原生基线，适用于 retest-video。

~~~json
{
  "videoId": "识别结果的 video_id",
  "segment": 0,
  "startingHand": {
    "characterIds": ["16016", "10105", "20040"],
    "videoTimeSeconds": 2,
    "reason": "原画面编队页选定的三张起手卡"
  },
  "edits": [
    {
      "step": "ex-002",
      "videoFrame": 160,
      "target": {"characterId": "16016"},
      "reason": "原画面确认释放目标"
    }
  ]
}
~~~

也可用 resultSha256 代替 videoId；有旧轴哈希时传 axisSha256 以核对版本。只复测起手时省略 edits。只修出牌时省略 startingHand。动作复核的 videoFrame 须对应所选段中的单个识别事件。确认实际原生提交帧后可写 atFrame。要按录像中的**技能接受时点**对齐，用 alignAcceptedFrame 和校准后的 --clock，工具会扣除原轴原生接受延迟。倒计时转换只作粗定位；校准重放后默认容许两帧误差。

~~~powershell
& $py -B -X utf8 $cli --pack $pack retest-video --scene raid-geburah-tm-52ex --axis axis.json --input desktop-result.json --segment 0 --review checked.json --seed 371 --output runs\video-retest
~~~

改起手时，新轴写入原生队伍起手选择并在首张牌提交前读回实际手牌。video-retest.json 保存原录像标识、复核来源、手牌与接受帧读回、同帧血量首个差异及两次结算。before 子目录保留原轴和原生报告。修改后的轴重新校准自动重开阈值。

### 搜索和验证

~~~powershell
& $py -B -X utf8 $cli --pack $pack tune --scene raid-geburah-tm-52ex --input draft.json --seeds 371 1049 --holdout 609 932 --delays 0 2 5 --budget 120 --output runs\geburah
& $py -B -X utf8 $cli --pack $pack verify --scene raid-geburah-tm-52ex --input runs\geburah\axis.json --seeds 202612041 202612042 --delays 0 2 5 --output runs\followup
& $py -B -X utf8 $cli compare runs\geburah\verification.json runs\followup\verification.json
~~~

训练预算按候选 × 训练种子 × 输入延迟组合计数。候选按整条脚本输入成功数、通关数、最差和中位得分顺序排名。需要通关时加 --require-clear。优先试录入的参考时机，再用通用变异补未知演员、时机和候选目标。--max-extra 限制每条新增出牌数，省略 --input 可从空白起步。每个候选组完成后保存进度，带相同输入及参数用 --resume 继续。可用 --defer-holdout 推迟留出验证，确定方案后再恢复并发布留出结果。

冻结后另跑留出种子和扰动。得分写明原生胜负剩余帧或进度代理。测试延迟用帧数明示，真实操作延迟需要实测。出牌错位时报告保存已接受前缀和第一个失败动作。compare 按同种子、同扰动配对，显示首个演员、提交帧、接受帧或目标差异及各自终局进度。

- axis.json 是新 CLI 原生回放入口可执行的轴。
- axis.md 是按释放者、首选提交帧、最晚接受帧、释放对象名和实测帧整理的人用脚本。
- verification.json 保留各试跑证据、首错和指标口径。
- search-state.json 是搜索续跑状态。

### 随轴输出重开条件

新生成或修订的轴附带重开规则与校准状态。Windows 固定轴同样带有 restart，可以交给 vision-grind.cjs。未校准时保留出牌超窗与已确认低分等失败条件，双血量规则等好局和坏局实测后生成。

使用相同固定轴各录一份拟合和留出报告。vision-grind.cjs 的结果文件会保存战斗计时可信时的 Boss 右侧条数和左侧精确 HP。每份报告应包含实际达到目标和实际未达到目标的完整试跑。保留原始固定轴文件以核对哈希。

~~~powershell
& $py -B -X utf8 $cli restart-rules fit\result.json holdout\result.json --axis fixed-axis.json --min-fitness 39000000 --margin 1 --hp-margin 100000 --output grind-axis.json
~~~

示例数值按 Boss 和目标分替换。工具在拟合集自动选窗口、冻结两侧阈值，再查留出集。发生一次误重开好局时，导出的血量规则保持禁用。窗口采用从战斗倒计时换算的游戏帧。有需要可使用 --window 指定复核范围。原生 verify --sample-every 30 能输出精确 HP 轨迹，视频和客户端的条数证据单独采集。

Windows 屏幕配置及启动方法见 [循环凹分说明](../../portable-kit/tools/ba-control/GRIND.md)。

### 断点和分支

~~~powershell
& $py -B -X utf8 $cli --pack $pack break --scene raid-geburah-tm-52ex --input runs\geburah\axis.json --seed 371 --frame 6300 --output runs\point
& $py -B -X utf8 $cli --pack $pack branch --scene raid-geburah-tm-52ex --breakpoint runs\point\breakpoint.json --input tail.json --output runs\branch
~~~

选择前缀输入窗口已经全部结束的边界。break 返回该逻辑帧输入前的观测和可重演前缀。branch 的费用包含从开局重演这段前缀。CLI 用 method=prefix-replay 标记这个行为，进程快照恢复由 doctor.nativeSnapshotRestore 单独声明。

### 两刀验收

同一总力战关卡需要为两队分别提供完整场景快照和各自的用轴。先以单个种子、零延迟跑首队的 verify，再对第二队加 --carry-from first/verification.json。该入口适用于首战结算后仍存活的单实体、无部件续战 Boss。首刀证据来自原生结算和终局实体。

二刀通过原生 OnDamageUpdated 接收首队的累计伤害，并在出牌前回读剩余 HP、阶段、黄条。证据报告包含 raidCarry。仍需二刀原生 Clear 才通过。可借同名角色，但需分别核对实际编队、借人合法性和养成。不同阶段 Boss、多部件续战要单独验收。

## 后端演进

常驻进程可再开放有版本的 JSONL 命令 open、advance、observe、cast、result。原生接受事件回传请求帧、提交帧、接受帧、对象和费用。恢复与分叉使用相同帧边界。快速恢复验收覆盖至少两条不同的尾轴，分别与从头重演逐帧对照，吞吐量计入快照的保存、恢复和剩余帧执行。
