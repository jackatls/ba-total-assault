"""Verify R85 shadow calls and the fully accelerated secondary replays."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import sys

from audit_control_series import HERE,read,digest
from native_static_r81 import signature as static
from native_reads_r82 import signature
import profile_sets_r79 as Profile

RUN=runpy.run_path(str(HERE/'run-keys-r85.py'))
R67=RUN['R67']
PREV=HERE/'evidence/r83-events.json'
OLDER=HERE/'evidence/r82-lookups.json'
DIAG=('shadow',)
ARMS=(*DIAG,'fast')


def inspect(path):
    r=read(path/'report.json')
    assert r['timing_is_diagnostic'] and r['completed']
    assert not r['original_exe_loaded'] and not r['unity_player_loaded']
    assert r['keys_r85']['variant']=='shadow' and r['remove_r84'] is None
    return dict(report=digest(path/'report.json'),lib=r['hash_r47']['sha256'],**r['keys_r85'])


def verify_query(q,lib):
    assert q['lib']==lib['shadow'] and len(q['report'])==64
    assert q['mode']=='full' and q['variant']=='shadow'
    assert q['checked']==q['found']+q['miss']==q['actions']+q['packs']>0
    assert q['mismatches']==0
    assert 0<=q['resolution']<=2 and q['resolution']+q['other_key']<=q['fallback']
    for field in ('actions','packs','found','miss','fallback','other_key'):
        assert type(q[field])==int and q[field]>=0


def plan(root):
    base=root.parent/'r83-events'
    for case in read(R67['REF'])['eq']['cases'][1:]:
        seed=str(case['seed'])
        yield seed,base/'replay'/(seed+'.command.json'),root/'extra',DIAG,case
    for case in read(OLDER)['binah']:
        stage=case['stage']
        yield stage,base/'binah'/(stage+'-fast.command.json'),root/'binah',ARMS,case


def case_record(root,case,cmd,path,mode):
    r=read(path/'report.json')
    assert read(path.with_suffix('.command.json'))==cmd
    assert r['hash_r47']['sha256']==digest(root/(mode+'85.dll'))
    assert r['completed'] and not r['original_exe_loaded'] and not r['unity_player_loaded']
    assert r['worker_affinity_mask']==256 and not r['reused_data']
    assert r['static_r81']==static('stack') and r['reads_r82']==signature('full')
    assert r['stats_r61']==dict(sha256=read(OLDER)['lib']['fast'],diagnostic=False)
    assert r['timing_is_diagnostic']==(mode!='fast')
    assert r['keys_r85']['mode']=='full' and r['keys_r85']['variant']==mode
    cfg=read(path/'configuration.json')
    with gzip.open(path/'checkpoints.jsonl.gz','rb') as f:
        h=hashlib.sha256()
        frames=[]
        for line in f:
            h.update(line)
            frames.append(json.loads(line)['battle']['CurrentFrame'])
    summary={k:r['final'][k] for k in ('battle','summary','boss')}
    assert frames==[*range(0,r['updates'],cfg['checkpoint_frames']),r['updates']]
    assert r['accepted_steps']==case['casts'] and r['updates']==summary['battle']['CurrentFrame']
    if 'rows' in case:
        assert not r['casts'] and cfg['initial']['StageId']==case['stage']
        assert digest(Path(cmd[cmd.index('--fixture')+1]))==case['rows'][0]['fixture']
        assert cfg['checkpoint_frames']==30 and read(Path(cmd[cmd.index('--plan')+1]))['steps']==[]
    else:
        assert digest(path/'inputs.jsonl')==case['native_raw_sha256']['inputs.jsonl']
        assert hashlib.sha256(json.dumps(r['casts'],sort_keys=True).encode()).hexdigest()==case['accepted_casts_sha256']
        assert cfg['checkpoint_frames']==case['stride']
    return dict(arm=mode,seed=cfg['initial']['RandomSeed'],lib=r['hash_r47']['sha256'],
                states=len(frames),trace=h.hexdigest(),final=summary,report=digest(path/'report.json'))


def extra(root,launch=False):
    items={}
    for label,src,folder,arms,case in plan(root):
        paths={a:folder/(label+'-'+a) for a in arms}
        rows=[]
        for arm,path in paths.items():
            cmd=RUN['command'](src,path,root/(arm+'85.dll'))
            if launch:
                RUN['execute'](cmd,path)
                print(label,arm,flush=True)
            rows.append(case_record(root,case,cmd,path,arm))
        items[label]=dict(states=rows,queries=inspect(paths['shadow']))
    return items


def search_command(root,mode):
    cmd=read(root/'search.command.json')
    dest=root/('search-'+mode)
    cmd[:3]=[sys.executable,'-B',str(HERE/'search-native.py')]
    cmd[cmd.index('--output')+1]=str(dest)
    cmd[cmd.index('--hash-r47')+1]=str(root/(mode+'85.dll'))
    return cmd,dest


def search(root,launch=False):
    for mode in DIAG:
        cmd,folder=search_command(root,mode)
        if launch: RUN['execute'](cmd,folder)
        assert read(folder.with_suffix('.command.json'))==cmd
    items=[]
    for case in read(R67['REF'])['search']:
        key=f"candidate-{case['id']:06}-seed-{case['seed']}"
        paths={a:root/('search-'+a)/key for a in DIAG}
        fast=read(root/'search'/key/'report.json')
        checks={k:digest(root/'search'/key/f) for k,f in [('events','program-events.jsonl'),('states','checkpoints.jsonl')]}
        for path in paths.values():
            r=read(path/'report.json')
            assert r['worker_affinity_mask']==1024
            for field in ('casts','inputs','search_program','updates','final','static_r81','reads_r82','stats_r61'):
                assert r[field]==fast[field],field
            assert checks=={k:digest(path/f) for k,f in [('events','program-events.jsonl'),('states','checkpoints.jsonl')]}
        items.append(dict(seed=case['seed'],id=case['id'],checks=checks,queries=inspect(paths['shadow'])))
    return items


def gather(root):
    return dict(pilots=[inspect(root/'shadow'/f'run-{i:03}') for i in range(1,4)],
                extra=extra(root),search=search(root))


def verify(data,lib,search_results):
    pairs=list(data['pilots'])
    assert len(pairs)==3
    assert pairs[1]['checked']==pairs[2]['checked']
    for p in pairs:
        assert p['actions']>0 and p['packs']>0 and p['miss']>0 and p['found']>0
    cases=read(R67['REF'])['eq']['cases'][1:]+read(OLDER)['binah']
    assert len(data['extra'])==len(cases)
    for case in cases:
        binah='rows' in case
        label=case['stage'] if binah else str(case['seed'])
        row=data['extra'][label]
        for state,arm in zip(row['states'],ARMS if binah else DIAG,strict=True):
            assert state['arm']==arm and state['seed']==case['seed'] and state['lib']==lib[arm]
            if binah:
                ref=case['rows'][0]
                assert ref['arm']=='native'
                assert all(state[k]==ref[k] for k in ('states','trace','final'))
            else:
                assert state['states']==case['states'] and state['trace']==case['decompressed_sha256']
                assert state['final']==case['score_inputs']
        assert row['states'][0]['report']==row['queries']['report']
        pairs.append(row['queries'])
    for row,ref in zip(data['search'],search_results,strict=True):
        assert row['id']==ref['id'] and row['seed']==ref['seed']
        assert row['checks']=={k:ref['checks'][k] for k in ('events','states')}
        pairs.append(row['queries'])
    for q in pairs: verify_query(q,lib)
    return dict(runs=len(pairs),**{k:sum(p[k] for p in pairs)
                for k in ('actions','packs','found','miss','fallback','resolution','other_key','checked','mismatches')})


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('part',choices=('search','extra','cpu'))
    args=parser.parse_args()
    root=args.root.resolve()
    RUN['B']['pin'](10 if args.part=='search' else 8)
    if args.part=='search': search(root,True)
    elif args.part=='cpu': Profile.run(root,work=root,label='85')
    else:
        for label in ('extra','binah'): (root/label).mkdir()
        extra(root,True)
