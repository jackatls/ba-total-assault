"""Decompose R51/R52 native CPU and allocation samples without double-counting.
The phase x flags tables are mutually exclusive within each probe and round.
"""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
R50 = runpy.run_path(str(HERE / 'summarize-r50.py'))
read, digest = R50['read'], R50['digest']
REF50 = HERE/'evidence/r50-cpu.json'
REF52 = HERE/'evidence/r52-templates.json'
EVIDENCE = HERE/'evidence/r53-paths.json'
ARMS = {'joint51': ('isolate2', 'alloc51'), 'templates52': ('reverse2', 'alloc52')}
PHASES, PATHS = R50['PHASES'], R50['PATHS']
FLAGS = ('aura', 'find_targets', 'allocation', 'dirty_bucket', 'coroutine', 'passive_update',
         'expression', 'function', 'projectile', 'content_hash', 'templates', 'constraint_closures',
         'spawn', 'start', 'tree', 'team', 'support', 'center', 'apply', 'targetable', 'match')
EXTRA = {
    'spawn': {'0x125aec0'},     # SkillEntityFactory.SpawnSkillEntity
    'start': {'0x15e0cc0'},     # BattleCoroutineManager.StartCoroutine
    'tree': {'0x159dd80'},      # BehaviorTree.Behave
    'team': {'0x156f5e0','0x15796c0'},  # CharacterGroup / PlayerGroup.Update
    'support': {'0x156ef40'},   # CharacterGroup.UpdateSupporter
    'center': {'0x126fbd0'},    # HeroService.CalcPositionCenter
    'apply': {'0x1336570'},     # Aura.ApplyAbility
    'targetable': {'0x12c9340'}, # BattleEntity.CanBeTargeted
    'match': {'0x1321660','0x13226e0'}, # EntityTargetFinder.IsMatch
}
TEMPLATES = {'0x13040e0','0x12f5010','0x1315b30','0x1306ba0'}
CONSTRAINTS = {'0x13ad440','0x13b20d0'}


def classify(stack, callers, module='', pc=''):
    hit = set(stack)
    phase = next((k for f in reversed(stack) for k,addresses in PHASES.items()
                  if f in addresses), 'unassigned')
    active = {k for k,f in PATHS.items() if f in hit}
    active.update(k for k,f in EXTRA.items() if hit.intersection(f))
    if hit.intersection(callers):
        active.add('allocation')
    if module=='GameAssembly.dll' and pc=='0x46e0c0':
        active.add('dirty_bucket')
    if hit.intersection(PHASES['coroutine']):
        active.add('coroutine')
    if hit.intersection(TEMPLATES) or module=='templates52.dll':
        active.add('templates')
    if hit.intersection(CONSTRAINTS):
        active.add('constraint_closures')
    mask = sum(1<<i for i,k in enumerate(FLAGS) if k in active)
    return phase+'/'+format(mask,'x')


def allocation_sample(base, arm, reference, callers):
    rows = []
    for idx in (1,2):
        folder = base/'diag'/f'run-{idx+1:03}'
        source = folder/'allocation-paths.json'
        types = folder/'allocation.json'
        assert digest(types)==reference['alloc'][arm][idx]['sha256']
        labels = {x['tag']:x['label'] for x in read(types)}
        matrix, events, names = Counter(), Counter(), Counter()
        for tag, stack in read(source):
            assert len(stack)>=2 and stack[0]=='0x3a5cb0' and stack[1] in callers
            events[stack[1]] += 1
            matrix[classify(stack,callers)] += 1
            if len(stack)>2 and stack[2] in CONSTRAINTS:
                names[stack[2]+' '+labels[tag]] += 1
        rows.append(dict(bins=matrix, events=events, classes=names, digest=digest(source)))
    return rows


def gather(root, previous):
    ref = read(REF52)
    callers = read(REF50)['callers']
    data = dict(flags=FLAGS, refs=[digest(REF50),digest(REF52)], batches={}, allocations={})
    for arm,(series,alloc) in ARMS.items():
        const = ref['series'][series]['jobs'][0]['constants']
        folder = root/arm
        batch = read(folder/'summary.json')
        assert batch['probe_sha256']==digest(folder/'sample.dll')
        pid = None
        for i,row in enumerate(batch['per_run'],1):
            run = folder/'diag'/f'run-{i:03}'
            file = run/'report.json'
            report = read(file)
            if pid is None: pid = report['worker_pid']
            assert report['worker_pid']==pid and report['worker_affinity_mask']==256
            assert report['completed'] and report['updates']==7200 and report['accepted_steps']==52
            assert report['timing_is_diagnostic'] and not report['original_exe_loaded'] and not report['unity_player_loaded']
            assert report['borrowed_checkpoint']==const['borrow']
            for key in ('query_r51','templates_r52'):
                assert report[key]==const[key]
            row['report_sha256'] = digest(file)
            assert digest(run/'inputs.jsonl')==row['input_sha256']
            assert hashlib.sha256(json.dumps(report['casts'],sort_keys=True).encode()).hexdigest()==row['casts_sha256']
            with gzip.open(run/'checkpoints.jsonl.gz','rb') as stream:
                assert hashlib.file_digest(stream,'sha256').hexdigest()==row['state']
            path = run/'cpu-paths.json'
            assert digest(path)==row['paths_sha256']
            bins = Counter()
            rows = read(path)
            for module,pc,stack,n in rows:
                bins[classify(stack,callers,module,pc)] += n
            row['bins'] = bins
            # Cross-check against the established R50 attribution independently.
            c = R50['count'](rows,callers)
            _, checks = totals(bins)
            for k in ('samples','allocation_parent','dirty_bucket','aura_and_find','path.aura','path.find_targets'):
                assert checks[k]==c[k]
        data['batches'][arm] = batch
        data['allocations'][arm] = allocation_sample(previous/alloc,arm,ref,callers)
    return data


def totals(bins):
    phase_count, counts = Counter(), Counter()
    for key,n in bins.items():
        phase, value = key.split('/')
        mask = int(value,16)
        assert 0<=mask<1<<len(FLAGS) and isinstance(n,int) and n>0
        assert phase in PHASES or phase=='unassigned'
        phase_count[phase] += n
        counts['samples'] += n
        active = {key for i,key in enumerate(FLAGS) if mask&(1<<i)}
        a,f,alloc,dirty,co,pas,expr,fn,proj,content,tmp,constraint = [key in active for key in FLAGS[:12]]
        target = a or f
        mem = alloc or dirty
        compound = target or mem or co or pas
        categories = {
            'path.aura':a, 'path.find_targets':f, 'aura_and_find':a and f,
            'target':target, 'entity_target':target and phase=='entity',
            'allocation_parent':alloc, 'dirty_bucket':dirty, 'memory':mem, 'target_memory':target and mem,
            'coroutine':co, 'coroutine_memory':co and mem, 'passive_update':pas,
            'passive_memory':pas and mem, 'expression_or_function':expr or fn, 'projectile':proj,
            'content_hash':content, 'template_frames_or_module':tmp, 'constraint_frames':constraint,
            'compound':compound, 'outside':not compound,
        }
        for name in EXTRA:
            categories['extra.'+name] = name in active
            categories['outside_extra.'+name] = name in active and not compound
        categories['all_coroutine'] = co or 'start' in active
        categories['spawn_and_start'] = 'spawn' in active and 'start' in active
        categories['support_center'] = 'support' in active and 'center' in active
        categories['match_or_targetable'] = 'match' in active or 'targetable' in active
        for name,included in categories.items():
            if included: counts[name] += n
        if not compound: counts['outside.'+phase] += n
    assert counts['samples']==sum(phase_count.values())
    assert counts['target']==counts['path.aura']+counts['path.find_targets']-counts['aura_and_find']
    assert counts['outside']+counts['compound']==counts['samples']
    return phase_count, counts


def verify(data):
    assert data['refs']==[digest(REF50),digest(REF52)] and tuple(data['flags'])==FLAGS
    ref = read(REF52)
    assert set(data['batches'])==set(data['allocations'])==set(ARMS)
    result = {}
    for arm,(series,_) in ARMS.items():
        batch = data['batches'][arm]
        assert batch['diagnostic'] and batch['arm']==arm and batch['cpu']==8
        assert len(batch['per_run'])==15
        const = ref['series'][series]['jobs'][0]['constants']
        bins = Counter()
        for i,row in enumerate(batch['per_run']):
            assert row['warm']==(i>0) and sum(row['bins'].values())==row['native']>0
            assert row['input_sha256']==const['inputs_sha256'] and row['state']==const['checkpoints_sha256']
            assert row['casts_sha256']==const['casts_sha256']
            totals(row['bins'])
            if i: bins.update(row['bins'])
        assert batch['native']['count']==sum(bins.values())
        events = Counter()
        classes = Counter()
        assert len(data['allocations'][arm])==2
        for row in data['allocations'][arm]:
            assert sum(row['bins'].values())==sum(row['events'].values())
            assert set(row['events'])<=set(read(REF50)['callers'])
            events.update(row['bins'])
            classes.update(row['classes'])
        metrics = {'closures':dict(classes)}
        for key,table in (('cpu',bins),('alloc',events)):
            phases,counts = totals(table)
            if key=='alloc': assert counts['samples']==counts['allocation_parent']
            fields = {**counts, **{'phase.'+k:n for k,n in phases.items()}}
            metrics[key] = dict(counts=fields, pct={k:round(100*v/counts['samples'],3) for k,v in fields.items()})
        result[arm] = metrics
    return result


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results',type=Path)
    p.add_argument('--r52',type=Path)
    p.add_argument('--write',type=Path)
    a=p.parse_args()
    if a.results:
        data=gather(a.results, a.r52 or a.results.parent/'r52-main')
        data['computed']=verify(data)
        if a.write:
            a.write.write_bytes((json.dumps(data,indent=1,allow_nan=False)+'\n').encode())
    else:
        data=read(EVIDENCE)
        assert data['computed']==verify(data)
    for arm,row in data['computed'].items():
        print(arm, row['closures'])
        for name in ('cpu','alloc'):
            print(name,row[name]['counts']['samples'],json.dumps(row[name]['pct'],sort_keys=True))
