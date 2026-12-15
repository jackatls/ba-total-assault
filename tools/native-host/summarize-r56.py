"""Check per-update managed allocation sequences against the untimed R55 probes."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import runpy
import statistics
import struct

HERE=Path(__file__).resolve().parent
R55=runpy.run_path(str(HERE/'summarize-r55.py'))
read,digest=R55['read'],R55['digest']
REF=R55['EVIDENCE']
EVIDENCE=HERE/'evidence/r56-census.json'
ARMS=('steps54','marks55')
EVENT=struct.Struct('<HHI')


def category(label):
    if label.startswith('System.Predicate<'): return 'predicate'
    if '<>c__DisplayClass' in label: return 'closure'
    if label.startswith('System.Collections.Generic.List.Enumerator<'): return 'enumerator'
    if label.startswith('System.Collections.Generic.List<'): return 'list'
    if label.startswith('MX.Core.Expressions.'): return 'expression'
    if label=='System.Byte[]': return 'byte_array'
    if label.endswith('[]'): return 'other_array'
    if label=='System.Diagnostics.Stopwatch': return 'stopwatch'
    return 'other'


def distribution(values):
    a=sorted(values)
    return dict(total=sum(a),minimum=a[0],median=statistics.median(a),
                p90=a[(9*len(a)-1)//10],p99=a[(99*len(a)-1)//100],
                peak=a[-1],peak_update=values.index(a[-1])+1)


def analyze(raw,metadata,classes):
    # Runtime class table slots depend on process layout. Replace each with
    # its ordinal among sorted type hashes before comparing event order.
    n=metadata['frames']
    slots={int(k):v for k,v in metadata['slots'].items()}
    by_tag={r['tag']:r for r in classes}
    tags=sorted(by_tag)
    assert len(slots)==len(tags)==len(classes) and sorted(slots.values())==tags
    ids={tag:i for i,tag in enumerate(tags)}
    remap={k:ids[v] for k,v in slots.items()}
    normalized=bytearray(len(raw))
    totals=[0]*len(tags)
    payload=[0]*len(tags)
    frequency=[0]*n
    sizes=[0]*n
    last_seen=[0]*len(tags)
    active=[0]*len(tags)
    repeated=[0]*len(tags)
    neighbors=[0]*len(tags)
    labels=[by_tag[t]['label'] for t in tags]
    size_hist=Counter()
    seen={}
    last=0
    previous=None
    for i,(frame,slot,size) in enumerate(EVENT.iter_unpack(raw)):
        assert max(1,last)<=frame<=n and frame-last<=1 and size>0
        if frame!=last:
            seen.clear()
            previous=None
            last=frame
        idx=remap[slot]
        EVENT.pack_into(normalized,i*EVENT.size,frame,idx,size)
        totals[idx]+=1
        payload[idx]+=size
        frequency[frame-1]+=1
        sizes[frame-1]+=size
        size_hist[size]+=1
        if last_seen[idx]!=frame:
            active[idx]+=1
            last_seen[idx]=frame
        key=idx,size
        if key in seen: repeated[idx]+=1
        else: seen[key]=True
        if previous==key: neighbors[idx]+=1
        previous=key
    assert last==n and min(frequency)>0
    groups={}
    items=[]
    for i,t in enumerate(tags):
        assert totals[i]==by_tag[t]['count'] and payload[i]==by_tag[t]['bytes']
        counts=dict(count=totals[i],payload=payload[i],active_updates=active[i],
                    repeat_type=totals[i]-active[i],repeat_exact=repeated[i],adjacent_exact=neighbors[i])
        key=category(labels[i])
        groups.setdefault(key,Counter()).update(counts)
        items.append(dict(tag=t,label=labels[i],**counts))
    # Bind the type dictionary as well as the normalized event bytes.
    h=hashlib.sha256(json.dumps(tags,separators=(',',':')).encode())
    h.update(normalized)
    return dict(sequence=h.hexdigest(),groups=groups,events=distribution(frequency),
                bytes=distribution(sizes),sizes=[list(x) for x in size_hist.most_common(12)],
                top=sorted(items,key=lambda x:(-x['repeat_exact'],x['tag']))[:20])


def closure_sources(folder,ref):
    """Sampled paths only. Attribute each event to one immediate managed caller."""
    rows=[]
    for i in (1,2):
        run=folder/'diag'/f'run-{i+1:03}'
        types=run/'allocation.json'
        assert digest(types)==ref['profiles']['marks55']['alloc'][i]['counts']['sha256']
        labels={r['tag']:r['label'] for r in read(types)}
        source=run/'allocation-paths.json'
        paths=read(source)
        groups=Counter()
        for tag,stack in paths:
            if category(labels[tag]) not in ('closure','predicate'): continue
            assert stack[0]=='0x3a5cb0'
            caller=stack[2] if len(stack)>2 else None
            if caller in R55['R53']['CONSTRAINTS']: key='constraints'
            elif caller in R55['R53']['TEMPLATES']: key='templates'
            elif caller in ('0x1336570','0x1335460'): key='aura'
            else: key='other'
            groups[key]+=1
        rows.append(dict(sha256=digest(source),classes=digest(types),samples=len(paths),groups=groups))
    return rows


def gather(root,paths):
    ref=read(REF)
    data=dict(ref=digest(REF),runs={},sequences={})
    data['sources']=closure_sources(paths,ref)
    done={}
    for arm in ARMS:
        folder=root/arm
        summaries=read(folder/'summary.json')
        assert len(summaries)==3
        rows=[]
        for j,item in enumerate(summaries):
            run=folder/'diag'/f'run-{j+1:03}'
            before=ref['profiles'][arm]['alloc'][j]
            current=R55['diagnostic'](run,arm==ARMS[1])
            assert read(run/'report.json')['timing_is_diagnostic']
            assert item['arm']==arm and item['cpu']==8 and item['diagnostic'] and item['warm']==bool(j)
            for k in ('token','steps','query','marks'): assert current[k]==before[k]
            assert digest(run/'allocation.json')==item['sha256']==before['counts']['sha256']
            meta=read(run/'frames56.json')
            assert meta['frames']==7200
            raw=gzip.decompress((run/'events56.bin.gz').read_bytes())
            assert len(raw)==EVENT.size*item['total']
            cache_key=(hashlib.sha256(raw).hexdigest(),digest(run/'frames56.json'),item['sha256'])
            if cache_key not in done:
                computed=analyze(raw,meta,read(run/'allocation.json'))
                seq=computed['sequence']
                if seq in data['sequences']: assert computed==data['sequences'][seq]
                data['sequences'][seq]=computed
                done[cache_key]=seq
            rows.append(dict(**current,frames=meta['frames'],warm=bool(j),raw_sha256=cache_key[0],
                             table_sha256=cache_key[1],class_sha256=cache_key[2],sequence=done[cache_key]))
        data['runs'][arm]=dict(text=R55['probe_hash'](folder/'alloc.dll'),rows=rows)
    return data


def verify(data):
    assert data['ref']==digest(REF)
    ref=read(REF)
    assert data['runs'][ARMS[0]]['text']==data['runs'][ARMS[1]]['text']
    seq=[]
    for arm in ARMS:
        rows=data['runs'][arm]['rows']
        assert len(rows)==3
        for i,row in enumerate(rows):
            assert row['frames']==7200 and row['warm']==bool(i)
            before=ref['profiles'][arm]['alloc'][i]
            for k in ('token','steps','query','marks'): assert row[k]==before[k]
            counts=before['counts']
            assert row['class_sha256']==counts['sha256']
            signature=row['sequence']
            if not i: seq.append(signature)
            elif i==1: seq.append(signature)
            else: assert signature==seq[-1]
            r=data['sequences'][signature]
            assert r['sequence']==signature and r['events']['total']==counts['total']
            assert r['bytes']['total']==counts['payload']
            total=Counter()
            for group in r['groups'].values():
                total.update(group)
                assert group['active_updates']+group['repeat_type']==group['count']
                assert 0<=group['adjacent_exact']<=group['repeat_exact']<=group['repeat_type']
            assert total['count']==counts['total'] and total['payload']==counts['payload']
            assert sum(n for _,n in r['sizes'])<=counts['total']
            assert all(0<t['active_updates']<=7200 and t['repeat_exact']<=t['repeat_type'] for t in r['top'])
    assert seq[:2]==seq[2:] and seq[0]!=seq[1] and set(seq)==set(data['sequences'])
    hits=Counter()
    assert len(data['sources'])==2
    for j,item in enumerate(data['sources'],1):
        assert item['classes']==ref['profiles']['marks55']['alloc'][j]['counts']['sha256']
        assert 0<sum(item['groups'].values())<=item['samples']
        hits.update(item['groups'])
    hot=data['sequences'][seq[1]]
    return dict(cold=seq[0],warm=seq[1],events=hot['events'],bytes=hot['bytes'],
                total=dict(total),sizes=hot['sizes'],groups=hot['groups'],sampled_sources=dict(hits))


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results',type=Path)
    p.add_argument('--paths',type=Path,help='R55 --paths marks55 allocation profile')
    p.add_argument('--write',type=Path)
    args=p.parse_args()
    if args.results:
        if not args.paths: p.error('Supply --paths with --results')
        data=gather(args.results,args.paths)
        data['computed']=verify(data)
        if args.write:
            args.write.write_bytes((json.dumps(data,indent=1,allow_nan=False)+'\n').encode())
    else:
        data=read(EVIDENCE)
        assert verify(data)==data['computed']
    print(json.dumps(data['computed'],indent=1))
