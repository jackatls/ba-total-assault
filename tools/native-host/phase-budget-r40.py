"""Reconstruct the R38 wall budget and three independent older QPC profiles."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
SERIES = HERE / 'evidence/r38-update-series.json'
PROBES = HERE / 'phase-probes-r40.json'
REPORT = HERE / 'phase-report-r40.md'
SOURCES = {
    'A': 'geburah-skill-miss-01/profile-deferred-phase-budget',
    'B': 'geburah-skill-miss-01/profile-deferred-entity-budget',
    'C': 'geburah-aura-filter-pipeline-01/stage-base',
}
TARGET = 50.0
FRAMES = 7200


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def extract(root, main):
    """Keep only profile rows and fingerprints, stripping all local paths."""
    bundle = {}
    for key, folder in SOURCES.items():
        p = root / folder
        config, report = read(p / 'configuration.json'), read(p / 'report.json')
        require(config['initial'] == dict(StageId='1122107', RandomSeed=371, BattleDurationInFrame=FRAMES)
                and config['checkpoint_frames'] == main['checkpoint']
                and report['completed'] and report['loop'] == 'native-direct'
                and report['updates'] == FRAMES and report['accepted_steps'] == 52
                and not report['original_exe_loaded'] and not report['unity_player_loaded']
                and (p / 'native-gc.json').is_file(), f'{key} unexpected scenario')
        files = {i['sha256'] for i in read(p / 'manifest.json')}
        require({main['fixture_sha256'], main['plan_sha256']} <= files, f'{key} fixture or plan mismatch')
        opts = []
        item = report['update_optimization']
        while item:
            opts.append(item['name'])
            item = item.get('other_optimizations', item.get('status_query'))
        hashes = {name: sha256((p / name).read_bytes()).hexdigest()
                  for name in ['profile.json', 'report.json', 'configuration.json', 'manifest.json']}
        bundle[key] = dict(sha256=hashes, options=opts, profile=read(p / 'profile.json'))
    return bundle


def validate(bundle):
    require(set(bundle) == set(SOURCES), 'Unexpected set of profiles')
    require(bundle['A']['options'] == bundle['B']['options']
            and bundle['C']['options'] == ['native_coroutine_cleanup'] + bundle['A']['options'],
            'Unexpected profile options')
    recorded = read(HERE / 'evidence/20261204-geburah-skill-miss.json')['phase_budget']
    require(bundle['A']['sha256']['profile.json'] == recorded['raw']['sha256'], 'Historical A hash differs')
    for key in SOURCES:
        p = bundle[key]['profile']
        hashed = sha256(json.dumps(p, indent=2).encode()).hexdigest()
        require(hashed == bundle[key]['sha256']['profile.json'], f'{key} original JSON differs')
        methods = p['methods']
        root = methods[0]
        require(p['diagnostic'] and p['balanced'] and p['frequency'] > 0
                and root['rva'] == ('0x1403010' if key == 'B' else '0x1400270')
                and root['calls'] == FRAMES and len({m['rva'] for m in methods}) == len(methods)
                and all(0 <= m['exclusive'] <= m['inclusive'] and m['calls'] > 0 for m in methods)
                and sum(m['exclusive'] for m in methods) == root['inclusive'], f'{key} unbalanced profile')


def current(series):
    main = series['main_224']
    require(series['scenario']['updates'] == FRAMES and main['seed'] == 371
            and main['order'] == [job['group'] for job in main['jobs']], 'Unexpected R38 series')
    rows = [r for job in main['jobs'] if job['group'] == 'host' for r in job['sample_rows'][1:]]
    require(len(rows) == main['warm_ms']['host']['n'] and series['timing_columns'][:4] ==
            ['compute_with_host_calls_ms', 'battle_with_observation_ms', 'gc_ms', 'total_ms']
            and all(0 < r[0] <= r[1] and abs(r[1] + r[2] - r[3]) < .0002 for r in rows), 'Bad wall rows')
    probes = [r for j in series['tsc_probes'] if j['group'] == 'host' for r in j['sample_rows'][1:]]
    share = median(r['update_ticks'] / (r['update_ticks'] + r['state_ticks'] + r['pop_ticks']) for r in probes)
    total = median(r[3] for r in rows)
    lines = [
        '# 盖布拉 TM 单核 50 ms 的开销归因',
        '',
        f'关卡 1122107，种子 371，{FRAMES:,} 帧，52 次 EX。R40 复算已有记录，未新增计时。',
        '',
        f'## R38 主批 host，{len(rows)} 次热跑',
        '',
        f'逐进程去掉第一局，保留全部热跑。单局中位数 {total:.3f} ms，到 {TARGET:g} ms 需要 '
        f'{total / TARGET:.2f} 倍加速，每帧平均预算 {1000 * TARGET / FRAMES:.3f} µs。',
        '',
        '| 逐局计算的开销 | 最小 ms | 中位 ms | 最大 ms |',
        '| --- | ---: | ---: | ---: |',
    ]
    for label, values in [('含控制及轮询的计算', [r[0] for r in rows]),
                          ('其余宿主工作，含观测、日志和释放根', [r[1] - r[0] for r in rows]),
                          ('赛后维护', [r[2] for r in rows]),
                          ('后两项合计', [r[3] - r[0] for r in rows]),
                          ('单局总耗时', [r[3] for r in rows])]:
        lines.append(f'| {label} | {min(values):.3f} | {median(values):.3f} | {max(values):.3f} |')
    over = sum(r[3] - r[0] > TARGET for r in rows)
    lines += [
        '',
        f'逐局用总耗时减去含控制的计算时间，{over}/{len(rows)} 局的余量已超过 {TARGET:g} ms。'
        '即使把计算时间设为零，维持原余量仍会超标。各行独立取中位数，不能直接相加。',
        '',
        f'另 {len(probes)} 次 host 热跑的 TSC 记录中，逐局计算 Update 在 state、Update 和 PopSnapshot '
        f'三个桶中的占比，中位数为 {share:.2%}。只反映这三个桶，不能折成墙钟毫秒。',
    ]
    return lines


def method_label(method):
    name = method['name'].split('/')[0]
    if '::' in name:
        name = name.split('.')[-1].replace('::', '.')
    return {'0x13feec0': 'Battle 效果分发', '0x1431530': '分组效果处理'}.get(method['rva'], name)


def render(series, bundle):
    validate(bundle)
    lines = current(series)
    lines += [
        '',
        '## 历史 QPC 探针',
        '',
        '三场独立采样与 R38 主批共用编队和轴的哈希。A、B 使用相同开关，C 另开协程清理。'
        '探针开销和调度噪声均在计数内，不能把毫秒数套用到 R38 或在表间相加。',
        '',
        '每表第一行是根方法。含子调用列记录完整区间，嵌套计时会重叠。独占列只扣除同表插桩的子调用，'
        '仍包含未插桩函数。每表独占计数之和已按整数核对，恰好等于本表根方法的含子调用计数。',
    ]
    for key, title in [('A', '战斗主循环'), ('B', '实体更新内部'), ('C', '目标筛选与光环')]:
        p = bundle[key]['profile']
        methods = p['methods']
        total = methods[0]['inclusive']
        ms = 1000 / p['frequency']
        lines += ['', f'### {key}　{title}', '',
                  '| 方法 | 次数 | 含子调用 ms | 独占 ms | 独占占根比例 |',
                  '| --- | ---: | ---: | ---: | ---: |']
        for row in [methods[0]] + sorted(methods[1:], key=lambda r: -r['exclusive']):
            lines.append(f"| {method_label(row)} | {row['calls']:,} | {row['inclusive'] * ms:.3f} "
                         f"| {row['exclusive'] * ms:.3f} | {row['exclusive'] / total:.2%} |")
        if key == 'A':
            groups = {
                '实体': ['0x1403010'], '被动': ['0x1579980', '0x156f7e0', '0x12f4430'],
                '效果': ['0x13feec0', '0x1431530'], '协程': ['0x15eb930', '0x15ec420'],
                '角色': ['0x14012c0'], '摘要及事件': ['0x14016e0', '0x1595800', '0x1594a60'],
            }
            labels = {rva: label for label, rvas in groups.items() for rva in rvas}
            by_phase = Counter()
            for row in methods:
                by_phase[labels.get(row['rva'], '其余及探针开销')] += row['exclusive']
            lines += ['', '仅在 A 表内按独占计数归组。假定依次将所列阶段的时间归零，其他成本不变。'
                      '此列只用于估算需要覆盖的范围，未实测这些改造。', '',
                      '| 依次移除 | 本组独占 ms | 累计移除后仍需 ms |', '| --- | ---: | ---: |']
            left = total
            for group in [*groups, '其余及探针开销']:
                left -= by_phase[group]
                lines.append(f'| {group} | {by_phase[group] * ms:.3f} | {left * ms:.3f} |')
            lines += ['', '仅去掉实体远远不够。即使同时去掉实体、被动、效果、协程与角色，本次探针中的'
                      '剩余项仍超过目标。应继续拆分 UpdateInProgress 内未插桩的调用，单独量化探针开销。']
        if key == 'C':
            lines += ['', '目标筛选可能由多个调用方发起，不能把全部 FindTargets 都算入 Aura。'
                      '优先审计共享规则的动态依赖，候选列表相同仍可能得到不同命中结果，'
                      '见[已有反例](evidence/r38-candidate-cache.json)。']
    lines += ['', '## 复算', '',
              '运行 python tools/native-host/phase-budget-r40.py --check 核对本表。'
              '加 --local-root .local 可逐项复核原始探针、报告及配置。使用 --write 重新生成表格。',
              '', '已保存 [R38 墙钟与 TSC](evidence/r38-update-series.json) 和'
              '[历史探针计数及原始文件 SHA-256](phase-probes-r40.json)。']
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local-root', type=Path, help='Optional directory containing the archived probe runs')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--write', action='store_true')
    args = parser.parse_args()
    series = read(SERIES)
    bundle = extract(args.local_root, series['main_224']) if args.local_root else read(PROBES)
    output = render(series, bundle)
    if args.write:
        if args.local_root:
            PROBES.write_text(json.dumps(bundle, indent=2) + '\n', encoding='utf-8', newline='\n')
        REPORT.write_text(output, encoding='utf-8', newline='\n')
    elif args.check:
        require(bundle == read(PROBES) and output == REPORT.read_text(encoding='utf-8'), 'Report or bundle drift')
        print('PASS R38 warm rows, three QPC profiles, R40 report')
    else:
        print(output, end='')


if __name__ == '__main__':
    main()
