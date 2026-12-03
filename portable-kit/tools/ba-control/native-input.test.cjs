'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const {validateNativeInput}=require('./native-input.js');
const {validate}=require('./timeline.cjs');
const sample=()=>({InputPosition:{x:0,y:0,z:0},GuidePosition:{x:1.5,y:-2,z:3},GuideDirection:{x:0.125,y:0,z:-0.25},AutoTargeting:false,IsAutoUse:false,IsIgnoreCoolTime:false,IsEmpty:false,SelectTargets:null});
test('negative zero has an explicit JSON marker',()=>{
 const value=sample();value.GuideDirection.y=-0;
 const encoded=validateNativeInput(value);assert.equal(encoded.GuideDirection.y,'-0');
 assert.deepEqual(validateNativeInput(JSON.parse(JSON.stringify(encoded))),encoded);
});
test('raw input preserves null, empty, order and repeated targets',()=>{
 const value=sample();assert.equal(validateNativeInput(value).SelectTargets,null);
 value.SelectTargets=[];assert.deepEqual(validateNativeInput(value).SelectTargets,[]);
 value.SelectTargets=[4,3,4].map(id=>({EntityId:id,Name:'target'+id,GroupTag:{value:1,label:'Group01'}}));
 assert.deepEqual(validateNativeInput(value),value);
});
test('raw input rejects missing fields, rounding, invalid flags and cooldown bypass',()=>{
 for(const key of Object.keys(sample())){const value=sample();delete value[key];assert.throws(()=>validateNativeInput(value));}
 for(const x of [NaN,Infinity,1e50,0.1,true,'0']){const value=sample();value.GuideDirection.x=x;assert.throws(()=>validateNativeInput(value));}
 for(const [key,value] of [['IsIgnoreCoolTime',true],['IsAutoUse',1],['AutoTargeting',null]])assert.throws(()=>validateNativeInput({...sample(),[key]:value}));
 assert.throws(()=>validateNativeInput({...sample(),SelectTargets:[{EntityId:1}]}));
});
test('raw input is an explicit isolated plan, never an implicit live UI target',()=>{
 const plan={schemaVersion:1,steps:[{atFrame:1,latestFrame:3,card:{characterId:'1'},nativeInput:sample()}]};
 assert.throws(()=>validate(plan),/RAW_NATIVE_INPUT_NOT_A_UI_PLAN/);
 validate(plan,{allowNativeInput:true});
 plan.steps[0].target={self:true};assert.throws(()=>validate(plan,{allowNativeInput:true}),/EXCLUSIVE/);
});
