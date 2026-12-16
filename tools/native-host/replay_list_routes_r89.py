"""Run or verify the R85 fixed cast corpus with the R89 reference-list kernel."""
import argparse
from pathlib import Path

from replay_boss_routes_r85 import B, HERE, EVIDENCE, corpus, digest, read, replay, save, verify

ARCHIVE=HERE/'evidence/r89-routes.json'


def validate(rows,data,helper):
    for rec,(kind,item) in zip(rows,corpus(data),strict=True):
        assert rec['kind']==kind and rec['stage']==item['stage']
        assert rec['arm']=='lists' and rec['lib']==helper and len(bytes.fromhex(rec['report']))==32
        assert rec['trace']==item['trace']['sha']
        assert rec['inputs']==item['runs']['native']['inputs'] and rec['accepted']==item['accepted']
        assert rec['frames']==item['trace']['frames'] and rec['completed']==item['completed']


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--local',type=Path)
    p.add_argument('--directory',default='r89-recheck')
    p.add_argument('--lists',dest='library',type=Path)
    p.add_argument('--cpu',type=int,default=2)
    p.add_argument('--part',nargs=2,type=int,default=(0,1))
    p.add_argument('--collect',type=Path)
    args=p.parse_args()
    data=read(EVIDENCE)
    assert verify(data)==data['computed']
    if not args.local:
        validate(read(ARCHIVE),data,read(HERE/'evidence/r89-lists.json')['lib']['fast'])
        print('Verified R89 against fixed R85 boss routes')
        return
    local=args.local.resolve(strict=True)
    dest=(local/args.directory).resolve()
    if dest.parent!=local: p.error('Expected a direct child of local')
    default='r89-lists/fast89.dll'
    library=(args.library or local/default).resolve(strict=True)
    i,n=args.part
    if not 0<=i<n or (args.collect and n!=1): p.error('Invalid shard')
    B['pin'](args.cpu)
    rows=[]
    for j,(kind,item) in enumerate(corpus(data)):
        if j%n!=i: continue
        r=replay(local,dest,'lists',library,kind,item,not args.collect)
        rows.append(r)
        print(kind,r['stage'],r['frames'],r['completed'],flush=True)
    if args.collect:
        validate(rows,data,digest(library))
        save(args.collect,rows)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    main()
