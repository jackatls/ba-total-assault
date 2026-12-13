# R41 运动被动逐次核验

在盖布拉 TM 关卡 1122107、种子 371、固定 52 EX 轴上，R41 对 917,368 次处理器更新中的 862,466 次给出了快速路径结果。逐次和原生虚方法的回调结果比较，**处理器实例字段差异为 0**。剩下的 54,902 次走原生回退。R40 同一场景回退 398,968 次，R41 多覆盖了 344,066 次调用。覆盖量不能直接换算成耗时。

| 角色位置来源 | 静止判断命中 | 运动判断命中 |
| --- | ---: | ---: |
| 角色本体 | 303,423 | 28,361 |
| 支援角色所在队伍 | 143,878 | 12,282 |
| 合计 | 447,301 | 40,643 |

另外两条快速路径与 [R40](PASSIVE-R40.md) 相同，共 176,892 次空更新和 197,630 次未触发更新。以上四种运动判断合计命中 487,944 次。位置查询共 492,424 次，其中 49,245 次重新计算，443,179 次复用。查询之后还可能触发原生回退，因此查询数与命中数有差异。

## 运行约束

只适用于哈希匹配的授权离线运行时。R41 独立编译，沿用原有被动扫描安装器和 R40 的处理顺序，不改变默认配置。

- 位置查询同时核对位置与时钟的实际方法、委托接收对象和当前战斗。直接角色使用 0x12c6680 和 0x12c5660。支援角色使用 0x12e1b30 和 0x12e8650，队伍中心保留 R40 的过滤与单精度累加顺序。
- 0x11ccd40 在位置变化帧与当前时钟相同时使用实时位移，其他帧使用运行时向量常量。位置、位移和阈值只在同一被动处理器内、同一所有者的连续无回调区间共享。处理器回调、技能回调和所有者变化都会中断复用。
- 静止处理器 0x15c4e40 和运动处理器 0x15c4b60 各自检查初始化标记。先减位移再减上次位置，按原顺序计算平方距离，严格大于实时阈值才判为移动。两类处理器的计数、冷却、触发与取消条件分别处理。可能启动或取消、委托和布局未识别等情况在写回前转交原方法。

## 证据范围

[诊断记录](evidence/r41-passive.json)来自逻辑核 4 上四个独立进程。host 为原有辅助库组合，shadow 使用 R41 对栈上处理器副本预测，candidate 启用 R41 计数版，r40 启用 R40 计数版。各组都实际执行 7,200 帧，52 次 EX 全部接受。输入、出牌、原生控制、最终状态和每 600 帧记录的 13 个检查点一致。所有进程均未加载游戏 EXE 或 UnityPlayer。

影子组每次都在真实对象上执行一次原生虚方法。对成功预测的处理器，逐字节比较对象头之后的实例字段。按真实位置读取器独立统计四条分支，和候选组的分类及计数一致。回退前意外写入、未覆盖布局、未知位置读取器、字段差异均为零。该核验不递归展开引用对象，13 点整局抽样也不能替代所有帧的状态对照。计数与影子组只用于诊断。

## 复跑

从仓库根目录使用 Windows x64、Python 3.13 和 Zig 0.15.2。路径按实际存放位置设置，输出目录应为新目录。

~~~powershell
$t = 'tools/native-host'
$local = 'C:/bawork/ba-total-assault/.local'
$zig = "$local/native-build-tools/ziglang/zig.exe"
$output = "$local/r41-hotpath/reproduce"
$params = @('--game', "$local/all-raid-runtime-01", '--fixture', "$local/geburah-tm-fixture-01.json",
            '--data-dir', "$local/geburah-tm-data-02", '--plan', "$t/examples/geburah-torment-best-axis.json",
            '--helpers', "$local/geburah-effect-compaction-01/offline-release/runtime",
            '--cpu', '4', '--seed', '371', '--stride', '600', '--frames', '7200', '--casts', '52',
            '--require-all-routes')
python -B "$t/diagnose-passive-r41.py" --zig $zig --output $output @params
~~~

诊断脚本会构建临时计数库，输出可分享的 r41-passive.json。候选与 R40 计数库共用 BA_R40_DIAGNOSTIC 宏。正式计时只使用未定义计数宏的库。下列单测在三套编译参数下各自通过 1,728 组边界组合及结构测试，覆盖有符号阈值、冷却、回绕、原生回退前无写入、跨回调重读等行为。

~~~powershell
$common = @('-Wall', '-Wextra', '-Werror', '-target', 'x86_64-windows-gnu')
& $zig cc -O3 @common -shared "$t/native-passive-r41.c" -o "$output/passive41.dll"
foreach ($level in @('-O0', '-O3')) {
    & $zig cc $level @common "$t/test-native-passive-r41.c" -o "$output/test$level.exe"
    & "$output/test$level.exe"
}
& $zig cc -O3 @common -fsanitize=undefined -fsanitize-trap=undefined "$t/test-native-passive-r41.c" -o "$output/test-ubsan.exe"
& "$output/test-ubsan.exe"
~~~

直接运行 run-battle.py 时只替换 --experimental-passive-scan 的 DLL 路径，其余参数应与对照组一致。
