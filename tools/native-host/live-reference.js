// Local diagnostic prototype: observe one new REAL battle from Initialize.
let liveReference=null;
function liveReferenceEmit(kind,data){send({type:'live-reference',kind,wallMs:Date.now(),data});}
function stopLiveReference(){
 const s=liveReference;if(!s)return;
 s.active=false;s.hooks.splice(0).forEach(h=>h.detach());s.handles.splice(0).forEach(h=>a.gcFree(h));
}
const beforeLiveReferenceShutdown=rpc.exports.shutdown;
rpc.exports.shutdown=async()=>{stopLiveReference();return beforeLiveReferenceShutdown();};
rpc.exports.armLiveReference=()=>main(()=>{
 if(liveReference?.active)throw Error('LIVE_REFERENCE_ALREADY_ARMED');
 const prior=battleRoot();if(!prior||!bool(invoke(prior.scene,'get_PauseUpdate')))throw Error('PAUSED_SOURCE_BATTLE_REQUIRED');
 if(bool(call(core.screen,'get_fullScreen')))throw Error('WINDOWED_CLIENT_REQUIRED');
 stopLiveReference();
 const s={active:true,started:Date.now(),hooks:[],handles:[a.gcHandle(prior.battle,0)],
  prior:prior.battle,id:'real-ui-reference',sourceBattleId:null,computeMs:0,cloneObjects:0,patches:[],updateCalls:0,
  inputs:[],events:[],eventCount:0,updateDepth:0,lastFrame:-1,inputCount:0,confirmed:false};
 liveReference=s;
 const fail=e=>{if(!s.active)return;s.active=false;liveReferenceEmit('failure',{message:String(e),lastFrame:s.lastFrame});};
 const guard=()=>{if(s.active&&Date.now()-s.started>300000)fail('LIVE_REFERENCE_WALL_LIMIT');return s.active;};
 const capture=kind=>{
  const root=battleRoot();
  if(root&&root.battle.equals(s.battle)){s.scene=root.scene;s.confirmed=true;}
  if(kind==='update'&&!s.confirmed)throw Error('LIVE_REFERENCE_NOT_BOUND_TO_SCENE');
  const value=simulationState(s),frame=value.battle.CurrentFrame;
  if(frame===s.lastFrame)return;
  if(frame!==s.lastFrame+1)throw Error('LIVE_REFERENCE_FRAME_GAP '+s.lastFrame+' -> '+frame);
  if(frame>7800)throw Error('LIVE_REFERENCE_FRAME_LIMIT');
  s.lastFrame=frame;
  liveReferenceEmit('frame',{kind,unityFrame:nowFrame(),state:value,
   clock:s.scene?inputAuditClock(s):null});
  if(value.logicState.value===3){s.active=false;liveReferenceEmit('complete',{lastFrame:frame,sceneConfirmed:s.confirmed,inputs:s.inputCount,summary:value.summary});}
 };
 const wrapper=cls('MX.Visual.Battles','O8f21dd90e67fff9582ce4c4bcb9a1629bd328d2a99a6a6c561d20a404b87ff56');
 s.hooks.push(Interceptor.attach(method(wrapper,'Initialize',1).readPointer(),{
  onEnter(args){this.matches=guard();if(!this.matches)return;try{
   if(s.wrapper)throw Error('LIVE_REFERENCE_MULTIPLE_INITIALIZATIONS');
   s.wrapper=args[0];s.template=args[1];s.handles.push(a.gcHandle(s.wrapper,0),a.gcHandle(s.template,0));
   liveReferenceEmit('fixture-before-initialize',exportInitialSetting(s.template));
  }catch(e){fail(e);}},
  onLeave(){if(!this.matches||!guard())return;try{
   s.battle=invoke(s.wrapper,'get_Battle');if(s.battle.isNull()||s.battle.equals(s.prior))throw Error('LIVE_REFERENCE_NEW_BATTLE_REQUIRED');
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
  onEnter(args){this.matches=guard()&&s.battle&&args[0].equals(s.battle);if(this.matches)s.updateDepth++;},
  onLeave(){if(!this.matches)return;s.updateDepth--;if(!guard())return;try{s.updateCalls++;capture('update');}catch(e){fail(e);}}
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
   liveReferenceEmit('input',{receiveRva:address.sub(mod.base).toString(),clock:inputAuditClock(s),
    insideBattleUpdate:s.updateDepth>0,card:cardSnapshot(args[0]),inputInfos:readNativeSkillInputs(args[1])});
  }catch(e){fail(e);}
 }}));
 return {armed:true,client:state(),receiveMethods:[...receivers.keys()],limits:{frames:7800,seconds:300,inputs:64},observation:'basic six state groups',diagnostic:true};
});
