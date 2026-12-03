// Read-only inventory of original runtime data. Never exports credentials.
function runtimeData(action,options={}) {
  if(action==='exportAsset'){
    if(!/^RawData\/(Ground|Table\/Battle)\/[A-Za-z0-9_/-]+$/.test(options.path)||options.path.includes('..')||!/^\.(bytes|json|bin)$/.test(options.extension))throw Error('DATA_ASSET_SELECTION');
    const bytes=call(cls('','TableService'),'LoadBytes',null,[a.stringNew(Memory.allocUtf8String(options.path)),a.stringNew(Memory.allocUtf8String(options.extension)),val('bool',false)]);
    if(bytes.isNull())throw Error('DATA_ASSET_NOT_FOUND');
    const graph=exportInitialSetting(bytes,{dataRow:true});
    const root=graph.nodes[graph.root.$ref];
    return {path:options.path,extension:options.extension,length:root.length,hex:root.hex,source:'native TableService.LoadBytes'};
  }
  const manager=cls('MX.Data','DataManager');
  const registry=a.fieldObject(field(manager,'dataDic'),ptr(0));
  let services=collectionEntries(registry).entries.map(e=>e.value);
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
        minimalityVerified:false,sensitiveLocalOnly:true};
    }
    const key=options.hashKey===undefined?options.key:scalar(call(cls('MX.Core.Services','XXHashService'),'CalculateHash',null,[a.stringNew(Memory.allocUtf8String(options.hashKey))]));
    const entry=entries.find(e=>e.key&&!e.key.isNull()&&String(simple(e.key))===String(key));
    if(!entry)throw Error('DATA_ROW_NOT_FOUND');
    return {...exportInitialSetting(entry.value,{dataRow:true}),selection:{service:options.service,field:options.field,key:exportInitialSetting(entry.key,{dataRow:true})}};
  }
  if(action==='repositories'){
    let object=a.fieldObject(field(manager,'<Repository>k__BackingField'),ptr(0));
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
    return {type:typeName(klass),fields};
  });
}
