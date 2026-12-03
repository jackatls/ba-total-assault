// Shared raw input contract. No target inference or gameplay rules.
function validateNativeInput(value){
 const vectors=['InputPosition','GuidePosition','GuideDirection'];
 const flags=['AutoTargeting','IsAutoUse','IsIgnoreCoolTime','IsEmpty'];
 const fields=[...vectors,...flags,'SelectTargets'];
 const keys=(o,wanted)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===wanted.length&&wanted.every(k=>Object.hasOwn(o,k));
 if(!keys(value,fields))throw Error('NATIVE_INPUT_REQUIRES_ALL_EIGHT_FIELDS');
 const result={};
 for(const name of vectors){
  if(!keys(value[name],['x','y','z']))throw Error('NATIVE_INPUT_VECTOR_REQUIRED');
  result[name]={};
  for(const axis of ['x','y','z']){const v=value[name][axis];
   if(v!=='-0'&&(!Number.isFinite(v)||Math.fround(v)!==v))throw Error('NATIVE_INPUT_EXACT_FLOAT32_REQUIRED');
   result[name][axis]=Object.is(v,-0)?'-0':v;
  }
 }
 for(const name of flags){if(typeof value[name]!=='boolean')throw Error('NATIVE_INPUT_BOOLEAN_REQUIRED');result[name]=value[name];}
 if(value.IsIgnoreCoolTime)throw Error('NATIVE_INPUT_COOLDOWN_BYPASS_REJECTED');
 result.SelectTargets=null;
 if(value.SelectTargets!==null){
  if(!Array.isArray(value.SelectTargets)||value.SelectTargets.length>64)throw Error('NATIVE_INPUT_TARGET_LIST');
  result.SelectTargets=value.SelectTargets.map(t=>{
   if(!keys(t,['EntityId','Name','GroupTag'])||!Number.isInteger(t.EntityId)||t.EntityId<-(2**31)||t.EntityId>=2**31||
    typeof t.Name!=='string'||!t.Name||!keys(t.GroupTag,['value','label'])||!Number.isSafeInteger(t.GroupTag.value)||typeof t.GroupTag.label!=='string')throw Error('NATIVE_INPUT_TARGET_IDENTITY');
   return {EntityId:t.EntityId,Name:t.Name,GroupTag:{value:t.GroupTag.value,label:t.GroupTag.label}};
  });
 }
 return result;
}
function readNativeSkillInput(input){
 if(typeName(a.objectClass(input))!=='MX.Logic.Battles.SkillCardInputInfo')throw Error('NATIVE_INPUT_TYPE');
 const row={};
 for(const name of ['InputPosition','GuidePosition','GuideDirection','AutoTargeting','IsAutoUse','IsIgnoreCoolTime','IsEmpty'])
  row[name]=simple(fieldObject(input,'<'+name+'>k__BackingField'));
 for(const name of ['InputPosition','GuidePosition','GuideDirection'])for(const axis of ['x','y','z'])
  if(Object.is(row[name][axis],-0))row[name][axis]='-0';
 const targets=fieldObject(input,'<SelectTargets>k__BackingField');
 row.SelectTargets=targets.isNull()?null:collection(targets).map(target=>readProps(target,['EntityId','Name','GroupTag']));
 return row;
}
function restoreNativeSkillInput(battle,value,keep){
 const expected=validateNativeInput(value);
 const input=keep(a.newObject(cls('MX.Logic.Battles','SkillCardInputInfo')));invoke(input,'.ctor');
 for(const name of ['InputPosition','GuidePosition','GuideDirection'])invoke(input,'set_'+name,[val('v3',['x','y','z'].map(axis=>Number(expected[name][axis])))]);
 for(const name of ['AutoTargeting','IsAutoUse','IsIgnoreCoolTime','IsEmpty'])invoke(input,'set_'+name,[val('bool',expected[name])]);
 let targets=ptr(0);
 if(expected.SelectTargets!==null){
  const entities=collection(invoke(battle,'get_AllActiveCharacters'));
  for(const group of ['PlayerSupporters','EnemySupporters'])entities.push(...collection(invoke(battle,'get_'+group)));
  const resolved=expected.SelectTargets.map(identity=>{
   const matches=entities.filter(entity=>JSON.stringify(readProps(entity,['EntityId','Name','GroupTag']))===JSON.stringify(identity));
   const unique=[...new Map(matches.map(entity=>[entity.toString(),entity])).values()];
   if(unique.length!==1)throw Error('NATIVE_INPUT_TARGET_ABSENT_OR_AMBIGUOUS');return unique[0];
  });
  targets=keep(api('array_new','pointer',['pointer','uint64'])(cls('MX.Logic.BattleEntities','BattleEntity'),resolved.length));
  resolved.forEach((entity,index)=>a.writeBarrier(targets,targets.add(32+index*8),entity));
 }
 invoke(input,'set_SelectTargets',[targets]);
 if(JSON.stringify(readNativeSkillInput(input))!==JSON.stringify(expected))throw Error('NATIVE_INPUT_READBACK_MISMATCH');
 return input;
}
if(typeof module!=='undefined')module.exports={validateNativeInput};
