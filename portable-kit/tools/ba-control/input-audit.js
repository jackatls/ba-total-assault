// Bounded read-only probe of the live UI -> native skill-input boundary.
// Appended after simulation.js. It never advances, pauses, or edits a battle.
let liveInputAudit=null;
function inputAuditClock(s){
  const manager=invoke(invoke(s.battle,'get_PlayerGroup'),'get_PlayerSkillCardManager');
  return {wallMs:Date.now(),unityFrame:nowFrame(),logicFrame:num(invoke(s.battle,'get_CurrentFrame')),
    scene:readProps(s.scene,['LogicFrame','FramePerSecond','PauseUpdate','IsBulletTime','SelectedSkillIndex']),
    manager:readProps(manager,['IsBulletTime','IsAutoUse']),
    time:readPropsStaticTime()};
}
function readPropsStaticTime(){
  return Object.fromEntries(['timeScale','deltaTime','unscaledDeltaTime','fixedDeltaTime']
    .map(name=>[name,scalar(call(core.time,'get_'+name))]));
}
function readNativeSkillInputs(inputs){
  if(inputs.isNull())return null;
  const values=collection(inputs);
  if(values.length>16)throw Error('INPUT_AUDIT_INPUT_COUNT');
  return values.map(input=>{
    if(typeName(a.objectClass(input))!=='MX.Logic.Battles.SkillCardInputInfo')throw Error('INPUT_AUDIT_INPUT_TYPE');
    const row={};
    for(const name of ['InputPosition','GuidePosition','GuideDirection','AutoTargeting','IsAutoUse','IsIgnoreCoolTime','IsEmpty'])
      row[name]=simple(fieldObject(input,'<'+name+'>k__BackingField'));
    const targets=fieldObject(input,'<SelectTargets>k__BackingField');
    row.SelectTargets=targets.isNull()?null:collection(targets).map(target=>readProps(target,['EntityId','Name','GroupTag']));
    return row;
  });
}
function inputAuditStop(){
  const s=liveInputAudit;if(!s)return {active:false};
  s.recording=false;
  s.hooks.splice(0).forEach(h=>h.detach());
  s.handles.splice(0).forEach(h=>a.gcFree(h));
  return {active:false,recorded:true,logicUpdates:s.updates.length,unitySamples:s.render.length,
    inputs:s.inputs.length,errors:s.errors,limitReached:s.limitReached};
}
function inputAudit(action,options={}){
  if(action==='current'){
    const r=battleRoot();if(!r)throw Error('NO_ACTIVE_BATTLE');
    const manager=invoke(invoke(r.battle,'get_PlayerGroup'),'get_PlayerSkillCardManager');
    const cards=[...collection(invoke(manager,'get_Hand')).map(slot=>ref(slot,'SkillCard')),
      ...collection(invoke(manager,'get_Deck'))].filter(card=>!card.isNull());
    return {clock:inputAuditClock(r),cards:cards.map(card=>({card:cardSnapshot(card),
      inputInfos:readNativeSkillInputs(fieldObject(card,'<InputInfos>k__BackingField'))}))};
  }
  if(action==='start'){
    if(liveInputAudit?.recording)throw Error('INPUT_AUDIT_ALREADY_ACTIVE');
    const r=battleRoot();if(!r)throw Error('NO_ACTIVE_BATTLE');
    if(!bool(invoke(r.scene,'get_PauseUpdate')))throw Error('INPUT_AUDIT_REQUIRES_PAUSED_START');
    const maxUpdates=options.maxUpdates??1200,maxUnityFrames=options.maxUnityFrames??4000,seconds=options.seconds??60;
    if(![maxUpdates,maxUnityFrames,seconds].every(Number.isSafeInteger)||maxUpdates<1||maxUpdates>7800||maxUnityFrames<1||maxUnityFrames>20000||seconds<1||seconds>300)throw Error('INPUT_AUDIT_INVALID_LIMITS');
    inputAuditStop();
    const s={...r,battleId:ensureBattle(r.battle),recording:true,started:Date.now(),
      initial:state(),initialBattle:battleState(),updates:[],render:[],inputs:[],errors:[],limitReached:null,
      hooks:[],handles:[],maxUpdates,maxUnityFrames,seconds};
    if(s.initial.screen.fullScreen!==false)throw Error('INPUT_AUDIT_REQUIRES_WINDOWED_CLIENT');
    liveInputAudit=s;
    const guard=()=>{
      if(!s.recording)return false;
      if(Date.now()-s.started>seconds*1000){s.limitReached='wall-time';s.recording=false;return false;}
      return true;
    };
    const fail=e=>{s.errors.push(String(e));s.recording=false;};
    try{
      s.handles.push(a.gcHandle(s.battle,0),a.gcHandle(s.scene,0));
      s.hooks.push(Interceptor.attach(method(battleClass,'Update',0).readPointer(),{
        onEnter(args){this.matches=guard()&&args[0].equals(s.battle);},
        onLeave(){if(!this.matches||!guard())return;try{
          if(s.updates.length>=maxUpdates){s.limitReached='logic-updates';s.recording=false;return;}
          s.updates.push(inputAuditClock(s));
        }catch(e){fail(e);}}
      }));
      s.hooks.push(Interceptor.attach(method(core.event,'Update',0).readPointer(),{onLeave(){
        if(!guard())return;try{
          if(s.render.length>=maxUnityFrames){s.limitReached='unity-frames';s.recording=false;return;}
          s.render.push(inputAuditClock(s));
        }catch(e){fail(e);}
      }}));
      const cardBase=cls('MX.Logic.Battles','O77533641b82ba6e89f996bbc3b5e92529689bb22f4cb6de3fd954b660194fff1');
      const manager=invoke(invoke(s.battle,'get_PlayerGroup'),'get_PlayerSkillCardManager');
      const cards=[...collection(invoke(manager,'get_Hand')).map(slot=>ref(slot,'SkillCard')),
        ...collection(invoke(manager,'get_Deck'))].filter(card=>!card.isNull());
      const classes=[cardBase,...cards.map(card=>a.objectClass(card))],receivers=new Map();
      for(const klass of classes){
        const receive=method(klass,'ReceiveInput',1).readPointer();
        if(receive.isNull())throw Error('INPUT_AUDIT_RECEIVE_METHOD_MISSING');
        const entry=receivers.get(receive.toString())??{address:receive,classes:[]};
        if(!entry.classes.includes(typeName(klass)))entry.classes.push(typeName(klass));
        receivers.set(receive.toString(),entry);
      }
      s.receiveMethods=[...receivers.values()].map(entry=>({rva:entry.address.sub(mod.base).toString(),classes:entry.classes}));
      for(const {address} of receivers.values())s.hooks.push(Interceptor.attach(address,{onEnter(args){
        if(!guard())return;try{
          const owner=invoke(args[0],'get_OwnerEntity');
          if(owner.isNull()||!invoke(owner,'get_Battle').equals(s.battle))return;
          if(s.inputs.length>=64){s.limitReached='inputs';s.recording=false;return;}
          s.inputs.push({kind:'native-receive-input',receiveRva:address.sub(mod.base).toString(),clock:inputAuditClock(s),
            card:cardSnapshot(args[0]),inputInfos:readNativeSkillInputs(args[1])});
        }catch(e){fail(e);}
      }}));
      return {active:true,battleId:s.battleId,initial:s.initial,receiveMethods:s.receiveMethods,maxUpdates,maxUnityFrames,seconds};
    }catch(e){inputAuditStop();throw e;}
  }
  if(action==='stop')return inputAuditStop();
  const s=liveInputAudit;if(!s)throw Error('INPUT_AUDIT_NOT_STARTED');
  if(action==='status')return {active:s.recording,logicUpdates:s.updates.length,unitySamples:s.render.length,inputs:s.inputs.length,errors:s.errors,limitReached:s.limitReached};
  if(action==='result'){
    if(s.recording)throw Error('INPUT_AUDIT_STOP_BEFORE_RESULT');
    return {format:'ba-live-input-audit-v1',battleId:s.battleId,initial:s.initial,initialBattle:s.initialBattle,
      receiveMethods:s.receiveMethods,updates:s.updates,render:s.render,inputs:s.inputs,errors:s.errors,
      limitReached:s.limitReached,hookedCardTypesAtStartOnly:true,timingIsDiagnostic:true,completeWorldEquivalenceVerified:false,uiEquivalenceVerified:false};
  }
  throw Error('INPUT_AUDIT_UNKNOWN_ACTION');
}
rpc.exports.inputaudit=(action,options={})=>main(()=>inputAudit(action,options));
