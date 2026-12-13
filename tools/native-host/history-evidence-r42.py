"""Aggregate fresh history comparisons. Use without --results to verify the public summary."""
from pathlib import Path
from collections import defaultdict
import argparse
import gzip
import hashlib
import importlib.util
import json
from statistics import median
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('series', HERE / 'benchmark-update-series.py')
series = importlib.util.module_from_spec(spec)
spec.loader.exec_module(series)
read, require = series.read, series.require
ARMS = {600: (5, 'both history history both'), 30: (3, 'history both both history')}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def collect(root):
    x = dict(shadow=[], runs={}, sources={n:sha(HERE/n) for n in ['history_r42.py','run-battle.py']})
    for i in (1,2):
        d = root/'diagnose42'/('run-%03d'%i)
        r = read(d/'report.json')
        require(r['timing_is_diagnostic'] and r['observation_metadata']['history_shadow'], 'Not diagnostic')
        require(not r['original_exe_loaded'] and not r['unity_player_loaded'] and r['completed'], 'Not standalone')
        with gzip.open(d/'checkpoints.jsonl.gz','rb') as f:
            digest = hashlib.file_digest(f,'sha256').hexdigest()
        x['shadow'].append(dict(history=r['observation_metadata']['history'], report=sha(d/'report.json'),
                        updates=r['updates'],casts=r['accepted_steps'],states=digest,inputs=sha(d/'inputs.jsonl')))
    for stride, (n, order) in ARMS.items():
        folder = root/('history'+str(stride))
        obj = read(folder/'series.json')
        cfg = SimpleNamespace(cpu=10,seed=371,frames=7200,casts=52,checkpoint=stride)
        require(obj['order']==order.split() and len(obj['jobs'])==4 and obj['repeat']==n, 'Unexpected jobs')
        for j, job in enumerate(obj['jobs'],1):
            path = folder/('%02d-%s'%(j,job['group']))
            for k, r in enumerate(job['rows']):
                leaf = path/('run-%03d'%(k+1))
                require(series.sample(leaf,cfg,k)==r,'Raw result changed')
                r['released'] = read(leaf/'report.json')['native_roots']['released_observations']
        x['runs'][str(stride)]=obj
    full = read(root/'proof42.json')
    require(full['matched'] and not full['errors'] and len(full['cases'])==1,'Full replay failed')
    test = full['cases'][0]
    require(test['matched'] and test['stride']==1,'Partial coverage')
    x['full'] = {k:{name:test[k][name] for name in ('frames','seed','stage','decompressed_sha256','records',
                    'casts','inputs_sha256','raw_sha256','observation_metadata','plan_sha256','fixture_sha256',
                    'runtime_tables_sha256','worker_affinity_mask')} for k in ('baseline','candidate')}
    return x


def validate(x):
    r41=read(HERE/'evidence/r41-series.json')
    ref=r41['runs']['baseline']['jobs'][0]['rows'][0]
    report={}
    a,b=x['full']['baseline'],x['full']['candidate']
    for k in ('seed','stage','frames','records','inputs_sha256','decompressed_sha256','casts',
              'plan_sha256','fixture_sha256','runtime_tables_sha256'):
        require(a[k]==b[k], 'Full run changed '+k)
    require(int(b['stage'])==1122107 and b['casts']==52 and b['records']==7201 and b['frames']==7200
            and b['seed']==371 and b['worker_affinity_mask']==64,'Unexpected test')
    hist=b['observation_metadata']['history']
    require(hist['fast']>0 and hist['fallback']==0 and not hist['checked'],'Reader not exercised')
    require(len(x['shadow'])==2,'Missing diagnostic')
    for stride,(n,order) in ARMS.items():
        obj=x['runs'][str(stride)]
        require(obj['seed']==371 and obj['checkpoint']==stride and not obj['rich']
                and obj['order']==[j['group']for j in obj['jobs']]==order.split(),'Run protocol mismatch')
        rows=defaultdict(list)
        check=obj['jobs'][0]['rows'][0]['checkpoints_sha256']
        if stride==30:
            for sample in x['shadow']:
                h=sample['history']
                require(sample['states']==check and sample['inputs']==ref['inputs_sha256']
                        and sample['updates']==7200 and sample['casts']==52,'Shadow mismatch')
                require(h['fast']==h['checked']>0 and h['fallback']==0,'Shadow fallback')
        else:
            require(check==ref['checkpoints_sha256'],'R40 checkpoint mismatch')
        for job in obj['jobs']:
            key=job['group']
            require(job['libraries']==r41['runs']['baseline']['jobs'][0]['libraries'],'Library mismatch')
            require(len(job['rows'])==n,'Missing repeat')
            for k,r in enumerate(job['rows']):
                require(r['checkpoints_sha256']==check and r['inputs_sha256']==ref['inputs_sha256']
                        and r['casts_sha256']==ref['casts_sha256'],'Different state or action')
                require(r['warm']==bool(k) and r['worker_mask']==1024 and r['standalone'] and
                        r['updates']==7200 and r['accepted']==52 and r['frames_logged']==1+7200//stride,
                        'Result mismatch')
                require(r['metadata']['fast'] and not r['polling']['fallback'],'Unexpected options')
                hist=r['metadata'].get('history')
                require(bool(hist)==(key=='history'),'Wrong observation')
                if hist:
                    require(hist['fast']>0 and not hist['fallback'] and not hist['checked'],'Not live')
                if k:rows[key].append(r)
        out={}
        for k,v in rows.items():
            out[k]=dict(n=len(v),total_ms=median(r['total_ms']for r in v),
                    compute_ms=median(r['host_compute_ms']for r in v),
                    outside_compute_ms=median(r['observed_ms']-r['host_compute_ms']for r in v),
                    maintenance_ms=median(r['gc_ms']for r in v),roots=median(r['released']for r in v))
            require(obj['warm_ms'][k]['median']==out[k]['total_ms'],'Median mismatch')
        report[str(stride)]=out
    return report


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--results',type=Path)
    p.add_argument('--evidence',type=Path,default=HERE/'evidence'/'r42-history.json')
    opt=p.parse_args()
    data=collect(opt.results)if opt.results else read(opt.evidence)
    result=validate(data)
    if opt.results:
        data['summary']=result
        opt.evidence.write_text(json.dumps(data,separators=(',',':'),allow_nan=False)+'\n',encoding='utf8')
    require(data['summary']==result,'Changed summary')
    print(json.dumps(result))
