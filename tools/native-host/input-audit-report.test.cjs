'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const {buildReport}=require('./input-audit-report.cjs');
const input=(frame=10,unity=20)=>({card:{CharacterId:'16004',SkillGroupId:'PinaEx01'},clock:{logicFrame:frame,unityFrame:unity}});
const event=(sequence=1,frame=12,unity=22)=>({sequence,battleId:'a',kind:'skill_used',logicFrame:frame,unityFrame:unity,data:{CharacterId:'16004',GroupId:'PinaEx01'}});
const report=(inputs,events,extra={})=>buildReport({battleId:'a',inputs,updates:[],render:[],errors:[],...extra},{events,gap:false});
test('missed native override is an incomplete capture',()=>{
 const r=report([],[event()]);assert.equal(r.observedEventCoveragePassed,false);assert.equal(r.unmatchedAcceptedEvents.length,1);
});
test('one recorded input cannot explain two accepted casts',()=>{
 const r=report([input()],[event(),event(2,30,50)]);assert.equal(r.matches.length,1);assert.equal(r.observedEventCoveragePassed,false);
});
test('input must precede acceptance on both logical and Unity clocks',()=>{
 assert.equal(report([input(10,23)],[event()]).observedEventCoveragePassed,false);
 assert.equal(report([input(13,20)],[event()]).observedEventCoveragePassed,false);
});
test('other battle events are excluded and matched events do not prove equivalence',()=>{
 const r=report([input()],[{...event(),battleId:'b'},event(2)]);
 assert.equal(r.observedEventCoveragePassed,true);assert.equal(r.matches.length,1);
 assert.equal(r.uiEquivalenceVerified,false);assert.equal(r.completeInputCaptureVerified,false);
});
test('superseded inputs and probe errors remain visible',()=>{
 const r=report([input(8,18),input()],[event()],{errors:['read failed']});
 assert.deepEqual(r.unassignedInputIndices,[0]);assert.equal(r.observedEventCoveragePassed,false);
});
