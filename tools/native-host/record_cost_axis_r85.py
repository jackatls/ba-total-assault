"""Record cost-cued EX requests against an independently loaded native battle.

Only the recording pass observes cost for scheduling. Verification consumes
the original raw native inputs at fixed frames, with no recorder installed.
"""
import argparse
from pathlib import Path
import struct
import subprocess
import sys

from boss_routes_r85 import B,HERE,INDEX,RUN,MODES,command,inputs,read


def field(node,name):
    value,=[x['value'] for x in node['fields'] if x['name']==name]
    return value


def mulligan(data,stage,ids,roster):
    nodes=data['nodes']
    def follow(v):
        n=nodes[v['$ref']]
        assert n['id']==v['$ref']
        return n
    root=nodes[0]
    ref=field(root,'<StageId>k__BackingField')
    assert int.from_bytes(bytes.fromhex(ref['hex']),'little')==int(stage)
    team=follow(field(root,'<LeftTeam>k__BackingField'))
    assert field(team,'<SkillCardHand>k__BackingField') is None
    cards=follow(field(team,'<SkillCardMulliganCharacterIds>k__BackingField'))
    storage=follow(field(cards,'_items'))
    size=field(cards,'_size')
    assert storage['type'].startswith('System.Int64[],') and not storage['items']
    assert len(ids)==len(set(ids)) and len(ids) in (3,5) and set(ids)<=set(roster)
    assert size['hex']=='00000000' and ref['type'].startswith('System.Int64,')
    storage['items']=[dict(ref,hex=struct.pack('<q',int(x)).hex()) for x in ids]
    size['hex']=struct.pack('<i',len(ids)).hex()
    return data


def record_worker():
    path=HERE/'run-battle.py'
    source=path.read_text('utf8')
    before='        manager = self.manager(battle)'
    header='    def submit_when_ready(self, battle, step):\n'+before
    assert source.count(header)==1
    source=source.replace(header,header+"""
        if 'cue' in step:
            cost=self.scalar(self.field(manager,COST_FIELDS[2]))
            if cost<step['cue']: return None
            step=dict(step,nativeInput=step['request'])
            print('cost request',step['card']['characterId'],cost,flush=True)
""")
    sys.argv=[str(path),*sys.argv[2:],'--worker']
    Path(sys.argv[sys.argv.index('--output')+1]).mkdir()
    exec(compile(source,str(path),'exec'),dict(__name__='__main__',__file__=str(path)))


def save(path,value):
    if path.exists(): assert read(path)==value
    else: B['save'](path,value)


CUES={
    # Source, character and requested pre-cast cost. Only shared actions,
    # never a claim that an entire video or its lineup was reproduced.
    '2041207':('BV1MQSvBuEKJ',[('20027',5.0)],['20027','10007','20040']),
    '1122108':('BV17GyWBBEb4',[('10105',3.6),('20027',9.9),('20040',9.9)],['10105','20027','20040']),
    '68':('BV1NqYQzRETc-68',[('10007',5.0)],[]),
    '2073407':('BV1NqYQzRETc-2073407',[('10007',5.0)],[]),
    '1007':('BV1k4AczeEoG',[('20027',3.5)],['20027','10007','20040']),
    '124':('BV1CryczuECT',[('20027',3.8)],['20027','20040','10105','16016','10106']),
}


def record(root,folder,stage,cues,opening):
    index=read(INDEX)
    row,=[r for m in MODES for r in index[m]['results'] if r['stageId']==stage]
    folder.mkdir(parents=True,exist_ok=True)
    original,_=inputs(root.parent,row)
    initial=read(original.parent/'initial.json')
    roster=[c['CharacterId'] for c in initial['cards']['deck'] if c]
    fixture=folder/'fixture.json'
    assert all(k in roster for k,cost in cues)
    if opening: save(fixture,mulligan(read(original),stage,opening,roster))
    else: fixture=original
    example=read(HERE/'examples/geburah-torment-best-axis.json')
    request=example['steps'][0]['nativeInput']
    assert request['AutoTargeting'] and not request['IsAutoUse'] and not request['IsIgnoreCoolTime']
    plan=folder/'plan.json'
    save(plan,dict(example,stageId=stage,steps=[
        dict(atFrame=1,latestFrame=initial['initial']['BattleDurationInFrame'],card=dict(characterId=k),
             cue=cost,request=request) for k,cost in cues]))
    cmd,dst=command(root,row,plan,'native')
    cmd[cmd.index('--fixture')+1]=str(fixture)
    cmd[:3]=[sys.executable,'-B',str(Path(__file__).resolve()),'--record-worker']
    if not dst.exists(): RUN['execute'](cmd,dst)
    assert read(dst.with_suffix('.command.json'))==cmd
    rep=read(dst/'report.json')
    print(rep['casts'],flush=True)
    assert rep['completed'] and rep['accepted_steps']==len(cues)
    freeze=folder/'fixed'/'plan.json'
    freeze.parent.mkdir(exist_ok=True)
    save(freeze,dict(example,stageId=stage,steps=[
        dict(atFrame=a['atFrame'],latestFrame=a['atFrame']+60,card=dict(characterId=a['characterId']),
             nativeInput=a['nativeInput']) for a in rep['inputs']]))
    for arm in ('native','fast'):
        cmd,dst=command(root,row,freeze,arm)
        cmd[cmd.index('--fixture')+1]=str(fixture)
        if not dst.exists(): RUN['execute'](cmd,dst)
        assert read(dst.with_suffix('.command.json'))==cmd
        result=read(dst/'report.json')
        assert result['completed'] and result['accepted_steps']==len(cues)
        for k in ('updates','final','inputs'): assert result[k]==rep[k],k
        assert result['casts']==[dict(c,plannedFrame=c['inputFrame']) for c in rep['casts']]
        print(arm,result['updates'],flush=True)


if __name__=='__main__':
    if not __debug__: raise RuntimeError('Assertions required')
    if sys.argv[1]=='--record-worker': record_worker()
    else:
        parser=argparse.ArgumentParser(description=__doc__)
        parser.add_argument('root',type=Path)
        parser.add_argument('--cpu',type=int,default=8)
        parser.add_argument('--stage',choices=tuple(CUES),default='1122108')
        args=parser.parse_args()
        B['pin'](args.cpu)
        root=args.root.resolve()
        label,cues,opening=CUES[args.stage]
        record(root,root/'recorded'/label,args.stage,cues,opening)
