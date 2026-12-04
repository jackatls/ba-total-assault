# Windows 循环凹分

运行由实测点击记录编译的固定轴。轴里携带 restart 字段。出牌超窗、目标画面有变化、实际结算低分都有相应记录。血量早退需要两套 OCR 在同一张战斗截图上确认。

实战读数是倒计时、当前 HP 和剩余血条数。原生报告的 GroggyPoint 是仿真内部的 Boss 黄条，只参与仿真诊断和多队续战交接。依赖黄条的检查点留在原生报告里。

## 复用 handoff 推理

固定版本为 Windows Desktop 分支的 8d272207bdd7741517179fedfbe9164cc34605b2。左侧精确 HP 用 HpCurrentV3Decoder，右侧剩余条数用 HpBarCountDecoder，非战斗过滤用 r54d 模型的卡槽、计时区和滚动时序。视频导入保留独立右侧读数、原始证据帧和置信度。在线短窗口与视频全片后处理使用同组模型，实时精度需要单独用真实录制验收。

该 handoff 提交的发布设置关闭了 HP。prepare_handoff_reader.py 在新的 worktree 启用两套 HP 读数并加入截图流入口。原 handoff checkout 保持原样。需要 64 位 JDK 17、handoff 已有的 Windows 构建依赖、模型资源和足够空间。

~~~powershell
python portable-kit\tools\ba-control\handoff-reader\prepare_handoff_reader.py D:\handoff D:\handoff-grind
cd D:\handoff-grind\apps\total_assault_video_to_text_windows
.\mvnw.cmd -s scripts\maven-settings.xml -B clean verify
.\sync-models.ps1
.\prepare-directml.ps1
~~~

确认 models/hud_v1 有 hp_slash.onnx、hp_slash_patch.onnx、hp_digit_length.onnx 和 hp_ranker.bin 的真实内容。可用同目录的 hp-v3-source.json 校验来源、大小和 SHA-256。

## 客户端配置

readerCommand 是当前检测器的进程参数数组。可启动 com.jackatls.bavideototext.AxisHudReader，位置参数为 models 目录、native 目录、数据目录及界面 profile。也可以接上已有实现同一协议的识别程序。输入每行携带 id、width、height、bgra。输出每行包含相同 id、screen、screenConfidence，战斗时附 timer 的 remainingMs/置信度和平行的 hp、hpBars。每种血量的 value、confidence 和 sampleId 都来自同一张截图。结果页需提供 result.clear、result.score 和置信度。

界面 profile 的 width、height 和 slots 尺寸必须匹配客户端。矩形使用 [左, 上, 右, 下]。可提供 timer 和 hp 矩形。hp 指整块 HP HUD，右侧条数裁剪由原识别器执行。templates 里的 skip_offer、skip_confirm、pause_menu、restart_confirm、result_clear、result_fail 对应当前客户端的辨识性截图裁剪，各提供 roi、image 和相似度下限。score 提供结算数值各数字裁剪位置和 0 到 9 顺序的数字模板。截图模版与点击位置均按实际布局校准。

grind.json 需要 maxAttempts、minScore、screenConfidence、timeoutMs、transitionTimeoutMs、readerCommand，以及 buttons 中的菜单按钮坐标。buttons 的键名为 skip_offer、skip_confirm、pause_menu、restart_confirm、result，坐标为对象 {x, y}。等待动画时停止出牌。仅在当前布局确认跳过按钮时才会点击；未知或未匹配的画面只等待。发生重开意图后，确认暂停、确认框，再等待接近满时间的开局。达标后停在结算画面。

~~~powershell
node portable-kit\tools\ba-control\vision-grind.cjs grind-axis.json grind.json GAME_PID runs\attempts
~~~

使用练习模式采集无血量早退的前几组完整战斗，按高低分对照生成规则并写入新的轴。采集模式可设 collectEvidence 为 true。已有规则时，默认只在重开窗口附近运行两套血量 OCR，选牌后的目标确认只复核画面和计时。先用留出记录和客户端截图确认模板、读数、跳过、菜单和结果。运行结果保存每次重开的截图读数、菜单轨迹和实际结算。F9 或窗口失去前台会终止输入。设备部署的实时识别及窗口点击须独立验证。
