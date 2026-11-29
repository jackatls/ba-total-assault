// Managed collection readers. Field access avoids executing lazy enumerators.
function collectionEntries(o) {
  if(o.isNull())return {kind:'null',entries:[]};
  const c=a.objectClass(o),t=typeName(c),has=n=>!field(c,n).isNull();
  const count=n=>{const v=scalar(fieldObject(o,n));if(!Number.isSafeInteger(v)||v<0||v>100000)throw Error('COLLECTION_LIMIT '+t);return v;};
  if(t.endsWith('[]')) {
    const n=a.arrayLength(o).toNumber();if(n>100000)throw Error('COLLECTION_LIMIT '+t);
    return {kind:'array',entries:Array.from({length:n},(_,i)=>({index:i,value:arrayAt(o,i)}))};
  }
  if(has('_dictionary'))return collectionEntries(ref(o,'_dictionary'));
  if(has('_items')) {
    const n=count('_size'),items=ref(o,'_items');
    return {kind:'list',entries:Array.from({length:n},(_,i)=>({index:i,value:arrayAt(items,i)}))};
  }
  if(has('items'))return collectionEntries(ref(o,'items'));
  if(has('_entries')) {
    const arr=ref(o,'_entries'),n=count('_count'),entries=[];
    for(let i=0;i<n;i++){const e=arrayAt(arr,i);if(scalar(fieldObject(e,'hashCode'))>=0)entries.push({key:fieldObject(e,'key'),value:fieldObject(e,'value')});}
    return {kind:'dictionary',entries};
  }
  if(has('_slots')) {
    const arr=ref(o,'_slots'),n=count('_lastIndex'),entries=[];
    for(let i=0;i<n;i++){const e=arrayAt(arr,i);if(scalar(fieldObject(e,'hashCode'))>=0)entries.push({index:entries.length,value:fieldObject(e,'value')});}
    return {kind:'set',entries};
  }
  if(has('_array')&&has('_head')&&has('_size')) {
    const arr=ref(o,'_array'),n=count('_size'),head=count('_head'),capacity=a.arrayLength(arr).toNumber();
    return {kind:'queue',entries:Array.from({length:n},(_,i)=>({index:i,value:arrayAt(arr,(head+i)%capacity)}))};
  }
  if(has('_set')||has('root')) {
    const setObject=has('_set')?ref(o,'_set'):o;
    const root=ref(setObject,'root'),n=scalar(fieldObject(setObject,'count'));
    if(!Number.isSafeInteger(n)||n<0||n>100000)throw Error('COLLECTION_LIMIT '+t);
    const stack=[],seen=new Set(),entries=[];let node=root;
    while(!node.isNull()||stack.length){
      while(!node.isNull()){
        if(seen.has(node.toString())||seen.size>n)throw Error('INVALID_SORTED_COLLECTION');
        seen.add(node.toString());stack.push(node);node=ref(node,'<Left>k__BackingField');
      }
      node=stack.pop();const item=fieldObject(node,'<Item>k__BackingField');
      if(has('_set'))entries.push({key:fieldObject(item,'key'),value:fieldObject(item,'value')});
      else entries.push({index:entries.length,value:item});
      node=ref(node,'<Right>k__BackingField');
    }
    if(entries.length!==n)throw Error('SORTED_COLLECTION_COUNT_MISMATCH');
    return {kind:has('_set')?'sortedDictionary':'sortedSet',entries};
  }
  throw Error('COLLECTION_NOT_MAPPED '+t);
}
function collection(o){return collectionEntries(o).entries.map(e=>e.value);}
