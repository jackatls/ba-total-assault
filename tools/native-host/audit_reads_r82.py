"""Additional checked R82 lookup runs. Never use the shadow worker for timing."""
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import sys

from audit_control_series import HERE, read, digest
from native_reads_r82 import SITES,OLD,signature
from native_stats_r61 import check
import profile_sets_r79 as Profile

RUN=runpy.run_path(str(HERE/'run-reads-r82.py'))
R67=RUN['R67']


def counts(report):
    c=check(report['stats_r61']['counts'])
    assert report['timing_is_diagnostic'] and report['stats_r61']['diagnostic']
    info=report['reads_r82']
    bysite=info['reads']
    assert info==dict(signature('full'),reads=bysite)
    assert bysite==sorted(bysite) and len({pc for pc,*_ in bysite})==len(bysite)
    assert all(pc in SITES and 0<=hits<=n and n>0 and 0<order<2**64 for pc,n,hits,order in bysite)
    assert sum(n for _,n,_,_ in bysite)==c['direct']
    assert sum(n for _,_,n,_ in bysite)==c['hits']
    assert c['calls']>0 and c['direct']>0
    return dict(total=c['direct'],added=sum(n for pc,n,_,_ in bysite if pc not in OLD),
                hits=c['hits'],miss=c['misses'],other=c['calls']-c['direct'],sites=len(bysite))


def case_record(path,case,sha):
    r=read(path/'report.json')
    assert r['completed'] and not r['original_exe_loaded'] and not r['unity_player_loaded']
    assert r['worker_affinity_mask']==256 and r['updates']==case['frames']
    assert r['accepted_steps']==case['casts'] and not r['reused_data']
    assert r['stats_r61']['sha256']==sha
    assert digest(path/'inputs.jsonl')==case['native_raw_sha256']['inputs.jsonl']
    assert hashlib.sha256(json.dumps(r['casts'],sort_keys=True).encode()).hexdigest()==case['accepted_casts_sha256']
    assert {k:r['final'][k] for k in ('battle','summary','boss')}==case['score_inputs']
    with gzip.open(path/'checkpoints.jsonl.gz','rb') as f:
        trace=hashlib.file_digest(f,'sha256').hexdigest()
    assert trace==case['decompressed_sha256']
    return dict(seed=case['seed'],trace=trace,report=digest(path/'report.json'),
                **{k:r[k] for k in ('stats_r61','reads_r82','timing_is_diagnostic','static_r81')})


def gather(root):
    return [case_record(root/'extra'/str(case['seed']),case,digest(root/'shadow.dll'))
            for case in read(R67['REF'])['eq']['cases'][1:]]


def run(root):
    RUN['B']['pin'](8)
    folder=root/'extra'
    folder.mkdir()
    for case in read(R67['REF'])['eq']['cases'][1:]:
        seed=str(case['seed'])
        src=root.parent/'r81-static/replay'/(seed+'.command.json')
        RUN['launch'](src,folder/seed,root/'shadow.dll')
    for record in gather(root):
        print(record['seed'],counts(record),flush=True)
    Profile.run(root,work=root,label='82')


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    run(Path(sys.argv[1]).resolve())
