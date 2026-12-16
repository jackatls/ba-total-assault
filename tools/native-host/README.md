# 原生后台运行时：提取与验证实验

2026-12-15 [当前目标与验收条件](SIMULATOR-GOAL.md) 为独立运行、单核单局 7,200 帧热跑 50 毫秒以内。先核对实际整局和逐帧等价数据，再判断候选是否可用。

[R59 跨阶段原生分配](UPDATE-R59.md) 单核 72 局热跑中位数 1159.236 ms，12 局冷跑中位数 1261.303 ms。四批直接对照各 48 热跑，R58 和 R59 分别为 1173.134 和 1157.271 ms。独立进程两快两慢，同进程 16 对均更快。四条回放、12 对随机程序和分配顺序对照相符。保留 pools59 实验和 filters58 对照，默认 native。

[R60 出牌控制读取](UPDATE-R60.md) 逻辑核 10 固定轴 72 局热跑中位数 1131.560 ms，12 局冷跑 1219.1035 ms。独立进程直接对照各 48 热跑，R59 和 R60 分别为 1148.061 与 1145.182 ms，四批两快两慢。同进程 16 对及随机程序的 11 对热跑均更快。四条回放与 12 组搜索相符，保留 control60 实验入口、pools59 对照和默认 native。

[R61 实时属性读取](UPDATE-R61.md) 72 局热跑中位数 1126.247 ms，12 局冷跑 1224.500 ms。直接对照每版 48 局，R60 与 R61 分别为 1122.187 和 1125.811 ms。四批三快一慢，同进程 16 对中 12 对更快，未证实独立进程稳定获益。四条回放、12 组搜索和 989151 次新旧属性查询相符。保留 control60 对照，stats61 单独实验，默认 native。

[R62 光环重复效果检查](UPDATE-R62.md) 72 局热跑中位数 1124.255 ms，12 局冷跑 1212.198 ms。四批直接对照每版 48 局，R60 和 R62 分别为 1146.391 与 1139.551 ms。每局少分配 102244 个对象，四批中仅一批更快，同进程 16 对中 11 对更快。四条回放、12 组搜索和 164347 次判断相符。黑白未触发该路径。保留 control60 对照，aura62 单独实验，默认 native。

[R63 固定表初始化](UPDATE-R63.md) 72 局热跑中位数 1108.435 ms，12 局冷跑 1207.007 ms。四批直接对照每版 48 局，R60 和 R63 分别为 1104.914 与 1109.841 ms。独立进程两快两慢，同进程 16 对中 16 对更快。四条回放、12 组随机程序、逐帧分配序列和 28 组指令结构检查相符。保留 control60 对照，layout63 单独实验，默认 native。

[R64 引用列表读取与遍历](UPDATE-R64.md) 72 局热跑中位数 1132.140 ms，12 局冷跑 1218.627 ms。四批直接对照每版 48 局，R60 和 R64 分别为 1104.601 与 1128.230 ms。独立进程四批中 0 批更快，同进程 16 对中 2 对更快。四条回放、12 组随机程序、逐帧分配序列和 29429067 次逐次核对相符。保留 control60 对照，iter64 单独实验，默认 native。

[R65 空闲链表预取](UPDATE-R65.md) 三版交错与反序测量，每版 24 局热跑。R40、R60、预取版中位数依次为 1370.691、1114.388、1104.830 ms。预取版 4 局冷跑中位 1204.720 ms。相对 R60 的热跑中位耗时减少 0.858%，四组进程对比有三组更快。四条回放、12 组随机程序、分配序列相符。保留可选编译开关，默认 native。

[R66 效果键查询](UPDATE-R66.md) 72 局热跑中位数 1118.051 ms，12 局冷跑 1211.342 ms。四批直接对照每版 48 局，R60 和 R66 分别为 1129.349 与 1117.740 ms。独立进程四批中 2 批更快，同进程 16 对中 14 对更快。四条回放、12 组随机程序、逐帧分配差分和 508267 次逐次核对相符。保留 control60 对照，keys66 单独实验，默认 native。

[R67 六项组合](UPDATE-R67.md) 独立原生 48 局热跑中位数 1051.603 ms，8 局冷跑 1141.146 ms。直接对照每版 24 局热跑，R60 和组合版分别为 1103.791 与 1047.212 ms，耗时减少 5.126%。四条参考回放和 12 组随机出牌相符。默认 native，组合版单独启用。

[R68 被动整数条件](UPDATE-R68.md) 盖布拉独立原生 48 局热跑中位数 1053.883 ms，8 局冷跑 1136.103 ms。直接对照每版 24 局热跑，R67 和 R68 分别为 1046.989 与 1044.653 ms。每局少分配 172608 个对象，反序慢 36.564 ms，未证实稳定获益。四条回放、12 组随机程序与逐帧分配差分相符。保留 R67 实验对照，默认 native。

[R69 帧末计时器](UPDATE-R69.md) 独立单核全部 48 局热跑中位数 1034.656 ms，8 局冷跑 1118.837 ms。直接对照各 24 局，R67 和 R69 分别为 1041.367 与 1034.455 ms，两个顺序的中位数都略低。每局 904322 次计数合并，151 次到期保留原回调。四条回放、协程清理边界和 12 组随机出牌相符。保留 R69 实验入口与 R67 对照，默认 native。

[R70 两处集合遍历](UPDATE-R70.md) 独立单核 48 局热跑中位数 1024.620 ms，8 局冷跑 1114.779 ms。与 R69 同批各 24 局，耗时由 1045.523 降至 1026.448 ms。同进程 16 对中 14 对更快。每局少分配 44442 个枚举器。固定轴 7201 点、另外三条回放和 12 组随机出牌均与基准一致。保留独立实验入口，默认仍为 native。

[R71 两类效果到期检查](UPDATE-R71.md) 单核 8 局冷跑中位数 1104.980 ms，全部 48 局热跑中位数 1017.484 ms。直接对照各 24 局，R70 和 R71 为 1030.297 与 1015.111 ms。进程内 16 对中 14 对改善，混合两次启动后中位数反而较高。每局少建 66514 个托管对象。固定轴 7201 点、三条跨种子回放及 12 组随机出牌相符。保留 R71 实验入口、R70 对照和默认 native。

[R72 协程启动、停止与空队列](UPDATE-R72.md) 单核 8 局冷跑中位数 1084.153 ms，全部 48 局热跑中位数 993.707 ms。直接对照各 24 局，R71 与 R72 分别为 1039.184 和 986.345 ms。同进程 16 对中 14 对改善，配对差值中位数 13.339 ms。固定轴 7201 点、另外三条回放、12 组随机出牌和协程清理摘要通过核对。常规分配记录触发回退，独立诊断确认每局热跑减少 36187 个对象。保留 R72 实验入口及 R71 对照，默认 native。

[R73 集合接口查找](UPDATE-R73.md) 单核 8 局冷跑中位数 1077.054 ms，全部 48 局热跑中位数 993.530 ms。同批各 24 局，R72 和 R73 分别为 1010.107 与 999.612 ms。独立进程一慢一快，同进程 16 对均提速，配对中位数节省 14.310 ms。主轴 7201 点、另外三场回放、12 组随机程序、两组无 EX 跨模式回放及 8669648 对实际调用相符。29 处中 6 处无真实覆盖，仅保留实验入口，默认 native。

[R74 位置中心的四处查找](UPDATE-R74.md) 单核 8 局冷跑中位数 1076.395 ms，全部 48 局热跑中位数 987.031 ms。直接对照各 24 局，R72 与 R74 分别为 1008.115 和 985.652 ms。交错和反序均改善，同进程 16 / 16 对更快，配对差值中位数 20.349 ms。主轴 7201 点、三条其他回放、12 组随机出牌、两组无 EX 回放和全部 29 处的 8669648 对调用相符。保留四处实验版，默认 native。

[R75 被动更新与整数求值](UPDATE-R75.md) 单核 8 局冷跑中位数 1054.692 ms，全部 48 局热跑中位数 976.415 ms。同批各 24 局，R74 和 R75 分别为 992.377 和 971.281 ms。同进程 16 / 16 对改善，配对中位数节省 19.550 ms。独立记录每局热跑少分配 281562 个对象。固定轴 7201 点、三条其他回放、12 组随机程序、两组无 EX 回放及 590674 对被动更新和条件返回事件相符。默认 native。

[R76 选敌排序的临时对象](UPDATE-R76.md) 单核 8 局冷跑中位数 1042.660 ms，全部 48 局热跑中位数 963.194 ms。同批各 24 局，R75 和 R76 分别为 962.534 和 958.227 ms。同进程 14 / 16 对更快，配对中位差 6.755 ms。单独记录热跑每局少分配 38622 个对象。固定轴 7201 点、三条其他回放、12 组随机程序、两组无 EX 回放及 95332 次选敌排序列表相符。默认 native。

[R77 连续推进帧末计时器](UPDATE-R77.md) 单核 8 局冷跑中位数 1039.190 ms，全部 48 局热跑中位数 969.553 ms。同批各 24 局，R76 和 R77 分别为 981.935 和 948.099 ms。同进程 15 / 16 对更快，配对中位差 14.307 ms。两段协程循环热跑累计时间中位数从 58.853 降到 44.874 ms。固定轴 7201 点、三条其他回放、12 组随机程序和两组无 EX 回放相符。默认 native。

[R78 同一角色的运动判定](UPDATE-R78.md) 单核 8 局冷跑中位数 1033.570 ms，全部 48 局热跑中位数 949.752 ms。同批各 24 局，R77 和 R78 分别为 955.739 和 948.849 ms。同进程 15 / 16 对更快，配对中位差 6.954 ms。旧 R41 路径单独接到 R77 上的配对中位差为 7.285 ms，新增几何复用的独立整局收益尚未证实。主轴 7201 点、三条其他回放、12 组随机程序及两局 1724934 次处理器实例对照相符。默认 native。

[R79 整数集合查询](UPDATE-R79.md) 第二版单核 8 局冷跑中位数 1011.667 ms，全部 48 局热跑中位数 931.056 ms。与 R78 同批各 24 局，R78 和第二版分别为 947.994 和 928.960 ms。同进程配对 12 / 16 对更快，差值中位数 7.242 ms。单独计时集合查询每局累计中位数减少 2.721 ms。第一版独立进程未稳定获益。两版各核对主轴 7201 点、其他三条回放和 12 组搜索。保留 R78，默认 native。

[R80 批量写回对象总数](UPDATE-R80.md) 单核 8 局冷跑中位数 1029.909 ms，全部 48 局热跑中位数 940.466 ms。同批各 24 局热跑，R79b 为 944.207 ms，R80 为 945.569 ms。同进程 6 / 16 对更快，差值中位数 -1.115 ms。每局少约 102 万次统计写回，独立进程两组都没有提速。主轴 7201 点、其他三条回放及 12 组搜索对齐。保留 R79b 作为实验基线，默认 native。

[R81 泛型静态读取](UPDATE-R81.md) 单核 8 局冷跑中位数 991.938 ms，全部 48 局热跑中位数 915.705 ms。与 R79b 同批各 24 局热跑，R79b 为 945.130 ms，R81 为 915.753 ms。同进程 15 / 16 对更快，配对中位差 27.979 ms。九个方法热局共 680093 次读取。主轴 7201 点、其他三条回放及 12 组搜索对齐。保留 stack 作为下一轮实验候选，默认 native。

[R82 实时属性查找](UPDATE-R82.md) 单核 8 局冷跑中位数 990.740 ms，全部 48 局热跑中位数 900.202 ms。与 R81 同批各 24 局，R81 为 927.176 ms，R82 为 903.377 ms。同进程 16 / 16 对更快，配对中位差 14.557 ms。仅扩大调用范围的收益不稳定。主轴 7201 点、三条其他回放、12 组搜索及大蛇城区 TM 和野外 Lunatic 空轴对齐。逐笔核对 1334954 次查询，零差异。15 处调用有 3 处未触发。默认 native，保留 R81 对照。

[R83 效果事件类型名摘要](UPDATE-R83.md) 盖布拉 TM 单核 8 局冷跑中位数 958.262 ms，全部 48 局热跑中位数 884.039 ms。独立进程同批各 24 局，R82 为 890.268 ms，R83 为 885.894 ms。两组方向不一致。同进程 16 / 16 对更快，配对中位数省 27.6955 ms。独立分配探针每局少建 45360 个对象。逐笔比对 113609 次摘要，零差异。固定轴 7201 点、三条其他回放、12 组搜索和大蛇两条空轴均匹配。默认 native，保留 R82 对照。

[R84 实体移除队列](UPDATE-R84.md) 保留 R83 作为提速基线。R84 独立 8 局冷跑中位数 962.582 ms、全部 48 局热跑 870.300 ms。同批各 24 局，R83 用时 873.154 ms，R84 用时 880.864 ms，交错和反序都较慢。同进程 10 / 16 对改善。移除阶段单独测量从 16.5976 降到 11.2759 ms。逐帧主轴、另外三场、12 组搜索和大蛇两条空轴对齐。641676 次队列检查、84418 次移除记录无差异。光束队列只测到空队列。

[R85 技能字典查询](UPDATE-R85.md) 保留 R83。盖布拉 TM 同批各 24 局，R83 热跑中位数 861.749 ms，R85 为 860.869 ms。两批方向相反，进程内 10 / 16 对变快。每热局少建 36131 个查询键，490052 次逐笔核验零差异。R85 独立 8 冷中位数 954.151 ms、全部 48 热中位数 874.553 ms。固定主轴 7201 点、另三场、12 组搜索和两场大蛇空轴均对齐。

[R86 与 R87 计时器重构](UPDATE-R87.md) 保留 R83。R87 每次收集四项，热局 96.16% 的常规递增进入列式计算。8 局冷跑和 48 局热跑中位数为 962.266 与 878.626 ms。同批各 24 热，R83 为 894.853 ms，R87 为 881.953 ms。独立进程两批略快，进程内仅 6 / 16 对更快。主轴 7201 点、三条其他回放、12 组搜索与 31 场跨 Boss 完整用例对齐。EN0013 仍仅验 300 帧。下一步优先验证跨帧持有的实体状态和外部写入同步，同时降低观测与回收成本。

[R88 跨帧实体表与三类更新重构](UPDATE-R88.md) 保留 R83。角色、战斗物件和被动生成器已在原生整局内试跑。R88 8 冷中位数 978.143 ms，48 热中位数 893.612 ms。同批 R83 与 R88 各 24 热为 886.077 和 893.612 ms，进程内完整对照仅 7 / 16 对更快。主轴 7201 点、三条回放、12 组搜索和跨 Boss 31 场完整用例匹配。被动生成器 121932 次在表变化后仍能接上前一轮，战斗物件两次时钟不一致。下一步跨结构变化维护对象索引，核对组件写入和目标查询的真实依赖。

[R89 跨系统列表内核](UPDATE-R89.md) 保留 R83。新实现同批 24 热 895.338 ms，R83 为 891.483 ms，配对 4 / 16 更快。记录每热局 5437638 次列表操作的顺序摘要和 746 组调用来源，冷局 756 组。主轴 7201 点、另三场、12 组搜索与 31 场完整跨 Boss 用例对齐。停止列表入口微调，按整条调用链选择算法重构范围。

[R90 跨系统重构范围](UPDATE-R90.md) 已修复部分调用栈截断，使用子集和变换比较 65536 种范围组合。优先重写整帧数据流，先接效果、角色、决策、光环和被动，同时削减观测、日志、回收。停止只改外围分派、单一容器或单条指令的独立迭代。先做整局快筛，有收益或实际改变大块执行路径的候选再做全套验收。采样覆盖不作为提速。

[R91 整帧调度与 R92 角色状态列](UPDATE-R91.md) 保留 R83。同批各 24 热，R83 为 876.589 ms，R91 为 892.600 ms。两批均未提速。R91 独立 8 冷中位数 955.240 ms，全部 48 热 883.889 ms。主轴 7201 点、三条其他回放、12 组搜索和跨 Boss 31 个完整用例对齐。R92 两个热局每局观测到 304 次引用稳定时的标量变化。下一步深入多系统共用的条件、实体筛选和效果执行，验证内部状态失效和可观察写入，不能仅按组件地址复用结果。

[跨 Boss 出牌回归](BOSS-ROUTES-R85.md) 按模式和 Boss 去重后，28 组中 27 组带 EX 到自然终局。31 场完整用例全部核对了原生、R83 和 R85 的 2195 个观察点。6 组使用 B 站资料中的 8 笔出牌，其余只有单牌冒烟。EN0013 仅匹配前 300 帧。完整实战轴与多阶段覆盖仍待补齐。

[R58 原生目标筛选](UPDATE-R58.md) 盖布拉 72 局热跑中位数 1167.335 ms，12 局冷跑中位数 1258.924 ms。相对 marks55 的四批直接对照两快两慢，合并每版 48 热跑耗时减少 1.994%。进程内 16 对中 14 对更快。四条回放、12 对随机出牌和 3473172 次判断相符。filters58 作为实验候选，保留 marks55 对照，默认 native。

[R57 小对象批量领取](UPDATE-R57.md) 四批直接对照每版 48 局热跑，中位数 marks55 为 1199.888 ms，reserve57 为 1201.378 ms。只有一批更快。四条回放、12 对搜索及逐笔分配顺序对照相符。保留 marks55，默认 native。

[R56 逐帧分配诊断](UPDATE-R56.md) 两版冷跑对应相符，四局热跑的 2714685 笔分配顺序相符。闭包与 Predicate 占对象数 33.36%。正式延迟沿用 R55。

[R55 原生页标记](UPDATE-R55.md) marks55 正反序直接对照每版 24 局热跑，中位数从 1206.245 降至 1165.821 ms，节省 3.351%。四条回放和 12 对搜索程序匹配，其中 2 对无效。48 局候选热跑总中位数 1169.104 ms。保留实验入口，默认 native。

[R54 原生协程遍历](UPDATE-R54.md) steps54 对 joint51 四批直接对照中三批更快，每版 48 局热跑的中位数从 1276.517 降至 1202.155 ms。修正了强制回退时的条目传递错误。四条回放、12 对随机程序、协程列表边界和强制回退核验相符。保留 steps54 作为候选，默认入口不变。

[R53 重叠开销](UPDATE-R53.md) 已采样 joint51 和 templates52。前者光环和目标筛选去重后占原生批次 CPU 样本 17.76%，协程启动、更新和后处理合计占 14.24%。继续使用 joint51。下一步核验协程与技能实体创建中的重复工作。

[R52 效果模板查询](UPDATE-R52.md) 四批直接对照中，joint51 与 templates52 每版各 48 局热跑，中位数为 1231.844、1263.739 ms。每局减少 206,008 个托管对象，独立进程未稳定提速。四条回放与 12 对随机程序相符，包含 3 对无效程序。保留 joint51，模板版仅供实验。

[R51 实时状态和阵营查询](UPDATE-R51.md) 已接入 search-native.py 的 query51 与 joint51 可选配置。后者在盖布拉 TM 7200 帧两批完整热跑中位数为 1271.489 和 1237.132 ms。两个配置通过四条原生对照，另核验了组合版在两个新种子上的八条随机程序回放。

[R50 原生更新跨阶段采样](UPDATE-R50.md) 对照 R40 与 R49 的分配、光环和目标选择开销。诊断组不计入正式速度。

[R49 编译版状态读取](UPDATE-R49.md) 将正式计时中的观测等开销降到约 22–23 ms。两轮整局中位数 1331.601、1312.803 ms，四条原生对照及搜索评分通过，仍未达 50 ms。

[R48 组合与分配来源](UPDATE-R48.md)、[R47 内容哈希](UPDATE-R47.md)、[R46 观测开销](UPDATE-R46.md) 及 [R45 跨阶段采样](UPDATE-R45.md) 均有真实整局对照和四条原生回归。R40 both 继续作为固定对照。

2026-12-12 [R40 单核 Update 实测与复跑](UPDATE-R40.md)覆盖被动更新、跨实体位置计算、观测和搜索入口。两批 7,200 帧热跑中位数为 1,256 和 1,359 ms。默认配置保持不变。

2026-12-04 新增：[总力战场景资源批量缓存与盖布拉 TM](RAID-IMPORT.md)。已实测导出当前总力战表的 515 项资源；盖布拉指定六人队伍的无 EX 原生参考与后台通过 3104 帧、9 组字段对照。资源导入与每个 Boss 的完整机制验证分开记录。

2026-12-04 新增：原生常驻进程池、随机程序与 `alns_uniform` 实际搜索基线，参见 [SEARCH.md](SEARCH.md)。该阶段只使用 CPU；新搜索轴的手动 UI 复现仍未验证，目标值是通关后的剩余原生帧数，不是官方分数。

## 2026-12-03 的两个目标

1. 抽离可脱离 `BlueArchive.exe` 运行的纯后台程序，保留原生战斗计算和本场所需数据；通过原生对照后再称为等价模拟器。
2. 在等价基础上尽可能加速。测量冷启动、初始化、逐帧计算、观测和总耗时；优化必须通过同配置、同种子对照及未参与优化的种子验证。

阶段代码及时提交到 `feature/raid-axis-control`。本地提取的客户端二进制、游戏资产、初始配置、会话信息和密钥保留在被忽略的 `.local/`，不随源码发布。

## 当前边界

已在 Windows Server 2022、Python 3.13.17 上单独加载原始 `GameAssembly.dll`、`baselib.dll` 和 metadata，初始化 IL2CPP。这个 Python 进程不加载 `BlueArchive.exe` 或 `UnityPlayer.dll`。唯一已补充的 Unity 环境接口是 `Application.dataPath`，返回本地数据目录；没有替换战斗、随机数、时钟、伤害或技能算法。

**独立后台已经跑通原生战斗，完整等价与极致加速目标尚未完成。** Binah Hardcore、种子 876、三次 EX 的 2756 个逐帧状态已与客户端原生基线精确对照，包含初始牌/补牌/费用、输入接受记录、角色状态、属性 Buff/状态/DoT（含支援角色）、完整战斗 RNG 状态、逻辑时钟及延迟效果托管载荷。留出种子 314159 的 2904 帧通过角色/牌组/输入记录、RNG/时钟与延迟效果载荷对照；种子 17 的原轴抽牌失败也一致复现。白黑双阶段、三次 EX 及所选场上对象也已通过下文列出的对照。未完成全部隐藏效果载荷、更多 Boss 和机制分支、真实 UI 操作与跨分辨率验证。已经恢复真实开局配置并逐字段回读：245 个节点、1,023 个字段、821 个标量、49 个数组通过。恢复配置不等于恢复任意帧快照。

目前已调用原生代码加载本场关卡网格、节点层、阶段和障碍物资源，并从运行中的客户端导出角色、武器、阵型、战斗常量等所需数据。部分小表暂时完整保留，**尚未证明依赖集合最小**。新 Boss 使用同一原生引擎和相应数据闭包，但仍需单独验证机制覆盖，不能根据 Binah 的结果推断全部 Boss 等价。

数据仓库仅调用构造器是不够的：未加载的原生仓库可能返回空值，导致机制被静默跳过。后台启动必须调用原生文件仓库的 `Load` 并检查 `LoadComplete`，后续还要核对所有缺失查找与原客户端是否一致。缺失依赖不能补成零值或空实现。

## 真实 UI 输入诊断（尚未完成等价验证）

`capture-input-audit.cjs` 只读记录暂停中的真实客户端战斗，调用者另行通过 UI 恢复和出牌。它记录每次原生 Battle.Update、Unity EventSystem.Update、逻辑帧率、子弹时间、时间缩放，以及技能 `ReceiveInput` 入口的八项原始字段：InputPosition、GuidePosition、GuideDirection、AutoTargeting、IsAutoUse、IsIgnoreCoolTime、IsEmpty、SelectTargets。目标列表保留顺序及 null/空数组区别。探针覆盖启动时手牌和牌库的具体类型与基类；不保证之后新建的其他技能类型已覆盖。

```powershell
# 客户端必须已有暂停中的战斗，且处于窗口模式。
node tools/native-host/capture-input-audit.cjs .local/live-input-audit 60
node --test tools/native-host/input-audit-report.test.cjs
```

录制有时间、帧数和输入条数上限，停止时解除探针并释放保活句柄。输出保留代码哈希、初始状态、两种帧采样、原生输入、技能接受事件及错误；当前磁盘上的 agent 源码哈希必须与已加载控制桥一致，否则拒绝录制，需重启控制桥。每次已接受技能必须有不同的、先于它的对应输入记录；这只是事件覆盖检查，不证明完整输入或战斗等价。暂停期间没有技能事件也不能算出牌验证通过。探针耗时一律属于诊断开销，不参与速度成绩。

2026-12-04 的一次真实 UI 诊断使用 960×540 窗口，原生逻辑帧率为 30，渲染目标为 32。Pina EX 的原生接受事件发生在逻辑帧 733、Unity 帧 1017665，费用为 4。选择技能期间捕获到 68 次子弹时间采样，时间缩放约 0.2；普通推进时约 1.3。渲染目标值不能直接当作实际渲染帧率。这次旧探针只挂基类方法，漏掉具体角色卡的重写方法，**没有捕获到调用前的输入载荷**；后续已补上具体类型探针，但新一轮战斗在四帧后结束，未验证新的入参捕获。

战斗结束后，原生 Pina 卡保留的 InputInfos 中 InputPosition 为零向量、GuideDirection 非零、SelectTargets 为 null，与当前后台便捷目标接口的构造方式不同。**这是调用后的保留值，可能已被原生逻辑修改，不能当作调用前载荷**。因此不能据此宣称便捷接口与 UI 完全等价，下一步仍需重新捕获调用前载荷并完善原始输入重演。

同次诊断还发现 UI 相机短暂不存在会使出牌后的状态读取报错，掩盖已经接受的技能事件。现在逻辑状态继续返回，并显式标记 `pointError`；选牌阶段遇到该错误仍拒绝点击。49 项相关测试通过。客户端重启后，Windows Server 的 VP9 解码缺失通过仅转换两段启动视频暂时绕过：原件及哈希保留在本地，分辨率、帧数和全部 PTS/帧持续时间核对一致，画面像素不声称无损。原生战斗代码和战斗资源未因此替换。当时已进入大厅，但平台服务输入层阻止交互；后续解除方式见下节。详细成功、失败与未验证边界见 `evidence/20261204-live-input-audit.json`。本轮没有新增速度或搜索成绩。

### 后续实测：真实调用前入参与无客户端进程运行

平台输入锁已定位到原始 `CallCommunityToy` 打开社区窗口。调用 SDK 的正常 `NPA.Toy.CloseCommunity` 后，异步关闭回调解除 PlatformService 输入层，随后通过正常 UI 重新进入编队与战斗；没有直接改写输入锁。

新一轮 Pina 出牌实际被接受，但探针调用了该版本不存在的实体 `get_Battle`，因此记录失败。现在按绑定战斗卡牌管理器中的实际手牌/牌库对象筛选，每次调用重新取成员。修正后，真实 Tomoe EX 在逻辑帧 **1795**、Unity 帧 **54268** 捕获八项调用前字段，在逻辑帧 **1797**、Unity 帧 **54270** 被接受，费用 3。InputPosition 与 GuidePosition 不同，GuideDirection 为 `(0,0,1)`，SelectTargets 依次为 Tomoe、CH0141、Pina；这是一份真实多目标输入，不能缩减成一个实体 ID。录制窗口为 960×540，逻辑帧率 30，渲染目标 60，包含 70 次子弹时间采样。没有探针错误或事件缺口。目标帧率仍不代表实测帧率，也未由一次出牌证明整场 UI 等价。

实际隔离检查在探针保持激活期间，让同进程另一场原生战斗释放 Pina EX；该技能在隔离帧 348 被接受，真实 UI 探针记录 0 输入、0 逻辑更新，真实战斗继续暂停在 1826 帧，前后完整返回状态一致。该检查验证本次战斗归属筛选，没有证明所有后续生成的卡牌类型都覆盖。

客户端内原始输入接口现已完整跑通白黑三 EX、种子 314159。将本次导出的初始配置交给独立后台，**3589 个逐帧状态**在 battle、logicState、entities、summary、cards、skillUses 六组字段上精确一致，接受帧为 348、702、1102。最初直接与旧会话参考比较时卡牌全局唯一 ID 不同，该失败记录保留；改用同一初始配置后精确通过，没有在比较时删除 ID。此测试使用已有隔离轴，未重演上述真实 Tomoe UI 整场战斗，也未重复验证九组字段。

此外，正常退出游戏后，从 `C:/Windows/Temp` 启动 v2 场景包，独立进程完成两轮白黑三 EX。运行前后检查均没有 BlueArchive 客户端进程，宿主未加载 BlueArchive.exe 或 UnityPlayer.dll；每轮 13 个检查点通过既有九组字段参考，共 26 点。该次私服仍运行，不能把它描述为停服测试；前后进程检查也不是持续进程监控。完整时间轴、源码/包哈希、失败及成功日志留在本地，公开索引见 `evidence/20261204-ui-input-capture.json`。52 项相关 Node 测试通过。本节没有新增搜索或速度成绩。

### 真实整场录制原型与发现的方向差异

`capture-live-reference.cjs` / `live-reference.js` 是独立的实验录制器，接替普通控制桥；窗口模式下可从编队/大厅、暂停战斗或结果界面布置录制，进行中的战斗必须先暂停。它从下一次原始 wrapper.Initialize 的调用前导出配置，在 Begin 后记录卡牌全局计数器及第 0 帧，随后只读记录原生 Update 后的六组状态、逻辑/Unity 时钟与原始技能输入。它不调用 Battle.Update，不修改开局或技能。操作仍通过正常 UI 进行；不要同时运行隔离模拟。输出配置含本地 Raid 信息，整个输出目录禁止提交。

```powershell
# 在编队或暂停界面执行；在另一个进程使用正常 UI 重试/开战。
node portable-kit/tools/ba-control/control.cjs stop
node tools/native-host/capture-live-reference.cjs .local/real-live-reference
# 录制结束后仍保留控制桥；不再需要时停止并恢复普通桥。
node portable-kit/tools/ba-control/control.cjs stop
node portable-kit/tools/ba-control/control.cjs start
```

若无人值守启动录制器，使用 `Start-Process -WindowStyle Hidden`，避免弹出终端干扰聊天。录制器只绑定下一场新 Battle，必须确认它属于真实场景；中途再次初始化、帧缺口、超出上限或读取错误均记录失败。当前只挂已知基类、CharacterSkillCard、SupportSkillCard，尚未完成全部类型与生命周期覆盖。调用前原始输入记录还标记是否处于 Battle.Update 内；不能把帧内输入擅自移到两帧之间重演。逐帧记录会增加诊断开销，不能用该运行计性能。

本地原型已实际录完 Binah Hardcore、种子 **842** 的真实 UI 战斗。开局三张牌为 16019、26011、26016，诊断控制器等待的 Pina 不在手牌，因此没有强行出牌，最终成为无 EX 基线。双方均在第 **3002** 帧 Clear。使用调用前配置与同一卡牌计数器独立重演，完整记录 **3003** 个状态；六组字段比较在第 **2666** 帧首次失败：Boss 的 Direction 不同，差异持续到 2807 帧，共 **142** 帧。其他所比较字段，包括初始牌、费用、位置、血量、行为和结局一致；没有因此忽略方向字段或宣布等价通过。

该次录制尚未证明真实 UI 出牌重演、多分辨率/帧率等价或完整内部状态一致。原生负例与录制器源码哈希见 `evidence/20261204-real-ui-direction-gap.json`。随后已用公开启动器录制另一场练习战斗，并定位、补齐所测方向写回，见下节。

### 场地视觉回调对逻辑方向的写回

给录制命令加 `--trace-directions` 可观察 Boss 的 BattleEntity.set_Direction、Body2D.set_Forward 调用栈，以及两次逻辑 Update 之间的方向变化。种子 **895** 的真实练习战斗录制了 2934 个状态，第 2666 帧再次出现相同差异。调用栈定位为 GroundCommandForceMoveToGroundPoint.Execute → VisualizeDelegate → GroundCommandForceMoveToGroundPointVisual.Visualize → CharacterVisual.SetDirectionImmediately → 原生方向 setter。整个调用发生在 Battle.Update 内；本次没有观察到两次逻辑 Update 之间的方向变化。画面层因此含有必须保留的逻辑副作用。

`run-battle.py --ground-visual-directions` 默认关闭。启用后，`ground_visual.py` 对当前 GroundStage 的对应命令安装托管委托，由原始 Execute 在原时机触发；目标角色列表、目标点、方向均读取原始命令状态，最终调用原生 set_Direction。它移植的是通用回调中的写回条件和调用，**没有复用完整 Visualize 画面方法**，也没有写入 Boss 名称、特定帧或方向常量。非瞬移命令不产生写回，与所审计原方法一致；该方法本身没有在此处检查 UseGroundPointDirection。缺失角色列表、目标角色或原生方法、委托参数不符、回调异常、已有委托被覆盖以及 GroundStage 更换都明确失败。尚未实现异步画面角色创建的等待语义，也未审计所有其他视觉回调。

最初直接用 ctypes 地址构造托管委托，在首次回调时使独立测试进程异常退出，失败日志保留。当前使用真实 MethodInfo 建立委托，再设置回调入口；每个绑定在开战前实际调用一次、验证参数身份，测试调用不执行方向写回。结束后解除绑定，再释放本轮对象。代码未修改客户端进程或原始 DLL。

实际结果：种子 895 的 native-direct、native-batch 各 2934 帧通过；种子 842 在开启观测/战斗对象释放后连续两轮，各 3003 帧通过，共 **11874 个逐帧状态**匹配真实 UI 参考的六组字段，包含先前失败的方向。日志记录了非瞬移回调不写入、瞬移回调写入一名 Boss 的原始方向；卡牌、费用、血量、位置、行为及结局也通过。本轮使用的都是已参与诊断的种子，没有宣称新的留出种子通过。各阶段源码哈希均保存；最终增加缺失依赖检查后的代码以 native-batch 和下述场景包实测。

场景包升级为 v3，携带 `ground_visual.py`，运行时仍需显式加 `--ground-visual-directions`。v1/v2 仍可校验和按原模式运行；要求旧包启用新适配时在启动前拒绝。v3 从 Windows 临时目录实际独立运行两轮，每轮 12 个检查点匹配真实 UI 参考，未加载 BlueArchive.exe 或 UnityPlayer.dll。此时客户端进程仍运行，未把该次包测试描述为关闭客户端测试。关闭适配的对照保留旧方向差异。

这只是所测无 EX 战斗的 JSON 数值状态对照，比较器不区分正负零，尚未证明所有浮点位模式、完整内部世界、真实 UI 出牌、其他 Boss 或渲染配置等价。适配仍是实验开关；旧隔离基准的速度不能直接当作新增 UI 等价路径的速度。本轮没有新增性能或搜索成绩。公开记录见 `evidence/20261204-ground-visual-directions.json`。

### 真实 UI 三 EX 与选牌子弹时间重演

后续整场 UI 录制已包含通过游戏自带起手牌界面选择的 Pina、Tomoe、16008，以及三次正常鼠标出牌。第一轮原始输入重演在第 2699 帧同样获胜，但有 **27 帧**的 `cards.manager.IsBulletTime` 不同；其余六组比较字段一致。该失败保留，没有删除字段后宣布通过。

录制器现在同时只读挂接原生卡牌管理器的 `SetBulletTime` / `set_IsBulletTime`，记录帧号、原始布尔入参、调用前后状态，以及与 ReceiveInput 共用的序号。实际 UI 使用前者；这两个方法在本版本的原生实现均直接写入同一个管理器字段。`native_controls.py` 在同一逻辑帧、同一输入前后顺序调用原始方法并核对前置状态和回读。调用不在录制帧、顺序重复/冲突、状态不符或结束时尚有调用未执行均失败。帧内调用不能移到帧间，多阶段输入和同一帧多次输入尚未支持。

```powershell
# 完整真实 UI 录制结束后，导出本地重演配置。
python tools/native-host/prepare-live-replay.py .local/real-live-reference .local/real-live-replay
python tools/native-host/run-battle.py --game .local/native-host-runtime --data-dir .local/native-data-compact-02 --fixture .local/real-live-replay/fixture.json --plan .local/real-live-replay/plan.json --output .local/real-live-host --checkpoint-frames 1 --engine native-direct --ground-visual-directions
```

转换器保留调用前原始八项输入、初始配置及卡牌唯一 ID 计数器；缺少事件序号的旧输入录制被拒绝，不能由事后旗标猜出遗漏调用。默认接受期限是输入后 10 帧；超期失败，不顺延输入。`controls` 在计划中显式携带 atFrame、sequence、method、value、before、after。不重演 Unity timeScale 或真实鼠标等待时间；这里验证的是所录制逻辑帧边界和逻辑状态，不是渲染帧率或物理耗时等价。

种子 **609** 的真实 UI 战斗在 2596 帧结束，三次 EX 接受帧为 **523、922、1693**。六次子弹时间调用全部发生在 Battle.Update 之外，其中关闭子弹时间与 ReceiveInput 同帧、在输入之后。后台 native-batch 一轮、native-direct 连续两轮，均逐帧匹配 **2597 个状态**，共 **7791** 个状态；包含初始牌/补牌、费用、技能接受、角色状态、方向和结局。后两轮使用最终代码并释放本轮观测/战斗根对象。首次原型与最终版本各自源码哈希保留。该次比较为 battle、logicState、entities、summary、cards、skillUses 六组，尚未覆盖完整 RNG、Buff/延迟队列和所有世界对象；JSON 数值比较仍不区分正负零。

代码固定后，又正常开始一场新种子 **668** 的真实 UI 战斗，接受帧为 **519、924、1691**，第 2680 帧结束。相同后台代码的 **2681 个逐帧状态**全部匹配同样六组字段；该种子没有用于修改适配代码。本次两种子的四轮完整对照合计 **10472 个状态**。诊断控制器首次启动早于控制桥就绪、尚未进行点击即退出，保留该启动失败及重试记录；不是一次失败战斗被丢弃。

v4 场景包增加 `native_controls.py`，v1/v2/v3 仍能校验并使用各自原宿主；旧包不能承载新的控制调用计划。v4 从 Windows 临时目录启动，native-direct 与 Python 驱动各连续运行 **20 局**，共 **400 个检查点**匹配种子 609 的真实 UI 参考，均未加载 BlueArchive.exe 或 UnityPlayer.dll。客户端与私服当时仍运行，未宣称停服/无客户端进程测试。

同一 86.53 秒逻辑战斗、每 300 帧观测一次、每种驱动 20 局，排除第一局共享数据尚未加载的情况后，19 局的工作进程单局总耗时中位数：**native-direct 611.18 ms，Python 驱动 907.05 ms**；前者约 **141.58 倍实时**，相对本次 Python 驱动约 1.48 倍。首局工作进程耗时分别为 3775.13/4084.74 ms。时间包含每局恢复开局、初始化、战斗和检查点，不包含启动新进程、包校验和父进程清单生成；客户端空闲运行，两组顺序执行，未进行 CPU 隔离或随机交错，不能据此宣称机器极限。**没有实测完整四分钟战斗，也没有新增搜索分数。** 全量逐帧诊断更慢，未把它混入轻量检查点性能数字。

原生错误前置条件负例在写入前失败；5 项控制顺序/拒绝契约测试和 6 项原始输入契约测试通过。代码、种子、完整时间轴和失败记录保留在本地，公开证据索引见 `evidence/20261204-real-ui-ex-replay.json`。真实 UI 的更多种子、内部状态、分辨率/帧率与 Boss 机制覆盖仍需继续验证。

### 扩展真实 UI 对照：内部状态、场上对象与显示条件

`capture-live-reference.cjs --extended-state` 在六组基础状态之外，每个逻辑帧同时读取：完整 MT RNG 数组/索引/序列、原生逻辑时钟、延迟效果队列的托管载荷图、活动及支援角色的属性 Buff/状态/DoT，以及登记的场上对象、变换、Boss 阶段/眩晕和已支持的特殊状态。任何既有读取器报告的缺口仍失败，不删掉读不到的字段。它增加的是观测，不改变 Battle.Update 或原生输入。

```powershell
node tools/native-host/capture-live-reference.cjs .local/real-extended --trace-directions --extended-state
# 正常 UI 完成战斗后，先用 prepare-live-replay.py 导出配置，再重演：
python tools/native-host/run-battle.py --game .local/native-host-runtime --data-dir .local/native-data-compact-02 --fixture .local/real-live-replay/fixture.json --plan .local/real-live-replay/plan.json --output .local/real-extended-host --checkpoint-frames 1 --engine native-direct --ground-visual-directions --release-observation-roots --release-battle-roots --internals --queues --buffs --support --world
```

首次扩展录制因 Buff 读取的旧 80 ms 预算耗尽，在 362 帧之后明确失败。前 363 个状态与同长度后台前缀的九组字段一致，但不是完整战斗；该后台故意限制更新预算，也以未完成状态退出。扩展录制现在单独使用 1000 ms Buff 读取预算和 600 秒总录制上限，原有调用仍默认 80 ms，普通录制仍限 300 秒。没有放宽字段完整性要求，也没有用失败前缀冒充完整结果。

重录的 Binah 种子 **371** 在 2735 帧结束，三次 EX 接受帧为 **528、929、1696**；后台及固定种子再运行各 **2736 个逐帧状态**通过全部九组字段比较。另一场新种子 **932** 在 800×450 窗口运行，接受帧 **528、928、1643**，第 2567 帧结束，后台的 **2568 个逐帧状态**也通过。三轮完整后台对照共 **8040 个状态**。此处增加了此前真实 UI 六组对照未覆盖的内部字段，仍没有宣称所有隐藏状态或全部浮点位模式等价。

种子 371 的实际观测覆盖了非空延迟队列（最多 16 项）、属性 Buff、状态、DoT、支援、地面效果区、投射物、光环、普通攻击、生成器和场景障碍。部分登记组全程为空，例如 Beam、敌方支援、运行时/屏障障碍；这些机制不能由本次结果推定已覆盖。Update 后的命令队列全程为空，也不能把它描述为活跃命令载荷验证。

显示实验发现本版本剥离了托管 `QualitySettings.get_vSyncCount`，原有读取显示 unavailable。原始 Unity icall 仍注册，录制器现在只读调用它，并在每帧时钟记录中保存窗口尺寸、全屏状态、帧率目标和垂直同步。单独把目标设为 30 时，菜单帧间隔仍接近 60 FPS；读到 vSyncCount=1，使用原始 setter 关闭垂直同步后，菜单采样间隔约 33 ms。种子 932 的全部 2568 个状态对应 800×450、窗口模式、目标 30、vSyncCount=0。测试后实际读回恢复为 960×540、目标 60、vSyncCount=1，没有全屏启动。

**这不是实际 30/60 FPS 下的整场复现证明。** 扩展逐帧观测非常重：两场录制的 Unity 帧计数差除以墙钟时间约为 5.08/4.20 Hz，多个逻辑更新会发生在同一 Unity 帧。原生逻辑帧率仍为 30。两场使用不同种子和各自真实 UI 输入，验证的是这些录制条件下的后台重放，不能据此声称分辨率/渲染时序对同一鼠标轴没有影响。录制耗时不计为后台速度成绩；本轮未新增性能或搜索成绩。

另外，白黑原生场景没有 ForceMoveToGroundPoint 指令，旧方向适配器因此直接拒绝运行。现在非空场景指令清单中没有该类型时，显式报告 `applicable:false`、0 绑定/调用/写回；空清单、缺失原生方法、异常回调及阶段替换仍失败。白黑三 EX 通过原有客户端内隔离参考的 **13 个九组检查点**；这没有证明白黑真实 UI 的其他视觉副作用等价。最终代码再次完整重演上述 Binah 种子 371，并由新 v4 场景包从 Windows 临时目录独立运行两轮，共 **22 个九组检查点**通过真实 UI 参考，未加载游戏 EXE/UnityPlayer。测试期间客户端与私服仍运行。

22 项相关 Node 测试、2 项场景指令清单契约测试通过；原生成功/失败、显示设置前后、配置、种子、源码哈希和完整时间轴均保留在本地。公开索引见 `evidence/20261204-real-ui-extended-state.json`。低开销渲染时序验证、更多 Boss 的真实 UI 参考、未覆盖状态及依赖最小性仍需继续处理。

### 原始技能输入重演

独立宿主与客户端内隔离模拟器新增 `nativeInput`，与便捷的 `target` 互斥。八项字段必须全部提供，不推断目标、补方向或采用构造器默认值。三个向量要求有限且能精确表示的 float32；负零用 JSON 字符串 `"-0"` 保留符号。SelectTargets 保留 null、空数组、顺序和重复项；非空目标必须以 EntityId、Name、GroupTag 三项同时匹配当前实体。目前目标解析覆盖活动角色和双方支援，其他实体类型未支持。

```json
{
  "atFrame": 346,
  "latestFrame": 360,
  "card": {"characterId": "16004"},
  "nativeInput": {
    "InputPosition": {"x": 0, "y": 0, "z": 0},
    "GuidePosition": {"x": 1.5, "y": 0, "z": 3},
    "GuideDirection": {"x": 0.125, "y": "-0", "z": -0.25},
    "AutoTargeting": false, "IsAutoUse": false,
    "IsIgnoreCoolTime": false, "IsEmpty": false,
    "SelectTargets": null
  }
}
```

上面仅为字段格式示例，**不是合法轴或 UI 捕获结果**。原始模式必须在 atFrame 当帧提交；牌或费用未就绪、目标身份不符或已错过该帧均失败，不能顺延录制输入。仍需等原生技能消耗事件才能记为接受，latestFrame 是接受期限。跳过冷却的输入被拒绝，多阶段出牌仍未支持。提交前从原生对象回读全部字段，核对成功后才调用原始 ReceiveInput。便捷模式也保存这份调用前记录，供精确重演；隔离 fork 优先重放记录字段。真实 UI 轴接口拒绝 nativeInput，以免把直接原生调用误当鼠标操作。

实际验证：白黑种子 314159 的两次原始输入重演，共 7,178 个逐帧状态与既有客户端内原生参考一致，覆盖牌组、角色、技能接受、RNG/时钟、Buff/支援、延迟载荷及已选场上对象；种子 876 的 3,948 个状态通过其已有八组字段参考。后者及独立包使用加入负零处理后的代码；每轮源码哈希保存在本地清单。两个种子均来自已有参考，未冒充新的留出种子。负零单独实际重演两次并回读保留；客户端内原生构造器/字段接口也验证了非零方向、true 标志与 null 目标的回读，但该构造测试没有出牌。

四组真实负例分别验证：指定场景中 Pina 的 null 目标和空列表均未被引擎接受、费用不足时不顺延输入、错误目标身份不自动替换。null 那组同时改变了位置/方向，不能由其结果单独推断拒绝的原因。保存的失败日志也是证据。55 项 Node 测试、6 项 Python 输入契约测试通过。

场景包升级为 v2，要求携带 `native_input.py`；校验器仍接受旧 v1 包。新包从 Windows 临时目录启动，实际独立进程完成两次原生战斗，且未加载游戏 EXE 或 UnityPlayer。新接口验证和包校验详见 `evidence/20261204-raw-native-input.json`。这些结果证明所测输入传输及已有原生参考下的重演，**尚未证明真实 UI 入参、UI 落帧与后台整场战斗等价**，也没有新增速度或搜索成绩。

## 第二个 Boss：白黑双阶段原生对照

2026-12-04 新增 ShiroKuro Hardcore（街道、StageId `24`、GroundId `203100004`）的独立后台验证。通过原生四参数 `BattleSettingFactory.CreateSingleRaid` 构造新练习战斗，阶段、场景、240 秒时限和阵容由原工厂产生。适配器按当前私服的初始 HP 来源，用原始 `CharacterStatExcel.MaxHP100` 建立 RaidDB/RaidBattleDB；两个 Boss 初始 HP 分别为 1,200,000、1,330,000。它不写服务器，不支持已有伤害的续战、指定中间阶段或助战借人。仅传 GroundId 的三参数工厂会产生不同的默认配置，因此未作为此接口开放。

同一组六名角色、不出 EX，种子 876 在第 4201 帧 Clear，4202 个状态与客户端内的隔离原生引擎精确一致；留出种子 314159 在第 4068 帧 Clear，4069 个状态同样一致。比较包含角色状态、位置/血量、初始牌与牌组费用、技能消费记录、完整战斗 RNG 与逻辑时钟。两个阶段都由同一原生 Battle 自行推进，没有重写白黑机制。这轮尚未覆盖白黑 EX 轴、完整世界对象、该 Boss 的 Buff/延迟载荷以及真实 UI 输入。

依赖记录为 127 个本地 JSON（36,946,992 字节）和 6 项原始资源。新发现的必要资源是 `RawData/RootMotion/Shiro_Original.bytes`：它参与逻辑位移，不能当作纯渲染数据删除。缺失时原生代码没有抛异常；第 1906 帧 Boss 位置开始不同，错误版本在 4021 帧提前 Clear。补回原始曲线后两种子均通过完整逐帧对照。初始化时缺少出生模板索引的失败实验也保留了。**跑完战斗或不加载 UnityPlayer 并不意味着等价**；还需扩展缺失资源审计。

同一进程依次新建 7 局，后 6 局的总热耗时中位数 **628.60 ms**，其中推进及控制调用 **468.08 ms**。每 300 帧及结算读取检查点，全部与参考一致。该局逻辑时间 140.03 秒，约 **223 倍实时**；不是完整四分钟局的耗时，也不是本次相对旧版本的加速比。首次数据装载和完整逐帧验证开销另计。没有使用任意帧快照或多实例并行。完整本地日志与公开哈希摘要见 `evidence/20261204-shirokuro-native.json`。

在暂停的原生战斗中，先跑参考局以加载该场景实际用到的技能缓存，再导出依赖：

```powershell
node tools/native-host/capture-frame-reference.cjs .local/shiro-reference tools/native-host/examples/shirokuro-hardcore-noex.json 876 internals tools/native-host/examples/shirokuro-hardcore-create.json
node tools/native-host/capture-dependencies.cjs tools/native-host/examples/shirokuro-hardcore-selections.json .local/shiro-data
node tools/native-host/capture-assets.cjs tools/native-host/examples/shirokuro-hardcore-assets.json .local/shiro-assets
python tools/native-host/prepare-runtime.py --client $env:BA_GAME_DIRECTORY --metadata .local/private/original-global-metadata.dat --assets .local/shiro-assets --loop-library .local/native-host-runtime/ba-loop.dll --output .local/shiro-runtime
python tools/native-host/run-battle.py --game .local/shiro-runtime --fixture .local/shiro-reference/fixture.json --data-dir .local/shiro-data --plan .local/shiro-reference/plan.json --engine native-direct --internals --checkpoint-frames 1 --max-updates 7800 --timeout-seconds 180 --output .local/shiro-run
python tools/native-host/compare-checkpoints.py .local/shiro-reference/frames.jsonl .local/shiro-run/checkpoints.jsonl --output .local/shiro-run/comparison.json --fields battle logicState entities summary cards skillUses internals
```

提取配置仍保留部分共用表和先前加载的技能缓存，并未证明全局最小；变化的养成、阵容或输入可能需要新依赖。空轴仅允许隔离模拟器用于无 EX 基线，真实 UI 轴仍拒绝空计划。`runtimedata rows` 可只读查询原始表 getter 与数组，用于选择关卡和依赖；不是另一份战斗规则实现。

### 白黑 EX、场上对象与资源加载审计

新增三次 EX 诊断轴 `examples/shirokuro-hardcore-axis.json`，两种子的实际接受帧均为 348、702、1102。种子 876 在 3947 帧 Clear：3948 个状态分别通过 Buff/支援角色/延迟载荷对照和场上对象对照。留出种子 314159 在 3588 帧 Clear：3589 个状态在同一次运行中通过角色/牌组/输入记录、RNG/时钟、Buff/支援、延迟载荷和场上对象全部已选字段对照。它是原生控制验证轴，不是自主搜索成绩或实战 UI 复现证明。

`capture-frame-reference.cjs` 的 `world` 模式与宿主 `--world` 读取相同的 13 类实体集合，保留集合顺序和实体共享身份；比较存在的坐标、朝向、状态、Boss 阶段/击倒条以及护盾、临时 HP、动作锁和击退的托管字段图。类型不存在某个 getter 时显式记为 `applicable:false`；存在却调用失败、集合读取失败或图遍历不完整均报错。原生实体/战斗/队伍引用和版本化定义仍是明确边界，**不是完整世界快照，也不支持任意帧恢复**。

这两局实际覆盖了圆形范围效果、普通与反弹投射物、普攻投递器、技能生成器和非空击退协程。种子 876 的非空击退记录有 58 个实体帧。非空护盾/临时 HP、光束、光环、障碍物及命令队列尚未由这些场景覆盖，不因接口可读取就声称已验证。完整局部日志及字段范围见 `evidence/20261204-shirokuro-world.json`。

```powershell
node tools/native-host/capture-frame-reference.cjs .local/shiro-ex-reference tools/native-host/examples/shirokuro-hardcore-axis.json 314159 internals,queues,buffs,support,world tools/native-host/examples/shirokuro-hardcore-create.json
python tools/native-host/run-battle.py --game .local/shiro-runtime --fixture .local/shiro-ex-reference/fixture.json --data-dir .local/shiro-data --plan .local/shiro-ex-reference/plan.json --engine native-direct --internals --queues --buffs --support --world --checkpoint-frames 1 --release-observation-roots --timeout-seconds 420 --output .local/shiro-ex-run
python tools/native-host/compare-checkpoints.py .local/shiro-ex-reference/frames.jsonl .local/shiro-ex-run/checkpoints.jsonl --output .local/shiro-ex-run/comparison.json --fields battle logicState entities summary cards skillUses internals buffs world
```

宿主默认更新预算改为原生 `BattleDurationInFrame + 600`，白黑 7200 帧时限对应 7800 次更新的保护预算，避免原先固定 6000 的宿主上限提前终止四分钟场景；这不改变原生时限、逻辑帧率或出牌时机。`--max-updates` 可显式覆盖，场景包入口也转发此参数。本轮仍未测量完整四分钟 TimeOut 局。

`trace-dependencies.cjs` 现在记录原生 `TableService.LoadBytes` 的实际返回内容哈希；二进制只通过本地探针传给 Node 计算哈希，不写入追踪日志。`audit-assets.py` 要求追踪战斗成功结束，并核对原生返回值与捕获资源的长度和 SHA256；原生返回 null、缺少捕获文件、未配对请求或追踪错误都使审计失败。对确实可选的 null 资源必须另找原生参考依据，不能默认忽略。只审计本次经过的加载路径，尚不证明所有分支或所有数据表的依赖闭包。追踪运行标为诊断耗时，不进入速度成绩。

```powershell
node tools/native-host/trace-dependencies.cjs python .local/shiro-runtime .local/shiro-reference/fixture.json .local/shiro-assets-trace.jsonl .local/shiro-data .local/shiro-assets-traced-run
python tools/native-host/audit-assets.py --trace .local/shiro-assets-trace.jsonl --assets .local/shiro-assets --output .local/shiro-assets-audit.json
```

实测缺少位移曲线的旧目录虽然能结束战斗，审计仍拒绝其 `Shiro_Original.bytes` 空返回；补齐后五项实际加载的资源均通过原始字节哈希核对。包含新观察器的独立白黑场景包为 144 文件、324,727,951 字节。从 `C:\Windows\Temp` 启动，三次 EX 完成，13 个检查点的上述九组字段与留出种子参考一致；宿主实际加载包内 GameAssembly/baselib，未加载游戏 EXE 或 UnityPlayer。游戏进程在此期间仍保留供后续参考捕获，未声称关闭客户端实验。本轮新增的是等价覆盖和资源审计，没有新增加速成绩。

### 隔离进程并行验证与吞吐实验

`parallel-benchmark.py` 显式接收进程数，调度多个独立 Python/IL2CPP 宿主。每个任务重新加载所选运行时、数据和初始配置，任务内的 `--repeat` 只复用已经加载的数据，每局仍创建新的原生 Battle；不共享跨进程托管对象，也不恢复任意帧快照。只有完成本次实测后，才能讨论该配置的并行能力，不能据 CPU 核数推算成绩。

每种进程数执行完全相同的任务和种子集合。总耗时包含启动、清单哈希、数据装载、初始化、逐帧计算及日志写入；对照检查在计时窗口外进行。每局必须成功结束、满足原始技能消费记录，并在全部约定检查点与客户端原生参考精确相同。错误、缺失检查点、种子不符、模块路径错误或诊断探针运行均不能计为通过。报告保留进程 PID、跨进程单调时钟区间、实际重叠数量、每局 CPU 时间和 Windows 内存读数，用于区分独立进程吞吐与单局延迟。

```powershell
# 先验证两个进程同时执行时的完整所选字段；观测耗时不当作纯计算成绩。
python tools/native-host/parallel-benchmark.py --cases tools/native-host/examples/shirokuro-parallel-cases.json --workers 2 --repeat 1 --checkpoint-frames 1 --full-observations --timeout-seconds 420 --output .local/parallel-full-check
# 每组 2 个种子 × 4 个任务副本 × 12 局 = 96 局，每 300 帧及结算核对基本状态。
python tools/native-host/parallel-benchmark.py --cases tools/native-host/examples/shirokuro-parallel-cases.json --workers 1 2 4 8 --copies 4 --repeat 12 --checkpoint-frames 300 --output .local/parallel-forward
python tools/native-host/parallel-benchmark.py --cases tools/native-host/examples/shirokuro-parallel-cases.json --workers 8 4 2 1 --copies 4 --repeat 12 --checkpoint-frames 300 --output .local/parallel-reverse
```

案例文件的路径相对于工作目录；示例引用本机已验证的白黑参考文件，并不随源码发布这些资产。`--full-observations` 使用每个案例明确列出的观察项和比较字段；吞吐实验比较 `battle logicState entities summary cards skillUses`。程序不会把检查点一致声明为全部隐藏状态一致，也不会把多进程吞吐增益称为单局加速。

2026-12-04 实测为本机报告的 8 核 / 16 逻辑处理器、64 GiB 内存。先验证两个进程同时执行的 7537 个完整所选状态，再按正序和逆序分别测试吞吐。以下每个数字都来自实际执行；吞吐用两次总局数除以两次总耗时计算，没有按核数外推。

| 并发进程 | 每次局数 | 两次总耗时（秒） | 合并吞吐（局/秒） | 单局热耗时中位数（毫秒） |
| --- | ---: | --- | ---: | ---: |
| 1 | 96 | 95.98 / 96.39 | 1.00 | 608.01 |
| 2 | 96 | 48.73 / 49.39 | 1.96 | 616.52 |
| 4 | 96 | 24.37 / 25.47 | 3.85 | 604.39 |
| 8 | 96 | 13.02 / 12.23 | 7.60 | 587.18 |

为了确实产生 16 个独立工作进程，另设同预算 192 局的对照（`--copies 8 --workers 8 16`，反向为 `--workers 16 8`）：

| 并发进程 | 每次局数 | 两次总耗时（秒） | 合并吞吐（局/秒） | 单局热耗时中位数（毫秒） |
| --- | ---: | --- | ---: | ---: |
| 8 | 192 | 24.35 / 24.23 | 7.90 | 584.46 |
| 16 | 192 | 14.90 / 14.71 | 12.97 | 631.80 |

在同为 192 局的比较中，16 进程吞吐为 8 进程的 1.64 倍，单局热延迟略增；它不是单局 12.97 倍加速。1536 局吞吐实验的 21,504 个检查点全部通过，进程区间记录确实观察到 1/2/4/8/16 局重叠。每个工作进程的峰值工作集不超过约 443 MiB，不将各进程共享映射简单相加当作实际总内存。完整局部清单、配置、代码哈希和验证摘要见 `evidence/20261204-parallel-native.json`。

这些结果覆盖两个固定种子的白黑三次 EX 场景、每个进程 12 局，并包含反复启动的代价。重复执行会保留更多原生对象和内存；目前依靠批次结束时退出进程回收资源，**未证明无限期常驻运行的内存稳定性**。下一步需验证更长的数据复用批次及对象生命周期，在不改变原生结果的前提下降低初始化占比。此处还没有新的搜索高分、完整四分钟局或真实 UI 复现成绩。

### 每局宿主引用释放与长批次

`--release-battle-roots` 是显式选项：完成全部原生观察并转成 Python 数据后，用原始 `gchandle_free` 释放本局宿主持有的强引用，原生 GC 自行决定回收时机。共享数据及第一次恢复的初始设置图保持常驻；后续每局恢复的新设置、wrapper、Battle 和临时观察值属于本局作用域。原来的数据加载顺序、创建新 Battle 的方式以及原生更新/出牌逻辑保持不变。`--release-observation-roots` 仍可在局内释放临时观察引用；完整逐帧导出建议同时启用两项。场景包入口转发这两个选项。

白黑两个种子各连续两局的 15,074 个逐帧状态，以及 Binah 连续两局的 5512 个逐帧状态通过所选字段对照，覆盖释放后再次创建战斗的情况。白黑独立场景包从 `C:\Windows\Temp` 连跑三局，39 个检查点的角色/牌组/输入、RNG/时钟、Buff、延迟载荷及所选场上对象字段也通过。

代码和批次参数固定后，另选此前未参与这些验证的种子 `20261204`：白黑无 EX 在 4149 帧 Clear，连续两局各 4150 个状态通过角色/牌组/输入、完整 RNG/时钟及所选场上对象对照。两局结束时宿主引用均回到 202,641；此次未额外采集 Buff 和延迟载荷。公开记录保留冻结代码哈希及两次比较结果，本轮逐帧回归与新种子验证合计 28,886 个状态。

同为 16 进程、每组 768 局，按短批次/长批次/清理长批次及反序各测一次：

| 每进程局数与引用管理 | 两次耗时（秒） | 合并吞吐（局/秒） | 单进程峰值工作集上界（MiB） |
| --- | --- | ---: | ---: |
| 12 局，保留引用 | 55.23 / 53.30 | 14.15 | 440.7 |
| 48 局，保留引用 | 40.78 / 40.24 | 18.96 | 837.9 |
| 48 局，每局结束释放 | 38.11 / 40.37 | 19.57 | 386.1 |

4608 局的 64,512 个检查点全部通过。48 局并释放引用相对本轮同预算的短批次吞吐提高约 38%；主要收益来自摊薄启动和初始化成本。清理本身的速度差异较小且样本只有两次，暂不声明其单独带来稳定加速。其明确收益是减少内存占用：48 局结束时各进程工作集的中位数由约 776.8 MiB 降至 340.2 MiB，已验证场景中每局结束后宿主引用数均回到 202,641。工作集仍可能包含尚未回收或已保留的 GC 堆页，这不是无限期内存稳定性的证明。

```powershell
# 三种布局每组均为 768 局；另按反序重复，保留每组的新输出目录。
python tools/native-host/parallel-benchmark.py --cases tools/native-host/examples/shirokuro-parallel-cases.json --workers 16 --copies 32 --repeat 12 --output .local/batch-short
python tools/native-host/parallel-benchmark.py --cases tools/native-host/examples/shirokuro-parallel-cases.json --workers 16 --copies 8 --repeat 48 --output .local/batch-long-retained
python tools/native-host/parallel-benchmark.py --cases tools/native-host/examples/shirokuro-parallel-cases.json --workers 16 --copies 8 --repeat 48 --release-battle-roots --output .local/batch-long-released
```

代码、对照范围、内存随局数变化的记录及完整本地日志清单哈希见 `evidence/20261204-batch-lifetime.json`。这些是固定场景的后台吞吐和生命周期验证，尚未新增搜索高分或真实 UI 复现成绩。

## 本地可搬移场景包

`pack.py create` 把已经提取的场景数据、初始配置、输入轴、宿主源码、原生 DLL/metadata 和捕获的场景资源汇总到新目录。它不会从游戏安装目录猜测依赖，不会把尚未验证的任意 Boss 声称为可用。包内保留文件大小/SHA256、编译器与批量循环源码/DLL 哈希；`verify` 和 `run` 拒绝缺失、修改、额外文件与路径逃逸。输出目录自带 `.gitignore`，含游戏二进制和资产的包只留本地，不推送到源码仓库。

```powershell
python tools/native-host/pack.py create --runtime .local/native-host-runtime --data-dir .local/native-data-compact-02 --fixture .local/native-queue-reference-01/fixture.json --plan .local/native-queue-reference-01/plan.json --output .local/my-native-pack
python .local/my-native-pack/pack.py verify
python .local/my-native-pack/pack.py run --output .local/my-native-pack-run
```

运行入口只需 Windows x64 和 Python；当前实测 Python 3.13.17。宿主使用包内文件，不需要 Node、Frida、控制桥或私服 RPC。启动时清除继承的 BA 路径、Python 搜索路径和代理环境变量，实验输出必须在包外。`--repeat`、`--seed`、`--checkpoint-frames` 和各观察选项传给原生宿主；种子/阵容/场景变化仍需对应验证。`create` 留在源码工作区使用，包内入口用于 `verify`/`run`。

本机 `.local/native-portable-01/` 共 136 个清单文件、316,454,321 字节，排除了运行时目录里的 PDB/导入库等构建产物。从 `C:\Windows\Temp` 调用包内入口，2756 个状态与原客户端基线一致，覆盖角色/牌组/输入/RNG/时钟/延迟效果载荷。Windows 模块查询实际读到包内 GameAssembly/baselib 路径，BlueArchive.exe 和 UnityPlayer.dll 均未加载；报告不再把这些模块状态写成常量。修改一个宿主源文件时校验拒绝运行，恢复原字节后重新通过。公开证据见 `evidence/20261204-portable-pack.json`。

这是当前已验证 Binah 场景的便携依赖集合，**尚未证明全局最小依赖**。完整原始 GameAssembly 与 metadata 仍占大部分体积；客户端进程在测试期间仍保留用于捕获其他参考场景，本次没有关闭它来声称进程终止实验。

### 从客户端重新提取本场数据与资源

`examples/binah-hardcore-selections.json` 给出本场 121 项服务/表/缓存选择；`examples/binah-hardcore-assets.json` 给出四项原生资源；`examples/binah-hardcore-axis.json` 是本轮三次 EX 验证轴。它们包含选择条件和测试输入，不包含提取的游戏资产或账号会话。适用范围是前文指定的六名角色、养成配置和 Binah Hardcore；这是可复现的已知场景提取配置，**不是任意 Boss 的自动依赖发现器**。

先在对应的暂停战斗中捕获原生参考局，确保本场原生 SQL DAO 缓存已经实际加载，再执行数据和资源提取。`prepare-runtime.py` 从本机原始 DLL、原始 metadata、校验过的资源及本地编译的循环库建立新运行时。原始 metadata 必须匹配版本哈希；不能拿修改后的客户端 metadata 冒充原始文件。

```powershell
node tools/native-host/capture-frame-reference.cjs .local/fresh-reference tools/native-host/examples/binah-hardcore-axis.json 876 internals,queues
node tools/native-host/capture-dependencies.cjs tools/native-host/examples/binah-hardcore-selections.json .local/fresh-data
node tools/native-host/capture-assets.cjs tools/native-host/examples/binah-hardcore-assets.json .local/fresh-assets
python tools/native-host/build-native-loop.py --zig .local/native-build-tools/ziglang/zig.exe --output .local/fresh-loop/ba-loop.dll
python tools/native-host/prepare-runtime.py --client "$env:BA_GAME_DIRECTORY" --metadata .local/private/original-global-metadata.dat --assets .local/fresh-assets --loop-library .local/fresh-loop/ba-loop.dll --output .local/fresh-runtime
python tools/native-host/pack.py create --runtime .local/fresh-runtime --data-dir .local/fresh-data --fixture .local/fresh-reference/fixture.json --plan .local/fresh-reference/plan.json --output .local/fresh-pack
python .local/fresh-pack/pack.py run --output .local/fresh-pack-run --internals --queues --checkpoint-frames 1 --timeout-seconds 180
python tools/native-host/compare-checkpoints.py .local/fresh-reference/frames.jsonl .local/fresh-pack-run/checkpoints.jsonl --output .local/fresh-pack-run/comparison.json --fields battle logicState entities summary cards skillUses internals
```

重新提取实测：121 个数据文件重新生成，四项资源与既有运行时字节哈希一致。`.local/native-recaptured-frame314159/` 与重新组装的 `.local/native-portable-recaptured-run-02/` 均通过留出种子 314159 的 2904 帧完整七组字段对照，Clear 2903。第一次资源重建漏掉 `RawData` 相对路径前缀，原生加载器报 `MemoryPackSerializationException`；该失败记录保留在 `.local/native-api-benchmark-uncached/`，修正后使用 `native-prepared-runtime-02`，没有把加载失败算作成功。

## 首场独立后台对照记录

本机证据位于 `.local/native-standalone-13/`：`stdout.jsonl`、`stderr.log`、`process.json`、`checkpoints.jsonl`、`report.json`、`comparison.json`。参照 `.local/native-baseline-20261203-01/run-a.jsonl`，12 个检查点全部通过上述四组字段对照。当前耗时为数据加载/恢复 7513.20 ms、战斗初始化 175.36 ms、含 Python 调用的推进 869.48 ms、推进加检查点观测 1332.06 ms。该局模拟时间 100.7 秒，**不是四分钟完整局，也不是已优化的纯原生批处理基准**。

中间失败结果保留：缺失星级成长、潜能、属性限制表时，开局属性偏低；缺失技能弹种映射时，属性已经一致，但伤害偏低，最终 5400 帧超时。补入原始数据后，3021 帧通关结果及检查点一致。没有调整公式或把结果补到目标值。

恢复器按字段的声明类型区分值类型和装箱对象引用。普通字典通过原生 `Clear`/`Add` 重建并逐键回读，避免直接沿用另一个进程的哈希桶；Excel 查询索引通过原生 `Cache` 重建。部分潜能/技能表目前整体导出，后续必须缩小到本场实际查询闭包，不能声称已取得最小依赖。

```powershell
python tools/native-host/run-battle.py --game .local/native-host-runtime --fixture .local/native-initial-setting.json --data-dir .local/native-data-rows --output .local/new-standalone-run
python tools/native-host/compare-checkpoints.py .local/native-baseline-20261203-01/run-a.jsonl .local/new-standalone-run/checkpoints.jsonl --output .local/new-standalone-run/comparison.json
```

输出目录必须为新目录，防止覆盖历史记录。`run-battle.py --plan plan.json` 支持与现有客户端测试相同的单次输入 EX 轴，通过原生 `ReceiveInput` 提交并核对原生费用使用记录；不把提交成功等同于接受成功。`capture-stat-checkpoints.cjs` 对照客户端内 0/300/600 帧的原生当前属性，不等于完整状态验证。

## 逐帧、出牌和留出种子验证（2026-12-04）

三次 EX 的计划分别为 300–360 帧 Pina 自身、700–760 帧 Tomoe 自身、1100–1160 帧角色 16008 选中 Boss。种子 876 的实际输入帧为 346/700/1100，原生接受帧 348/702/1102，费用 4/3/4；2755 帧通关。

- `.local/native-frame-reference-01/` 对 `.local/native-standalone-frame-01/`：2756 个逐帧状态全部一致，覆盖 `battle`、`logicState`、`entities`、`summary`、`cards`、`skillUses`。有效比较记录为 `comparison-final.json`；较早 `comparison.json` 是进程尚未结束时误比较部分日志的失败记录，现已加入运行完成检查。
- 留出种子 314159：2903 帧通关，共 2904 个状态全部一致。Python 宿主和直接原生循环均通过；直接原生循环连续两局均通过完整逐帧比较（`.local/native-direct-frame314159/run-001/` 和 `run-002/`）。
- 留出种子 17：第三张指定卡未在窗口内抽到，原客户端与宿主都在 1160 帧停止执行该轴。修正控制器窗口边界后，失败前 1161 个状态全部一致（`.local/native-standalone-seed17-windowfix/comparison-prefix.json`）。这是轴的复现失败，不能列为通关结果。

手牌内部编号使用原生卡牌基类的静态 `SkillUniqueIndex`。初始配置导出现在记录该计数器，宿主在开局前恢复并回读；不通过忽略编号字段掩盖差异。此上下文仍不是任意帧快照。

上述比较未穷尽内部 Buff/条件效果/随机数状态，也尚未覆盖跨分辨率、真实鼠标输入、UI 子弹时间及其他 Boss。当前只证明这些明确观察字段与测试场景的一致性。

后续已补充种子 876 的逐帧属性 Buff、状态、DoT 及持有者计时对照：`.local/native-buff-reference-02/` 对 `.local/native-buff-standalone-02/`，2756 个状态的上述六组字段加 `buffs` 全部一致。范围与已有 `simulationBuffs` 相同，只含活动角色集合；支持位内部效果、护盾/光环/条件效果的完整对象图和隐藏 RNG 状态仍待扩展。第一次客户端捕获因观测预算不完整而拒绝通过，第二次完整捕获才用于对照。完整读取和导出约 99 MB 参照轨迹；宿主运行约 77.6 秒主要用于观测，不是搜索性能基准。

捕获命令在种子后追加 `buffs`，宿主追加 `--buffs --checkpoint-frames 1 --timeout-seconds 180`，比较字段追加 `buffs`。观测缺项会使测试失败，不能默认为一致。

## 内部状态与性能诊断

### 补充：随机数、时钟与支援角色对照

`.local/native-internals-reference-02/` 对 `.local/native-internals-standalone-02/`：2756 个逐帧状态的 `battle logicState entities summary cards skillUses buffs internals` 全部一致。新增观察完整 `PseudoRandom`/`MersenneTwister` 状态（种子、序列号、mti、mt、mag01），原生逻辑时钟（FPS、帧、暂停、超时和 TimeSpan ticks），命令队列数量及按帧分组的延迟效果数量。支援角色纳入 Buff 观察；原生 SupportActor 没有状态处理器的字段明确记为不适用，不能把任意缺失字段当空集合。

这次验证只读队列数量，`queuePayloadsObserved` 保持 false；后续载荷对照见下节。护盾/光环/条件效果完整对象图、UI 输入等边界仍未完成。公开摘要与本地完整轨迹哈希见 `evidence/20261204-internals-profile.json`。

```powershell
node tools/native-host/capture-frame-reference.cjs .local/new-internals-reference .local/native-cast-20261203-01/plan.json 876 buffs,internals,support
python tools/native-host/run-battle.py --game .local/native-host-runtime --fixture .local/new-internals-reference/fixture.json --data-dir .local/native-data-compact-02 --plan .local/new-internals-reference/plan.json --engine native-direct --buffs --internals --support --checkpoint-frames 1 --timeout-seconds 300 --output .local/new-internals-run
python tools/native-host/compare-checkpoints.py .local/new-internals-reference/frames.jsonl .local/new-internals-run/checkpoints.jsonl --output .local/new-internals-run/comparison.json --fields battle logicState entities summary cards skillUses buffs internals
```

### 延迟效果载荷对照

在 `internals` 模式上增加 `queues`，宿主使用 `--internals --queues`，可对照命令队列与按帧分组的延迟效果对象图。客户端复用 `effects.js` 的字段/集合读取器，宿主的 `managed_effects.py` 读取相同原生托管字段及集合有效元素；不依赖跨进程地址，不比较未使用的哈希桶，也不调用惰性集合枚举器。节点引用保留共享关系，实体/战斗/队伍引用与版本化游戏定义是明确的观察边界。未知 native 状态、超过节点/深度限制或读取缺失均拒绝通过。

种子 876：`.local/native-queue-reference-01/` 对 `.local/native-queue-standalone-01/` 的 2756 个状态全部一致（`battle logicState entities summary cards skillUses internals`）。第 710 帧的 16 个待生效效果展开为 68 个对象节点和 16 个定义引用；第 1081 帧存在另一项延迟效果。这里的 `queuePayloadsObserved:true` 仅表示成功读取上述范围，不表示全部世界对象图等价。每帧观测点的命令队列均为空，**尚未覆盖非空命令队列载荷**。完整日志留在 `.local/`，公开验证摘要与哈希见 `evidence/20261204-queue-payloads.json`。

留出种子 314159：`.local/native-queue-reference-seed314159/` 对 `.local/native-queue-standalone-seed314159/`，2904 个状态的同七组字段全部一致，2903 帧 Clear。这是实际运行结果；逐帧读取整个对象图的耗时不作为低观测开销搜索基准。

### 原生性能剖析

`--engine native-profile` 使用序列化 TSC 计数区分 state、Update、PopSnapshot；当前三局的 Update 占约 99.3%，PopSnapshot 约 0.6–0.7%。`profile-native.cjs` 只附加自己创建的宿主子进程，通过 Frida C 回调计数原生函数调用。计划是最多 64 项 `{name,rva}` 数组，必须为当前 DLL 的函数入口，不接受任意指令地址。它保留配置、输入、日志、依赖/源码哈希、原生观测结果及函数统计。

一次完整 2755 帧剖析中，Battle.Update 累计 578.84 ms，其中 SingleRaidBattle.ProcessEntityUpdate 273.87 ms、ProcessCharacter 95.05 ms、逻辑效果处理 76.49 ms。嵌套函数的包含时间相互重叠，探针也产生开销，因此**这些时间只定位瓶颈，不列为加速成绩**；`benchmark-report.py` 拒绝诊断运行。现在没有跳过实体、效果、快照或逻辑帧。

```powershell
node tools/native-host/profile-native.cjs python .local/native-host-runtime .local/new-reference/fixture.json .local/native-data-compact-02 .local/new-reference/plan.json .local/profile-plan.json .local/new-profile
```

## 数据依赖缩减记录

### 按场景排除已有缓存行

`filter-data.py` 按显式规则构造新的本地候选目录。它只支持独立捕获的字典行，以字符串键或 ValueTuple 的字符串 `Item1` 筛选；保留行的托管字段图、数值、引用关系及加载顺序不变，未修改文件逐字节复制。每条规则必须声明预期删除行数，文件缺失、数量不符、键类型不支持或清空整个表均拒绝。原始目录不改动，已有输出目录不覆盖；`filter-manifest.jsonl` 保存规则、被排除键、源码及每个输入/输出文件的哈希。

这只是可追溯的数据筛选工具，不自动发现依赖，也不将生成候选视为等价证明。`examples/shirokuro-cache-filter.json` 专门排除白黑数据中先前保留的 24 条 Binah 动作、被动、效果和视觉缓存，不能用于仍需要这些缓存的 Binah 场景。没有删掉角色其他形态的好感表，也没有把视觉类缓存整体当作无用数据。每个新场景或筛选规则仍须用原生参考验证。

实测数据仍为 127 个 JSON，从 36,946,992 缩到 35,161,990 字节。白黑 EX 种子 876/314159 各连续两局共 15,074 个逐帧状态通过原有各自字段范围对照；额外无 EX 种子 20261204 连续两局共 8300 个状态通过角色/牌组/输入、完整 RNG/时钟和所选场上对象对照。从临时目录启动的独立包为 144 文件、322,945,187 字节，两局共 26 个检查点通过全部九组字段对照，且未加载游戏 EXE 或 UnityPlayer。另作负对照：故意移除必需的 `PinaNormal01` 动作缓存，原生初始化报 `NullReferenceException`，保留失败记录；它没有被补成空实现并计为成功。

完整诊断结束后，按「原数据→筛选数据→筛选数据→原数据」顺序计时，每组单进程、同两种子各 7 局；每个模式有 4 次冷启动和 24 次热运行。56 局的 784 个检查点全部通过：

| 数据 | 两组总耗时（秒，各 14 局） | 冷加载中位数（ms） | 完整热运行中位数（ms） |
| --- | --- | ---: | ---: |
| 原捕获数据 | 18.71 / 18.72 | 3958.09 | 619.60 |
| 筛选后的数据 | 17.73 / 17.41 | 3587.46 | 597.57 |

本轮冷加载约少 9.4%，热运行约少 3.6%，合并整批吞吐约提高 6.5%；这是单进程、短批次实测，不与前面的 16 进程吞吐直接比较。每局结束的宿主引用从 202,641 降到 191,723，但单进程峰值工作集上界从约 331.5 MiB 到 343.2 MiB，没有据此宣称工作集下降。源码、实际规则、完整本地日志清单哈希及各次计时见 `evidence/20261204-cache-filter.json`。5 项工具测试检查原图保留、输入不变、错误数量、目录覆盖和键类型限制；它们不代替原生对照。该子集仍未证明全局最小，也不代表所有轴和所有 Boss 已验证。

```powershell
python tools/native-host/filter-data.py --source .local/native-shiro-data-01 --rules tools/native-host/examples/shirokuro-cache-filter.json --output .local/shiro-filtered-data
python tools/native-host/run-battle.py --game .local/native-shiro-runtime-02 --fixture .local/native-shiro-all-reference-seed314159/fixture.json --data-dir .local/shiro-filtered-data --plan .local/native-shiro-all-reference-seed314159/plan.json --engine native-direct --internals --queues --buffs --support --world --checkpoint-frames 1 --release-observation-roots --release-battle-roots --timeout-seconds 420 --output .local/shiro-filtered-check
python tools/native-host/compare-checkpoints.py .local/native-shiro-all-reference-seed314159/frames.jsonl .local/shiro-filtered-check/checkpoints.jsonl --output .local/shiro-filtered-check/comparison.json --fields battle logicState entities summary cards skillUses internals buffs world
```

原始调试目录 `.local/native-data-rows/` 共 121 个 JSON、72,417,203 字节；候选目录 `.local/native-data-compact-02/` 保留 121 个 JSON、30,097,647 字节。文件数量不变，缩减的是原生表中的无关行和索引，不是游戏规则。

- 技能弹种：5911 行缩到本阵容/Boss 声明的 42 个技能组，19,569,965 字节缩到 32,007 字节；42 个查询键全部存在于客户端原表。
- 角色潜能映射：834 行筛到六名角色的 18 行，保留原始行值。
- 潜能属性：1638 行筛到这些映射实际引用的 12 个组、配置中的等级 25，共 12 行。筛选后的索引仍通过原生仓库 `Cache` 重建。

缩减候选通过种子 314159 的 2904 状态对照，以及种子 876 含上述 Buff 的 2756 状态对照。后者加载/回读约 3.56 秒。当前未做全部行/文件的必要性证明，未声明全局最小闭包；换阵容、养成等级、技能或 Boss 必须重新提取依赖并验证。原始目录和失败实验保留，避免缩减后无法追溯。

```powershell
node tools/native-host/capture-frame-reference.cjs .local/new-reference .local/native-cast-20261203-01/plan.json 876
python tools/native-host/run-battle.py --game .local/native-host-runtime --fixture .local/new-reference/fixture.json --data-dir .local/native-data-rows --plan .local/new-reference/plan.json --checkpoint-frames 1 --output .local/new-frame-run
python tools/native-host/compare-checkpoints.py .local/new-reference/frames.jsonl .local/new-frame-run/checkpoints.jsonl --output .local/new-frame-run/comparison.json --fields battle logicState entities summary cards skillUses
```

## 第一轮加速实测

同种子 876、同三次 EX 轴，每种循环 3 局，同一进程内连续新建原生战斗，数据加载一次；每 300 帧及结算读取状态。三种实现的全部检查点与客户端逐帧参照一致。下表取后两局中位数；只有两次热运行样本，不代表性能极限。

| 循环 | 推进（含控制） | 推进和检查点观测 | 加配置恢复与战斗初始化 |
| --- | ---: | ---: | ---: |
| Python 逐帧调用 | 778.95 ms | 846.22 ms | 912.37 ms |
| C 批量调用原生 runtime invoke | 467.67 ms | 534.66 ms | 595.38 ms |
| C 直接调用原生入口 | 443.18 ms | 504.95 ms | 566.71 ms |

该局逻辑时间 91.83 秒，直接原生循环推进约 207 倍实时，总热耗时约 162 倍实时；相对当前 Python 完整热运行约快 1.61 倍。**尚未达到 500–1500 倍预估，不把估计列为成绩。** 第一次加载/恢复数据仍约 7 秒，逐帧导出全部状态另有显著观测开销，不能混作纯计算速度。完整比较/聚合记录为 `.local/native-loop-benchmark-01.json`。

`native-loop.c` 仅组织原始 state/Update/PopSnapshot 调用，仍执行每个原生逻辑帧，不替换伤害、Buff、随机数、动作或 Boss 算法。直接入口模式以指定 GameAssembly 哈希和本地库 ABI 为门槛，异常让隔离子进程失败，不跳过错误继续报分。`--repeat` 仅复用已加载数据并重建开局，不表示支持多实例并行或任意帧恢复。

构建工具实测 Zig 0.15.2，安装在本机忽略目录 `.local/native-build-tools/`；编译器不是宿主运行时依赖。构建脚本记录编译器版本、命令及源码/DLL 哈希。运行父进程为每次实验保存配置、原始输入、观测轨迹、结果、依赖及宿主代码哈希。

```powershell
python tools/native-host/build-native-loop.py --zig .local/native-build-tools/ziglang/zig.exe --output .local/native-host-runtime/ba-loop.dll
python tools/native-host/run-battle.py --game .local/native-host-runtime --fixture .local/new-reference/fixture.json --data-dir .local/native-data-rows --plan .local/new-reference/plan.json --engine native-direct --repeat 3 --output .local/new-benchmark
```

## 临时 GC 引用释放实验

`--release-observation-roots` 在每次完整状态读取结束后，通过原生 `gchandle_free` 释放本次观察及控制产生的临时引用；原始数据、当前战斗和初始化引用继续保留，不关闭 GC、不跳过任何战斗更新。它是可选模式，默认路径保持不变。该模式不承诺清理历次战斗初始化留下的全部引用。

种子 876 的 2756 帧通过角色/牌组/输入/RNG/时钟/延迟效果载荷对照，并单独与支援 Buff 基线逐帧比较一致；完整观察共释放 5,976,460 个临时引用，结束时保留 160,530 个。留出种子 314159 的 2904 帧同样通过角色/牌组/输入/RNG/时钟/延迟载荷对照。

两个模式在相同配置和 300 帧观察间隔下各跑 7 局，首局冷启动、后 6 局热运行，所有检查点一致。完整热运行中位数从 600.19 ms 变为 607.77 ms，**这轮没有测出加速收益**；第七局结束时保留引用从 215,784 降至 175,278。此实验的价值是减少观察造成的持有，不作为更快的成绩。结果、配置和轨迹保存在 `.local/native-roots-benchmark-*`；公开摘要见 `evidence/20261204-scoped-roots.json`。

## 原生 API 签名缓存的对照

宿主现在按 API 名称、返回类型和参数类型缓存 ctypes 绑定，避免重复查询及改写函数描述符；不同签名使用独立描述符。它不替换原生函数或计算规则。默认开启，`run-battle.py --no-api-cache` 和场景包 `pack.py run --no-api-cache` 可恢复原先的绑定方式。

正确性：`.local/native-api-cache-frame876/` 的 2756 帧通过角色/牌组/输入/RNG/时钟/延迟效果载荷对照，支援 Buff 单独逐帧通过；`.local/native-api-cache-frame314159/` 的 2904 帧通过前述七组字段对照。新提取数据与重新组装场景包另行通过留出种子验证。

同一新运行时、数据、种子和三次 EX 轴，按「未缓存→缓存→缓存→未缓存」顺序，每组 7 局；每个模式共 14 局（2 次冷启动、12 次热运行），全部 308 个检查点与原生参考匹配。合并后的热运行中位数：未缓存总计 609.93 ms、缓存 556.14 ms，耗时下降约 8.8%；推进加控制从 474.46 ms 到 445.93 ms。样本仍有限，这表示本轮宿主运行收益，不是修改战斗算法后的理论极限。聚合记录为 `.local/native-api-benchmark-abba.json` 和 `native-api-benchmark-grouped.json`，公开证据见 `evidence/20261204-recapture-api-cache.json`。

## 客户端内初始测试

下表来自原客户端进程中的隔离原生 `Battle`，不是后台程序成绩。客户端 1.96.480345，Binah Hardcore，种子 876，关卡数据 201200004，逻辑 30 帧/秒；前排 16019/16008/16007/16004，支援 26016/26011。原生私服的本次 StageId 为 `4`。

| 轴 | 两次结束帧 | 原生计算耗时 | 含控制与观测耗时 |
| --- | --- | --- | --- |
| 不手动出 EX | 3021 / 3021，Clear | 555 / 563 ms | 1903.1362 / 1820.7102 ms |
| 三次 EX | 2755 / 2755，Clear | 570 / 574 ms | 1624 / 1637 ms |

无 EX 的 12 个观测检查点一致。三次 EX 的原生接受帧均为 348、702、1102，最终观测一致。检查点一致不等于隐藏状态、完整逐帧状态或真实鼠标操作等价，也没有证明最优分数。当前未做留出种子验证。

可复现入口：`native-baseline.cjs`、`native-cast-check.cjs`。本机原始记录位于 `.local/native-baseline-20261203-01/` 和 `.local/native-cast-20261203-01/`，包含配置、种子、输入轴、观测、原生技能消耗和差异记录。

## 工具与用法

必须使用 SHA256 匹配 `acbf539cc78af4652dbc08af0ec7db081c4aa50635fb0c3ab9f6cc3016b4ded9` 的本机原始 DLL。`restore-setting.py` 使用 Python 标准库；静态调用分析另需 Capstone，动态跟踪另需 Frida Node 模块（通过 `BA_FRIDA_MODULE` 指定）。

```powershell
# 运行中的原客户端必须暂停。sim ID 以实际输出为准。
node portable-kit/tools/ba-control/control.cjs sim create
node portable-kit/tools/ba-control/control.cjs sim export-initial sim-1 .local/initial.json
node portable-kit/tools/ba-control/control.cjs data inventory
node portable-kit/tools/ba-control/control.cjs data export-row .local/selection.json .local/row.json

# 不启动客户端 EXE；runtime 是本地 DLL、metadata 和所需资源目录。
python tools/native-host/restore-setting.py --game .local/native-host-runtime --fixture .local/initial.json --stage restore
python tools/native-host/restore-setting.py --game .local/native-host-runtime --fixture .local/initial.json --data-dir .local/native-data-rows --stage initialize
```

`selection.json` 例如 `{"service":"MX.Data.GroundData","field":"dic","key":"201200004"}`。`export-field` 导出最多 256 行的小表，可用 `where.Item1` 等筛选元组键；`export-value` 保存字段值；`export-asset` 通过原生 `TableService.LoadBytes` 导出已确认的关卡/战斗资源。`capture-dependencies.cjs` 顺序执行选择配置并记录文件哈希。

`inspect-pe.py` 检查 PE 导入/导出；`probe-runtime.py` 检查隔离加载；`analyze-native.py` 只分析本地直接调用，不能表示完整动态依赖；`trace-dependencies.cjs` 只附加它自己创建的后台子进程。诊断 RVAs 仅适用于上述哈希，跟踪开销不能混入性能成绩。

## 等价验收与加速顺序

- 同一初始配置、阵容、装备、种子和完整输入序列，对照开局选牌、洗牌、补牌、费用、随机消耗、位置、行动、Buff、延迟伤害、召唤物、阶段切换、Boss 机制及结算；报告首个分歧，不只比较最终血量。
- 分开记录逻辑帧率、渲染目标/实测帧率、时间倍率、子弹时间、Unity 画面尺寸、Win32 客户区尺寸、DPI、焦点和输入后端。2026-12-03 后续读取曾出现逻辑 30 FPS、渲染目标 32 FPS、Unity 1024×768 与实际客户区 1008×729 不一致；不能沿用旧坐标或据此声称跨分辨率等价。保持用户可聊天的窗口，不为测试强制全屏。
- 先验证原生 `ReceiveInput` 的逻辑轨迹，再在客户端验证真实操作落帧、补牌动画和目标坐标；分别标注覆盖范围。
- 正确性通过后，依次实测减少跨语言调用、原生批量逐帧推进、减少观测开销、复用只读数据。每项优化保留前后结果；多实例、状态快照和跳帧均须独立证明可用及等价，不能默认支持。
- 最终保存代码版本、数据清单及哈希、配置、训练/留出种子、完整时间轴、冷/热耗时与复现差异。客户端内基线、独立后台基线和加速后台成绩分别列出。

源码回归：2026-12-03 `node --test --test-isolation=none portable-kit/tools/ba-control/*.test.cjs` 实测 48 项通过。这些测试不能替代上述真实客户端与后台对照。
