"""Run the fixed EX corpus on a fresh worker. No client or video files required."""
import argparse
from pathlib import Path
import subprocess
import sys

from record_cost_axis_r85 import CUES,mulligan,save
from boss_routes_r85 import B,HERE,INDEX,MODES,RUN,read,digest,inputs,command
from verify_boss_routes_r85 import EVIDENCE,trace,verify

ARCHIVE=HERE/'evidence/r85-retained.json'


def corpus(data):
    for row in data['openings']: yield 'opening',row
    for row in data['excerpts']: yield 'video',row
    yield 'partial',data['prefix']


def replay(local,dest,arm,lib,kind,item,launch,*,steps=None,store=None):
    stage=item['stage']
    index=read(INDEX)
    row,=[r for mode in MODES for r in index[mode]['results'] if r['stageId']==stage]
    folder=dest/kind/stage
    if launch: folder.mkdir(parents=True,exist_ok=True)
    plan=folder/'plan.json'
    if launch: save(plan,item['plan'])
    assert read(plan)==item['plan']
    cmd,dst=command(dest,row,plan,arm)
    if kind=='video' and CUES[stage][2]:
        fixture=folder/'fixture.json'
        if launch:
            original,_=inputs(local,row)
            roster=[c['CharacterId'] for c in read(original.parent/'initial.json')['cards']['deck'] if c]
            save(fixture,mulligan(read(original),stage,CUES[stage][2],roster))
        cmd[cmd.index('--fixture')+1]=str(fixture)
    if kind=='partial': cmd+=['--max-updates',str(item['trace']['frames'])]
    if arm!='native':
        cmd[cmd.index('--experimental-hash-r47')+1]=str(lib)
    if steps:
        cmd[cmd.index('--experimental-steps-r54')+1]=str(steps)
    if store:
        cmd[cmd.index('--experimental-entity-traversal')+1]=str(store)
    assert digest(Path(cmd[cmd.index('--fixture')+1]))==item['fixture']
    if launch and not dst.exists():
        try: RUN['execute'](cmd,dst)
        except subprocess.CalledProcessError:
            if kind!='partial': raise
            assert 'Battle did not finish within update budget' in (dst/'stderr.log').read_text()
    assert read(dst.with_suffix('.command.json'))==cmd
    r=read(dst/'report.json')
    assert r['loop']=='native-direct' and not r['unity_player_loaded'] and not r['original_exe_loaded']
    assert not r['timing_is_diagnostic'] and not r['reused_data']
    expected=None if arm=='native' else digest(lib)
    assert (r['hash_r47']['sha256'] if r['hash_r47'] else None)==expected
    if arm=='lists':
        assert r['lists_r89']==dict(sha256=expected,mode=2,diagnostic=False)
    if arm=='frame':
        assert 0<r['frame_r91']['frames']<=r['updates']
        assert r['frame_r91']==dict(sha256=expected,mode=1,diagnostic=False,frames=r['frame_r91']['frames'])
    if steps:
        assert r['steps_r54']==dict(sha256=digest(steps),diagnostic=False)
    if store:
        assert r['store_r88']==dict(sha256=digest(store),diagnostic=False,mode=2)
    assert r['completed']==item['completed'] and r['updates']==item['trace']['frames']
    assert r['casts']==item['accepted'] and digest(dst/'inputs.jsonl')==item['runs']['native']['inputs']
    assert r['final']['boss'].get('CurrentBattlePlayerDamage')==item['damage']
    assert trace(dst)==item['trace'],stage
    return dict(kind=kind,stage=stage,arm=arm,lib=expected,report=digest(dst/'report.json'),
                trace=item['trace']['sha'],inputs=digest(dst/'inputs.jsonl'),
                frames=r['updates'],completed=r['completed'],accepted=r['casts'])


def validate(rows,data):
    helper=read(HERE/'evidence/r83-events.json')['lib']['fast']
    for rec,(kind,item) in zip(rows,corpus(data),strict=True):
        assert rec['kind']==kind and rec['stage']==item['stage']
        assert rec['arm']=='retained' and rec['lib']==helper and len(bytes.fromhex(rec['report']))==32
        assert rec['trace']==item['trace']['sha'] and rec['inputs']==item['runs']['native']['inputs']
        assert rec['accepted']==item['accepted'] and rec['frames']==item['trace']['frames']
        assert rec['completed']==item['completed']


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--local',type=Path)
    p.add_argument('--directory',default='r85-recheck')
    p.add_argument('--stage',nargs='+')
    p.add_argument('--cpu',type=int,default=2)
    p.add_argument('--part',nargs=2,type=int,default=(0,1))
    p.add_argument('--collect',type=Path)
    arm=p.add_mutually_exclusive_group()
    arm.add_argument('--native',action='store_true')
    arm.add_argument('--library',type=Path)
    args=p.parse_args()
    data=read(EVIDENCE)
    assert verify(data)==data['computed']
    if not args.local:
        validate(read(ARCHIVE),data)
        print('Verified retained R83 against the fixed boss corpus')
        return
    local=args.local.resolve(strict=True)
    dest=(local/args.directory).resolve()
    if dest.parent!=local: p.error('Directory must be a direct child of the local data root')
    mode='native' if args.native else 'candidate' if args.library else 'retained'
    lib=args.library.resolve(strict=True) if args.library else local/'r83-events/fast83.dll'
    i,n=args.part
    if not 0<=i<n: p.error('Invalid shard')
    if args.stage and not set(args.stage)<={r['stage'] for _,r in corpus(data)}: p.error('Unknown stage')
    if args.collect and (mode!='retained' or n!=1 or args.stage): p.error('Collect requires the complete R83 run')
    B['pin'](args.cpu)
    rows=[]
    for j,(kind,item) in enumerate(corpus(data)):
        if j%n!=i or (args.stage and item['stage'] not in args.stage): continue
        rec=replay(local,dest,mode,lib,kind,item,not args.collect)
        rows.append(rec)
        print(mode,kind,item['stage'],rec['frames'],rec['completed'],flush=True)
    if args.collect:
        validate(rows,data)
        save(args.collect,rows)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    main()
