// Read-only inventory of original runtime data. Never exports credentials.
function runtimeData(action,options={}) {
  if(action==='exportAsset'){
    if(!/^RawData\/(Ground|RootMotion|Table\/Battle)\/[A-Za-z0-9_/-]+$/.test(options.path)||options.path.includes('..')||!/^\.(bytes|json|bin)$/.test(options.extension))throw Error('DATA_ASSET_SELECTION');
    const bytes=call(cls('','TableService'),'LoadBytes',null,[a.stringNew(Memory.allocUtf8String(options.path)),a.stringNew(Memory.allocUtf8String(options.extension)),val('bool',false)]);
    if(bytes.isNull())throw Error('DATA_ASSET_NOT_FOUND');
    const graph=exportInitialSetting(bytes,{dataRow:true});
    const root=graph.nodes[graph.root.$ref];
    return {path:options.path,extension:options.extension,length:root.length,hex:root.hex,source:'native TableService.LoadBytes'};
  }
  const manager=cls('MX.Data','DataManager');
  function repositoryReader(name){
    if(!/^MX\.GameData\.Repository\.(SkillLogic|SkillVisual|LogicEffect)DAORepository$/.test(name))throw Error('REPOSITORY_READER_SELECTION');
    const root=a.fieldObject(field(manager,'<Repository>k__BackingField'),ptr(0));
    const group=ref(root,'_memoryPackSqLiteRepository');
    const reader=collectionEntries(ref(group,'_dictionary')).entries.map(e=>e.value).find(o=>typeName(a.objectClass(o))===name);
    if(!reader)throw Error('REPOSITORY_READER_NOT_FOUND');return reader;
  }
  if(action==='exportLogicEffects'){
    // Use the original reader for both the level lookup and its typed cache key.
    const requests=options.requests;
    if(!Array.isArray(requests)||!requests.length||requests.length>12||
       requests.some(e=>typeof e?.group!=='string'||!/^[A-Za-z0-9_]{1,160}$/.test(e.group)||
          !Number.isInteger(e.level)||e.level<1||e.level>100))throw Error('EFFECT_ROW_SELECTION');
    const repository='MX.GameData.Repository.LogicEffectDAORepository';
    const reader=repositoryReader(repository);
    const lookup=typedMethod(a.objectClass(reader),'TryGetLogicEffectData',
      ['System.String','System.Int32','MX.GameData.DAO.Battle.LogicEffectDAO&']);
    const found=new Set(),missingKeys=[];
    for(const e of requests){
      const out=Memory.alloc(Process.pointerSize);out.writePointer(ptr(0));
      const name=a.stringNew(Memory.allocUtf8String(e.group));
      const ok=bool(invokeMethod(lookup,reader,[name,val('i32',e.level),out]));
      if(ok===out.readPointer().isNull())throw Error('EFFECT_LOOKUP_INCONSISTENT');
      if(ok)found.add(e.group+'@'+e.level);else missingKeys.push(e);
    }
    const source=fieldObject(reader,'lruCache');
    const rows=[];
    for(const entry of collectionEntries(ref(source,'cache')).entries){
      const key=text(fieldObject(entry.key,'Item1'))+'@'+scalar(fieldObject(entry.key,'Item2'));
      if(!found.delete(key))continue;
      const effect=fieldObject(entry.value,'Item2');
      rows.push({...exportInitialSetting(effect,{dataRow:true}),selection:{
        repository,field:'lruCache',kind:'lru',capacity:scalar(fieldObject(source,'capacity')),
        key:exportInitialSetting(entry.key,{dataRow:true})}});
    }
    if(found.size)throw Error('EFFECT_LOOKUP_NOT_CACHED '+found.size);
    return {format:'ba-managed-data-field-v1',rows,missingKeys,source:'LogicEffectDAORepository.TryGetLogicEffectData',sensitiveLocalOnly:true};
  }
  if(action==='probeSkillLogic'||action==='exportSkillLogic'){
    if(typeof options.key!=='string'||!/^[A-Za-z0-9_]{1,128}$/.test(options.key))throw Error('SKILL_LOGIC_KEY_SELECTION');
    const reader=repositoryReader('MX.GameData.Repository.SkillLogicDAORepository');
    const lookup=typedMethod(a.objectClass(reader),'TryGetValue',['System.String','MX.GameData.DAO.Battle.SkillLogicDAO&']);
    const key=a.stringNew(Memory.allocUtf8String(options.key)),value=Memory.alloc(Process.pointerSize);
    value.writePointer(ptr(0));
    const found=bool(invokeMethod(lookup,reader,[key,value])),row=value.readPointer();
    if(found!==!row.isNull())throw Error('SKILL_LOGIC_LOOKUP_INCONSISTENT');
    const source='original SkillLogicDAORepository.TryGetValue';
    if(action==='probeSkillLogic')return {key:options.key,found,type:found?typeName(a.objectClass(row)):null,source};
    if(!found)return {format:'ba-managed-data-field-v1',rows:[],missingKeys:[options.key],source};
    const fields={NewSkillActionDAO:'skillActionDataDic',PassiveSkillDAO:'passiveSkillDataDic',
      ManualSkillDAO:'manualSkillDataDic',SelectExSkillActionDAO:'selectExSkillDataDic'};
    let target;
    for(let klass=a.objectClass(row);!klass.isNull()&&!target;klass=a.parent(klass))target=fields[a.className(klass).readUtf8String()];
    if(!target)throw Error('SKILL_LOGIC_UNSUPPORTED_VALUE_TYPE '+typeName(a.objectClass(row)));
    const handles=[a.gcHandle(key,0),a.gcHandle(row,0)];
    try{return {format:'ba-managed-data-field-v1',source,rows:[{...exportInitialSetting(row,{dataRow:true}),selection:{
      repository:'MX.GameData.Repository.SkillLogicDAORepository',field:target,key:exportInitialSetting(key,{dataRow:true})}}],missingKeys:[]};}
    finally{handles.forEach(handle=>a.gcFree(handle));}
  }
  if(action==='exportRepositoryField'||action==='exportRepositoryLRU'){
    if(action==='exportRepositoryLRU')options={...options,field:'lruCache'};
    if(!/^[A-Za-z0-9_]+$/.test(options.field)||/secret|password|token|credential|ticket/i.test(options.field))throw Error('REPOSITORY_FIELD_SELECTION');
    const reader=repositoryReader(options.reader),source=fieldObject(reader,options.field);
    let entries=collectionEntries(action==='exportRepositoryLRU'?ref(source,'cache'):source).entries;
    const sourceRows=entries.length,offset=options.offset??0,limit=options.limit??256;
    let missingKeys;
    if(options.keys!==undefined){
      if(action!=='exportRepositoryField'||options.reader!=='MX.GameData.Repository.SkillLogicDAORepository'||
        !['skillActionDataDic','passiveSkillDataDic','manualSkillDataDic','selectExSkillDataDic'].includes(options.field)||
        !Array.isArray(options.keys)||options.keys.length>256||options.keys.some(key=>typeof key!=='string'||key.length>256))throw Error('REPOSITORY_KEY_SELECTION');
      const wanted=new Set(options.keys),found=new Set();
      entries=entries.filter(entry=>{const key=text(entry.key);if(!wanted.has(key))return false;found.add(key);return true;});
      missingKeys=[...wanted].filter(key=>!found.has(key));
    }
    if(!Number.isSafeInteger(offset)||offset<0||!Number.isSafeInteger(limit)||limit<1||limit>256)throw Error('REPOSITORY_FIELD_PAGE');
    if(options.offset===undefined&&entries.length>256)throw Error('REPOSITORY_FIELD_TOO_LARGE');
    entries=entries.slice(offset,offset+limit);
    return {format:'ba-managed-data-field-v1',rows:entries.map(entry=>({...exportInitialSetting(action==='exportRepositoryLRU'?fieldObject(entry.value,'Item2'):entry.value,{dataRow:true}),
      selection:{repository:options.reader,field:options.field,...(action==='exportRepositoryLRU'?{kind:'lru',capacity:scalar(fieldObject(source,'capacity'))}:{}),key:exportInitialSetting(entry.key,{dataRow:true})}})),sourceRows,offset,exportedRows:entries.length,
      ...(missingKeys?{queriedKeys:options.keys,missingKeys}:{}),minimalityVerified:false};
  }
  const registry=a.fieldObject(field(manager,'dataDic'),ptr(0));
  let services=collectionEntries(registry).entries.map(e=>e.value);
  if(action==='bossExternalBehaviors'){
    if(!Array.isArray(options.keys)||options.keys.length<1||options.keys.length>64||options.keys.some(id=>typeof id!=='string'||!/^\d+$/.test(id)))throw Error('EXTERNAL_BT_SELECTION');
    const wanted=new Set(options.keys);
    const characterData=services.find(object=>typeName(a.objectClass(object))==='MX.Data.CharacterData');
    if(!characterData)throw Error('DATA_SERVICE_NOT_LOADED');
    const groups=collectionEntries(ref(characterData,'characterExternalBTDic')).entries.filter(entry=>wanted.has(String(scalar(entry.key))));
    const properties=['AIPhase','ExternalBTTrigger','TriggerArgument','ExternalBehavior','BehaviorArgument'];
    const found=new Set(),rows=[];
    for(const entry of groups){
      const externalBTId=String(scalar(entry.key));
      found.add(externalBTId);
      for(const row of collection(entry.value)){
        if(rows.length>=4096)throw Error('EXTERNAL_BT_RESULT_TOO_LARGE');
        const klass=a.objectClass(row), receiver=a.unbox(row);
        rows.push({externalBTId,...Object.fromEntries(properties.map(name=>[name,simple(invokeMethod(method(klass,'get_'+name,0),receiver,[]))]))});
      }
    }
    return {rows,missingIds:[...wanted].filter(id=>!found.has(id)),source:'original BossExternalBTExcel getters'};
  }
  if(action==='rows'){
    if(!/^MX\.Data\.[A-Za-z0-9]+Data$/.test(options.service)||!/^[A-Za-z0-9_]+$/.test(options.field)||/secret|password|token|credential|ticket/i.test(options.field))throw Error('DATA_ROW_SELECTION');
    const service=services.find(o=>typeName(a.objectClass(o))===options.service);if(!service)throw Error('DATA_SERVICE_NOT_LOADED');
    const properties=options.properties??[],arrays=options.arrays??[],limit=options.limit??20,offset=options.offset??0;
    if(!Array.isArray(properties)||properties.length>16||properties.some(name=>!/^[A-Za-z0-9_]+$/.test(name)||/secret|password|token|credential|ticket/i.test(name)))throw Error('DATA_ROW_PROPERTIES');
    if(!Array.isArray(arrays)||arrays.length>4||arrays.some(name=>!/^[A-Za-z0-9_]+$/.test(name)||/secret|password|token|credential|ticket/i.test(name)))throw Error('DATA_ROW_ARRAYS');
    if(!Number.isSafeInteger(limit)||limit<1||limit>128||!Number.isSafeInteger(offset)||offset<0)throw Error('DATA_ROW_PAGE');
    if(options.match&&(!/^[A-Za-z0-9_]+$/.test(options.match.property)||/secret|password|token|credential|ticket/i.test(options.match.property)||typeof options.match.contains!=='string'||options.match.contains.length>128))throw Error('DATA_ROW_MATCH');
    if(options.keys&&(!Array.isArray(options.keys)||options.keys.length>256))throw Error('DATA_ROW_KEYS');
    let all;
    if(options.repository){
      if(options.service!=='MX.Data.MultiFloorRaidData'||options.field!=='cache'||options.repository!=='MX.Data.Excel.MultiFloorRaidStageExcelRepository')throw Error('DATA_ROW_REPOSITORY_SELECTION');
      const repository=collectionEntries(ref(service,'repositoryDic')).entries.map(e=>e.value).find(o=>typeName(a.objectClass(o))===options.repository);
      if(!repository)throw Error('DATA_ROW_REPOSITORY_NOT_LOADED');
      all=collection(ref(repository,'cache')).map(value=>{
        const c=a.objectClass(value);return {key:invokeMethod(method(c,'get_Id',0),a.isValue(c)?a.unbox(value):value,[]),value};
      });
    }else all=collectionEntries(fieldObject(service,options.field)).entries;
    const available=new Set();
    if(all.length){for(let c=a.objectClass(all[0].value);!c.isNull();c=a.parent(c)){
      const iterator=Memory.alloc(8);iterator.writePointer(ptr(0));for(;;){const m=a.classMethods(c,iterator);if(m.isNull())break;
        const name=a.methodName(m).readUtf8String();if(name.startsWith('get_')&&a.paramCount(m)===0&&!/secret|password|token|credential|ticket/i.test(name))available.add(name.slice(4));}
    }}
    function get(row,name){const c=a.objectClass(row),m=method(c,'get_'+name,0);if(m.isNull())throw Error('DATA_ROW_PROPERTY_NOT_FOUND '+name);
      return simple(invokeMethod(m,a.isValue(c)?a.unbox(row):row,[]));}
    const wanted=options.keys?new Set(options.keys.map(String)):null;
    const match=row=>{const value=get(row,options.match.property);return String(value?.label??value).toLowerCase().includes(options.match.contains.toLowerCase());};
    const selected=all.filter(entry=>(!wanted||wanted.has(String(simple(entry.key))))&&(!options.match||match(entry.value)));
    return {service:options.service,field:options.field,total:all.length,matched:selected.length,availableProperties:[...available].sort(),
      rows:selected.slice(offset,offset+limit).map(entry=>({key:simple(entry.key),type:typeName(a.objectClass(entry.value)),values:Object.fromEntries(properties.map(name=>[name,get(entry.value,name)])),
        ...(arrays.length?{arrays:Object.fromEntries(arrays.map(name=>{const count=get(entry.value,name+'Length');if(!Number.isSafeInteger(count)||count<0||count>128)throw Error('DATA_ROW_ARRAY_LENGTH');
          const c=a.objectClass(entry.value),m=method(c,name,1);if(m.isNull())throw Error('DATA_ROW_ARRAY_NOT_FOUND');
          return [name,Array.from({length:count},(_,index)=>simple(invokeMethod(m,a.isValue(c)?a.unbox(entry.value):entry.value,[val('i32',index)])))];}))}:{})}))};
  }
  if(action==='exportExcelCache'){
    if(options.service!=='MX.Data.CharacterPotentialData'||!/^MX\.Data\.Excel\.CharacterPotential(?:Stat)?ExcelRepository$/.test(options.repository))throw Error('EXCEL_CACHE_SELECTION');
    const service=services.find(o=>typeName(a.objectClass(o))===options.service);
    if(!service)throw Error('DATA_SERVICE_NOT_LOADED');
    const repository=collectionEntries(ref(service,'repositoryDic')).entries.map(e=>e.value).find(o=>typeName(a.objectClass(o))===options.repository);
    if(!repository)throw Error('EXCEL_REPOSITORY_NOT_FOUND');
    if(options.filters){
      const predicates=Object.entries(options.filters);
      if(!predicates.length||predicates.some(([name,values])=>!['Id','PotentialStatGroupId','PotentialLevel','PotentialStatBonusRateType'].includes(name)||!Array.isArray(values)||values.length>256))throw Error('EXCEL_CACHE_FILTER');
      const source=ref(repository,'cache'),rows=collection(source),get=(row,name)=>simple(invokeMethod(method(a.objectClass(row),'get_'+name,0),a.unbox(row),[]));
      const selected=rows.filter(row=>predicates.every(([name,values])=>{const value=get(row,name),actual=value?.value??value;return values.some(expected=>String(expected)===String(actual));}));
      if(!selected.length)throw Error('EXCEL_CACHE_FILTER_EMPTY');
      const rowClass=a.elementClass(a.objectClass(source)),lookup=arrayAt(ref(repository,'cacheByIndex'),0);
      const elements=ref(ref(lookup,'lastGrouping'),'elements'),tupleClass=a.elementClass(a.objectClass(elements));
      const handles=[],keep=o=>{handles.push(a.gcHandle(o,0));return o;};
      const newArray=api('array_new','pointer',['pointer','uint64']);
      try{
        const cache=keep(newArray(rowClass,selected.length)),indexed=keep(newArray(tupleClass,selected.length));
        const setCache=typedMethod(a.objectClass(cache),'SetValue',['System.Object','System.Int32']);
        const setIndexed=typedMethod(a.objectClass(indexed),'SetValue',['System.Object','System.Int32']);
        selected.forEach((row,index)=>{
          invokeMethod(setCache,cache,[row,val('i32',index)]);
          const tuple=keep(a.newObject(tupleClass));
          invokeMethod(method(tupleClass,'.ctor',2),a.unbox(tuple),[a.unbox(row),val('i32',index)]);
          invokeMethod(setIndexed,indexed,[tuple,val('i32',index)]);
        });
        const propertyNames=options.repository.endsWith('CharacterPotentialExcelRepository')?['Id','PotentialStatGroupId','PotentialStatBonusRateType']:['PotentialStatGroupId','PotentialLevel'];
        return {format:'ba-native-excel-cache-v1',selection:options,sourceRows:rows.length,selectedRows:selected.length,
          selectedProperties:selected.map(row=>Object.fromEntries(propertyNames.map(name=>[name,get(row,name)]))),
          cache:exportInitialSetting(cache,{dataRow:true}),indexedRows:exportInitialSetting(indexed,{dataRow:true}),
          minimalityVerified:false,indexesRebuildRequired:true};
      }finally{handles.forEach(handle=>a.gcFree(handle));}
    }
    return {format:'ba-native-excel-cache-v1',selection:options,
      cache:exportInitialSetting(ref(repository,'cache'),{dataRow:true}),
      index:exportInitialSetting(arrayAt(ref(repository,'cacheByIndex'),0),{dataRow:true}),
      minimalityVerified:false};
  }
  if(action==='skillGroups'){
    if(!Array.isArray(options.groups)||options.groups.length>32)throw Error('SKILL_GROUP_SELECTION');
    const wanted=new Set(options.groups.map(String)),names=new Set();let rows=0;
    const service=services.find(o=>typeName(a.objectClass(o))==='MX.Data.CharacterData');
    for(const entry of collectionEntries(ref(service,'characterSkillDic')).entries){
      if(!wanted.has(String(simple(fieldObject(entry.key,'Item1')))))continue;
      rows++;
      const klass=a.objectClass(entry.value),iterator=Memory.alloc(8);iterator.writePointer(ptr(0));
      const get=(name,args=[])=>invokeMethod(method(klass,name,args.length),a.unbox(entry.value),args);
      for(;;){const m=a.classMethods(klass,iterator);if(m.isNull())break;
        const name=a.methodName(m).readUtf8String();
        if(!name.endsWith('SkillGroupId')||a.paramCount(m)!==1)continue;
        const count=scalar(get('get_'+name+'Length'));
        if(!Number.isSafeInteger(count)||count<0||count>100)throw Error('SKILL_LIST_LENGTH');
        for(let i=0;i<count;i++){const value=text(get(name,[val('i32',i)]));if(value)names.add(value);}
      }
    }
    return {characterSkillRows:rows,groups:[...names].sort(),source:'original CharacterSkillListExcel getters',completeDynamicSkillClosure:false};
  }
  if(['exportRow','exportField','exportValue','exportScalars'].includes(action)){
    if(!/^MX\.Data\.[A-Za-z0-9]+Data$/.test(options.service)||(action!=='exportScalars'&&(!/^(?:[A-Za-z0-9_]+|<[A-Za-z0-9_]+>k__BackingField)$/.test(options.field)||/secret|password|token|credential|ticket|key/i.test(options.field))))throw Error('DATA_EXPORT_SELECTION');
    const service=services.find(o=>typeName(a.objectClass(o))===options.service);
    if(!service)throw Error('DATA_SERVICE_NOT_LOADED');
    if(action==='exportScalars'){
      const rows=[];
      for(let c=a.objectClass(service);!c.isNull();c=a.parent(c)){
        const iterator=Memory.alloc(8);iterator.writePointer(ptr(0));
        for(;;){const f=a.fields(c,iterator);if(f.isNull())break;if(a.fieldFlags(f)&16)continue;
          const name=a.fieldName(f).readUtf8String();if(/secret|password|token|credential|ticket|key/i.test(name))continue;
          const value=a.fieldObject(f,service);if(value.isNull())continue;
          const klass=a.objectClass(value),type=typeName(klass);
          if(a.isEnum(klass)||/^System\.(Boolean|Byte|SByte|Int16|UInt16|Int32|UInt32|Int64|UInt64|Single|Double|Char|Decimal)$/.test(type))
            rows.push({...exportInitialSetting(value,{dataRow:true}),selection:{kind:'field',service:options.service,field:name}});
        }
      }
      return {format:'ba-managed-data-field-v1',selection:{service:options.service},rows,minimalityVerified:false};
    }
    const dictionary=fieldObject(service,options.field);
    if(action==='exportValue')return {...exportInitialSetting(dictionary,{dataRow:true}),selection:{kind:'field',service:options.service,field:options.field}};
    let entries=collectionEntries(dictionary).entries;
    let missingKeys;
    if(options.keys){
      if(!Array.isArray(options.keys)||options.keys.length>256||options.keys.some(k=>!['string','number'].includes(typeof k)))throw Error('DATA_KEY_SELECTION');
      const wanted=new Set(options.keys.map(String));
      entries=entries.filter(entry=>wanted.has(String(simple(entry.key))));
      const found=new Set(entries.map(entry=>String(simple(entry.key))));
      missingKeys=[...wanted].filter(key=>!found.has(key));
    }
    if(options.where){
      const predicates=Object.entries(options.where);
      if(predicates.some(([name])=>!/^Item[1-7]$/.test(name)))throw Error('DATA_KEY_FILTER');
      entries=entries.filter(entry=>predicates.every(([name,wanted])=>{
        const actual=String(simple(fieldObject(entry.key,name)));
        return (Array.isArray(wanted)?wanted:[wanted]).some(value=>String(value)===actual);
      }));
    }
    if(action==='exportField'){
      if(entries.length>256)throw Error('DATA_FIELD_TOO_LARGE_SELECT_ROWS');
      return {format:'ba-managed-data-field-v1',selection:{service:options.service,field:options.field},
        rows:entries.map(entry=>({...exportInitialSetting(entry.value,{dataRow:true}),selection:{service:options.service,field:options.field,key:exportInitialSetting(entry.key,{dataRow:true})}})),
        ...(missingKeys?{queriedKeys:options.keys,missingKeys}:{}),
        minimalityVerified:false,sensitiveLocalOnly:true};
    }
    const key=options.hashKey===undefined?options.key:scalar(call(cls('MX.Core.Services','XXHashService'),'CalculateHash',null,[a.stringNew(Memory.allocUtf8String(options.hashKey))]));
    const entry=entries.find(e=>e.key&&!e.key.isNull()&&String(simple(e.key))===String(key));
    if(!entry)throw Error('DATA_ROW_NOT_FOUND');
    return {...exportInitialSetting(entry.value,{dataRow:true}),selection:{service:options.service,field:options.field,key:exportInitialSetting(entry.key,{dataRow:true})}};
  }
  if(action==='repositories'){
    if(options.service&&!/^MX\.Data\.[A-Za-z0-9]+Data$/.test(options.service))throw Error('DATA_SERVICE_SELECTION');
    let object=options.service?services.find(o=>typeName(a.objectClass(o))===options.service):options.reader?repositoryReader(options.reader):a.fieldObject(field(manager,'<Repository>k__BackingField'),ptr(0));
    if(!object)throw Error('DATA_SERVICE_NOT_LOADED');
    for(const name of options.path||[]){
      if(!/^[A-Za-z0-9_]+$/.test(name)||/secret|password|token|credential|ticket|key/i.test(name))throw Error('REPOSITORY_FIELD_EXCLUDED');
      object=fieldObject(object,name);if(object.isNull())break;
    }
    services=object.isNull()?[]:options.enumerate?collectionEntries(object).entries.map(e=>e.value):[object];
  }
  else if(action!=='inventory')throw Error('RUNTIME_DATA_ACTION');
  return services.map(object=>{
    const klass=a.objectClass(object),fields=[];
    for(let c=klass;!c.isNull();c=a.parent(c)){
      const iterator=Memory.alloc(8);iterator.writePointer(ptr(0));
      for(;;){
        const f=a.fields(c,iterator);if(f.isNull())break;
        if(a.fieldFlags(f)&16)continue;
        const name=a.fieldName(f).readUtf8String();
        if(/secret|password|token|credential|ticket|key/i.test(name))continue;
        const value=a.fieldObject(f,object),row={name,type:a.typeName(a.fieldType(f)).readUtf8String(),present:!value.isNull()};
        if(!value.isNull()){
          const valueClass=a.objectClass(value),has=n=>!field(valueClass,n).isNull();
          if(typeName(valueClass).endsWith('[]'))row.count=a.arrayLength(value).toNumber();
          else if(has('_size'))row.count=scalar(fieldObject(value,'_size'));
          else if(has('_count'))row.count=scalar(fieldObject(value,'_count'))-(has('_freeCount')?scalar(fieldObject(value,'_freeCount')):0);
        }
        fields.push(row);
      }
    }
    const methods=[];
    if(options.methods){const iterator=Memory.alloc(8);iterator.writePointer(ptr(0));
      for(;;){const m=a.classMethods(klass,iterator);if(m.isNull())break;methods.push({name:a.methodName(m).readUtf8String(),args:a.paramCount(m)});}}
    return {type:typeName(klass),fields,...(options.methods?{methods}:{} )};
  });
}
