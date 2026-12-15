"""Run R67 in new standalone processes using the same R66 fixture and options."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
from types import SimpleNamespace

from audit_control_series import HERE, read, digest, score_native_result

B=runpy.run_path(str(HERE/'benchmark-update-series.py'))
REF=HERE/'evidence/r66-keys.json'
# A is R40 both. B is unmodified control60. C combines six isolated changes.
ORDERS=('CAAC','ACCA','BCCB','CBBC')
OPTIONS=dict(A='compare/02-both',B='isolate/01-control60',C='compare/01-keys66')
ADD={'--experimental-hash-r47':'r47-main/hash47.dll',
     '--experimental-stats-r61':'r61-main/live/stats61.dll',
     '--experimental-aura-r62':'r62-main/live/aura62.dll',
     '--experimental-layout-r63':'r63-main/live/layout63.json'}
HINT='r65-hint/hint/pools59.dll'
COMMON=SimpleNamespace(cpu=10,seed=371,casts=52,checkpoint=600,frames=7200)


def launch(local,command,dst,arm):
    cmd=[sys.executable,'-B',str(HERE/'run-battle.py'),*command[3:]]
    cmd[cmd.index('--output')+1]=str(dst)
    if arm=='C':
        cmd[cmd.index('--experimental-pools-r59')+1]=str(local/HINT)
        cmd.append('--experimental-combined-r67')
        for key,path in ADD.items():
            cmd.extend((key,str(local/path)))
    assert not dst.exists()
    B['save'](dst.with_suffix('.command.json'),cmd)
    with dst.with_suffix('.log').open('xb') as log:
        subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True)


def trace(path,ref):
    report=read(path/'report.json')
    assert report['completed'] and not report['timing_is_diagnostic']
    assert not report['original_exe_loaded'] and not report['unity_player_loaded']
    assert report['worker_affinity_mask']==64 and report['updates']==ref['frames']
    assert report['accepted_steps']==ref['casts'] and not report['reused_data']
    assert digest(path/'inputs.jsonl')==ref['native_raw_sha256']['inputs.jsonl']
    assert hashlib.sha256(json.dumps(report['casts'],sort_keys=True,allow_nan=False).encode()).hexdigest()==ref['accepted_casts_sha256']
    with gzip.open(path/'checkpoints.jsonl.gz','rb') as f:
        assert hashlib.file_digest(f,'sha256').hexdigest()==ref['decompressed_sha256']
    data={k:report['final'][k] for k in ('battle','summary','boss')}
    assert data==ref['score_inputs']
    assert report['hash_r47']['mismatches']==0
    print('matched',ref['seed'],ref['states'],score_native_result(data,True,'raid-progress',data['boss'])[0],flush=True)


def run(local,out):
    base=local/'r66-keys'
    out.mkdir()
    prior=read(REF)
    B['pin'](6)
    matrix=read(base/'eq/matrix.json')
    for ref in prior['eq']['cases']:
        seed=ref['seed']
        case=next(c for c in matrix['cases'] if c['seed']==seed)
        dst=out/str(seed)
        launch(local,case['commands']['custom'],dst,'C')
        trace(dst,ref)
    B['pin'](10)
    first=read(base/'compare/series.json')['jobs'][0]['rows'][0]
    for i,order in enumerate(ORDERS):
        for j,arm in enumerate(order):
            dst=out/f'{i}-{j}-{arm}'
            cmd=read(base/(OPTIONS[arm]+'.command.json'))
            assert cmd[cmd.index('--repeat')+1]=='7'
            launch(local,cmd,dst,arm)
            rows=[]
            for n in range(7):
                row=B['sample'](dst/f'run-{n+1:03}',COMMON,n)
                assert all(row[k]==first[k] for k in ('checkpoints_sha256','inputs_sha256','casts_sha256'))
                rows.append(row)
            B['save'](dst/'samples.json',rows)
            print(i,j,arm,[round(r['total_ms'],3) for r in rows],flush=True)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--local-root',type=Path,required=True)
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    run(args.local_root.resolve(strict=True),args.out.resolve())
