"""Recompute standalone R63 timing, replay, allocation and exact-PC evidence."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import runpy

from audit_control_series import Experiment, HERE, read, digest, stats
from native_layout_r63 import TIMED, TRACE, read_plan

R62=runpy.run_path(str(HERE/'summarize-r62.py'))
R61=R62['R61']
R60=R61['R60']
REF=R60['EVIDENCE']
EVIDENCE=HERE/'evidence/r63-layout.json'
T,J='layout63','control60'
KEY='layout_r63'
GUARDS='8f471df94ea3f20a37a625eb8ccfd0ab77dc49fdf4abc82c84e2c743839f7435'
# These seven addresses identify code, not battle frames, seeds or data.
STARTS={'0x1431e40':0x1431e6d,'0x141d9e0':0x141da30,'0x12afcf0':0x12afd1f,
        '0x13feec0':0x13feee9,'0x128f490':0x128f4a7,'0x1400440':0x1400453,
        '0x143dc20':0x143dc3f}


def ranges(guards):
    buf=(json.dumps(guards,sort_keys=True,separators=(',',':'))+'\n').encode()
    assert hashlib.sha256(buf).hexdigest()==GUARDS
    return {b['entry']:range(STARTS[b['entry']],STARTS[b['entry']]+b['bytes']) for b in guards['blocks']}


# Fixed method extents from the unwind records of the verified 480345 image.
# Split direct instruction samples from nested callbacks, allocations, etc.
LISTS={
    'enumeration':((0x4dfd870,0x4dfd8ab),(0x4dfd8c0,0x4dfd968),
                   (0x6dc99d0,0x6dc9a06),(0x6dc9a10,0x6dc9a90)),
    'index':((0x6dc88f0,0x6dc892f),),
    'storage':((0x6dc8460,0x6dc8700),(0x6dc8720,0x6dc882b),(0x6dc8c20,0x6dc8c87)),
    'walk':((0x6dc9050,0x6dc9082),(0x6dc9490,0x6dc95b4),(0x6dc95c0,0x6dc95f0),
            (0x6dc95f0,0x6dc96cb),(0x6dc98f0,0x6dc99c1),(0x6dc9c10,0x6dc9c43),
            (0x6dca6d0,0x6dca8b5),(0x6dcac30,0x6dcacce))}
LIST_ENTRIES={hex(a) for spans in LISTS.values() for a,b in spans}


def list_bucket(module,pc,path):
    if module=='GameAssembly.dll':
        offset=int(pc,16)
        for name,spans in LISTS.items():
            if any(a<=offset<b for a,b in spans):
                return name
    if LIST_ENTRIES.intersection(path):
        if module=='pools59.dll' or R61['GROUPS']['allocator'].intersection(path):
            return 'nested_allocation'
        return 'nested_other'
    return 'outside'


def record_pc(root,arm,sites):
    folder=root/('pc-'+arm)
    meta=read(folder/'summary.json')
    assert meta['probe_sha256']==digest(folder/'sample.dll') and meta['arm']==arm
    assert meta['diagnostic'] and meta['cpu']==8 and meta['pc']=='instruction'
    rows=[]
    for i,sample in enumerate(meta['per_run'],1):
        run=folder/f'diag/run-{i:03}'
        trace=run/'cpu-paths.json'
        r=read(run/'report.json')
        assert digest(trace)==sample['paths_sha256']
        assert r['timing_is_diagnostic'] and r['reused_data']==(i>1)
        pcs=Counter()
        lists=Counter()
        outside=0
        for mod,pc,path,n in read(trace):
            lists[list_bucket(mod,pc,path)]+=n
            if mod=='GameAssembly.dll' and any(int(pc,16) in site for site in sites.values()):
                pcs[pc]+=n
            else:
                outside+=n
        rows.append(dict(**R60['R55']['diagnostic'](run,True),helper=r.get(KEY),
                         total=sample['native'],outside=outside,pcs=dict(pcs),lists=dict(lists),trace=digest(trace)))
    return dict(rows=rows,probe=meta['probe_sha256'])


def pc_report(group,sites,token,helper):
    rows=group['rows']
    assert len(rows)==15 and len(group['probe'])==64
    counts=Counter()
    lists=Counter()
    for i,row in enumerate(rows):
        assert row['token']==token and row['helper']==helper and len(row['trace'])==64
        assert set(row['lists'])<=set(LISTS)|{'nested_allocation','nested_other','outside'}
        assert sum(row['lists'].values())==row['total'] and all(n>0 for n in row['lists'].values())
        if i: lists.update(row['lists'])
        assert row['outside']>0 and row['outside']+sum(row['pcs'].values())==row['total']
        for pc,n in row['pcs'].items():
            name,=[name for name,site in sites.items() if int(pc,16) in site]
            assert n>0
            if i: counts[name]+=n
    return dict(total=sum(r['total'] for r in rows[1:]),setup=sum(counts.values()),hits=dict(counts),
                lists=dict(lists),direct=sum(lists[k] for k in LISTS))


def probes(root):
    g=R60['probes'](root,(J,T),KEY)
    g['guards']=read(root/'checked/guards.json')
    sites=ranges(g['guards'])
    for file,key in (('layout63.plan','timed'),('trace63.plan','trace')):
        sha,blocks=read_plan(root/'checked'/file)
        assert {hex(b['entry']):range(b['start'],b['end']) for b in blocks}==sites
        g[key]=sha
    g['offsets']={arm:record_pc(root,arm,sites) for arm in (J,T)}
    g['alloc']=[]
    for i in range(1,4):
        run=root/f'calls/diag/run-{i:03}'
        r=read(run/'report.json')
        assert r['timing_is_diagnostic'] and r['reused_data']==(i>1)
        g['alloc'].append(dict(**R60['R55']['diagnostic'](run,True),layout_r63=r[KEY],**R61['allocations'](run)))
    g['shadow']=[R61['shadow'](root/f'pilot/run-{i:03}',KEY) for i in (1,2,3)]
    g['extra']={str(s):R61['shadow'](root/f'shadow/{s}',KEY) for s in (609,932,314159)}
    for i,r in enumerate(g['cpu'],1):
        path=f'cpu/diag/run-{i:03}/cpu-paths.json'
        before=root.parent/'r60-main'/path
        r.update(baseline=digest(before),budget=R61['budget'](root/path),prior_budget=R61['budget'](before),
                 phase=R62['phase_counts'](root/path),prior_phase=R62['phase_counts'](before))
    return g


def check_probes(p,token,step,query,filters,pools,control,helper):
    out=R60['check_probes'](p,token,step,query,filters,pools,control,(J,T),REF)
    prev=read(REF)
    assert len(p['alloc'])==3
    out['alloc']=R61['allocation_report'](p['alloc'],p['census'],helper,token,KEY)
    assert p['timed']==helper['sha256']==TIMED and p['trace']==TRACE
    sites=ranges(p['guards'])
    out['pc']={k:pc_report(p['offsets'][k],sites,token,helper if k==T else None) for k in (J,T)}
    for rows in (p['cpu'],p['census'],p['ticks'][T]):
        assert all(row[KEY]==helper for row in rows)
    assert all(row[KEY] is None for row in p['ticks'][J])
    refs={str(e['seed']):e for e in prev['eq']['cases']}
    assert len(p['shadow'])==3 and set(p['extra'])==set(refs)-{'371'}
    sizes={b['entry']:b['slots'] for b in p['guards']['blocks']}
    def workload(row):
        lib=row['helper']
        assert lib['diagnostic'] and lib['sha256']==TRACE
        counts=lib['counts']
        assert set(counts)==set(sizes) and all(isinstance(v,int) and v>=0 for v in counts.values())
        assert counts['0x1400440']==row['frames']>0
        return dict(invocations=sum(counts.values()),slots=sum(sizes[k]*n for k,n in counts.items()))
    out['work']={'371':workload(p['shadow'][0])}
    for i,row in enumerate(p['shadow']):
        assert row['warm']==bool(i) and row['frames']==7200 and row['accepted']==52 and row['token']==token
        assert row['helper']==p['shadow'][0]['helper'] and all(row['helper']['counts'].values())
    for seed,row in p['extra'].items():
        assert not row['warm']
        ref=refs[seed]
        assert row['frames']==ref['frames'] and row['accepted']==ref['casts']
        assert row['token']==[ref['decompressed_sha256'],ref['native_raw_sha256']['inputs.jsonl'],
                              ref['accepted_casts_sha256']]
        out['work'][seed]=workload(row)
    out['coverage']={}
    out['phase_counts']={}
    for k,prefix in ((J,'prior_'),(T,'')):
        groups=Counter()
        phases=Counter()
        for i,r in enumerate(p['cpu']):
            old=prev['probes']['cpu'][i]
            assert r['baseline']==old['paths']
            n=(old if k==J else r)['hits']['samples']
            for dest,field in ((groups,'budget'),(phases,'phase')):
                v=r[prefix+field]
                assert sum(v.values())==n and all(x>0 for x in v.values())
                if i: dest.update(v)
        g=R61['budget_report'](groups)
        src=prev['computed']['probes'] if k==J else out
        assert g['groups']['allocator']['inclusive']==src['cpu']['union']
        out['coverage'][k]=g
        out['phase_counts'][k]=R62['phase_report'](phases,g)
    return out


audit=Experiment(REF,J,T,6301,probes,check_probes,
                 ('--experimental-layout-r63',KEY,'layout63.plan'))
ORDERS=audit.orders
gather=audit.gather
verify=audit.verify


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results',type=Path)
    parser.add_argument('--write',type=Path)
    args=parser.parse_args()
    if args.results:
        evidence=gather(args.results)
        evidence['computed']=verify(evidence)
        if args.write:
            args.write.write_bytes((json.dumps(evidence,indent=1,allow_nan=False)+'\n').encode())
    else:
        evidence=read(EVIDENCE)
        assert verify(evidence)==evidence['computed']
    print(json.dumps(evidence['computed'],indent=1))
