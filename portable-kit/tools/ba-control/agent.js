'use strict';
// Local Unity UI bridge. All Unity object access is scheduled on EventSystem.Update.
const mod=Process.getModuleByName('GameAssembly.dll');
const uiCardField=globalThis.baClientVersion==='1.96.485453'?'O2003fc5e4bb621048dd7cc0f1ec5d860c45e8fcf004ff57848b89d61f8c78d06':'O17bd0c2e6eed1e7774fa4d1d45ec65fa740cc06f63d371ba5988294a2b08ad8f';
const costFieldNames=globalThis.baClientVersion==='1.96.485453'
 ?['O20bc0552ce347ac3af33ee6383084b873e024eeca599c370f607cc3ecbb7b8e0','Od24ddf76e74bde8728e9b9a52ad1f0ac6f792871b942eaae7038730757ef7668','O9a5f305e48735f636d12f2365c18383462bb37682dd81c763ca7d914d8aa47fe']
 :['Oc1f93d48b603aaa34d662940d00e47746bbdaa75a3a883f98363f1065704ef4e','Ob068340ef3867c90529eabeaa25fdf63cc8855f735950ca0a282d23bbfe5231c','O564e3e72161a96b7bbc42e1d3f8d920ec89f8651b990a195c955ab9ea625ee62'];
const api=(name,ret,args)=>new NativeFunction(mod.getExportByName('il2cpp_'+name),ret,args);
const a={domain:api('domain_get','pointer',[]),assemblies:api('domain_get_assemblies','pointer',['pointer','pointer']),image:api('assembly_get_image','pointer',['pointer']),imageName:api('image_get_name','pointer',['pointer']),klass:api('class_from_name','pointer',['pointer','pointer','pointer']),method:api('class_get_method_from_name','pointer',['pointer','pointer','int']),parent:api('class_get_parent','pointer',['pointer']),invoke:api('runtime_invoke','pointer',['pointer','pointer','pointer','pointer']),objectClass:api('object_get_class','pointer',['pointer']),unbox:api('object_unbox','pointer',['pointer']),stringChars:api('string_chars','pointer',['pointer']),stringLength:api('string_length','int',['pointer']),classType:api('class_get_type','pointer',['pointer']),typeObject:api('type_get_object','pointer',['pointer']),arrayLength:api('array_length','uint64',['pointer']),attach:api('thread_attach','pointer',['pointer']),className:api('class_get_name','pointer',['pointer']),classNamespace:api('class_get_namespace','pointer',['pointer']),newObject:api('object_new','pointer',['pointer']),field:api('class_get_field_from_name','pointer',['pointer','pointer']),fieldValue:api('field_get_value','void',['pointer','pointer','pointer']),fields:api('class_get_fields','pointer',['pointer','pointer']),fieldName:api('field_get_name','pointer',['pointer']),fieldType:api('field_get_type','pointer',['pointer']),typeName:api('type_get_name','pointer',['pointer']),fieldFlags:api('field_get_flags','uint',['pointer']),fieldOffset:api('field_get_offset','int',['pointer'])};
a.attach(a.domain());
a.classMethods=api('class_get_methods','pointer',['pointer','pointer']);a.methodName=api('method_get_name','pointer',['pointer']);a.paramCount=api('method_get_param_count','uint',['pointer']);a.param=api('method_get_param','pointer',['pointer','uint']);
a.methodReturnType=api('method_get_return_type','pointer',['pointer']);a.classFromType=api('class_from_type','pointer',['pointer']);
a.staticData=api('class_get_static_field_data','pointer',['pointer']);a.writeBarrier=api('gc_wbarrier_set_field','void',['pointer','pointer','pointer']);
a.fieldObject=api('field_get_value_object','pointer',['pointer','pointer']);a.isValue=api('class_is_valuetype','bool',['pointer']);a.isEnum=api('class_is_enum','bool',['pointer']);a.elementClass=api('class_get_element_class','pointer',['pointer']);a.elementSize=api('array_element_size','int',['pointer']);a.box=api('value_box','pointer',['pointer','pointer']);
a.staticGet=api('field_static_get_value','void',['pointer','pointer']);a.staticSet=api('field_static_set_value','void',['pointer','pointer']);a.fieldSet=api('field_set_value','void',['pointer','pointer','pointer']);a.fieldSetObject=api('field_set_value_object','void',['pointer','pointer','pointer']);a.gcHandle=api('gchandle_new','uint',['pointer','bool']);a.gcFree=api('gchandle_free','void',['uint']);
const images=new Map(),classes=new Map(),methods=new Map();
const count=Memory.alloc(8);const assemblies=a.assemblies(a.domain(),count);
for(let i=0;i<count.readU64().toNumber();i++){const image=a.image(assemblies.add(i*8).readPointer());images.set(a.imageName(image).readUtf8String(),image);}
function cls(ns,name,image){const key=[ns,name,image||''].join(':');if(classes.has(key))return classes.get(key);for(const [label,img] of images){if(image&&label!==image)continue;const found=a.klass(img,Memory.allocUtf8String(ns),Memory.allocUtf8String(name));if(!found.isNull()){classes.set(key,found);return found;}}throw Error('CLASS_NOT_FOUND '+key);}
function method(c,name,n){const key=c+':'+name+':'+n;if(methods.has(key))return methods.get(key);for(let k=c;!k.isNull();k=a.parent(k)){if(name!=='Raycast'){const m=a.method(k,Memory.allocUtf8String(name),n);if(!m.isNull()){methods.set(key,m);return m;}continue;}const it=Memory.alloc(8);it.writePointer(ptr(0));for(;;){const m=a.classMethods(k,it);if(m.isNull())break;let label;try{label=a.methodName(m).readUtf8String()}catch{continue}if(label!==name||a.paramCount(m)!==n)continue;if(a.typeName(a.param(m,0)).readUtf8String()!=='UnityEngine.Vector3')continue;methods.set(key,m);return m;}}throw Error('METHOD_NOT_FOUND '+key);}
function val(type,value){const p=Memory.alloc(32);if(type==='i32')p.writeS32(value);else if(type==='bool')p.writeU8(value?1:0);else if(type==='f32')p.writeFloat(value);else if(type==='v2'||type==='v3'){value.forEach((v,i)=>p.add(i*4).writeFloat(v));}else if(type==='ptr')p.writePointer(value);else throw Error('ARG_TYPE '+type);return p;}
function call(c,name,obj,args=[]){const m=method(c,name,args.length);const ex=Memory.alloc(8);ex.writePointer(ptr(0));const values=args.length?Memory.alloc(args.length*8):ptr(0);args.forEach((p,i)=>values.add(i*8).writePointer(p));const result=a.invoke(m,obj||ptr(0),values,ex);if(!ex.readPointer().isNull())throw Error('UNITY_EXCEPTION '+name);return result;}
const invoke=(o,name,args=[])=>call(a.objectClass(o),name,o,args);
const text=o=>o.isNull()?null:a.stringChars(o).readUtf16String(a.stringLength(o));
const num=o=>a.unbox(o).readS32();const bool=o=>!o.isNull()&&a.unbox(o).readU8()!==0;
const list=o=>{if(o.isNull())return [];let size=a.arrayLength(o).toNumber();if(size>100000)throw Error('ARRAY_LIMIT');return Array.from({length:size},(_,i)=>o.add(32+i*8).readPointer());};
function typeName(c){return a.classNamespace(c).readUtf8String()+'.'+a.className(c).readUtf8String();}
function field(c,name){for(let k=c;!k.isNull();k=a.parent(k)){const f=a.field(k,Memory.allocUtf8String(name));if(!f.isNull())return f;}return ptr(0);}
function ref(o,name){const f=field(a.objectClass(o),name);if(f.isNull())throw Error('FIELD_NOT_FOUND '+name);const p=Memory.alloc(8);a.fieldValue(o,f,p);return p.readPointer();}
function set(o,name,type,value){const f=field(a.objectClass(o),name);if(f.isNull())throw Error('FIELD_NOT_FOUND '+name);if(type==='ptr')a.fieldSetObject(o,f,value);else a.fieldSet(o,f,val(type,value));}
function staticValue(c,name){const f=field(c,name);if(f.isNull())throw Error('FIELD_NOT_FOUND '+name);const p=Memory.alloc(64);a.staticGet(f,p);return p;}
function setStatic(c,name,type,value){const f=field(c,name);if(f.isNull()||!(a.fieldFlags(f)&16))throw Error('STATIC_FIELD_REQUIRED');const address=a.staticData(c).add(a.fieldOffset(f));if(type==='ptr')a.writeBarrier(ptr(0),address,value);else if(type==='i32')address.writeS32(value);else throw Error('STATIC_TYPE');}
function schema(ns,name){let c=cls(ns,name);const rows=[];for(let k=c;!k.isNull();k=a.parent(k)){const it=Memory.alloc(8);it.writePointer(ptr(0));for(;;){const f=a.fields(k,it);if(f.isNull())break;rows.push({owner:typeName(k),name:a.fieldName(f).readUtf8String(),type:a.typeName(a.fieldType(f)).readUtf8String(),offset:a.fieldOffset(f),flags:a.fieldFlags(f)});}}return rows;}
function scalar(o){if(o.isNull())return null;const c=a.objectClass(o),t=typeName(c);if(t==='System.String')return text(o);if(!a.isValue(c))return undefined;const p=a.unbox(o);if(a.isEnum(c))return {value:p.readS32(),label:text(invoke(o,'ToString'))};switch(t){case 'System.Boolean':return p.readU8()!==0;case 'System.Int32':return p.readS32();case 'System.UInt32':return p.readU32();case 'System.Int64':return p.readS64().toString();case 'System.UInt64':return p.readU64().toString();case 'System.Single':return p.readFloat();case 'System.Double':return p.readDouble();case 'System.Byte':return p.readU8();case 'System.SByte':return p.readS8();case 'System.Int16':return p.readS16();case 'System.UInt16':return p.readU16();}return undefined;}
function fieldObject(o,name){const f=field(a.objectClass(o),name);if(f.isNull())throw Error('FIELD_NOT_FOUND '+name);return a.fieldObject(f,o);}
function simple(o){const v=scalar(o);if(v!==undefined)return v;const c=a.objectClass(o),t=typeName(c);if(!a.isValue(c))return {type:t};const p=a.unbox(o);if(t==='UnityEngine.Vector2')return {x:p.readFloat(),y:p.add(4).readFloat()};if(t==='UnityEngine.Vector3')return {x:p.readFloat(),y:p.add(4).readFloat(),z:p.add(8).readFloat()};if(t==='MX.Logic.BattleEntities.EntityId')return p.readS32();if(t==='MX.Core.Math.BasisPoint')return {raw:p.readS64().toString(),scale:10000};if(t==='System.IntPtr'||t==='System.UIntPtr')return {native:true};return {type:t};}
function arrayAt(o,i){const n=a.arrayLength(o).toNumber();if(!Number.isInteger(i)||i<0||i>=n)throw Error('INDEX_OUT_OF_RANGE');const c=a.objectClass(o),ec=a.elementClass(c),addr=o.add(32+i*a.elementSize(c));return a.isValue(ec)?a.box(ec,addr):addr.readPointer();}
function fieldsPlain(o,names){const result={};for(const n of names)try{result[n]=simple(fieldObject(o,n))}catch(e){result[n]={unavailable:String(e)}}return result;}
function cardSnapshot(card){if(card.isNull())return null;const row={type:typeName(a.objectClass(card)),...readProps(card,['CharacterId','OwnerEntityId','CastCharacterId','SkillGroupId','SkillLevel','State','HandIndex','CoolTime','RemainCoolTime','CostUsed','SkillRemainCount','IsCopyCard','BaseCostLength','MinBaseCost']),...fieldsPlain(card,['SkillCardUniqueId','SelectedSkillIndex','CopyUseCount','CopyUseMaxCount'])};row.costOptions=[];if(typeof row.BaseCostLength==='number')for(let i=0;i<row.BaseCostLength;i++)row.costOptions.push({index:i,base:scalar(invoke(card,'GetBaseCost',[val('i32',i)])),extra:scalar(invoke(card,'GetExtraCost',[val('i32',i)]))});const owner=invoke(card,'get_OwnerEntity');if(!owner.isNull())row.owner=readProps(owner,['EntityId','Alive','CurrentActionState','CurrentBehavior']);return row;}
function cardsSnapshot(manager,includeUI=true){
 const out={manager:readProps(manager,['CostPerFrame','IsRegenBan','IsAutoUse','LastSkillUseIndex','IsBulletTime']),costFields:fieldsPlain(manager,costFieldNames),hand:[],deck:[],ui:[]};
 out.currentCostField=costFieldNames[2];out.currentCost=out.costFields[out.currentCostField];
 for(const [index,slot] of collection(invoke(manager,'get_Hand')).entries())out.hand.push({index,slotCoolFrame:simple(fieldObject(slot,'SlotCoolFrame')),card:cardSnapshot(ref(slot,'SkillCard'))});
 out.deck=collection(invoke(manager,'get_Deck')).map(cardSnapshot);
 if(includeUI)for(const u of findAll(cls('','UISkillCard'))){const go=invoke(u,'get_gameObject');if(!bool(invoke(go,'get_activeInHierarchy')))continue;const card=ref(u,uiCardField);if(card.isNull())continue;const row={id:num(invoke(go,'GetInstanceID')),path:goPath(go),cardId:simple(fieldObject(card,'SkillCardUniqueId')),state:simple(invoke(u,'get_CurState')),dimmed:bool(invoke(u,'IsDimed',[card])),...fieldsPlain(u,['isWaiting','<isTweenPlaying>k__BackingField','Selected','isPressStarted'])};try{row.point=point(go)}catch(error){row.pointError=String(error)}const pending=ref(u,'snapshotQueue');row.pendingSnapshots=scalar(invoke(pending,'get_Count'));for(const n of ['Enable','Disable','Cancel','Parcel']){const x=ref(u,n);row[n]=!x.isNull()&&bool(invoke(x,'get_activeInHierarchy'));}out.ui.push(row);}
 return out;
}
function graph(root,options={}){
 const maxDepth=Math.min(8,options.depth??2),maxNodes=Math.min(2000,options.nodes??200),limit=Math.min(1000,options.items??50),deadline=Date.now()+Math.min(100,options.budgetMs??30);const seen=new Map(),nodes=[],gaps=[];
 function visit(o,depth,path){if(o.isNull())return null;const s=scalar(o);if(s!==undefined)return s;const key=o.toString();if(seen.has(key))return {$ref:seen.get(key)};const c=a.objectClass(o),t=typeName(c);if(t==='System.IntPtr'||t==='System.UIntPtr')return {native:true};if(depth>maxDepth||nodes.length>=maxNodes||Date.now()>deadline){gaps.push(path);return {$type:t,unread:true};}const id='n'+nodes.length;seen.set(key,id);const node={id,type:t,fields:{}};nodes.push(node);
  if(/(?:Delegate|EventHandler|System\.Action|System\.Func)/.test(t)){node.excluded='delegate';return {$ref:id};}
  if(t.endsWith('[]')){const n=a.arrayLength(o).toNumber(),ec=a.elementClass(c),es=a.elementSize(c);node.length=n;node.items=[];for(let i=0;i<Math.min(n,limit);i++){const addr=o.add(32+i*es);node.items.push(visit(a.isValue(ec)?a.box(ec,addr):addr.readPointer(),depth+1,path+'['+i+']'));}if(n>limit)gaps.push(path+'['+limit+':]');return {$ref:id};}
  for(let k=c;!k.isNull();k=a.parent(k)){const it=Memory.alloc(8);it.writePointer(ptr(0));for(;;){const f=a.fields(k,it);if(f.isNull())break;if(a.fieldFlags(f)&16)continue;const name=a.fieldName(f).readUtf8String();if(/secret|password|token|credential|ticket/i.test(name)){node.fields[name]={excluded:'credential'};continue;}try{node.fields[name]=visit(a.fieldObject(f,o),depth+1,path+'.'+name);}catch(e){node.fields[name]={error:String(e)};gaps.push(path+'.'+name);}}}
  return {$ref:id};
 }
 const result=visit(root,0,'root');return {root:result,nodes,coverage:{complete:gaps.length===0,gaps}};
}
function battleRoot(){const all=findAll(cls('MX.Visual.Battles','BattleSceneHandler'));for(const scene of all){const go=invoke(scene,'get_gameObject');if(!bool(invoke(go,'get_activeInHierarchy')))continue;const logic=ref(scene,'logicComponent');if(logic.isNull())continue;const battle=invoke(logic,'get_Battle');if(!battle.isNull())return {scene,battle};}return null;}
function readProps(o,names){const out={};for(const n of names){try{out[n]=simple(invoke(o,'get_'+n));}catch(e){out[n]={unavailable:String(e)}}}return out;}
function captureWorld(battle,result){
 result.boss=readProps(battle,['CurrentBattlePlayerDamage','RaidBossHPRate','RaidBossAIPhase','TotalGroggyPoint','GroggyProgressValue','MaxGroggyPoint','GroggyCount']);
 result.objects={};
 for(const group of ['BattleItems','GroundEffectAreas','GroundProjectiles','Auras','Spawners','GroundObstacles','RuntimeObstacles','BarrierObstacles']){
  try{const all=collection(invoke(battle,'get_'+group));result.objects[group]={count:all.length,truncated:all.length>500,items:all.slice(0,500).map(e=>({type:typeName(a.objectClass(e)),...readProps(e,['EntityId','Name','Active','Alive','GroupTag','HitPoint','MaxHitPoint','Position2D','PositionVisual'])}))};}
  catch(e){result.objects[group]={unavailable:String(e)}}
 }
}
function battleState(){const r=battleRoot();if(!r)return {active:false};const result={active:true,battleId:ensureBattle(r.battle),scene:readProps(r.scene,['LogicFrame','FramePerSecond','PauseUpdate','BattleState','IsBulletTime','SelectedSkillIndex']),battle:readProps(r.battle,['CurrentFrame','RemainGameTimeFrame','StageId','GroundId','BattleType','PlayerHasSurvivor','IsPlayerWin']),coverage:{complete:false}};const setting=invoke(r.battle,'get_Setting');result.initial=readProps(setting,['RandomSeed','BattleDurationInFrame','StageId','EnvironmentType']);const group=invoke(r.battle,'get_PlayerGroup');if(!group.isNull()){const manager=invoke(group,'get_PlayerSkillCardManager');result.cards=cardsSnapshot(manager);}result.entities=collection(invoke(r.battle,'get_AllActiveCharacters')).map(e=>({type:typeName(a.objectClass(e)),...readProps(e,['EntityId','Name','Alive','GroupTag','HitPoint','MaxHitPoint','Position2D','PositionVisual','Direction','CurrentBehavior','CurrentActionState','Level','Grade'])}));captureWorld(r.battle,result);try{result.summary=readProps(invoke(ref(r.scene,'logicComponent'),'get_Summary'),['EndType','EndFrame','Winner']);}catch(error){result.summary={unavailable:String(error)};}return result;}
const core={event:cls('UnityEngine.EventSystems','EventSystem'),resources:cls('UnityEngine','Resources'),gameObject:cls('UnityEngine','GameObject'),selectable:cls('UnityEngine.UI','Selectable'),application:cls('UnityEngine','Application'),time:cls('UnityEngine','Time'),screen:cls('UnityEngine','Screen')};
const windowHooks=[];let windowWidth=640,windowHeight=360,windowOverrides=0;
const resolveEngineCall=api('resolve_icall','pointer',['pointer']);
const resolutionCall=resolveEngineCall(Memory.allocUtf8String('UnityEngine.Screen::SetResolution'));
const fullScreenModeCall=resolveEngineCall(Memory.allocUtf8String('UnityEngine.Screen::set_fullScreenMode'));
if(globalThis.baClientVersion==='1.96.485453'){
 const it=Memory.alloc(8),seen=new Set();it.writePointer(ptr(0));
 for(;;){const m=a.classMethods(core.screen,it);if(m.isNull())break;
  const name=a.methodName(m).readUtf8String(),n=a.paramCount(m);
  if(!name.startsWith('SetResolution')||n<3||a.typeName(a.param(m,0)).readUtf8String()!=='System.Int32'||a.typeName(a.param(m,1)).readUtf8String()!=='System.Int32')continue;
  const mode=a.typeName(a.param(m,2)).readUtf8String();if(!['System.Boolean','UnityEngine.FullScreenMode'].includes(mode))continue;
  const address=m.readPointer();if(address.isNull()||seen.has(address.toString()))continue;seen.add(address.toString());
  windowHooks.push(Interceptor.attach(address,{onEnter(args){args[0]=ptr(windowWidth);args[1]=ptr(windowHeight);args[2]=ptr(mode==='System.Boolean'?0:3);windowOverrides++;}}));
 }
 if(!resolutionCall.isNull()&&!seen.has(resolutionCall.toString()))windowHooks.push(Interceptor.attach(resolutionCall,{onEnter(args){args[0]=ptr(windowWidth);args[1]=ptr(windowHeight);args[2]=ptr(3);windowOverrides++;}}));
 // The PC client also resizes through Win32Native without calling Unity SetResolution.
 const resizeClass=cls('Win32Native','ResizeWindow'),controllerClass=cls('Win32Native','ScreenController');
 for(const name of ['SetExactWindowSize','SyncLastSize'])windowHooks.push(Interceptor.attach(method(resizeClass,name,2).readPointer(),{
  onEnter(args){args[1]=ptr(windowWidth);args[2]=ptr(windowHeight);windowOverrides++;}
 }));
 windowHooks.push(Interceptor.attach(method(controllerClass,'SetOptions',2).readPointer(),{
  onEnter(args){args[1]=ptr(1);args[2]=ptr(1);}
 }));
}
core.ngui=cls('','UICamera');
let ticks=0,queue=[],closing=false;
const inputTrace=[];
const battleEvents=[];let eventSequence=0,observedBattle=null,observedHandle=null,battleSerial=0,battleId=null;const attachmentId=Process.id+":"+Date.now();
function logBattleEvent(kind,battle,data){const sim=simulationBattle(battle);if(sim){sim.eventCount++;if(kind==='skill_used'){sim.events.push({kind,logicFrame:num(invoke(battle,'get_CurrentFrame')),data});if(sim.events.length>1000)sim.events.shift();}return;}const id=ensureBattle(battle);const row={sequence:++eventSequence,battleId:id,kind,unityFrame:nowFrame(),logicFrame:num(invoke(battle,'get_CurrentFrame')),data};battleEvents.push(row);if(battleEvents.length>10000)battleEvents.shift();send({type:'battle-event',event:row});}
const battleHooks=[];
const battleClass=cls('MX.Logic.Battles','Battle');
function ensureBattle(battle){if(!observedBattle||!observedBattle.equals(battle)){if(observedHandle)a.gcFree(observedHandle);observedBattle=battle;observedHandle=a.gcHandle(battle,0);battleId=attachmentId+':'+(++battleSerial);logBattleEvent('observed_battle',battle,readProps(invoke(battle,'get_Setting'),['RandomSeed','StageId','BattleDurationInFrame']));}return battleId;}
battleHooks.push(Interceptor.attach(method(battleClass,'Update',0).readPointer(),{onEnter(args){if(!simulationBattle(args[0]))ensureBattle(args[0]);}}));
for(const [name,kind,props] of [['OnPlayerSkillCardUsed','skill_used',['CharacterId','Cost','GroupId','Level','GroupTag']],['OnPlayerSkillCardCostAdded','cost_added',[]],['OnSkillCardRedrawed','card_redrawn',[]]]){
 battleHooks.push(Interceptor.attach(method(battleClass,name,1).readPointer(),{onEnter(args){try{let data=props.length?readProps(args[1],props):graph(args[1],{depth:1,nodes:12,items:8,budgetMs:5});if(kind==='card_redrawn')data=cardSnapshot(invoke(args[1],'get_SkillCard'));logBattleEvent(kind,args[0],data);}catch(e){send({type:'capture-error',kind,error:String(e)})}}}));
}
const playerGroupClass=cls('MX.Logic.Battles','PlayerGroup');
const cardManagerClass=a.classFromType(a.methodReturnType(method(playerGroupClass,'get_PlayerSkillCardManager',0)));
battleHooks.push(Interceptor.attach(method(cardManagerClass,'OnSkillCardEvent',1).readPointer(),{onEnter(args){try{const card=invoke(args[1],'get_SkillCard');logBattleEvent('card_state',invoke(args[0],'get_Battle'),{...readProps(args[1],['Index','State','GroupTag']),card:cardSnapshot(card)});}catch(e){send({type:'capture-error',kind:'card_state',error:String(e)})}}}));
battleHooks.push(Interceptor.attach(method(cls('','UISkillCard'),'set_CurState',1).readPointer(),{onEnter(args){this.ui=args[0]},onLeave(){try{const manager=ref(this.ui,'<skillCardManager>k__BackingField');if(manager.isNull())return;const card=ref(this.ui,uiCardField);logBattleEvent('card_ui_state',invoke(manager,'get_Battle'),{state:simple(invoke(this.ui,'get_CurState')),card:card.isNull()?null:readProps(card,['CharacterId','OwnerEntityId','HandIndex']),...fieldsPlain(this.ui,['isWaiting','<isTweenPlaying>k__BackingField'])});}catch(e){send({type:'capture-error',kind:'card_ui_state',error:String(e)})}}}));
const pressHook=Interceptor.attach(method(cls('','MXButton'),'OnPress',1).readPointer(),{onEnter(args){inputTrace.push({pressed:args[1].toInt32(),time:Date.now()});if(inputTrace.length>20)inputTrace.shift();}});
let backgroundBefore=null;
const hook=Interceptor.attach(method(core.event,'Update',0).readPointer(),{onLeave(){ticks++;const jobs=queue.splice(0,1);for(const job of jobs){if(job.cancelled)continue;try{job.resolve(job.fn());}catch(e){job.reject(e);}}}});
function main(fn){if(closing)return Promise.reject(Error('BRIDGE_CLOSING'));return new Promise((resolve,reject)=>{const job={fn,resolve:v=>{clearTimeout(timer);resolve(v)},reject:e=>{clearTimeout(timer);reject(e)},cancelled:false};const timer=setTimeout(()=>{job.cancelled=true;reject(Error('MAIN_THREAD_TIMEOUT'));},8000);queue.push(job);});}
function findAll(c){return list(call(core.resources,'FindObjectsOfTypeAll',null,[a.typeObject(a.classType(c))]));}
function goPath(go){const parts=[];let transform=invoke(go,'get_transform');for(let i=0;!transform.isNull()&&i<45;i++){parts.push(text(invoke(transform,'get_name')));transform=invoke(transform,'get_parent');}return parts.reverse().join('/');}
function state(){
 const optional=(c,name)=>{try{return scalar(call(c,'get_'+name));}catch{return {unavailable:true};}};
 return {pid:Process.id,unityFrames:num(call(core.time,'get_frameCount')),updates:ticks,
  runInBackground:bool(call(core.application,'get_runInBackground')),
  screen:{width:num(call(core.screen,'get_width')),height:num(call(core.screen,'get_height')),fullScreen:optional(core.screen,'fullScreen')},
  rendering:{targetFrameRate:optional(core.application,'targetFrameRate'),vSyncCount:optional(cls('UnityEngine','QualitySettings'),'vSyncCount'),
   ...Object.fromEntries(['timeScale','deltaTime','unscaledDeltaTime','fixedDeltaTime'].map(name=>[name,optional(core.time,name)]))},
  eventSystem:!call(core.event,'get_current').isNull()};
}
function point(go){const handler=call(core.ngui,'FindCameraForLayer',null,[val('i32',num(invoke(go,'get_layer')))]);if(handler.isNull())throw Error('NO_UI_CAMERA');const camera=invoke(handler,'get_cachedCamera');let world=a.unbox(invoke(invoke(go,'get_transform'),'get_position'));const collider=invoke(go,'GetComponent',[a.typeObject(a.classType(cls('UnityEngine','Collider')))]);if(!collider.isNull())world=a.unbox(invoke(collider,'get_bounds'));const projected=a.unbox(invoke(camera,'WorldToScreenPoint',[world]));return {x:projected.readFloat(),y:num(call(core.screen,'get_height'))-projected.add(4).readFloat(),z:projected.add(8).readFloat()};}
let virtualMouse=null;
function assertUIInput(){const lock=a.fieldObject(field(cls('','UIManager'),'CanInputLayer'),ptr(0));if(!lock.isNull()&&!bool(invoke(lock,'get_CanInput')))throw Error('UI_INPUT_BLOCKED');}
async function releaseInput(){await main(()=>{if(virtualMouse)virtualMouse.upFrame=nowFrame()+1});await main(()=>{});await main(()=>{virtualMouse=null;const manager=findAll(cls('','UIManager'))[0];if(manager)invoke(manager,'ForceReleaseCurrentPress');});return {released:true};}

const inputHooks=[];
const inputClass=cls('UnityEngine','Input');
a.resolveIcall=api('resolve_icall','pointer',['pointer']);
function inputIcall(name){const p=a.resolveIcall(Memory.allocUtf8String('UnityEngine.Input::'+name));if(p.isNull())throw Error('INPUT_ICALL_NOT_FOUND '+name);return p;}
function nowFrame(){return num(call(core.time,'get_frameCount'));}
for(const [name,index,mode] of [['GetMouseButton',0,'held'],['GetMouseButtonDown',0,'down'],['GetMouseButtonUp',0,'up'],['GetKeyInt',323,'held'],['GetKeyDownInt',323,'down'],['GetKeyUpInt',323,'up']]){
 inputHooks.push(Interceptor.attach(inputIcall(name),{onEnter(args){this.matches=args[0].toInt32()===index},onLeave(result){if(!virtualMouse)return;if(!this.matches){result.replace(0);return;}const f=nowFrame(),m=virtualMouse;const value=mode==='down'?f===m.downFrame:mode==='up'?f===m.upFrame:f>=m.downFrame&&f<m.upFrame;result.replace(value?1:0);}}));
}
inputHooks.push(Interceptor.attach(inputIcall('get_mousePosition_Injected'),{onEnter(args){this.out=args[0]},onLeave(){if(!virtualMouse)return;const m=virtualMouse;this.out.writeFloat(m.x);this.out.add(4).writeFloat(num(call(core.screen,'get_height'))-m.y);this.out.add(8).writeFloat(0);}}));
inputHooks.push(Interceptor.attach(method(core.ngui,'Update',0).readPointer(),{onEnter(args){if(!virtualMouse)return;this.instance=args[0];this.before=scalar(fieldObject(this.instance,'hasFocus'));set(this.instance,'hasFocus','bool',true)},onLeave(){if(this.instance)set(this.instance,'hasFocus','bool',this.before)}}));
function pointer(kind,x,y){
 if(!Number.isFinite(x)||!Number.isFinite(y)||x<0||y<0||x>=num(call(core.screen,'get_width'))||y>=num(call(core.screen,'get_height')))throw Error('OUTSIDE_VIEWPORT');
 const f=nowFrame();if(kind==='down'){if(virtualMouse&&virtualMouse.downFrame!==Infinity&&virtualMouse.upFrame===Infinity)throw Error('POINTER_ALREADY_HELD');virtualMouse={x,y,downFrame:f+1,upFrame:Infinity};}else if(kind==='up'){if(!virtualMouse||virtualMouse.downFrame===Infinity||virtualMouse.upFrame!==Infinity)throw Error('POINTER_NOT_HELD');virtualMouse.x=x;virtualMouse.y=y;virtualMouse.upFrame=f+1;}else if(kind==='move'){if(!virtualMouse)virtualMouse={x,y,downFrame:Infinity,upFrame:-Infinity};virtualMouse.x=x;virtualMouse.y=y;}else throw Error('UNKNOWN_POINTER_ACTION');
 return {dispatched:true,backend:'UnityEngine.Input',kind,x,y,frame:f,effectiveFrame:f+1};
}
function resolveControl(selector){const candidates=[];for(const kind of ['MXButton','UIButton','UIToggle','UISlider','UIInput'])for(const component of findAll(cls('',kind))){const go=invoke(component,'get_gameObject');if(!bool(invoke(go,'get_activeInHierarchy'))||!bool(invoke(component,'get_enabled')))continue;const id=num(invoke(go,'GetInstanceID')),path=goPath(go);if(selector.id===id||selector.path===path)candidates.push({go,component,id,path});}const unique=[...new Map(candidates.map(c=>[c.id,c])).values()];if(unique.length!==1)throw Error('TARGET_NOT_UNIQUE '+unique.length);return unique[0];}
function clickStart(selector){
 assertUIInput();
 const c=resolveControl(selector),p=point(c.go);
 if(p.x<0||p.y<0||p.x>=num(call(core.screen,'get_width'))||p.y>=num(call(core.screen,'get_height')))throw Error('TARGET_OFFSCREEN');
 const hitTest=call(core.ngui,'Raycast',null,[val('v3',[p.x,num(call(core.screen,'get_height'))-p.y,0])]);
 if(!bool(hitTest))throw Error('TARGET_NOT_HITTABLE');
 const hit=staticValue(core.ngui,'mRayHitObject').readPointer(),hitPath=hit.isNull()?'':goPath(hit);
 if(hitPath!==c.path&&!hitPath.startsWith(c.path+'/')&&!c.path.startsWith(hitPath+'/'))throw Error('TARGET_OCCLUDED '+hitPath);
 return pointer('down',p.x,p.y);
}
function ui(){const rows=[];const counts={};for(const kind of ['MXButton','UIButton','UIToggle','UISlider','UIInput','UIScrollView']){const objects=findAll(cls('',kind));counts[kind]=objects.length;for(const s of objects){try{const go=invoke(s,'get_gameObject');if(!bool(invoke(go,'get_activeInHierarchy')))continue;const row={id:num(invoke(go,'GetInstanceID')),path:goPath(go),type:typeName(a.objectClass(s)),enabled:bool(invoke(s,'get_enabled'))};try{row.point=point(go)}catch(e){row.pointError=String(e)}if(kind==='MXButton'){row.interactable=bool(invoke(s,'get_isColliderEnabled'));const label=ref(s,'label');if(!label.isNull())row.text=text(invoke(label,'get_text'));}rows.push(row);}catch(e){rows.push({error:String(e),kind})}}}return {state:state(),controls:rows,counts,coverage:{ngui:'active known controls',customPointerHandlers:'not yet enumerated',complete:false}};}
function roster(){const out=[];for(const slot of findAll(cls('','UIPopupFormationCharSlot'))){const go=invoke(slot,'get_gameObject');if(!bool(invoke(go,'get_activeInHierarchy')))continue;const card=ref(slot,'CharacterCard'),character=invoke(card,'get_CharacterObject');if(character.isNull())continue;const db=invoke(character,'get_DB');out.push({id:num(invoke(go,'GetInstanceID')),path:goPath(go),point:point(go),selected:bool(invoke(slot,'get_IsSelect')),character:readProps(db,['UniqueId','ServerId','Level','StarGrade','ExSkillLevel','PublicSkillLevel','PassiveSkillLevel','ExtraPassiveSkillLevel']),...readProps(character,['WeaponStarGrade','WeaponLevel','GearTier'])});}return {slots:out,coverage:{complete:false,scope:'active formation inventory slots; virtualized slots require scrolling'}};}
a.stringNew=api('string_new','pointer',['pointer']);
function nativeGraphics(){
 if(globalThis.baClientVersion!=='1.96.485453')throw Error('GRAPHICS_INSPECTION_REQUIRES_485453');
 const resize=staticValue(cls('Win32Native','ResizeWindow'),'s_instance').readPointer();
 if(resize.isNull())throw Error('NATIVE_WINDOW_CONTROLLER_NOT_READY');
 const manager=invoke(ref(resize,'onSizeChanged'),'get_Target');
 if(manager.isNull()||typeName(a.objectClass(manager))!=='.GraphicsManager')throw Error('GRAPHICS_MANAGER_NOT_READY');
 return {resize,manager,controller:ref(resize,'screenController')};
}
function graphicsState(){
 const {manager,controller}=nativeGraphics();
 return {screen:state().screen,controller:readProps(controller,['ScreenMode','RatioType','CurrentAspect','IsFullScreen']),
  device:readProps(manager,['DeviceWidth','DeviceHeight','DeviceAspect','NeedsTopBottomLetterBox']),
  renderScale:scalar(fieldObject(manager,'currentRenderScale')),
  mostNarrowAspect:scalar(call(cls('','ScreenService'),'get_MostNarrowAspectRatio'))};
}
rpc.exports={
 graphics(){return main(graphicsState)},
 syncdisplay(width,height){return main(()=>{
  if(!Number.isInteger(width)||!Number.isInteger(height)||width<640||width>960||height<360||height>540)throw Error('SMALL_WINDOW_DIMENSIONS_REQUIRED');
  const screen=state().screen;
  if(screen.fullScreen||screen.width!==width||screen.height!==height)throw Error('RESTORE_PHYSICAL_WINDOW_BEFORE_SYNC');
  const {manager,controller}=nativeGraphics();
  invoke(controller,'SetOptions',[val('i32',1),val('i32',1)]);
  invoke(manager,'StopChangeWindowCoroutine');
  invoke(manager,'CacheDeviceScreenResolution',[val('i32',width),val('i32',height)]);
  invoke(manager,'SetRenderScale',[val('f32',scalar(fieldObject(manager,'currentRenderScale')))]);
  const changed=ref(manager,'OnScreenResolutionChanged');
  if(!changed.isNull())invoke(changed,'Invoke');
  // Recompute letterboxing using the game's own current aspect constraints.
  invoke(manager,'ChangeMostNarrowAspectRatio',[val('f32',scalar(call(cls('','ScreenService'),'get_MostNarrowAspectRatio')))]);
  return graphicsState();
 })},
 cardlayout(side){return main(()=>{
  if(!['Left','Right'].includes(side))throw Error('CARD_LAYOUT_SIDE_REQUIRED');
  if(battleRoot())throw Error('CARD_LAYOUT_REQUIRES_LOBBY');
  const suffix='/UIPopup_Option_PC/Center/Popup/List/Game_Scroll View/Table_1/BattleBottomLeftHanded/Type_1/'+side;
  const matches=findAll(cls('','UIToggle')).filter(toggle=>{const go=invoke(toggle,'get_gameObject');return bool(invoke(go,'get_activeInHierarchy'))&&goPath(go).endsWith(suffix);});
  if(matches.length!==1)throw Error('OPEN_GAME_OPTIONS_REQUIRED');
  invoke(matches[0],'set_value',[val('bool',true)]);
  return {side,selected:bool(invoke(matches[0],'get_value')),backend:'native options UIToggle'};
 })},
 closewebnotice(){return main(()=>{
  const expected='NXPWebView(Clone)/Overlay/Window/Header/CloseButton';
  const matches=findAll(cls('UnityEngine.UI','Button')).filter(button=>{const go=invoke(button,'get_gameObject');return bool(invoke(go,'get_activeInHierarchy'))&&goPath(go)===expected;});
  if(matches.length!==1)throw Error('ONE_VISIBLE_WEB_NOTICE_CLOSE_BUTTON_REQUIRED');
  if(!bool(invoke(matches[0],'get_interactable')))throw Error('WEB_NOTICE_CLOSE_BUTTON_DISABLED');
  invoke(invoke(matches[0],'get_onClick'),'Invoke');
  return {invoked:true,path:expected,backend:'native Unity Button.onClick'};
 })},
 display(width,height){return main(()=>{
  if(!Number.isInteger(width)||!Number.isInteger(height)||width<640||width>960||height<360||height>540)throw Error('SMALL_WINDOW_DIMENSIONS_REQUIRED');
  windowWidth=width;windowHeight=height;
  let gameWindow;
  if(globalThis.baClientVersion==='1.96.485453'){
   const resize=staticValue(cls('Win32Native','ResizeWindow'),'s_instance').readPointer();
   if(resize.isNull())throw Error('NATIVE_WINDOW_CONTROLLER_NOT_READY');
   const controller=ref(resize,'screenController');
   // Verified native enums: ScreenModeType.Window=1, ScreenRatioType.Ratio169=1.
   invoke(controller,'SetOptions',[val('i32',1),val('i32',1)]);
   invoke(resize,'SetExactWindowSize',[val('i32',width),val('i32',height)]);
   invoke(resize,'SyncLastSize',[val('i32',width),val('i32',height)]);
   gameWindow=readProps(controller,['ScreenMode','RatioType','CurrentAspect','IsFullScreen']);
  }
  const it=Memory.alloc(8);it.writePointer(ptr(0));let chosen=null;
  for(;;){const m=a.classMethods(core.screen,it);if(m.isNull())break;
   if(a.methodName(m).readUtf8String()==='SetResolution'&&a.paramCount(m)===3&&a.typeName(a.param(m,2)).readUtf8String()==='System.Boolean'){chosen=m;break;}}
  if(!chosen)throw Error('WINDOWED_SET_RESOLUTION_SIGNATURE_NOT_FOUND');
  call(core.application,'set_runInBackground',null,[val('bool',true)]);
  const signatures=[];const signatureIt=Memory.alloc(8);signatureIt.writePointer(ptr(0));
  for(;;){const m=a.classMethods(core.screen,signatureIt);if(m.isNull())break;if(a.methodName(m).readUtf8String()==='SetResolution')signatures.push(Array.from({length:a.paramCount(m)},(_,i)=>a.typeName(a.param(m,i)).readUtf8String()).join(','));}
  if(resolutionCall.isNull()||fullScreenModeCall.isNull()||!signatures.includes('System.Int32,System.Int32,UnityEngine.FullScreenMode,System.Int32'))throw Error('NATIVE_RESOLUTION_SIGNATURE_NOT_VERIFIED');
  new NativeFunction(fullScreenModeCall,'void',['int'])(3);
  new NativeFunction(resolutionCall,'void',['int','int','int','int'])(width,height,3,60);
  return {requested:{width,height,fullscreen:false},gameWindow,beforeNextFrame:state()};
 })},
 runtimedata(action,options={}){return main(()=>runtimeData(action,options))},
 roster(){return main(()=>{const out=roster();out.mulligan=[];for(const card of findAll(cls('','UIMulliganCardInfo'))){const go=invoke(card,'get_gameObject');if(!bool(invoke(go,'get_activeInHierarchy')))continue;const c=invoke(card,'get_ChracterObject');if(c.isNull())continue;const label=ref(card,'mulliganIndexLabel');out.mulligan.push({id:num(invoke(go,'GetInstanceID')),path:goPath(go),selected:bool(invoke(card,'get_IsSelected')),index:label.isNull()?null:text(invoke(label,'get_text')),character:readProps(invoke(c,'get_DB'),['UniqueId'])});}out.formationCards=[];for(const card of findAll(cls('','UICharacterCard'))){const go=invoke(card,'get_gameObject');if(!bool(invoke(go,'get_activeInHierarchy')))continue;const path=goPath(go);if(!path.includes('/Bottom/Normal/'))continue;const character=invoke(card,'get_CharacterObject');if(character.isNull())continue;out.formationCards.push({path,character:readProps(invoke(character,'get_DB'),['UniqueId','ServerId','Level','StarGrade'])});}return out;})},
 settext(selector,value){return main(()=>{assertUIInput();if(typeof value!=='string'||value.length>1024)throw Error('INVALID_TEXT');const c=resolveControl(selector);const input=invoke(c.go,'GetComponent',[a.typeObject(a.classType(cls('','UIInput')))]);if(input.isNull())throw Error('NOT_TEXT_INPUT');invoke(input,'set_value',[a.stringNew(Memory.allocUtf8String(value))]);return {value:text(invoke(input,'get_value'))};})},
 info(){return {pid:Process.id,updates:ticks,bridge:'experimental',version:globalThis.baClientVersion??'1.96.480345',sourceSha256:globalThis.baAgentSourceSha256??null,inputTrace,windowGuard:{hooks:windowHooks.length,overrides:windowOverrides,width:windowWidth,height:windowHeight},coverageComplete:false}},
 state(){return main(state)},
 inputstate(){return main(()=>graph(a.fieldObject(field(cls('','UIManager'),'CanInputLayer'),ptr(0)),{depth:5,nodes:150,items:20}))},
 renderstate(){return main(()=>{const manager=findAll(cls('','UIManager'))[0];const last=ref(manager,'<LastOpenUI>k__BackingField');const ani=ref(last,'ChangeUIAni');const clip=invoke(ani,'get_clip');const out={frame:nowFrame(),focus:scalar(call(core.application,'get_isFocused')),last:typeName(a.objectClass(last)),animation:readProps(ani,['isPlaying','enabled','cullingType']),clip:readProps(clip,['name','length'])};const animState=invoke(ani,'get_Item',[invoke(clip,'get_name')]);out.state=readProps(animState,['enabled','normalizedTime','time','speed','length']);return out;})},
 battle(){return main(battleState)},
 events(since=0){return {events:battleEvents.filter(x=>x.sequence>since),nextSequence:eventSequence,earliestSequence:battleEvents[0]?.sequence??null,gap:battleEvents.length>0&&since<battleEvents[0].sequence-1}},
 project(point){return main(()=>{const r=battleRoot();if(!r)throw Error('NO_ACTIVE_BATTLE');const camera=invoke(invoke(r.scene,'get_BattleGroundCamera'),'get_CalcCamera');const v=simple(invoke(camera,'WorldToScreenPoint',[val('v3',[point.x,point.y,point.z])]));return {x:v.x,y:num(call(core.screen,'get_height'))-v.y,z:v.z};})},
 inspect(selector,options={}){return main(()=>{let o;if(selector.ui)o=resolveControl(selector.ui).component;else if(selector.component){if(!['UIManager','UICamera','UIBattle'].includes(selector.component))throw Error('COMPONENT_NOT_ALLOWED');o=findAll(cls('',selector.component))[selector.index||0];if(!o)throw Error('COMPONENT_NOT_FOUND');}else{const r=battleRoot();if(!r)throw Error('NO_ACTIVE_BATTLE');o=selector.root==='scene'?r.scene:r.battle;}for(const name of selector.fields||[]){if(/secret|password|token|credential|ticket/i.test(name))throw Error('FIELD_EXCLUDED');o=fieldObject(o,name);if(o.isNull())return {root:null};}return graph(o,options);})},
 ui(){return main(ui)},
 texts(){return main(()=>findAll(cls('','UILabel')).flatMap(label=>{const go=invoke(label,'get_gameObject');return bool(invoke(go,'get_activeInHierarchy'))?[{path:goPath(go),text:text(invoke(label,'get_text'))}]:[]}))},
 async click(selector){const down=await main(()=>clickStart(selector));const up=await main(()=>pointer('up',down.x,down.y));return {down,up};},
 pointer(kind,x,y){return main(()=>pointer(kind,x,y))},
 schema(ns,name){return schema(ns,name)},
 background(enabled){return main(()=>{if(backgroundBefore===null)backgroundBefore=bool(call(core.application,'get_runInBackground'));call(core.application,'set_runInBackground',null,[val('bool',enabled)]);return state();})},
 async release(){return releaseInput()},
 async shutdown(){await releaseInput();return main(()=>{inputAuditStop();if(backgroundBefore!==null)call(core.application,'set_runInBackground',null,[val('bool',backgroundBefore)]);for(const id of [...simulations.keys()])dropSimulation(id);closing=true;inputHooks.forEach(h=>h.detach());battleHooks.forEach(h=>h.detach());windowHooks.forEach(h=>h.detach());if(observedHandle)a.gcFree(observedHandle);pressHook.detach();hook.detach();return {detached:true};})}
};
