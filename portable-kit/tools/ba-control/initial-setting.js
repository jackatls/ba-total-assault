// Lossless managed INITIAL SETTING export, not a battle snapshot/save state.
// Static repositories and Unity native state are deliberately not implied present.
function exportInitialSetting(root, options={}) {
  const nodes=[],seen=new Map(),types=new Map(),deadline=Date.now()+2500;
  const tableKeys=[],checkedTableKeys=new Set();
  const valueSize=api('class_value_size','int',['pointer','pointer']);
  function identity(c){
    const key=c.toString();if(types.has(key))return types.get(key);
    const name=text(invoke(a.typeObject(a.classType(c)),'get_AssemblyQualifiedName'));
    if(!name)throw Error('INITIAL_EXPORT_TYPE_IDENTITY_MISSING');
    types.set(key,name);return name;
  }
  function visit(o,path='$'){
    if(o.isNull())return null;
    if(Date.now()>deadline||nodes.length>=50000)throw Error('INITIAL_EXPORT_BUDGET_EXCEEDED');
    const c=a.objectClass(o),name=typeName(c),type=identity(c);
    if(options.dataRow&&name.startsWith('FlatData.')&&!checkedTableKeys.has(name)){
      checkedTableKeys.add(name);
      const keyField=field(c,'TableKey');
      if(!keyField.isNull()&&(a.fieldFlags(keyField)&16)){
        const expected=a.fieldObject(keyField,ptr(0));
        if(expected.isNull())throw Error('DATA_TABLE_KEY_NOT_INITIALIZED');
        const length=a.arrayLength(expected).toNumber();if(length>256)throw Error('DATA_TABLE_KEY_SIZE');
        const bytes=new Uint8Array(expected.add(32).readByteArray(length));
        const short=name.slice('FlatData.'.length),candidates=[short.replace(/Excel$/,''),short];
        let found=false;
        for(const seed of [...new Set(candidates)]){
          const generated=call(cls('MX.Data','TableEncryptionService'),'CreateKey',null,[a.stringNew(Memory.allocUtf8String(seed))]);
          if(a.arrayLength(generated).toNumber()!==length)continue;
          const actual=new Uint8Array(generated.add(32).readByteArray(length));
          if(bytes.every((byte,i)=>byte===actual[i])){tableKeys.push({type,seed,liveBytesMatched:true});found=true;break;}
        }
        if(!found)throw Error('DATA_TABLE_KEY_SEED_NOT_RESOLVED '+name);
      }
    }
    if(name==='System.String')return {kind:'string',value:text(o)};
    if(a.isEnum(c)||/^System\.(Boolean|Byte|SByte|Int16|UInt16|Int32|UInt32|Int64|UInt64|Single|Double|Char|Decimal)$/.test(name)){
      const size=valueSize(c,Memory.alloc(4));if(size<1||size>32)throw Error('INITIAL_EXPORT_SCALAR_SIZE');
      return {kind:'value',type,hex:Array.from(new Uint8Array(a.unbox(o).readByteArray(size)),b=>b.toString(16).padStart(2,'0')).join('')};
    }
    if(name==='System.RuntimeType')return {kind:'type',name:text(invoke(o,'get_AssemblyQualifiedName'))};
    if(name==='System.IntPtr'||name==='System.UIntPtr'||name.includes('Delegate'))throw Error('INITIAL_EXPORT_NATIVE_REFERENCE '+name+' at '+path.slice(-500));
    const key=o.toString();if(seen.has(key))return {$ref:seen.get(key)};
    const node={id:nodes.length,type,valueType:!!a.isValue(c)};seen.set(key,node.id);nodes.push(node);
    if(name==='System.Byte[]'&&options.dataRow){
      const length=a.arrayLength(o).toNumber();if(length>16777216)throw Error('DATA_EXPORT_BYTE_LIMIT');
      node.kind='rawArray';node.length=length;
      const bytes=new Uint8Array(o.add(32).readByteArray(length)),chunks=[];
      for(let start=0;start<length;start+=8192)chunks.push(Array.from(bytes.subarray(start,start+8192),b=>b.toString(16).padStart(2,'0')).join(''));
      node.hex=chunks.join('');
    }else if(name.endsWith('[]')){
      const length=a.arrayLength(o).toNumber(),element=a.elementClass(c),size=a.elementSize(c);
      if(length>100000)throw Error('INITIAL_EXPORT_ARRAY_LIMIT');
      node.kind='array';node.items=[];
      for(let i=0;i<length;i++){const address=o.add(32+i*size);node.items.push(visit(a.isValue(element)?a.box(element,address):address.readPointer(),path+'['+i+']'));}
    }else{
      node.kind='object';node.fields=[];
      for(let k=c;!k.isNull();k=a.parent(k)){
        const iterator=Memory.alloc(8);iterator.writePointer(ptr(0));
        for(;;){const f=a.fields(k,iterator);if(f.isNull())break;if(a.fieldFlags(f)&16)continue;
          const fieldName=a.fieldName(f).readUtf8String();
          // The raid's own initial SecretCode is part of BattleSetting. Keep this
          // fixture local; unrelated login/session credentials remain forbidden.
          const raidCode=typeName(k)==='MX.Logic.Data.RaidSetting'&&['<SecretCode>k__BackingField','<IsTicket>k__BackingField'].includes(fieldName);
          if(!raidCode&&/secret|password|token|credential|ticket/i.test(fieldName))throw Error('INITIAL_EXPORT_CREDENTIAL_FIELD '+typeName(k)+'.'+fieldName);
          node.fields.push({owner:identity(k),name:fieldName,value:visit(a.fieldObject(f,o),path+'.'+fieldName)});
        }
      }
    }
    return {$ref:node.id};
  }
  const value=visit(root);
  return {format:options.dataRow?'ba-managed-data-row-v1':'ba-managed-initial-setting-v1',root:value,nodes,...(tableKeys.length?{tableKeys}:{}),
    coverage:{managedSettingComplete:true,staticRepositoriesIncluded:false,nativeWorldIncluded:false},
    sensitiveLocalOnly:true,restoreVerified:false,arbitraryFrameSnapshot:false};
}
