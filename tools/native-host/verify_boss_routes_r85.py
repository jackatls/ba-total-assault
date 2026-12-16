"""Collect or verify single-EX coverage separately from cost-cued Bilibili excerpts."""
import argparse
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path

from boss_routes_r85 import HERE,INDEX,MODES,cases,read,digest,command,smoke
from record_cost_axis_r85 import CUES
import bilibili_sources_r85 as Sources

EVIDENCE=HERE/'evidence/r85-bosses.json'
BASE=HERE/'evidence/r85-keys.json'
# The two local P1 decodes are observations from the previously saved video pipeline.
MOVIES={'BV1k4AczeEoG':(1,163,'02:56.633'),'BV1CryczuECT':(4,343,'04:13.467')}


def trace(path):
    h=hashlib.sha256()
    frames=[]
    opening=None
    with gzip.open(path/'checkpoints.jsonl.gz') as stream:
        for line in stream:
            h.update(line)
            row=json.loads(line)
            frames.append(row['battle']['CurrentFrame'])
            cards=row['cards']['hand']
            if not opening and cards and all(t['card'] for t in cards):
                opening=[t['card']['CharacterId'] for t in cards]
    assert opening and frames==[*range(0,frames[-1],30),frames[-1]]
    return dict(sha=h.hexdigest(),frames=frames[-1],count=len(frames),opening=opening)


def pair(root,row,folder,partial=False,record=None):
    stage=row['stageId']
    plan=read(folder/'plan.json')
    assert plan['stageId']==stage and plan['steps']
    if not record: assert plan==smoke(root.parent,row)
    runs={}
    states=[]
    for arm in ('native','fast'):
        cmd,d=command(root,row,folder/'plan.json',arm)
        if record and (record/'fixture.json').exists():
            cmd[cmd.index('--fixture')+1]=str(record/'fixture.json')
        if partial: cmd+=['--max-updates','300']
        assert read(d.with_suffix('.command.json'))==cmd
        assert (arm=='fast')==any(k.startswith('--experimental') for k in cmd)
        r=read(d/'report.json')
        assert r['completed']==(not partial) and r['loop']=='native-direct'
        assert not r['original_exe_loaded'] and not r['unity_player_loaded']
        assert r['keys_r85']==(dict(mode='full',variant='fast') if arm=='fast' else None)
        assert r['planned_steps']==r['submitted_steps']==r['accepted_steps']==len(plan['steps'])
        assert r['final']['battle']['StageId']==stage and r['updates']==r['final']['battle']['CurrentFrame']
        cfg=read(d/'configuration.json')
        assert cfg['initial']['RandomSeed']==371 and cfg['checkpoint_frames']==30
        assert all(cfg['observations'][key] for key in ('buffs','internals','queues','support','boss_state'))
        t=trace(d)
        assert t['frames']==r['updates']
        fixture=Path(cmd[cmd.index('--fixture')+1])
        states.append(dict(trace=t,fixture=digest(fixture),inputs=digest(d/'inputs.jsonl'),
                           controls=r['inputs'],casts=r['casts'],final=r['final']))
        runs[arm]=dict(report=digest(d/'report.json'),trace=t['sha'],inputs=digest(d/'inputs.jsonl'),
                       helper=r['hash_r47']['sha256'] if r['hash_r47'] else None)
    assert states[0]==states[1],stage
    result=dict(stage=stage,group=row['group'],difficulty=row['difficulty'],fixture=states[0]['fixture'],
                plan=plan,runs=runs,trace=t,accepted=r['casts'],end=r['final']['summary']['EndType']['label'],
                damage=r['final']['boss'].get('CurrentBattlePlayerDamage'),completed=r['completed'])
    if record:
        folder=record/'native'
        original=read(folder/'report.json')
        assert original['completed'] and not original['original_exe_loaded'] and not original['unity_player_loaded']
        assert trace(folder)==t and original['inputs']==r['inputs'] and original['final']==r['final']
        assert r['casts']==[dict(c,plannedFrame=c['inputFrame']) for c in original['casts']]
        assert digest(folder/'inputs.jsonl')==states[0]['inputs']
        cues=[line.split()[2:] for line in (record/'native.log').read_text('utf8').splitlines()
              if line.startswith('cost request ')]
        label=record.name
        result['source']=dict(bv=label.split('-')[0],page=1,record=digest(folder/'report.json'),
                              observations=cues,trace=t['sha'])
        if label in MOVIES:
            i,frame,time=MOVIES[label]
            movie=read(root.parents[2]/'film200/movies.json')[label]
            ev=movie['events'][i]
            assert ev['start']==frame and ev['battle_time']==time
            assert (str(ev['role_id']),ev['cost'])==CUES[stage][1][0]
            result['source'].update(frame=frame,battle_time=time,video_sha256=movie['sha256'])
    return result


def gather(root):
    openings=[]
    excerpts=[]
    failed=[]
    for mode,boss,row in cases():
        stage=row['stageId']
        d=root/'opening'/stage
        if (d/'fast/report.json').exists():
            openings.append(pair(root,row,d))
        else:
            report=read(d/'native/process.json')
            assert report['exit_hex']!='0x0'
            failed.append(dict(stage=stage,**report))
    idx=read(INDEX)
    entries={r['stageId']:r for m in MODES for r in idx[m]['results']}
    for stage,(label,_,_) in CUES.items():
        rec=root/'recorded'/label
        excerpts.append(pair(root,entries[stage],rec/'fixed',record=rec))
    missing=idx['remainingRaidProbe']['stageId']
    prefix=pair(root,entries[missing],root/'partial-300'/missing,partial=True)
    source=root/'observed-absence'/'control'/'native.log'
    unresolved=[s.split(' ',2)[2] for s in source.read_text('utf8').splitlines() if s.startswith('SkillLogicDAO query ')]
    failure=dict(queries=unresolved,log=digest(source),source=digest(root.parent/'en0013-skill-lookup-result.json'))
    return dict(unresolved=failure,index=digest(INDEX),library=read(BASE)['lib']['fast'],openings=openings,
                excerpts=excerpts,failed=failed,prefix=prefix)


def verify(data):
    assert data['index']==digest(INDEX) and data['library']==read(BASE)['lib']['fast']
    provenance=read(Sources.ARCHIVE)
    Sources.verify(provenance)
    idx=read(INDEX)
    entries={r['stageId']:(m,r) for m in MODES for r in idx[m]['results']}
    expected={(mode,boss) for mode,boss,_ in cases()}
    primary={r['stageId'] for mode,boss,r in cases()}
    sources=set()
    covered=set()
    def check(item,partial=False):
        stage=item['stage']
        mode,ref=entries[stage]
        assert item['group']==ref['group'] and item['difficulty']==ref['difficulty']
        assert item['completed']==(not partial) and len(bytes.fromhex(item['fixture']))==32
        t=item['trace']
        assert len(bytes.fromhex(t['sha']))==32 and t['count']==(t['frames']+29)//30+1
        if partial: assert t['frames']==300 and item['end']=='None'
        else: assert t['frames']>300 and item['end']!='None'
        a,b=(item['runs'][k] for k in ('native','fast'))
        assert a['helper'] is None and b['helper']==data['library']
        assert a['trace']==b['trace']==t['sha'] and a['inputs']==b['inputs']
        assert len(bytes.fromhex(a['inputs']))==32 and a['report']!=b['report']
        assert item['plan']['stageId']==stage and item['accepted']
        for step,actual in zip(item['plan']['steps'],item['accepted'],strict=True):
            assert step['atFrame']==actual['plannedFrame']==actual['inputFrame']
            assert step['atFrame']<=int(actual['actual']['frame'])<=min(step['latestFrame'],t['frames'])
            assert step['card']['characterId']==actual['actual']['characterId']
            request=step['nativeInput']
            assert request['AutoTargeting'] and not request['IsIgnoreCoolTime'] and not request['IsAutoUse']
            assert request==read(HERE/'examples/geburah-torment-best-axis.json')['steps'][0]['nativeInput']
        return mode,item['group'].split('_')[0]
    for failed in data['failed']:
        assert failed['exit_hex']!='0x0' and not failed['timeout']
    assert len(data['openings'])+len(data['failed'])==len(primary)
    assert {i['stage'] for i in data['openings']+data['failed']}==primary
    for item in data['openings']:
        assert 'source' not in item and len(item['accepted'])==1
        assert item['accepted'][0]['actual']['characterId']=='16016' and len(item['accepted'])==1
        covered.add(check(item))
    assert len(data['excerpts'])==len(CUES) and {r['stage'] for r in data['excerpts']}==set(CUES)
    for item in data['excerpts']:
        k=check(item)
        covered.add(k)
        sources.add(k)
        label,cues,opening=CUES[item['stage']]
        src=item['source']
        assert src['page']==1 and src['bv']==label.split('-')[0] and src['trace']==item['trace']['sha']
        if label in MOVIES:
            assert all(src[f]==provenance[label][f] for f in ('frame','battle_time','video_sha256'))
            assert (src['frame'],src['battle_time'])==MOVIES[label][1:]
            assert len(bytes.fromhex(src['video_sha256']))==32
        if opening: assert item['trace']['opening']==opening
        for (who,minimum),(actor,value),cast in zip(cues,src['observations'],item['accepted'],strict=True):
            assert actor==who==cast['actual']['characterId'] and minimum<=float(value)<minimum+0.1
    absence=data['unresolved']
    assert len(absence['queries'])>=2 and absence['queries'][0]==idx['remainingRaidProbe']['nativeKey']
    assert len(bytes.fromhex(absence['log']))==len(bytes.fromhex(absence['source']))==32
    partial=check(data['prefix'],True)
    assert partial not in covered and covered|{partial}==expected
    return dict(groups=len(expected),completed=len(covered),mode_totals=dict(sorted(Counter(m for m,b in covered).items())),
                partial=list(partial),video_groups=len(sources),
                video_casts=sum(len(t['accepted']) for t in data['excerpts']),
                full_pairs=len(data['openings'])+len(data['excerpts']),
                full_checkpoints=sum(r['trace']['count'] for r in data['openings']+data['excerpts']))


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results',type=Path)
    p.add_argument('--write',type=Path)
    args=p.parse_args()
    data=gather(args.results.resolve()) if args.results else read(EVIDENCE)
    result=verify(data)
    if args.results:
        if args.write: args.write.write_bytes((json.dumps(dict(data,computed=result),indent=1)+'\n').encode())
    else: assert data['computed']==result
    print(result)
