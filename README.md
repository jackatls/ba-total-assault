# 蔚蓝档案总力战：模拟、调轴与真实键鼠回放

当前分支 **`feature/offline-student-roster`** 提供 [Windows 离线换队说明](tools/native-host/ROSTER.md) 和 [270 人战斗数据包](tools/native-host/data/BA-Team-270-bank.zip)。解压数据包后是 `bank/`。已有本分支代码时，可在仓库根目录执行 `python -B tools/native-host/roster.py . --list` 自动校验并解压。没有原生运行库也能查询学生。离线跑局另需 20261204 版运行库，路径和校验值见换队说明。

下文保留 `feature/raid-axis-control` 的调轴开发记录。

私服部署、账号初始化、一键启动器和网络兼容请看 [`master` 分支的搭建说明](https://github.com/jackatls/ba-total-assault/blob/master/README.md)。本分支继承已有私服代码，后续打轴改动在这里独立提交。

**当前是开发检查点，尚未完成一条 62 步轴的纯视觉真实键鼠回放。** 已验证和未完成的部分如下，不能把模拟成功或发出点击当成实操成功。

## 当前进展

| 能力 | 当前状态 |
| --- | --- |
| 原引擎模拟与加速 | 已实现；盖布拉样例约 60 倍逻辑演算速度，依赖正在运行的匹配版本游戏进程 |
| 世界线分叉与对照 | 可从相同开局、种子和已接受输入重演模拟副本；不是任意帧恢复桌面 Unity 世界 |
| 游戏内输入回放 | 已有完成 62 步的记录；与 Windows 真实键鼠是不同输入后端 |
| Windows 真实键鼠 | 10 步探针全部匹配；两次 62 步尝试均在第 28 步后因转场停止 |
| 倒计时识别 | 已接入 timer_v10，固定轴按截图倒计时触发技能 |
| HP 图像识别 | 已选定 hp_current_v3 并固定来源与哈希；二进制下载、接入和当前 Steam 截图验收尚未完成 |
| 开场／中途动画跳过 | 尚未修复验证；Esc 可能打开 Skip? 确认框，不能当成暂停或已跳过 |
| 暂停与重开条件 | 待补齐纯视觉确认和完整回放验证；系统输入未触发结果页按钮的问题仍在排查 |

约 60 倍仅指特定样例的原引擎逻辑演算，不能当成前台录像或真实鼠标回放速度。Boss 机制、对象、Buff 与输入时序的完整等价尚未全部验证。

## 从哪里开始

| 入口 | 内容 |
| --- | --- |
| [控制 CLI](portable-kit/tools/ba-control/README.md) | 原引擎模拟、对象与效果观察、游戏内输入回放、接口和测试命令 |
| [真实键鼠回放](portable-kit/tools/ba-control/WINDOWS-REPLAY.md) | Windows SendInput、计时识别、固定轴、验收日志与修订方式 |
| [最新状态与下一步](portable-kit/tools/ba-control/BRANCH-STATUS.md) | 当前阻塞、分支范围、纯视觉要求及 HP 模型接入状态 |
| [AI 调轴 skill](skills/ba-axis-to-clicks/SKILL.md) | 从文字轴／视频事件生成点击计划，区分执行后端并验证结果 |
| [世界线与回溯说明](skills/ba-axis-to-clicks/references/branches.md) | 模拟 fork、开局参数假设与实际回放的能力边界 |
| [固定 Windows 轴示例](portable-kit/tools/ba-control/examples/geburah-fixed-windows.json) | 当前 62 步开发样例，尚非完整实操验收版本 |
| [实测汇总](reports/windows-replay-progress-2026-11-29.json) | 10/10、28/62 两次尝试及测试结果 |

获取本分支：

```powershell
git clone --branch feature/raid-axis-control --single-branch https://github.com/jackatls/ba-total-assault.git
cd ba-total-assault
```

已有检出目录可先保存本地修改，再切换分支：

```powershell
git fetch origin
git switch feature/raid-axis-control
```

先按照搭建说明使本地私服进入实际战斗，再按对应入口准备 Node 和依赖。原引擎模拟／游戏内控制桥使用 Frida；截图识别使用 ONNX Runtime。源码分支不是免安装的一键回放 ZIP，当前适配的客户端为 Steam `1.96.480345`，不能直接套用到未知版本。

## 两层调轴流程

1. **原引擎试轴**：在游戏暂停或结果页时创建独立逻辑副本，推演时机、目标和随机种子，保留各版本的输入与结果。
2. **真实画面实操**：固定完整六张起始牌顺序、窗口尺寸和目标坐标，通过 Windows 键鼠执行。最终实操目标是只靠画面判断倒计时、必要的 HP 和界面状态，按明确条件暂停、重开及跳过动画。

当前 Windows 示例仍启用了开发期只读后台验收；纯视觉结束确认、失败处理和重开流程尚未补齐。关闭 `verifyNative` 本身不等于这条流程已经完成。用户要求真实键鼠时，不以游戏内虚拟鼠标替代；游戏失去前台或按 F9 时停止输入，停止输入也不代表游戏已暂停。

每次分别记录输入发送、技能是否实际释放、完整轴是否执行、Boss 结果和结算。失败后保留首个分歧、另存修订轴，再正常重开重放，不在已经偏离的局面连续补点。

## 已选 HP 模型

采用私有仓库 `jackatls/ba-throw-e2e-handoff` 的 `hp_current_v3`，来源提交固定为 `8d272207bdd7741517179fedfbe9164cc34605b2`。它用真实截图与客户端字体、描边和布局的 Unity／NGUI 渲染数据微调，读取单张图中斜杠左侧的当前 HP。

上游已有真实截图回归 **107/107**、合成压力集 **174/512**；这不代表当前 Steam 画面准确率。文件大小与 SHA-256 见 [模型来源清单](portable-kit/tools/ba-control/hp-v3-source.json)。当前提交保存来源清单，不包含已可用的 HP 推理集成。

## 验证

在仓库根目录执行固定轴逻辑测试：

```powershell
node --test --test-isolation=none portable-kit/tools/ba-control/vision-timeline.test.cjs
```

当前 8 项测试通过，覆盖计时器门控、迟到停止、重复采样、隐藏 HUD 恢复及技能验收逻辑。这些测试不能替代真实窗口中的动画跳过、完整打轴或重复稳定性验收。
