// Version-gated reflection view of managed battle effects, including conditional state.
const effectFieldCache=new Map();
function instanceFields(c){
  const key=c.toString();if(effectFieldCache.has(key))return effectFieldCache.get(key);
  const out=[];for(let k=c;!k.isNull();k=a.parent(k)){
    const it=Memory.alloc(8);it.writePointer(ptr(0));
    for(;;){const f=a.fields(k,it);if(f.isNull())break;if(a.fieldFlags(f)&16)continue;
      out.push({pointer:f,name:a.fieldName(f).readUtf8String(),type:a.typeName(a.fieldType(f)).readUtf8String(),owner:typeName(k)});}
  }
  effectFieldCache.set(key,out);return out;
}
function derives(c,ns,name){for(let k=c;!k.isNull();k=a.parent(k))if(typeName(k)===ns+'.'+name)return true;return false;}
function effectGraph(root,options={}) {
  const nodes=[],seen=new Map(),gaps=[],externals=[],until=Date.now()+(options.budgetMs??80);
  const maxNodes=options.nodes??4000,maxDepth=options.depth??24,maxItems=options.items??2000;
  function visit(o,path,depth){
    if(o.isNull())return null;const primitive=scalar(o);if(primitive!==undefined)return primitive;
    const c=a.objectClass(o),t=typeName(c);
    if(['UnityEngine.Vector2','UnityEngine.Vector3','MX.Logic.BattleEntities.EntityId','MX.Core.Math.BasisPoint'].includes(t))return simple(o);
    if(t==='System.IntPtr'||t==='System.UIntPtr'){gaps.push({path,reason:'native-state',type:t});return {$native:true};}
    if(depth>0&&derives(c,'MX.Logic.BattleEntities','Entity'))return {$entity:readProps(o,['EntityId']),type:t};
    if(depth>0&&derives(c,'MX.Logic.Battles','Battle'))return {$battle:true,type:t};
    if(depth>0&&derives(c,'MX.Logic.Battles','CharacterGroup'))return {$group:readProps(o,['GroupTag','GroupId']),type:t};
    // These are versioned game definitions. Runtime effect values are kept separately.
    if(options.expandDefinitions!==true&&(t.startsWith('MX.Data.')||t.startsWith('MX.Logic.Data.')||t.startsWith('MX.GameData.DAO.')||/Excel$/.test(t)||t==='System.RuntimeType')){
      const identity={};for(const f of instanceFields(c)){try{const v=scalar(a.fieldObject(f.pointer,o));if(v!==undefined&&v!==null)identity[f.name]=v;}catch{}}
      const reference={type:t,identity};externals.push({path,...reference});return {$definition:reference};
    }
    const key=o.toString();if(seen.has(key))return {$ref:seen.get(key)};
    if(nodes.length>=maxNodes||depth>maxDepth||Date.now()>until){gaps.push({path,type:t,reason:'budget'});return {$unread:t};}
    const node={id:'n'+nodes.length,type:t,fields:{}};seen.set(key,node.id);nodes.push(node);
    if(derives(c,'System','Delegate')) {
      try{const m=invoke(o,'get_Method');node.method=text(invoke(m,'ToString'));node.target=visit(invoke(o,'get_Target'),path.concat('$target'),depth+1);}
      catch(error){gaps.push({path,type:t,reason:String(error)});}
      return {$ref:node.id};
    }
    let mapped;
    try{mapped=collectionEntries(o);}catch(e){if(!String(e).includes('COLLECTION_NOT_MAPPED')){gaps.push({path,type:t,reason:String(e)});}}
    if(mapped){
      node.collection=mapped.kind;node.count=mapped.entries.length;node.entries=[];
      for(let i=0;i<Math.min(maxItems,mapped.entries.length);i++){
        const row=mapped.entries[i];node.entries.push({...(row.key?{key:visit(row.key,path.concat(i,'key'),depth+1)}:{index:i}),value:visit(row.value,path.concat(i,'value'),depth+1)});
      }
      if(mapped.entries.length>maxItems)gaps.push({path,type:t,reason:'item-limit'});
    }else{
      for(const f of instanceFields(c)){
        const fieldPath=path.concat(f.name);
        if(/secret|password|token|credential|ticket/i.test(f.name)){node.fields[f.name]={excluded:'credential'};continue;}
        try{node.fields[f.name]=visit(a.fieldObject(f.pointer,o),fieldPath,depth+1);}
        catch(error){node.fields[f.name]={unavailable:String(error)};gaps.push({path:fieldPath,type:f.type,reason:String(error)});}
      }
    }
    return {$ref:node.id};
  }
  const value=visit(root,[],0);
  return {root:value,nodes,coverage:{complete:gaps.length===0,scope:'reachable managed fields; game definitions are references',gaps,definitions:externals}};
}
function typedEntityField(entity,typeSuffix){return instanceFields(a.objectClass(entity)).find(f=>f.type.endsWith('.'+typeSuffix)||f.type===typeSuffix);}
function entitySpecialState(e){
  const out={};for(const [name,t] of [['shield','ShieldInfo'],['temporaryHP','TemporaryHpInfo'],['actionLock','ActionLock'],['knockback','KnockbackInfo']]){
    const f=typedEntityField(e,t);if(!f){out[name]={applicable:false};continue;}
    const value=a.fieldObject(f.pointer,e);out[name]=value.isNull()?null:effectGraph(value,{nodes:350,items:200,depth:14,budgetMs:25});
  }return out;
}
function battleEntities(battle){
  const seen=new Set(),entities=[],groups={},gaps=[];
  for(const name of ['AllActiveCharacters','PlayerSupporters','EnemySupporters','BattleItems','GroundEffectAreas','GroundProjectiles','Beams','Auras','NormalAttacks','Spawners','GroundObstacles','RuntimeObstacles','BarrierObstacles']){
    try{const values=collection(invoke(battle,'get_'+name));groups[name]=values.length;
      for(const e of values){if(e.isNull()||seen.has(e.toString()))continue;seen.add(e.toString());entities.push({object:e,group:name});}
    }catch(error){groups[name]={unavailable:String(error)};gaps.push({group:name,error:String(error)});}
  }
  return {entities,groups,gaps};
}
function observeEffects(battle,entityId,options={}) {
  const inventory=battleEntities(battle),out=[],gaps=[...inventory.gaps];
  const totalBudget=options.totalBudgetMs??1500;
  if(!Number.isSafeInteger(totalBudget)||totalBudget<1||totalBudget>5000)throw Error('INVALID_EFFECT_BUDGET');
  if(options.fields!==undefined&&(!Array.isArray(options.fields)||options.fields.length>16||options.fields.some(f=>typeof f!=='string')))throw Error('INVALID_EFFECT_FIELDS');
  const until=Date.now()+totalBudget;
  function capture(value){return effectGraph(value,{nodes:4000,items:2000,depth:32,...options,budgetMs:Math.max(0,Math.min(options.budgetMs??100,until-Date.now()))});}
  const selected=inventory.entities.filter(({object:e})=>entityId===undefined||simple(invoke(e,'get_EntityId'))===entityId);
  if(entityId!==undefined&&selected.length!==1)throw Error('ENTITY_NOT_UNIQUE');
  for(const {object:e,group} of selected){
    const row={...readProps(e,['EntityId','Name','Alive']),type:typeName(a.objectClass(e)),group,containers:{},manifest:[],unselectedFields:[]};
    for(const f of instanceFields(a.objectClass(e))){
      const isEffect=/Processor|Effect|Ability|Status|Shield|TemporaryHp|ActionLock|Passive|CommandInfo|Knockback/.test(f.type+' '+f.name);
      const selectedField=options.fields?options.fields.includes(f.name):options.allFields===true||isEffect;
      if(!selectedField){row.unselectedFields.push({field:f.name,type:f.type});continue;}
      if(/secret|password|token|credential|ticket/i.test(f.name)){row.containers[f.name]={excluded:'credential'};continue;}
      try{const value=a.fieldObject(f.pointer,e);const observed=capture(value);
        row.containers[f.name]=observed;row.manifest.push({field:f.name,type:f.type,owner:f.owner});
        for(const gap of observed.coverage.gaps)gaps.push({entityId:row.EntityId,container:f.name,...gap});
      }catch(error){row.containers[f.name]={unavailable:String(error)};gaps.push({entityId:row.EntityId,container:f.name,error:String(error)});}
    }
    out.push(row);
  }
  const global={};
  for(const f of instanceFields(a.objectClass(battle))){
    if(options.global===false||(options.global!==true&&entityId!==undefined))continue;
    if(!/Processor|delayedLogicEffects|ToRemove|ToAdd|CommandQueue|Blackboard|PseudoRandom|GameTime|ExpirableObjectHolder/.test(f.type+' '+f.name))continue;
    try{global[f.name]=capture(a.fieldObject(f.pointer,battle));
      for(const gap of global[f.name].coverage.gaps)gaps.push({container:'battle.'+f.name,...gap});
    }catch(error){global[f.name]={unavailable:String(error)};gaps.push({container:'battle.'+f.name,error:String(error)});}
  }
  return {frame:num(invoke(battle,'get_CurrentFrame')),entities:out,groups:inventory.groups,global,
    coverage:{complete:false,containerReadComplete:gaps.length===0,gaps,scope:'managed effect containers discovered by type; all registered entity collections',
      pending:['unclassified obfuscated runtime fields','native/visual state equivalence']}};
}
