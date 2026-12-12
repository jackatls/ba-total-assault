# 盖布拉 TM 单核 50 ms 的开销归因

关卡 1122107，种子 371，7,200 帧，52 次 EX。R40 复算已有记录，未新增计时。

## R38 主批 host，12 次热跑

逐进程去掉第一局，保留全部热跑。单局中位数 1282.260 ms，到 50 ms 需要 25.65 倍加速，每帧平均预算 6.944 µs。

| 逐局计算的开销 | 最小 ms | 中位 ms | 最大 ms |
| --- | ---: | ---: | ---: |
| 含控制及轮询的计算 | 1165.080 | 1215.822 | 1393.231 |
| 其余宿主工作，含观测、日志和释放根 | 48.270 | 51.683 | 57.602 |
| 赛后维护 | 12.345 | 14.020 | 18.554 |
| 后两项合计 | 60.615 | 65.853 | 72.517 |
| 单局总耗时 | 1230.676 | 1282.260 | 1461.490 |

逐局用总耗时减去含控制的计算时间，12/12 局的余量已超过 50 ms。即使把计算时间设为零，维持原余量仍会超标。各行独立取中位数，不能直接相加。

另 6 次 host 热跑的 TSC 记录中，逐局计算 Update 在 state、Update 和 PopSnapshot 三个桶中的占比，中位数为 99.19%。只反映这三个桶，不能折成墙钟毫秒。

## 历史 QPC 探针

三场独立采样与 R38 主批共用编队和轴的哈希。A、B 使用相同开关，C 另开协程清理。探针开销和调度噪声均在计数内，不能把毫秒数套用到 R38 或在表间相加。

每表第一行是根方法。含子调用列记录完整区间，嵌套计时会重叠。独占列只扣除同表插桩的子调用，仍包含未插桩函数。每表独占计数之和已按整数核对，恰好等于本表根方法的含子调用计数。

### A　战斗主循环

| 方法 | 次数 | 含子调用 ms | 独占 ms | 独占占根比例 |
| --- | ---: | ---: | ---: | ---: |
| Battle.Update | 7,200 | 1605.411 | 7.969 | 0.50% |
| Battle.ProcessEntityUpdate | 7,200 | 634.250 | 634.250 | 39.51% |
| 分组效果处理 | 14,400 | 202.815 | 202.815 | 12.63% |
| CharacterGroup.UpdatePassive | 14,400 | 252.258 | 157.625 | 9.82% |
| Battle.UpdateInProgress | 7,200 | 1595.161 | 142.703 | 8.89% |
| Battle.ProcessCharacter | 7,200 | 140.352 | 140.352 | 8.74% |
| SupportActor.UpdatePassive | 14,400 | 94.633 | 94.633 | 5.89% |
| BattleCoroutineManager.LateUpdate | 7,200 | 84.761 | 84.761 | 5.28% |
| BattleCoroutineManager.Update | 7,200 | 76.464 | 76.464 | 4.76% |
| Battle.ProcessRemove | 7,200 | 19.653 | 19.653 | 1.22% |
| Battle.WriteSummaryPerFrame | 7,200 | 16.175 | 16.175 | 1.01% |
| Battle 效果分发 | 7,200 | 208.155 | 7.237 | 0.45% |
| BattleEventBroker.EndWrite | 7,200 | 5.187 | 5.187 | 0.32% |
| PlayerGroup.UpdatePassive | 7,200 | 205.837 | 3.954 | 0.25% |
| BattleEventBroker.BeginWrite | 7,200 | 3.455 | 3.455 | 0.22% |
| BattleCommandExecuter.Process | 7,200 | 3.403 | 3.403 | 0.21% |
| SpawnProcessor.Update | 7,200 | 2.493 | 2.493 | 0.16% |
| LogicGameTime.Tick | 7,200 | 2.280 | 2.280 | 0.14% |

仅在 A 表内按独占计数归组。假定依次将所列阶段的时间归零，其他成本不变。此列只用于估算需要覆盖的范围，未实测这些改造。

| 依次移除 | 本组独占 ms | 累计移除后仍需 ms |
| --- | ---: | ---: |
| 实体 | 634.250 | 971.161 |
| 被动 | 256.212 | 714.948 |
| 效果 | 210.052 | 504.896 |
| 协程 | 161.225 | 343.671 |
| 角色 | 140.352 | 203.319 |
| 摘要及事件 | 24.818 | 178.502 |
| 其余及探针开销 | 178.502 | 0.000 |

仅去掉实体远远不够。即使同时去掉实体、被动、效果、协程与角色，本次探针中的剩余项仍超过目标。应继续拆分 UpdateInProgress 内未插桩的调用，单独量化探针开销。

### B　实体更新内部

| 方法 | 次数 | 含子调用 ms | 独占 ms | 独占占根比例 |
| --- | ---: | ---: | ---: | ---: |
| Battle.ProcessEntityUpdate | 7,200 | 876.068 | 100.566 | 11.48% |
| Aura.Update | 20,520 | 194.180 | 192.443 | 21.97% |
| Character.Update | 43,196 | 176.881 | 176.875 | 20.19% |
| TargetCharacterProjectile.Update | 8,179 | 104.955 | 104.955 | 11.98% |
| PassiveSkillSpawner.Update | 149,134 | 173.573 | 100.264 | 11.44% |
| BattleItem.Update | 4,610 | 100.651 | 99.090 | 11.31% |
| PassiveSkillSpawner.SpawnSkillEntity | 149,134 | 73.302 | 73.302 | 8.37% |
| SummonedCharacter.Update | 15,370 | 15.125 | 15.125 | 1.73% |
| SpawningEntity.Update | 718 | 6.463 | 6.463 | 0.74% |
| Battle.get_AllActiveCharacters | 26,463 | 4.602 | 4.602 | 0.53% |
| Area update dispatch | 424 | 2.394 | 2.383 | 0.27% |

### C　目标筛选与光环

| 方法 | 次数 | 含子调用 ms | 独占 ms | 独占占根比例 |
| --- | ---: | ---: | ---: | ---: |
| Battle.Update | 7,200 | 2062.142 | 249.630 | 12.11% |
| Battle.ProcessEntityUpdate | 7,200 | 921.466 | 499.497 | 24.22% |
| CharacterGroup.UpdatePassive | 14,400 | 262.800 | 262.203 | 12.72% |
| Battle 效果分发 | 7,200 | 244.610 | 244.610 | 11.86% |
| EntityTargetFinder.FindCharacterTSSCandidates | 20,229 | 184.919 | 184.919 | 8.97% |
| Battle.ProcessCharacter | 7,200 | 177.540 | 170.537 | 8.27% |
| Coroutine.LateUpdate | 7,200 | 136.535 | 136.535 | 6.62% |
| Coroutine.Update | 7,200 | 68.868 | 68.831 | 3.34% |
| Aura.ApplyAbility | 32,434 | 61.497 | 61.497 | 2.98% |
| EntityTargetFinder.FindTargets | 25,485 | 269.623 | 47.752 | 2.32% |
| Aura.ProcessHit | 9,914 | 261.149 | 31.285 | 1.52% |
| EntityTargetFinder.FindCandidates | 25,485 | 213.898 | 28.979 | 1.41% |
| Body2D.IsCollide | 87,360 | 25.453 | 25.453 | 1.23% |
| Aura.FindCollideTargets | 9,914 | 168.367 | 24.298 | 1.18% |
| Aura.Update | 20,520 | 279.291 | 18.142 | 0.88% |
| EntityTargetFinder.ExcludeTargets | 25,477 | 7.973 | 7.973 | 0.39% |

目标筛选可能由多个调用方发起，不能把全部 FindTargets 都算入 Aura。优先审计共享规则的动态依赖，候选列表相同仍可能得到不同命中结果，见[已有反例](evidence/r38-candidate-cache.json)。

## 复算

运行 python tools/native-host/phase-budget-r40.py --check 核对本表。加 --local-root .local 可逐项复核原始探针、报告及配置。使用 --write 重新生成表格。

已保存 [R38 墙钟与 TSC](evidence/r38-update-series.json) 和[历史探针计数及原始文件 SHA-256](phase-probes-r40.json)。
