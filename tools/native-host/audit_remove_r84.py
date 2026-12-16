"""Compare native and value-enumerator removal transcripts in diagnostic workers."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import struct
import sys

from audit_control_series import HERE,read,digest
from native_static_r81 import signature as static
from native_reads_r82 import signature
import profile_sets_r79 as Profile

RUN=runpy.run_path(str(HERE/'run-remove-r84.py'))
R67=RUN['R67']
PREV=HERE/'evidence/r83-events.json'
OLDER=HERE/'evidence/r82-lookups.json'
DIAG=('control','trace')
ARMS=(*DIAG,'fast')
BINAH=('1007','8')


def analyze(raw,frames):
    """Decode entire stream. A missing final Clear or an extra frame is fatal."""
    if len(raw)%16: raise ValueError('Partial queue event')
    records=iter(struct.iter_unpack('<IIII',raw))
    empty=[0]*6
    ids=[0]*6
    misses=[0]*6
    for _ in range(frames):
        for lane in range(6):
            opening=next(records,None)
            if not opening or opening[:2]!=(0,lane): raise ValueError('Missing queue')
            n,start=opening[2:]
            empty[lane]+=int(n==0)
            for _ in range(n):
                event=next(records,None)
                if not event or event[:2]!=(1,lane) or event[3]>1: raise ValueError('Invalid removal')
                ids[lane]+=1
                misses[lane]+=1-event[3]
            if next(records,None)!=(2,lane,0,(start+1)&0xffffffff):
                raise ValueError('Incorrect Clear size or version')
    if next(records,None) is not None: raise ValueError('Unexpected queue')
    return dict(frames=frames,empty=empty,ids=ids,misses=misses)


def compare(paths):
    rows=[]
    previous=None
    for mode in DIAG:
        path=paths[mode]
        r=read(path/'report.json')
        q=r['remove_r84']
        raw=gzip.decompress((path/'queues84.bin.gz').read_bytes())
        assert q['mode']=='full' and q['variant']==mode and r['timing_is_diagnostic']
        assert q['sha256']==hashlib.sha256(raw).hexdigest() and q['records']*16==len(raw)
        assert r['completed'] and not r['original_exe_loaded'] and not r['unity_player_loaded']
        if previous is not None:
            assert raw==previous
            assert all(old[k]==r[k] for k in ('updates','casts','final','accepted_steps','worker_affinity_mask'))
        else: old=r
        previous=raw
        rows.append(dict(q,lib=r['hash_r47']['sha256'],report=digest(path/'report.json')))
    return dict(analyze(previous,r['updates']),rows=rows)


def verify_pair(pair,lib,frames):
    assert frames==pair['frames']>0
    assert len(pair['empty'])==len(pair['ids'])==len(pair['misses'])==6
    for n,ids,miss in zip(pair['empty'],pair['ids'],pair['misses'],strict=True):
        assert 0<=n<=frames and ids>=frames-n and 0<=miss<=ids
        assert (n==frames)==(ids==0)
    for arm,row in zip(DIAG,pair['rows'],strict=True):
        assert row['variant']==arm and row['lib']==lib[arm] and row['mode']=='full'
        assert len(row['sha256'])==len(row['report'])==64
        assert row['records']==12*frames+sum(pair['ids'])
        if arm=='trace': assert 6*frames-1<=row['walked']<=6*frames
        else: assert row['walked']==0
    assert pair['rows'][0]['sha256']==pair['rows'][1]['sha256']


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
    assert r['hash_r47']['sha256']==digest(root/(mode+'84.dll'))
    assert r['completed'] and not r['original_exe_loaded'] and not r['unity_player_loaded']
    assert r['worker_affinity_mask']==256 and not r['reused_data']
    assert r['static_r81']==static('stack') and r['reads_r82']==signature('full')
    assert r['stats_r61']==dict(sha256=read(OLDER)['lib']['fast'],diagnostic=False)
    assert r['timing_is_diagnostic']==(mode!='fast')
    assert r['remove_r84']['mode']=='full' and r['remove_r84']['variant']==mode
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
            cmd=RUN['command'](src,path,root/(arm+'84.dll'))
            if launch:
                RUN['execute'](cmd,path)
                print(label,arm,flush=True)
            rows.append(case_record(root,case,cmd,path,arm))
        items[label]=dict(states=rows,queues=compare(paths))
    return items


def search_command(root,mode):
    cmd=read(root/'search.command.json')
    dest=root/('search-'+mode)
    cmd[:3]=[sys.executable,'-B',str(HERE/'search-native.py')]
    cmd[cmd.index('--output')+1]=str(dest)
    cmd[cmd.index('--hash-r47')+1]=str(root/(mode+'84.dll'))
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
        items.append(dict(seed=case['seed'],id=case['id'],checks=checks,queues=compare(paths)))
    return items


def gather(root):
    return dict(pilots=[compare({a:root/a/f'run-{i:03}' for a in DIAG}) for i in range(1,4)],
                extra=extra(root),search=search(root))


def verify(data,lib,search_results):
    pairs=list(data['pilots'])
    assert len(pairs)==3
    for p in pairs: verify_pair(p,lib,7200)
    assert len({p['rows'][0]['sha256'] for p in pairs})==1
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
        verify_pair(row['queues'],lib,state['final']['battle']['CurrentFrame'])
        pairs.append(row['queues'])
    for row,ref in zip(data['search'],search_results,strict=True):
        assert row['id']==ref['id'] and row['seed']==ref['seed']
        assert row['checks']=={k:ref['checks'][k] for k in ('events','states')}
        verify_pair(row['queues'],lib,ref['frames'])
        pairs.append(row['queues'])
    return dict(pairs=len(pairs),calls=sum(p['frames']*6 for p in pairs),
                walked=sum(p['rows'][1]['walked'] for p in pairs),
                **{k:[sum(p[k][i] for p in pairs) for i in range(6)] for k in ('empty','ids','misses')})


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('part',choices=('search','extra','cpu'))
    args=parser.parse_args()
    root=args.root.resolve()
    RUN['B']['pin'](10 if args.part=='search' else 8)
    if args.part=='search': search(root,True)
    elif args.part=='cpu': Profile.run(root,work=root,label='84')
    else:
        for label in ('extra','binah'): (root/label).mkdir()
        extra(root,True)
