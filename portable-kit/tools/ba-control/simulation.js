// Experimental isolated logic runner. Appended to agent.js by native.cjs.
// Never attach this Battle to the live scene or submit its summary to the server.
const simulations = new Map();
let simulationSerial = 0;
function simulationBattle(p) { for (const s of simulations.values()) if (s.battle?.equals(p)) return s; return null; }
function cloneSetting(source) {
  const seen = new Map(), handles = [], types = new Set(), until = Date.now() + 1500;
  function keep(o) { handles.push(a.gcHandle(o, 0)); return o; }
  function copy(o, depth = 0) {
    if (o.isNull()) return o;
    if (depth > 64 || seen.size > 20000 || Date.now() > until) throw Error('SETTING_CLONE_LIMIT');
    const c = a.objectClass(o), t = typeName(c);
    types.add(t);
    if (t === 'System.String' || a.isEnum(c) || /^(System\.(Boolean|Byte|SByte|Int16|UInt16|Int32|UInt32|Int64|UInt64|Single|Double|Char|Decimal)|UnityEngine\.Vector[234])$/.test(t)) return o;
    if (/System\.(U?IntPtr|Runtime.*Handle)$/.test(t)) throw Error('SETTING_NATIVE_HANDLE_UNSUPPORTED');
    if (!a.isValue(c) && !t.endsWith('[]') && t!=='FlatBuffers.ByteBuffer' && !/^(MX\.(Logic\.Data|Core\.Math|Data)\.|System\.Collections\.Generic\.|System\.(Object|ValueTuple|Tuple)|UnityEngine\.Vector)/.test(t)) throw Error('SETTING_TYPE_UNSUPPORTED ' + t);
    const key = o.toString(); if (seen.has(key)) return seen.get(key);
    const result = keep(invoke(o, 'MemberwiseClone')); seen.set(key, result);
    if (t.endsWith('[]')) {
      const count = a.arrayLength(o).toNumber(), ec = a.elementClass(c);
      // MemberwiseClone already copies the storage of primitive arrays. No
      // managed references or GC barriers are needed for their elements.
      if(a.isEnum(ec)||/^System\.(Boolean|Byte|SByte|Int16|UInt16|Int32|UInt32|Int64|UInt64|Single|Double|Char|Decimal)$/.test(typeName(ec))){
        if(count*a.elementSize(c)>16777216)throw Error('SETTING_PRIMITIVE_ARRAY_LIMIT');
        return result;
      }
      if (count > 20000) throw Error('SETTING_ARRAY_LIMIT');
      for (let i = 0; i < count; i++) {
        const child = copy(arrayAt(o, i), depth + 1);
        const address = result.add(32 + i * a.elementSize(c));
        if (a.isValue(ec)) {
          // System.Array.SetValue performs the necessary GC barriers for structs.
          const m = typedMethod(c, 'SetValue', ['System.Object', 'System.Int32']);
          invokeMethod(m, result, [child, val('i32', i)]);
        } else a.writeBarrier(result, address, child);
      }
    } else {
      for (let k = c; !k.isNull(); k = a.parent(k)) {
        const it = Memory.alloc(8); it.writePointer(ptr(0));
        for (;;) {
          const f = a.fields(k, it); if (f.isNull()) break;
          if (a.fieldFlags(f) & 16) continue;
          const old = a.fieldObject(f, o), child = copy(old, depth + 1);
          if (child.isNull() || !a.isValue(a.objectClass(child))) a.fieldSetObject(result, f, child);
          else a.fieldSet(result, f, a.unbox(child));
        }
      }
    }
    return result;
  }
  try { return {value:copy(source), handles, objects:seen.size, types:[...types].sort()}; }
  catch (e) { handles.forEach(h => a.gcFree(h)); throw e; }
}
function typedMethod(c, name, signature) {
  for (let k = c; !k.isNull(); k = a.parent(k)) {
    const it = Memory.alloc(8); it.writePointer(ptr(0));
    for (;;) {
      const m = a.classMethods(k, it); if (m.isNull()) break;
      if (a.methodName(m).readUtf8String() !== name || a.paramCount(m) !== signature.length) continue;
      if (signature.every((t, i) => a.typeName(a.param(m, i)).readUtf8String() === t)) return m;
    }
  }
  throw Error('TYPED_METHOD_NOT_FOUND ' + name);
}
const simulationInvoke = new NativeFunction(mod.getExportByName('il2cpp_runtime_invoke'),'pointer',
  ['pointer','pointer','pointer','pointer'],{traps:'all'});
function invokeMethod(m, o, args, captureEvents=false) {
  const ex = Memory.alloc(8); ex.writePointer(ptr(0));
  const values = Memory.alloc(Math.max(8, args.length * 8)); args.forEach((v,i) => values.add(i*8).writePointer(v));
  const result = (captureEvents?simulationInvoke:a.invoke)(m, o, values, ex);
  if (!ex.readPointer().isNull()) throw Error('SIMULATION_UNITY_EXCEPTION');
  return result;
}
function simulationState(s) {
  const b = s.battle;
  const summary=invoke(s.wrapper,'get_Summary');
  const costSummary=invoke(invoke(summary,'get_Group01Summary'),'get_SkillCostSummary');
  const skillUses=collection(invoke(costSummary,'get_CostUseSnapshots')).map(o=>({
    frame:scalar(fieldObject(o,'<Frame>k__BackingField')),characterId:scalar(fieldObject(o,'<CharId>k__BackingField')),
    cost:scalar(fieldObject(o,'<Used>k__BackingField')),level:scalar(fieldObject(o,'<Level>k__BackingField'))}));
  return {id:s.id, experimental:true, deterministicReplayVerified:false, uiEquivalentVerified:false,
    sourceBattleId:s.sourceBattleId, cloneObjects:s.cloneObjects, computeMs:s.computeMs, updateCalls:s.updateCalls,
    patches:s.patches, initial:readProps(s.template,['RandomSeed','StageId','BattleDurationInFrame']),
    raid:readProps(invoke(s.template,'get_RaidSetting'),['RaidBossHP','RaidBossInitialPhase','GroggyPoint']),
    battle:readProps(b,['CurrentFrame','CurrentGameTimeFrame','RemainGameTimeFrame','IsPlayerWin','StageId']),
    logicState:simple(invoke(b,'O69b423202e5b75dc8e95077a8e45765e09c75c39f2435f30397099fc39164604')),
    cards:cardsSnapshot(invoke(invoke(b,'get_PlayerGroup'),'get_PlayerSkillCardManager'),false),
    entities:collection(invoke(b,'get_AllActiveCharacters')).map(e=>readProps(e,['EntityId','Name','Alive','HitPoint','MaxHitPoint','Position2D','Direction','CurrentBehavior','CurrentActionState'])),
    coverage:{complete:false,unknown:['UI timing and transitions','complete buff/object observation','cross-process restore','mid-battle value mutation']},
    inputs:s.inputs, summary:readProps(summary,['EndType','EndFrame','Winner']),skillUses,
    events:s.events.slice(-20), eventCount:s.eventCount};
}
function groundSkillDependencies(s){
  const ground=invoke(s.battle,'get_Ground'),stage=invoke(ground,'get_Stage');
  const global=ref(stage,'Global');
  const events=global.isNull()?[]:collection(ref(global,'GroundEvents'));
  for(const section of collection(ref(stage,'Sections')))events.push(...collection(ref(section,'EventList')));
  const rows=[];
  for(const event of events){
    for(const command of collection(ref(event,'Commands'))){
      if(typeName(a.objectClass(command))!=='MX.Logic.Battles.GroundCommandUseSkill')continue;
      rows.push(fieldsPlain(command,['CharacterId','CharacterLevel','CreateCharacterStat','SkillGroupId','SkillLevel']));
    }
  }
  return {stageId:scalar(invoke(s.battle,'get_StageId')),rows,source:'original GroundCommandUseSkill in global and section events'};
}
function patchSetting(root, patches) {
  if(!Array.isArray(patches)||patches.length>100)throw Error('INVALID_SETTING_PATCHES');
  const changes=[];
  for(const patch of patches) {
    if(!Array.isArray(patch.path)||!patch.path.length||patch.path.length>12)throw Error('INVALID_SETTING_PATH');
    let o=root;
    for(const segment of patch.path.slice(0,-1)) {
      if(Number.isSafeInteger(segment)&&segment>=0){const items=collection(o);if(segment>=items.length)throw Error('SETTING_INDEX_OUT_OF_RANGE');o=items[segment];}
      else if(typeof segment==='string'&&/^[A-Za-z][A-Za-z0-9]*$/.test(segment)&&!/(secret|password|token|credential|ticket|account)/i.test(segment))o=fieldObject(o,'<'+segment+'>k__BackingField');
      else throw Error('INVALID_SETTING_PATH');
      if(o.isNull())throw Error('NULL_SETTING_PATH');
    }
    const name=patch.path.at(-1);
    if(typeof name!=='string'||!/^[A-Za-z][A-Za-z0-9]*$/.test(name)||/(secret|password|token|credential|ticket|account|ServerId)/i.test(name))throw Error('INVALID_SETTING_FIELD');
    const f=field(a.objectClass(o),'<'+name+'>k__BackingField');
    if(f.isNull()||(a.fieldFlags(f)&(16|32)))throw Error('SETTING_NOT_WRITABLE');
    const boxed=a.fieldObject(f,o),before=simple(boxed),t=typeName(a.objectClass(boxed));
    if(!Object.prototype.hasOwnProperty.call(patch,'expected')||JSON.stringify(patch.expected)!==JSON.stringify(before))throw Error('SETTING_PRECONDITION_FAILED '+patch.path.join('.'));
    const p=Memory.alloc(16),v=patch.value;
    if(t==='System.Int32'&&Number.isSafeInteger(v)&&v>=-2147483648&&v<=2147483647)p.writeS32(v);
    else if(t==='System.Int64'&&typeof v==='string'&&/^-?\d+$/.test(v)&&BigInt(v)>=-9223372036854775808n&&BigInt(v)<=9223372036854775807n)p.writeS64(new Int64(v));
    else if(t==='System.Single'&&Number.isFinite(v)&&Math.abs(v)<=3.402823466e38)p.writeFloat(v);
    else if(t==='System.Boolean'&&typeof v==='boolean')p.writeU8(v?1:0);
    else throw Error('SETTING_VALUE_TYPE_UNSUPPORTED '+t);
    a.fieldSet(o,f,p);changes.push({path:patch.path,before,after:simple(a.fieldObject(f,o))});
  }
  return changes;
}
function dropSimulation(id) {
  const s=simulations.get(id); if(!s)return {dropped:false};
  simulations.delete(id); s.handles.forEach(h=>a.gcFree(h)); return {dropped:true};
}
function simulationCardReady(s, characterId) {
  const manager=invoke(invoke(s.battle,'get_PlayerGroup'),'get_PlayerSkillCardManager');
  const cards=collection(invoke(manager,'get_Hand')).map(slot=>ref(slot,'SkillCard')).filter(c=>!c.isNull()&&simple(invoke(c,'get_CharacterId'))===String(characterId));
  if(cards.length!==1)return false;
  const card=cards[0];
  if(![1,7].includes(num(invoke(card,'get_State')))||!bool(invoke(invoke(card,'get_OwnerEntity'),'get_Alive')))return false;
  if(num(invoke(card,'get_BaseCostLength'))!==1)return false;
  const cost=scalar(fieldObject(manager,'O564e3e72161a96b7bbc42e1d3f8d920ec89f8651b990a195c955ab9ea625ee62'));
  return cost>=num(invoke(card,'GetBaseCost',[val('i32',0)]));
}
function simulationInput(s, options) {
  const raw=Object.hasOwn(options,'nativeInput');
  if(raw){if(Object.hasOwn(options,'target'))throw Error('NATIVE_INPUT_AND_TARGET_EXCLUSIVE');validateNativeInput(options.nativeInput);}
  const frame=num(invoke(s.battle,'get_CurrentFrame'));
  if(options.atFrame!==frame)throw Error('SIMULATION_FRAME_MISMATCH');
  if(num(invoke(s.battle,'O69b423202e5b75dc8e95077a8e45765e09c75c39f2435f30397099fc39164604'))!==2)throw Error('SIMULATION_NOT_RUNNING');
  const manager=invoke(invoke(s.battle,'get_PlayerGroup'),'get_PlayerSkillCardManager');
  const candidates=collection(invoke(manager,'get_Hand')).map(slot=>ref(slot,'SkillCard')).filter(c=>!c.isNull()&&simple(invoke(c,'get_CharacterId'))===String(options.characterId));
  if(candidates.length!==1)throw Error('SIMULATION_CARD_NOT_UNIQUE');
  const card=candidates[0],before=cardSnapshot(card);
  if(before.owner.Alive===false)throw Error('OWNER_DEAD');
  if(![1,7].includes(before.State.value))throw Error('SIMULATION_CARD_NOT_READY');
  if(before.BaseCostLength!==1)throw Error('MULTI_INPUT_SKILL_NOT_SUPPORTED');
  const cost=scalar(fieldObject(manager,'O564e3e72161a96b7bbc42e1d3f8d920ec89f8651b990a195c955ab9ea625ee62'));
  if(cost<before.costOptions[0].base)throw Error('INSUFFICIENT_COST');
  const target=options.target??{};
  let entity=null,world=target.world;
  if(!raw){
  if(target.self===true)entity=invoke(card,'get_OwnerEntity');
  else if(target.entityId!==undefined||target.boss===true||target.entityName!==undefined) {
    const matches=collection(invoke(s.battle,'get_AllActiveCharacters')).filter(e=>bool(invoke(e,'get_Alive'))&&
      (target.entityId===undefined||simple(invoke(e,'get_EntityId'))===target.entityId)&&
      (target.entityName===undefined||text(invoke(e,'get_Name'))===target.entityName)&&
      (target.boss!==true||typeName(a.objectClass(e)).endsWith('.RaidBossCharacter')));
    if(matches.length!==1)throw Error('SIMULATION_TARGET_NOT_UNIQUE');entity=matches[0];
  }
  if(entity){if(!bool(invoke(entity,'get_Alive')))throw Error('TARGET_NOT_ALIVE');if(!world)world=simple(invoke(entity,'get_PositionVisual'));}
  if(!world||![world.x,world.y,world.z].every(Number.isFinite))throw Error('WORLD_TARGET_REQUIRED');
  }
  const handles=[];
  const keep=p=>{handles.push(a.gcHandle(p,0));return p;};
  try {
    let input;
    if(raw)input=restoreNativeSkillInput(s.battle,options.nativeInput,keep);
    else{
    input=keep(a.newObject(cls('MX.Logic.Battles','SkillCardInputInfo')));invoke(input,'.ctor');
    invoke(input,'set_InputPosition',[val('v3',[world.x,world.y,world.z])]);
    invoke(input,'set_GuidePosition',[val('v3',[world.x,world.y,world.z])]);
    const newArray=api('array_new','pointer',['pointer','uint64']);
    const targets=keep(newArray(cls('MX.Logic.BattleEntities','BattleEntity'),entity?1:0));
    if(entity)a.writeBarrier(targets,targets.add(32),entity);
    invoke(input,'set_SelectTargets',[targets]);
    }
    const fromType=api('class_from_type','pointer',['pointer']);
    const inputListClass=fromType(a.fieldType(field(a.objectClass(card),'<InputInfos>k__BackingField')));
    const inputs=keep(a.newObject(inputListClass));invoke(inputs,'.ctor');invoke(inputs,'Add',[input]);
    const nativeInput=readNativeSkillInput(input);
    invoke(card,'ReceiveInput',[inputs]);
    const entry={atFrame:frame,characterId:String(options.characterId),target:options.target,resolvedWorld:world,
      resolvedEntityId:entity?simple(invoke(entity,'get_EntityId')):null,nativeInput,inputMode:raw?'raw-native':'legacy-target'};s.inputs.push(entry);
    return {submitted:true,accepted:false,needsLogicUpdate:true,input:entry,card:cardSnapshot(card)};
  }finally{handles.forEach(h=>a.gcFree(h));}
}
function simulationBuffs(s, entityId, includeSupport=false, budgetMs=80) {
  if(!Number.isSafeInteger(budgetMs)||budgetMs<1||budgetMs>5000)throw Error('INVALID_BUFF_OBSERVATION_BUDGET');
  const until=Date.now()+budgetMs,entities=[],gaps=[];
  const source=collection(invoke(s.battle,'get_AllActiveCharacters'));
  if(includeSupport)for(const group of ['PlayerSupporters','EnemySupporters'])source.push(...collection(invoke(s.battle,'get_'+group)));
  const all=[...new Map(source.map(e=>[e.toString(),e])).values()].filter(e=>entityId===undefined||simple(invoke(e,'get_EntityId'))===entityId);
  if(entityId!==undefined&&all.length!==1)throw Error('ENTITY_NOT_UNIQUE');
  function members(o,names) {
    const out={};for(const name of names){const f=field(a.objectClass(o),'<'+name+'>k__BackingField');if(!f.isNull())out[name]=simple(a.fieldObject(f,o));}return out;
  }
  function holder(h) {
    const out=members(h,['Elapsed','DurationFrame','IsExpired','IsRemoved','IsDispelled','IsExpiredByDuplicate']);
    out.remaining=readProps(h,['RemainDuration']);
    const value=fieldObject(h,'<Value>k__BackingField');
    out.effect={type:typeName(a.objectClass(value)),...members(value,['LogicEffectGroupId','Category','LogicEffectLevel','SkillEntityName',
      'StatType','BaseAmount','TargetCoefficientAmount','CasterStatType','CasterCoefficientAmount','CasterStatAmount',
      'StackSameEffectCount','ExpireOldIfStackCountOver','StatChangeLayer','EndCondition','EndConditionArgumentFirst','EndConditionArgumentSecond',
      'RemoveCondition','RemoveConditionArgumentFirst','RemoveConditionArgumentSecond','Status','IsCrowdControl','ParameterNumber','ParameterSecond',
      'DotInvokerEntityId','Interval','CurrentCount','TotalCount','StartDelay','EndConditionArgument'])};
    const invoker=field(a.objectClass(value),'<Invoker>k__BackingField');
    if(!invoker.isNull()){const e=a.fieldObject(invoker,value);out.effect.invoker=e.isNull()?null:readProps(e,['EntityId','Name']);}
    const template=field(a.objectClass(value),'templateId');if(!template.isNull())out.effect.TemplateId=simple(a.fieldObject(template,value));
    return out;
  }
  for(const e of all) {
    const row=readProps(e,['EntityId','Name']),groups={};
    const readers={
      stats:()=>invoke(ref(e,'<statProcessor>k__BackingField'),'get_RuntimeEffects'),
      statuses:()=>ref(ref(e,'Of90ffd1c3f051642392b2315820c9330e7c46ed129ca5ff4257d110d9a1bc1df'),'<runningStatusList>k__BackingField'),
      dots:()=>invoke(e,'get_RuntimeDotAbilities')
    };
    for(const [name,get] of Object.entries(readers)) {
      if(name==='statuses'&&field(a.objectClass(e),'Of90ffd1c3f051642392b2315820c9330e7c46ed129ca5ff4257d110d9a1bc1df').isNull()&&derives(a.objectClass(e),'MX.Logic.BattleEntities','SupportActor')){groups[name]={applicable:false};continue;}
      try {
        const items=collection(get());groups[name]={count:items.length,items:[]};
        for(const h of items){if(Date.now()>until||groups[name].items.length>=500){groups[name].truncated=true;gaps.push({entityId:row.EntityId,group:name,reason:'budget'});break;}groups[name].items.push(holder(h));}
      }catch(error){groups[name]={unavailable:String(error)};gaps.push({entityId:row.EntityId,group:name,reason:String(error)});}
    }
    entities.push({...row,groups});
  }
  return {frame:num(invoke(s.battle,'get_CurrentFrame')),entities,coverage:{complete:false,gaps,
    knownGroups:['runtime stat changes','runtime statuses','runtime DoT abilities'],
    pending:['other effect processors including shields, immunities and auras','queued/conditional effects',...(includeSupport?[]:['support entities outside active character collection'])]}};
}
function simulationInternals(s,includeQueues=false){
  const random=ref(s.battle,'<PseudoRandom>k__BackingField');
  if(typeName(a.objectClass(random))!=='MX.Core.Math.PseudoRandom')throw Error('RNG_OBSERVATION_TYPE');
  const mt=ref(random,'random'),arrays={};
  for(const name of ['mag01','mt']){
    const array=ref(mt,name),length=a.arrayLength(array).toNumber();
    if(typeName(a.objectClass(array))!=='System.UInt32[]'||length>10000)throw Error('RNG_ARRAY_TYPE');
    arrays[name]={length,hex:Array.from(new Uint8Array(array.add(32).readByteArray(length*4)),x=>x.toString(16).padStart(2,'0')).join('')};
  }
  const clock=ref(s.battle,'O9e51a96a0436a7f468ec1a161bed0b12e52f33299f48e481d03a3f80230879d6'),time={};
  for(const name of ['FramePerSecond','CurrentFrame','Paused','TimeoutFrame','Timeout'])time[name]=simple(fieldObject(clock,'<'+name+'>k__BackingField'));
  for(const name of ['SecondPerFrame','TotalGameTime'])time[name]={ticks:a.unbox(fieldObject(clock,'<'+name+'>k__BackingField')).readS64().toString()};
  const queue=ref(ref(s.battle,'<CommandQueue>k__BackingField'),'<Queue>k__BackingField');
  const delayedObject=ref(s.battle,'delayedLogicEffects');
  const delayed=collectionEntries(delayedObject).entries.map(entry=>({frame:simple(entry.key),count:collection(entry.value).length}));
  let queuePayloads;
  if(includeQueues){
    queuePayloads=Object.fromEntries([['commands',queue],['delayedEffects',delayedObject]].map(([name,value])=>{
      const graph=effectGraph(value,{nodes:4000,items:2000,depth:32,budgetMs:1000});
      if(!graph.coverage.complete)throw Error('QUEUE_OBSERVATION_INCOMPLETE '+JSON.stringify(graph.coverage.gaps));
      return [name,graph];
    }));
  }
  return {random:{sequence:scalar(fieldObject(random,'<Sequence>k__BackingField')),seed:scalar(fieldObject(mt,'<Seed>k__BackingField')),index:scalar(fieldObject(mt,'mti')),arrays},clock:time,
    commandQueueCount:collection(queue).length,delayedEffectCounts:delayed,queuePayloadsObserved:includeQueues,...(includeQueues?{queuePayloads}:{})};
}
function simulationWorld(s){
  const inventory=battleEntities(s.battle);
  if(inventory.gaps.length)throw Error('WORLD_COLLECTION_INCOMPLETE '+JSON.stringify(inventory.gaps));
  // An absent getter is an explicit type boundary. A throwing getter is a failure.
  function properties(object,names){return Object.fromEntries(names.map(name=>{
    const m=a.method(a.objectClass(object),Memory.allocUtf8String('get_'+name),0);
    return [name,m.isNull()?{applicable:false}:simple(invokeMethod(m,object,[]))];
  }));}
  const entities=inventory.entities.map(({object:e,group})=>{
    const special=entitySpecialState(e);
    for(const [name,state] of Object.entries(special))if(state?.coverage&&!state.coverage.complete)throw Error('WORLD_STATE_INCOMPLETE '+name);
    return {group,type:typeName(a.objectClass(e)),...properties(e,['EntityId','Name','Active','Alive','GroupTag','HitPoint','MaxHitPoint','Position2D','PositionVisual','Direction','CurrentBehavior','CurrentActionState']),...special};
  });
  return {frame:num(invoke(s.battle,'get_CurrentFrame')),groups:inventory.groups,entities,
    boss:properties(s.battle,['CurrentBattlePlayerDamage','RaidBossHPRate','RaidBossAIPhase','TotalGroggyPoint','GroggyProgressValue','MaxGroggyPoint','GroggyCount']),
    completeWorldEquivalenceVerified:false,scope:'registered entities, transforms, boss phase/groggy, shield/temporaryHP/actionLock/knockback managed state'};
}
function factoryFormation(options,mode,keep){
  if(!options.formation)return null;
  const extension=mode==='multifloor'?1:0,mainCount=extension?6:4,supportCount=extension?4:2;
  const {main:mainIds,support:supportIds,mulligan=[]}=options.formation;
  if(!Array.isArray(mainIds)||mainIds.length!==mainCount||!Array.isArray(supportIds)||supportIds.length!==supportCount||!Array.isArray(mulligan)||mulligan.length>3)throw Error('INVALID_FACTORY_FORMATION');
  const ids=[...mainIds,...supportIds];
  if(ids.some(id=>typeof id!=='string'||!/^\d+$/.test(id))||new Set(ids).size!==ids.length||new Set(mulligan).size!==mulligan.length||mulligan.some(id=>!ids.includes(id)))throw Error('INVALID_FACTORY_FORMATION_IDS');
  const account=call(cls('','MXAccount'),'get_Instance',null,[]),slot=field(a.objectClass(account),'EchelonInfo'),original=keep(a.fieldObject(slot,account));
  const inventory=collectionEntries(ref(ref(account,'CharacterInventory'),'assetTable')).entries.map(e=>e.value);
  const characters=ids.map(id=>{const found=inventory.filter(o=>String(scalar(invoke(invoke(o,'get_DB'),'get_UniqueId')))===id);if(found.length!==1)throw Error('FACTORY_CHARACTER_NOT_OWNED '+id);return invoke(found[0],'get_DB');});
  const i64=value=>{const p=Memory.alloc(8);p.writeS64(new Int64(String(value)));return p;};
  const source=invokeMethod(typedMethod(a.objectClass(original),'GetEchelon',['FlatData.EchelonType','FlatData.EchelonExtensionType','System.Int64']),original,[val('i32',2),val('i32',0),i64(1)]);
  const accountId=scalar(invoke(ref(source,'DB'),'get_AccountServerId'));
  const temporary=keep(a.newObject(cls('','EchelonListObject')));invoke(temporary,'.ctor');invoke(temporary,'Initialize');
  const fromType=api('class_from_type','pointer',['pointer']);
  const list=(db,property,values)=>{const c=fromType(a.fieldType(field(a.objectClass(db),'<'+property+'>k__BackingField'))),o=keep(a.newObject(c));invoke(o,'.ctor');for(const value of values)invoke(o,'Add',[i64(value)]);invoke(db,'set_'+property,[o]);};
  const serverIds=characters.map(o=>scalar(invoke(o,'get_ServerId')));
  for(const echelonType of mode==='raid'?[2]:mode==='eliminate'?[20,21,22]:[24]){
    const db=keep(a.newObject(cls('MX.GameLogic.DBModel','EchelonDB')));
    invokeMethod(typedMethod(a.objectClass(db),'.ctor',['System.Int64','FlatData.EchelonExtensionType','FlatData.EchelonType']),db,[i64(accountId),val('i32',extension),val('i32',echelonType)]);
    invoke(db,'set_EchelonNumber',[i64(options.echelonNumber)]);invoke(db,'set_LeaderServerId',[i64(serverIds[0])]);
    list(db,'MainSlotServerIds',serverIds.slice(0,mainCount));list(db,'SupportSlotServerIds',serverIds.slice(mainCount));list(db,'SkillCardMulliganCharacterIds',mulligan);
    invokeMethod(typedMethod(a.objectClass(temporary),'Sync',['MX.GameLogic.DBModel.EchelonDB']),temporary,[db]);
  }
  return {account,slot,original,temporary,provenance:{main:mainIds,support:supportIds,mulligan,
    source:'owned account CharacterDBs; temporary original EchelonDB/EchelonListObject, restored after factory call',
    builds:characters.map(db=>readProps(db,['UniqueId','ServerId','Level','StarGrade','FavorRank','ExSkillLevel','PublicSkillLevel','PassiveSkillLevel','ExtraPassiveSkillLevel']))}};
}
function buildRaidSettingFromStage(options){
  const mode=options.mode??'raid',contentType={raid:10,eliminate:18,multifloor:21}[mode];
  if(contentType===undefined)throw Error('UNSUPPORTED_RAID_FACTORY_MODE');
  if(typeof options.stageId!=='string'||!/^\d+$/.test(options.stageId)||BigInt(options.stageId)<1n||BigInt(options.stageId)>9223372036854775807n||!Number.isSafeInteger(options.echelonNumber)||options.echelonNumber<0||options.echelonNumber>20)throw Error('INVALID_RAID_STAGE_OPTIONS');
  const bossIndex=options.bossIndex??0,seed=options.seed??876;
  // This factory adapter models a fresh practice attempt, not a resumed raid.
  if(bossIndex!==0||!Number.isSafeInteger(seed)||seed<-2147483648||seed>2147483647)throw Error('INVALID_RAID_STAGE_INDEX_OR_SEED');
  const handles=[],keep=o=>{handles.push(a.gcHandle(o,0));return o;},i64=value=>{const p=Memory.alloc(8);p.writeS64(new Int64(value));return p;};
  const make=(ns,name)=>{const value=keep(a.newObject(cls(ns,name)));invoke(value,'.ctor');return value;};
  try{
    const manager=cls('MX.Data','DataManager'),services=collectionEntries(a.fieldObject(field(manager,'dataDic'),ptr(0))).entries.map(e=>e.value);
    const formation=factoryFormation(options,mode,keep);
    function createSetting(factory,args,seasonContext){
      const overrides=[formation,seasonContext].filter(Boolean);
      try{
        for(const context of overrides)a.fieldSetObject(context.account,context.slot,context.temporary);
        return keep(invokeMethod(factory,ptr(0),args));
      }
      finally{
        for(const context of overrides)a.fieldSetObject(context.account,context.slot,context.original);
        if(overrides.some(c=>!a.fieldObject(c.slot,c.account).equals(c.original)))throw Error('FACTORY_ACCOUNT_CONTEXT_RESTORE_FAILED');
      }
    }
    if(mode==='multifloor'){
      const data=services.find(o=>typeName(a.objectClass(o))==='MX.Data.MultiFloorRaidData');if(!data)throw Error('MULTIFLOOR_DATA_NOT_LOADED');
      const repo=collectionEntries(ref(data,'repositoryDic')).entries.map(e=>e.value).find(o=>typeName(a.objectClass(o))==='MX.Data.Excel.MultiFloorRaidStageExcelRepository');if(!repo)throw Error('MULTIFLOOR_STAGE_REPOSITORY_MISSING');
      const stages=collection(ref(repo,'cache'));
      const stage=stages.find(o=>String(simple(invokeMethod(method(a.objectClass(o),'get_Id',0),a.unbox(o),[])))===options.stageId);if(!stage)throw Error('MULTIFLOOR_STAGE_NOT_FOUND');keep(stage);
      const factory=typedMethod(cls('','BattleSettingFactory'),'CreateMultiFloorRaid',['MX.Data.Excel.MultiFloorRaidStageExcel','System.Int32','System.Collections.Generic.List<MX.GameLogic.DBModel.AssistCharacterDB>']);
      const fromType=api('class_from_type','pointer',['pointer']),assistClass=fromType(a.param(factory,2)),assists=keep(a.newObject(assistClass));invoke(assists,'.ctor');
      const setting=createSetting(factory,[a.unbox(stage),val('i32',options.echelonNumber),assists]);if(setting.isNull())throw Error('RAID_FACTORY_SETTING_MISSING');invoke(setting,'set_RandomSeed',[val('i32',seed)]);
      return {value:setting,handles,provenance:{mode,contentType,stageId:options.stageId,seed,factory:'original BattleSettingFactory.CreateMultiFloorRaid(stage,echelonNumber,assists)',formation:formation?.provenance??null,source:'original MultiFloorRaidStageExcel; original factory applies floor stat modifiers'}};
    }
    const raidData=services.find(o=>typeName(a.objectClass(o))==='MX.Data.RaidData'),characterData=services.find(o=>typeName(a.objectClass(o))==='MX.Data.CharacterData');
    if(!raidData||!characterData)throw Error('RAID_STAGE_DATA_NOT_LOADED');
    const stage=invokeMethod(typedMethod(a.objectClass(raidData),'GetStage',['FlatData.ContentType','System.Int64']),raidData,[val('i32',contentType),i64(options.stageId)]);if(stage.isNull())throw Error('RAID_STAGE_NOT_FOUND');keep(stage);
    const bossIds=collection(invoke(stage,'get_BossCharacterIds')).map(scalar);if(!bossIds.length||bossIndex>=bossIds.length)throw Error('RAID_STAGE_BOSS_INDEX');
    const raid=make('MX.GameLogic.DBModel','RaidDB'),battle=make('MX.GameLogic.DBModel','RaidBattleDB');
    for(const object of [raid,battle])invoke(object,'set_ContentType',[val('i32',contentType)]);
    let seasonId=null,seasonContext=null,seasonTargetIndex=null,seasonEchelonType=null;
    if(mode==='eliminate'){
      const group=text(invoke(stage,'get_RaidBossGroup'));
      const seasons=collectionEntries(ref(raidData,'eliminateSeasonDic')).entries.filter(entry=>
        ['OpenRaidBossGroup01','OpenRaidBossGroup02','OpenRaidBossGroup03'].some(name=>text(invokeMethod(method(a.objectClass(entry.value),'get_'+name,0),a.unbox(entry.value),[]))===group));
      if(!seasons.length)throw Error('ELIMINATE_NATIVE_SEASON_MISSING '+group);
      seasons.sort((left,right)=>Number(scalar(left.key))-Number(scalar(right.key)));
      seasonId=String(scalar(seasons[0].key));invoke(raid,'set_SeasonId',[i64(seasonId)]);
      const season=keep(invokeMethod(typedMethod(a.objectClass(raidData),'GetRaidSeasonInfo',['FlatData.ContentType','System.Int64']),raidData,[val('i32',contentType),i64(seasonId)]));
      if(season.isNull())throw Error('ELIMINATE_SEASON_CONTEXT_MISSING '+seasonId);
      const groups=collection(invoke(season,'get_OpenRaidBossGroup')).map(text),targetIndex=groups.indexOf(group);
      if(targetIndex<0)throw Error('ELIMINATE_SEASON_TARGET_MISSING '+group);
      const temporary=make('','EliminateRaidObject');
      invoke(temporary,'set_RaidSeasonInfo',[season]);invoke(temporary,'set_SelectTargetIndex',[val('i32',targetIndex)]);
      const echelonType=scalar(invoke(temporary,'GetEchelonType'));
      if(![20,21,22].includes(echelonType?.value))throw Error('ELIMINATE_SEASON_ECHELON_TYPE '+JSON.stringify(echelonType));
      seasonTargetIndex=targetIndex;seasonEchelonType=echelonType;
      const account=call(cls('','MXAccount'),'get_Instance',null,[]),slot=field(a.objectClass(account),'EliminateRaidObject');
      const original=keep(a.fieldObject(slot,account));
      seasonContext={account,slot,original,temporary};
    }
    invoke(raid,'set_UniqueId',[i64(options.stageId)]);invoke(raid,'set_IsPractice',[val('bool',true)]);
    invoke(raid,'set_SecretCode',[keep(a.stringNew(Memory.allocUtf8String('0')))]);
    invoke(battle,'set_RaidUniqueId',[i64(options.stageId)]);invoke(battle,'set_RaidBossIndex',[val('i32',bossIndex)]);
    const members=make('MX.Logic.Data','RaidMemberCollection');invoke(battle,'set_RaidMembers',[members]);
    const fromType=api('class_from_type','pointer',['pointer']),listClass=fromType(a.fieldType(field(a.objectClass(raid),'<RaidBossDBs>k__BackingField')));
    const bosses=keep(a.newObject(listClass));invoke(bosses,'.ctor');
    const stats=collectionEntries(ref(characterData,'statDic')).entries,hitPoints=[];
    bossIds.forEach((id,index)=>{
      const row=stats.find(entry=>String(scalar(entry.key))===String(id));if(!row)throw Error('RAID_BOSS_STAT_MISSING '+id);
      const hp=keep(invokeMethod(method(a.objectClass(row.value),'get_MaxHP100',0),a.unbox(row.value),[]));
      const boss=make('MX.GameLogic.DBModel','RaidBossDB');invoke(boss,'set_ContentType',[val('i32',contentType)]);invoke(boss,'set_BossIndex',[val('i32',index)]);
      invoke(boss,'set_BossCurrentHP',[a.unbox(hp)]);invoke(bosses,'Add',[boss]);hitPoints.push(scalar(hp));
      if(index===bossIndex)invoke(battle,'set_CurrentBossHP',[a.unbox(hp)]);
    });
    invoke(raid,'set_RaidBossDBs',[bosses]);
    const factoryName=mode==='raid'?'CreateSingleRaid':'CreateEliminateRaid';
    const factory=typedMethod(cls('','BattleSettingFactory'),factoryName,['MX.GameLogic.DBModel.RaidDB','MX.GameLogic.DBModel.RaidBattleDB','System.Int32','MX.GameLogic.DBModel.AssistCharacterDB']);
    const setting=createSetting(factory,[raid,battle,val('i32',options.echelonNumber),ptr(0)],seasonContext);
    if(setting.isNull())throw Error('RAID_FACTORY_SETTING_MISSING');invoke(setting,'set_RandomSeed',[val('i32',seed)]);
    return {value:setting,handles,provenance:{mode,contentType,seasonId,seasonTargetIndex,seasonEchelonType,formation:formation?.provenance??null,factory:'original BattleSettingFactory.'+factoryName+'(RaidDB,RaidBattleDB,echelonNumber,assist)',
      stageId:options.stageId,bossIndex,bossIds,initialBossHPs:hitPoints,seed,source:'RaidData stage getters and original CharacterStatExcel.MaxHP100; mirrors private server initial boss HP source',
      stage:readProps(stage,['GroundId','BattleDuration','RaidBossGroup','Difficulty','EchelonExtensionType'])}};
  }catch(error){handles.forEach(h=>a.gcFree(h));throw error;}
}
rpc.exports.simulation = (action, options={}) => main(() => {
  if(action==='previewRaidSetting'){
    const live=battleRoot();if(!live||!bool(invoke(live.scene,'get_PauseUpdate')))throw Error('PAUSED_LIVE_BATTLE_REQUIRED');
    const built=buildRaidSettingFromStage(options);try{return {source:built.provenance,
      summary:readProps(built.value,['GroundUniqueId','GroundSceneName','GroundGridFileName','GroundStageName','StageId','BattleDurationInFrame','RandomSeed','StageTopography']),
      fixture:exportInitialSetting(built.value)};}finally{built.handles.forEach(h=>a.gcFree(h));}
  }
  if(action==='create') {
    if(simulations.size>=2)throw Error('SIMULATION_LIMIT');
    const live=battleRoot(); if(!live&&!options.raidStage)throw Error('NO_SOURCE_BATTLE');
    const scene=live?readProps(live.scene,['PauseUpdate','BattleState']):null;
    if(scene&&!scene.PauseUpdate && scene.BattleState?.label!=='ShowResult')throw Error('PAUSE_LIVE_BATTLE_FIRST');
    const parent=options.from?simulations.get(options.from):null;
    if(options.from&&!parent)throw Error('SIMULATION_NOT_FOUND');
    if(parent&&options.raidStage)throw Error('RAID_FACTORY_CANNOT_REPLACE_FORK_TEMPLATE');
    let built,copied;
    try{built=options.raidStage?buildRaidSettingFromStage(options.raidStage):null;
      copied=cloneSetting(built?built.value:parent?parent.template:invoke(live.battle,'get_Setting'));
    }finally{built?.handles.forEach(h=>a.gcFree(h));}
    const id='sim-'+(++simulationSerial), s={id,handles:copied.handles,cloneObjects:copied.objects,
      sourceFactory:built?.provenance??parent?.sourceFactory??null,
      sourceBattleId:parent?.sourceBattleId??(live?ensureBattle(live.battle):null),computeMs:0,updateCalls:0,events:[],eventCount:0,inputs:[]};
    try {
      s.patches=[...(parent?.patches??[]),...patchSetting(copied.value,options.patches??[])];
      if(options.resetRaidDamage===true) {
        const raid=invoke(copied.value,'get_RaidSetting');if(raid.isNull())throw Error('RAID_SETTING_REQUIRED');
        const members=a.newObject(cls('MX.Logic.Data','RaidMemberCollection'));s.handles.push(a.gcHandle(members,0));invoke(members,'.ctor');
        const previous=invoke(raid,'get_RaidMembers');
        s.patches.push({path:['RaidSetting','RaidMembers'],operation:'clearPriorDamage',before:readProps(previous,['TotalDamage']),after:{TotalDamage:'0'}});
        set(raid,'<RaidMembers>k__BackingField','ptr',members);
      }
      s.template=copied.value;
      const working=cloneSetting(s.template);s.handles.push(...working.handles);
      const wrapper=a.newObject(cls('MX.Visual.Battles','O8f21dd90e67fff9582ce4c4bcb9a1629bd328d2a99a6a6c561d20a404b87ff56'));
      s.handles.push(a.gcHandle(wrapper,0)); invoke(wrapper,'.ctor');
      invoke(wrapper,'Initialize',[working.value]);
      s.wrapper=wrapper;s.battle=invoke(wrapper,'get_Battle');
      if(s.battle.isNull()||(live&&s.battle.equals(live.battle)))throw Error('ISOLATED_BATTLE_REQUIRED');
      simulations.set(id,s);
      invoke(s.battle,'Prepare'); invoke(s.battle,'Begin');
        const cardBase=cls('MX.Logic.Battles','O77533641b82ba6e89f996bbc3b5e92529689bb22f4cb6de3fd954b660194fff1');
        s.initialRuntimeContext={skillUniqueIndex:scalar(a.fieldObject(field(cardBase,'SkillUniqueIndex'),ptr(0)))};
      return simulationState(s);
    } catch(e) { simulations.delete(id);s.handles.forEach(h=>a.gcFree(h));throw e; }
  }
  if(action==='drop')return dropSimulation(options.id);
  const s=simulations.get(options.id); if(!s)throw Error('SIMULATION_NOT_FOUND');
  if(action==='state')return simulationState(s);
  if(action==='groundSkillDependencies')return groundSkillDependencies(s);
  if(action==='world')return simulationWorld(s);
    if(action==='internals')return simulationInternals(s,options.includeQueues===true);
    if(action==='stats')return {frame:num(invoke(s.battle,'get_CurrentFrame')),
      entities:collection(invoke(s.battle,'get_AllActiveCharacters')).map(e=>({
        ...readProps(e,['EntityId','Name']),
        stats:Object.fromEntries(collectionEntries(ref(invoke(e,'get_CurrentStat'),'valueTable')).entries.map(entry=>[simple(entry.key).label,scalar(entry.value)]))
      }))};
    if(action==='exportInitial')return {...exportInitialSetting(s.template),initialRuntimeContext:s.initialRuntimeContext,sourceFactory:s.sourceFactory};
  if(action==='buffs')return simulationBuffs(s,options.entityId,options.includeSupport===true,options.budgetMs??80);
  if(action==='effects')return observeEffects(s.battle,options.entityId,options.options??{});
  if(action==='objects'){
    const inventory=battleEntities(s.battle);
    return {frame:num(invoke(s.battle,'get_CurrentFrame')),groups:inventory.groups,gaps:inventory.gaps,
      entities:inventory.entities.map(({object:e,group})=>({group,type:typeName(a.objectClass(e)),...readProps(e,['EntityId','Name','Alive','HitPoint','MaxHitPoint','Position2D']),...entitySpecialState(e)}))};
  }
  if(action==='input')return simulationInput(s,options);
  if(action==='inspect') {
    let root=s.battle;
    if(options.root==='setting')root=s.template;
    else if(options.root==='cards')root=invoke(invoke(s.battle,'get_PlayerGroup'),'get_PlayerSkillCardManager');
    else if(options.root==='entity') {
      const matches=collection(invoke(s.battle,'get_AllActiveCharacters')).filter(e=>simple(invoke(e,'get_EntityId'))===options.entityId);
      if(matches.length!==1)throw Error('ENTITY_NOT_UNIQUE');root=matches[0];
    } else if(options.root!==undefined&&options.root!=='battle')throw Error('UNKNOWN_INSPECTION_ROOT');
    if(!Array.isArray(options.fields??[])||(options.fields??[]).length>12)throw Error('INVALID_INSPECTION_PATH');
    for(const name of options.fields??[]) {
      if(typeof name!=='string'||/secret|password|token|credential|ticket/i.test(name))throw Error('FIELD_EXCLUDED');
      root=fieldObject(root,name);if(root.isNull())return {root:null};
    }
    return graph(root,options.limits??{});
  }
  if(action==='step') {
    const frames=options.frames??30,budget=options.budgetMs??10;
    if(!Number.isSafeInteger(frames)||frames<1||frames>20000||!Number.isFinite(budget)||budget<1||budget>50)throw Error('INVALID_SIMULATION_BUDGET');
    const observationStride=options.observationStride??1;
    if(!Number.isSafeInteger(observationStride)||observationStride<1||observationStride>300)throw Error('INVALID_OBSERVATION_STRIDE');
      const began=Date.now(),frameTrace=[];let calls=0;
    while(calls<frames&&Date.now()-began<budget) {
      if(num(invoke(s.battle,'O69b423202e5b75dc8e95077a8e45765e09c75c39f2435f30397099fc39164604'))===3)break;
      if(options.stopWhenCardReady!==undefined&&simulationCardReady(s,options.stopWhenCardReady))break;
      invokeMethod(method(a.objectClass(s.battle),'Update',0),s.battle,[],true);calls++;
      // Presentation consumes these normally. They are output events, not save states.
      invoke(s.battle,'PopSnapshot');
        if(options.observeEveryFrame===true&&(num(invoke(s.battle,'get_CurrentFrame'))%observationStride===0||num(invoke(s.battle,'O69b423202e5b75dc8e95077a8e45765e09c75c39f2435f30397099fc39164604'))===3)){
          const state=simulationState(s);
          if(options.observeBuffs===true){const buffs=simulationBuffs(s,undefined,options.includeSupport===true,options.buffBudgetMs??80);if(buffs.coverage.gaps.length)throw Error('BUFF_OBSERVATION_INCOMPLETE '+JSON.stringify({frame:buffs.frame,gaps:buffs.coverage.gaps}));state.buffs={frame:buffs.frame,entities:buffs.entities};}
          if(options.observeInternals===true)state.internals=simulationInternals(s,options.includeQueues===true);
          if(options.observeWorld===true)state.world=simulationWorld(s);
          frameTrace.push(state);
        }
    }
    s.computeMs+=Date.now()-began;s.updateCalls+=calls;
    return {...simulationState(s), advancedUpdates:calls,
        ...(options.observeEveryFrame===true?{frameTrace}:{}),
      cardReady:options.stopWhenCardReady!==undefined?simulationCardReady(s,options.stopWhenCardReady):undefined};
  }
  throw Error('UNKNOWN_SIMULATION_ACTION');
});
