# Windows x64 离线回放与搜索包

发布分支提供构建器、脚本、示例和证据。完整场景包在本机构建，包含本机游戏安装的原生 DLL、已捕获的战斗数据与 Python 3.13。包建立后可用自己的 `run.cmd` 和 `search.cmd`，无需另外安装 Python 或启动客户端。运行环境为 Windows x64。

盖布拉 TM 示例采用关卡 `1122107` 和已验证的六人队面板。准备该场的原生运行目录、捕获数据和开局配置后，在仓库根目录构建。

```powershell
python -B tools/native-host/pack.py create `
  --runtime .local/all-raid-runtime-01 `
  --data-dir .local/geburah-tm-data-02 `
  --fixture .local/geburah-tm-fixture-01.json `
  --plan tools/native-host/examples/geburah-torment-best-axis.json `
  --output .local/geburah-offline-v5 --bundle-python
```

空间紧张时可追加 `--link-local-inputs`，在同一个 NTFS 卷上复用原始文件的数据块。打包器默认复制输入，每次运行前都会核对包内文件哈希。原版 DLL、游戏资源和账号快照保留在本机。

回放和搜索的输出都指定为新的、位于包外的目录。

```powershell
.local\geburah-offline-v5\run.cmd --output .local/pack-replay --checkpoint-frames 30 --buffs --internals --support --queues --ground-visual-directions --release-observation-roots --release-battle-roots
.local\geburah-offline-v5\search.cmd --output .local/pack-search --workers 2 --count 16 --objective raid-progress
```

两条命令均可追加 `--defer-native-gc`。回放还需要如上同时启用两项根释放选项，检查点间隔最多 600 帧。该模式在战斗期间延后原生 GC，每个检查点检查进程私有内存，超出阈值便中止。结束后恢复 GC 并回收，额外耗时记录在 `native-gc.json`。增大并行进程数之前，应按每个进程约 800 MB 的盖布拉实测值留出内存。

实测包为 403,645,784 字节。关闭 BA 后，从 `C:\Windows\Temp` 使用包内 Python，回放执行 7,200 帧、接受 52 次 EX，与客户端参考的 241 对检查点一致。包内搜索也在两个种子上复现了冻结序列的输入和结果。

同一条轴的 A/B/B/A 测试中，热跑整局中位数从 3.02 秒降到 2.50 秒，计入赛后回收。每组各有 6 个热跑样本，赛中检查点记录的私有内存中位数约为 265 MB 和 796 MB。三次诊断测量中，`Battle.Update` 占原生循环采样计数约 99.5%～99.6%，目前只有这个量级的 GC 优化经过回放对照。原始计时、作用范围与包校验摘要见[实测记录](evidence/20261204-geburah-offline-update.json)。

包默认携带已验证的单种子 52 张 EX 固定轴。[双种子训练的可执行序列](examples/geburah-torment-multiseed-program.json)可通过 `search.cmd --genomes` 使用。其逐张输入、实际接受帧和费用见[文字轴](evidence/20261204-geburah-multiseed-axis.md)。包的场景覆盖取决于输入的原生依赖和初始设置，批量关卡的验证状态见[关卡验证](VALIDATION.md)。
