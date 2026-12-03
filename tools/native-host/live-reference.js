// Local diagnostic prototype: observe one new REAL battle from Initialize.
let liveReference=null;
function liveReferenceEmit(kind,data){send({type:'live-reference',kind,wallMs:Date.now(),data});}
function stopLiveReference(){
 const s=liveReference;if(!s)return;
 s.active=false;s.hooks.splice(0).forEach(h=>h.detach());s.handles.splice(0).forEach(h=>a.gcFree(h));
}
const beforeLiveReferenceShutdown=rpc.exports.shutdown;
rpc.exports.shutdown=async()=>{stopLiveReference();return beforeLiveReferenceShutdown();};
rpc.exports.armLiveReference=(options={})=>main(()=>{
 if(liveReference?.active)throw Error('LIVE_REFERENCE_ALREADY_ARMED');
 if(Object.keys(options).some(key=>!['traceDirections','extendedState'].includes(key))||
   ['traceDirections','extendedState'].some(key=>options[key]!==undefined&&typeof options[key]!=='boolean'))throw Error('LIVE_REFERENCE_INVALID_OPTIONS');
 const prior=battleRoot();
 if(prior&&!bool(invoke(prior.scene,'get_PauseUpdate'))&&readProps(prior.scene,['BattleState']).BattleState.label!=='ShowResult')throw Error('PAUSE_SOURCE_BATTLE_FIRST');
 if(bool(call(core.screen,'get_fullScreen')))throw Error('WINDOWED_CLIENT_REQUIRED');
 // The managed vSync getter is stripped in this build. Read the original
 // Unity icall if registered; do not infer sync state from targetFrameRate.
 const resolveIcall=api('resolve_icall','pointer',['pointer']);let vSyncGetter=null;
 for(const name of ['UnityEngine.QualitySettings::get_vSyncCount()','UnityEngine.QualitySettings::get_vSyncCount']){
  const p=resolveIcall(Memory.allocUtf8String(name));if(!p.isNull()){vSyncGetter=new NativeFunction(p,'int',[]);break;}
 }
 const display=()=>({width:num(call(core.screen,'get_width')),height:num(call(core.screen,'get_height')),
  fullScreen:bool(call(core.screen,'get_fullScreen')),targetFrameRate:num(call(core.application,'get_targetFrameRate')),
  vSyncCount:vSyncGetter?vSyncGetter():{unavailable:true}});
 stopLiveReference();
 const s={active:true,started:Date.now(),hooks:[],handles:prior?[a.gcHandle(prior.battle,0)]:[],
  prior:prior?.battle,id:'real-ui-reference',sourceBattleId:null,computeMs:0,cloneObjects:0,patches:[],updateCalls:0,
  inputs:[],events:[],eventCount:0,updateDepth:0,lastFrame:-1,inputCount:0,confirmed:false,
  bosses:new Map(),bodies:new Map(),directionWrites:0,externalSequence:0,controlCount:0};
 liveReference=s;
 const fail=e=>{if(!s.active)return;s.active=false;liveReferenceEmit('failure',{message:String(e),lastFrame:s.lastFrame});};
 const wallLimitSeconds=options.extendedState?600:300;
 const guard=()=>{if(s.active&&Date.now()-s.started>wallLimitSeconds*1000)fail('LIVE_REFERENCE_WALL_LIMIT');return s.active;};
 const capture=kind=>{
  const root=battleRoot();
  if(root&&root.battle.equals(s.battle)){s.scene=root.scene;s.confirmed=true;}
  if(kind==='update'&&!s.confirmed)throw Error('LIVE_REFERENCE_NOT_BOUND_TO_SCENE');
  const value=simulationState(s),frame=value.battle.CurrentFrame;
  if(frame===s.lastFrame)return;
  if(frame!==s.lastFrame+1)throw Error('LIVE_REFERENCE_FRAME_GAP '+s.lastFrame+' -> '+frame);
  if(frame>7800)throw Error('LIVE_REFERENCE_FRAME_LIMIT');
  if(options.extendedState){
   const buffs=simulationBuffs(s,undefined,true,1000);
   if(buffs.coverage.gaps.length)throw Error('LIVE_REFERENCE_BUFF_OBSERVATION_INCOMPLETE '+JSON.stringify(buffs.coverage.gaps));
   value.buffs={frame:buffs.frame,entities:buffs.entities};
   value.internals=simulationInternals(s,true);
   value.world=simulationWorld(s);
  }
  s.lastFrame=frame;
  if(options.traceDirections){
   s.bosses.clear();s.bodies.clear();
   for(const entity of collection(invoke(s.battle,'get_AllActiveCharacters'))){
    if(typeName(a.objectClass(entity))!=='MX.Logic.BattleEntities.RaidBossCharacter')continue;
    const row={entity,id:simple(invoke(entity,'get_EntityId')),direction:simple(invoke(entity,'get_Direction'))};
    s.bosses.set(entity.toString(),row);s.bodies.set(ref(entity,'<Body>k__BackingField').toString(),row);
   }
  }
  liveReferenceEmit('frame',{kind,unityFrame:nowFrame(),display:display(),state:value,
   clock:s.scene?inputAuditClock(s):null});
  if(value.logicState.value===3){s.active=false;liveReferenceEmit('complete',{lastFrame:frame,sceneConfirmed:s.confirmed,inputs:s.inputCount,controls:s.controlCount,extendedState:options.extendedState===true,summary:value.summary});}
 };
 const wrapper=cls('MX.Visual.Battles','O8f21dd90e67fff9582ce4c4bcb9a1629bd328d2a99a6a6c561d20a404b87ff56');
 s.hooks.push(Interceptor.attach(method(wrapper,'Initialize',1).readPointer(),{
  onEnter(args){this.matches=guard();if(!this.matches)return;try{
   if(s.wrapper)throw Error('LIVE_REFERENCE_MULTIPLE_INITIALIZATIONS');
   s.wrapper=args[0];s.template=args[1];s.handles.push(a.gcHandle(s.wrapper,0),a.gcHandle(s.template,0));
   liveReferenceEmit('fixture-before-initialize',exportInitialSetting(s.template));
  }catch(e){fail(e);}},
  onLeave(){if(!this.matches||!guard())return;try{
   s.battle=invoke(s.wrapper,'get_Battle');if(s.battle.isNull()||(s.prior&&s.battle.equals(s.prior)))throw Error('LIVE_REFERENCE_NEW_BATTLE_REQUIRED');
   s.handles.push(a.gcHandle(s.battle,0));s.sourceBattleId=ensureBattle(s.battle);
   liveReferenceEmit('initialized',{battleId:s.sourceBattleId,setting:readProps(s.template,['RandomSeed','StageId','BattleDurationInFrame'])});
  }catch(e){fail(e);}}
 }));
 s.hooks.push(Interceptor.attach(method(battleClass,'Begin',0).readPointer(),{
  onEnter(args){this.matches=guard()&&s.battle&&args[0].equals(s.battle);},
  onLeave(){if(!this.matches||!guard())return;try{
   const cardBase=cls('MX.Logic.Battles','O77533641b82ba6e89f996bbc3b5e92529689bb22f4cb6de3fd954b660194fff1');
   liveReferenceEmit('initial-runtime-context',{skillUniqueIndex:scalar(a.fieldObject(field(cardBase,'SkillUniqueIndex'),ptr(0)))});
   capture('begin');
  }catch(e){fail(e);}}
 }));
 s.hooks.push(Interceptor.attach(method(battleClass,'Update',0).readPointer(),{
  onEnter(args){this.matches=guard()&&s.battle&&args[0].equals(s.battle);if(!this.matches)return;try{
   if(options.traceDirections)for(const row of s.bosses.values()){
    const before=simple(invoke(row.entity,'get_Direction'));
    if(JSON.stringify(before)!==JSON.stringify(row.direction))liveReferenceEmit('direction-between-updates',{
     entityId:row.id,logicFrame:num(invoke(s.battle,'get_CurrentFrame')),unityFrame:nowFrame(),afterPreviousUpdate:row.direction,beforeNextUpdate:before});
   }
  }catch(e){fail(e);}s.updateDepth++;},
  onLeave(){if(!this.matches)return;s.updateDepth--;if(!guard())return;try{s.updateCalls++;capture('update');}catch(e){fail(e);}}
 }));
 if(options.traceDirections)for(const [ns,type,name,body] of [
  ['MX.Logic.BattleEntities','BattleEntity','set_Direction',false],
  ['MX.Core.Physics2D.Bodies','Body2D','set_Forward',true]
 ])s.hooks.push(Interceptor.attach(method(cls(ns,type),name,1).readPointer(),{
  onEnter(args){this.row=guard()?(body?s.bodies:s.bosses).get(args[0].toString()):null;if(!this.row)return;try{
   this.before=simple(invoke(this.row.entity,'get_Direction'));
   const packed=Memory.alloc(8);packed.writePointer(args[1]);
   this.input={x:packed.readFloat(),y:packed.add(4).readFloat()};
   this.clock={logicFrame:num(invoke(s.battle,'get_CurrentFrame')),unityFrame:nowFrame(),insideBattleUpdate:s.updateDepth>0};
   this.stack=Thread.backtrace(this.context,Backtracer.ACCURATE).filter(p=>p.compare(mod.base)>=0&&p.compare(mod.base.add(mod.size))<0).slice(0,16).map(p=>p.sub(mod.base).toString());
  }catch(e){this.row=null;fail(e);}},
  onLeave(){if(!this.row||!guard())return;try{
   const after=simple(invoke(this.row.entity,'get_Direction'));
   if(JSON.stringify(after)===JSON.stringify(this.before))return;
   if(++s.directionWrites>2000)throw Error('LIVE_REFERENCE_DIRECTION_LIMIT');
   liveReferenceEmit('direction-write',{method:type+'.'+name,entityId:this.row.id,before:this.before,input:this.input,after,...this.clock,stack:this.stack});
  }catch(e){fail(e);}}
 }));
 // Preserve native selection side effects separately from skill payloads. Do
 // not infer these calls from sampled flags or move calls out of Update.
 const cardManager=cls('MX.Logic.Battles','O1e14c1609b6c7e47d36d01a3714796609068ffe2708d278b7ab1bc7372003e26');
 for(const name of ['SetBulletTime','set_IsBulletTime'])s.hooks.push(Interceptor.attach(method(cardManager,name,1).readPointer(),{
  onEnter(args){this.matches=false;if(!guard()||!s.battle)return;try{
   const manager=invoke(invoke(s.battle,'get_PlayerGroup'),'get_PlayerSkillCardManager');
   if(manager.isNull()||!manager.equals(args[0]))return;
   if(++s.controlCount>2000)throw Error('LIVE_REFERENCE_CONTROL_LIMIT');
   this.matches=true;this.manager=manager;
   this.record={sequence:s.externalSequence++,method:name,value:!!(args[1].toInt32()&255),
    logicFrame:num(invoke(s.battle,'get_CurrentFrame')),unityFrame:nowFrame(),
    insideBattleUpdate:s.updateDepth>0,before:bool(invoke(manager,'get_IsBulletTime'))};
  }catch(e){fail(e);}},
  onLeave(){if(!this.matches||!guard())return;try{
   liveReferenceEmit('control',{...this.record,after:bool(invoke(this.manager,'get_IsBulletTime'))});
  }catch(e){fail(e);}}
 }));
 const receivers=new Map();
 for(const name of ['O77533641b82ba6e89f996bbc3b5e92529689bb22f4cb6de3fd954b660194fff1','CharacterSkillCard','SupportSkillCard']){
  const p=method(cls('MX.Logic.Battles',name),'ReceiveInput',1).readPointer();receivers.set(p.toString(),p);
 }
 for(const address of receivers.values())s.hooks.push(Interceptor.attach(address,{onEnter(args){
  if(!guard()||!s.battle)return;try{
   const manager=invoke(invoke(s.battle,'get_PlayerGroup'),'get_PlayerSkillCardManager');
   if(manager.isNull())return;
   const cards=[...collection(invoke(manager,'get_Hand')).map(slot=>ref(slot,'SkillCard')),...collection(invoke(manager,'get_Deck'))];
   if(!cards.some(c=>c.equals(args[0])))return;
   if(!s.scene)throw Error('LIVE_REFERENCE_INPUT_BEFORE_SCENE_BINDING');
   if(++s.inputCount>64)throw Error('LIVE_REFERENCE_INPUT_LIMIT');
   liveReferenceEmit('input',{sequence:s.externalSequence++,receiveRva:address.sub(mod.base).toString(),clock:inputAuditClock(s),
    insideBattleUpdate:s.updateDepth>0,card:cardSnapshot(args[0]),inputInfos:readNativeSkillInputs(args[1])});
  }catch(e){fail(e);}
 }}));
 return {armed:true,client:state(),display:display(),traceDirections:options.traceDirections===true,extendedState:options.extendedState===true,
  receiveMethods:[...receivers.keys()],controlMethods:['SetBulletTime','set_IsBulletTime'],
  limits:{frames:7800,seconds:wallLimitSeconds,inputs:64,directionWrites:2000,controls:2000,buffReadMs:options.extendedState?1000:80},
  observation:options.extendedState?'basic six plus RNG/clock/queue payloads, runtime buffs including supporters, and registered world state':'basic six state groups',diagnostic:true};
});
