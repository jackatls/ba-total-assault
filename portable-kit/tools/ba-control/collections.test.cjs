'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
let serial=0;
class Obj {constructor(type,fields={},items){this.type=type;this.fields=fields;this.items=items;this.id=++serial;}isNull(){return false;}toString(){return String(this.id);}}
const nil={isNull:()=>true};
const context=vm.createContext({a:{objectClass:o=>o,arrayLength:o=>({toNumber:()=>o.items.length})},typeName:o=>o.type,
  field:(o,n)=>({isNull:()=>!(n in o.fields)}),scalar:x=>x,fieldObject:(o,n)=>o.fields[n],ref:(o,n)=>o.fields[n],arrayAt:(o,i)=>o.items[i]});
vm.runInContext(fs.readFileSync(require.resolve('./collections.js'),'utf8'),context);
const read=o=>context.collectionEntries(o);
test('dictionary and hash set skip removed entries without losing keys or active slots',()=>{
  const slot=(hashCode,value,key)=>new Obj('Entry',{hashCode,value,key});
  const arr=new Obj('Entry[]',{},[slot(4,'a',7),slot(-1,'removed',8),slot(8,'b',9)]);
  const d=read(new Obj('Dictionary',{_entries:arr,_count:3}));
  assert.equal(JSON.stringify(d.entries),JSON.stringify([{key:7,value:'a'},{key:9,value:'b'}]));
  const s=read(new Obj('HashSet',{_slots:arr,_lastIndex:3}));
  assert.equal(JSON.stringify(s.entries.map(x=>x.value)),JSON.stringify(['a','b']));
});
test('wrapped queue preserves FIFO and sorted dictionary traverses all keyed entries',()=>{
  const q=read(new Obj('Queue',{_array:new Obj('Object[]',{},['c','d','a','b']),_head:2,_size:4}));
  assert.equal(JSON.stringify(q.entries.map(x=>x.value)),JSON.stringify(['a','b','c','d']));
  const node=(key,value,left=nil,right=nil)=>new Obj('Node',{'<Left>k__BackingField':left,'<Right>k__BackingField':right,'<Item>k__BackingField':new Obj('Pair',{key,value})});
  const root=node(2,'b',node(1,'a'),node(3,'c'));
  const d=read(new Obj('SortedDictionary',{_set:new Obj('SortedSet',{root,count:3})}));
  assert.equal(JSON.stringify(d.entries),JSON.stringify([{key:1,value:'a'},{key:2,value:'b'},{key:3,value:'c'}]));
  root.fields['<Left>k__BackingField']=root;
  assert.throws(()=>read(new Obj('SortedSet',{root,count:3})),/INVALID_SORTED_COLLECTION/);
});
