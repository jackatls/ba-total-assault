"""Check R83 event digests on additional casts, seeds, ShiroKuro and Binah."""
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import sys

from audit_control_series import HERE, read, digest
from native_digest_r83 import check
from native_reads_r82 import signature
from native_static_r81 import signature as static
import profile_sets_r79 as Profile

RUN=runpy.run_path(str(HERE/'run-digests-r83.py'))
R67=RUN['R67']
PREV=HERE/'evidence/r82-lookups.json'


def plan(root):
    base=root.parent/'r82-lookups'
    for case in read(R67['REF'])['eq']['cases'][1:]:
        seed=str(case['seed'])
        yield base/'replay'/(seed+'.command.json'),root/'extra'/seed,'shadow',case
    for case in read(PREV)['binah']:
        stage=case['stage']
        for mode in ('fast','shadow'):
            yield base/'binah'/(stage+'-fast.command.json'),root/'binah'/(stage+'-'+mode),mode,case


def record(src,path,mode,case,root):
    lib=root/(mode+'83.dll')
    assert read(path.with_suffix('.command.json'))==RUN['command'](src,path,lib)
    r=read(path/'report.json')
    assert r['completed'] and not r['original_exe_loaded'] and not r['unity_player_loaded']
    assert r['worker_affinity_mask']==256 and not r['reused_data']
    assert r['hash_r47']['sha256']==digest(lib)
    assert r['static_r81']==static('stack') and r['reads_r82']==signature('full')
    assert r['stats_r61']==dict(sha256=read(PREV)['lib']['fast'],diagnostic=False)
    assert r['timing_is_diagnostic']==(mode=='shadow')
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
        cmd=read(src)
        assert digest(Path(cmd[cmd.index('--fixture')+1]))==case['rows'][0]['fixture']
        assert cfg['checkpoint_frames']==30 and read(Path(cmd[cmd.index('--plan')+1]))['steps']==[]
    else:
        assert digest(path/'inputs.jsonl')==case['native_raw_sha256']['inputs.jsonl']
        assert hashlib.sha256(json.dumps(r['casts'],sort_keys=True).encode()).hexdigest()==case['accepted_casts_sha256']
        assert cfg['checkpoint_frames']==case['stride']
    return dict(name=path.name,mode=mode,seed=cfg['initial']['RandomSeed'],sha=r['hash_r47']['sha256'],
                events=check(r['digest_r83']),states=len(frames),trace=h.hexdigest(),final=summary,
                report=digest(path/'report.json'))


def gather(root):
    return [record(*args,root) for args in plan(root)]


def verify(rows,lib,eq,base):
    result={}
    cases=read(R67['REF'])['eq']['cases'][1:]
    names=[(str(c['seed']),'shadow',c) for c in cases]
    names.extend((c['stage']+'-'+m,m,c) for c in base['binah'] for m in ('fast','shadow'))
    for row,(name,mode,c) in zip(rows,names,strict=True):
        assert row['name']==name and row['mode']==mode and row['seed']==c['seed']
        assert row['sha']==lib[mode]
        events=check(row['events'])
        assert events['mode']=='full' and events['shadow']==(mode=='shadow')
        if 'rows' in c:
            ref=c['rows'][0]
            assert ref['arm']=='native' and row['final']==ref['final'] and row['trace']==ref['trace']
            assert row['states']==ref['states']
            compare=result.get(c['stage']+'-fast')
        else:
            assert row['final']==c['score_inputs'] and row['trace']==c['decompressed_sha256']
            assert row['states']==c['states']
            compare=eq[name]
        if compare is not None:
            assert (events['calls'],events['trace'])==(compare['calls'],compare['trace'])
        result[name]=events
    return result


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    RUN['B']['pin'](8)
    root=Path(sys.argv[1]).resolve()
    (root/'binah').mkdir()
    (root/'extra').mkdir()
    for args in plan(root):
        src,path,mode,case=args
        RUN['launch'](src,path,root/(mode+'83.dll'))
        print(path.name,record(*args,root)['events'],flush=True)
    Profile.run(root,work=root,label='83')
