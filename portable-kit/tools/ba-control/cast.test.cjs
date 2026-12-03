'use strict';
const {test}=require('node:test');const assert=require('node:assert/strict');
const {cast,chooseCard}=require('./cast.cjs');
function fixture(){return {active:true,battleId:'one',scene:{PauseUpdate:false,BattleState:{label:'InBattle'},IsBulletTime:false},initial:{RandomSeed:1},battle:{StageId:'1',CurrentFrame:100},cards:{manager:{IsAutoUse:false},hand:[{index:0,card:{CharacterId:'1',OwnerEntityId:1,SkillGroupId:'Skill',SkillCardUniqueId:4,owner:{Alive:true}}}],ui:[{id:5,cardId:4,Enable:true}]},entities:[{EntityId:1,Alive:true,PositionVisual:{x:1,y:2,z:3}}]};}
for(const [name,change,code] of [
 ['dead owner',b=>b.cards.hand[0].card.owner.Alive=false,'OWNER_DEAD'],
 ['grey card',b=>b.cards.ui[0].dimmed=true,'CARD_UNAVAILABLE'],
 ['animation',b=>b.cards.ui[0]['<isTweenPlaying>k__BackingField']=true,'CARD_ANIMATING'],
 ['queued draw',b=>b.cards.ui[0].pendingSnapshots=1,'CARD_ANIMATING'],
 ['missing UI camera',b=>b.cards.ui[0].pointError='Error: NO_UI_CAMERA','CARD_UI_NOT_READY'],
 ['missing card',b=>b.cards.hand[0].card=null,'CARD_NOT_IN_HAND']]){
 test('does not force '+name,()=>{const b=fixture();change(b);assert.throws(()=>chooseCard(b,{characterId:1}),new RegExp(code));});
}
function fakeIO(accept=true){
 let selected=false,eventCalls=0,releases=0;const calls=[];
 const io=async(method,args)=>{calls.push(method);
  if(method==='battle'){const b=fixture();if(selected){b.scene.IsBulletTime=true;b.cards.ui[0].Selected=true;}return b;}
  if(method==='events'){eventCalls++;return {nextSequence:1,gap:false,events:eventCalls>1&&accept?[{kind:'skill_used',battleId:'one',logicFrame:103,data:{CharacterId:'1',GroupId:'Skill',Cost:3}}]:[]};}
  if(method==='click'){selected=true;return {dispatched:true};}
  if(method==='project')return {x:100,y:100,z:3};
  if(method==='pointer')return {dispatched:true};
  if(method==='release'){releases++;return {};}
  throw Error('UNKNOWN');};
 return {io,calls,get releases(){return releases}};
}
const spec={card:{characterId:1},target:{entityId:1},timeoutMs:100};
test('native acceptance supplies actual frame and cost; pointer delivery alone is insufficient',async()=>{
 const f=fakeIO();const r=await cast(spec,f.io);assert.equal(r.acceptedLogicFrame,103);assert.equal(r.actualCost,3);assert.equal(f.releases,1);
 const g=fakeIO(false);await assert.rejects(cast(spec,g.io),/SKILL_NOT_ACCEPTED/);assert.equal(g.releases,1);
});
test('cleanup errors do not hide the original failed cast',async()=>{
 const f=fakeIO(false);await assert.rejects(cast(spec,async(m,a)=>{if(m==='release')throw Error('DISCONNECTED');return f.io(m,a)}),e=>e.message==='SKILL_NOT_ACCEPTED'&&e.cleanupError==='DISCONNECTED');
});
test('a new battle epoch cannot supply acceptance for the old one',async()=>{
 const f=fakeIO();let reads=0;
 await assert.rejects(cast(spec,async(m,a)=>{const r=await f.io(m,a);if(m==='battle'&&++reads>1)r.battleId='two';return r;}),/BATTLE_CHANGED/);
 assert.equal(f.releases,1);
});
test('a transient missing camera after native acceptance does not erase the accepted event',async()=>{
 const f=fakeIO();let released=false;
 const result=await cast(spec,async(method,args)=>{
  const value=await f.io(method,args);
  if(method==='pointer'&&args[0]==='up')released=true;
  if(method==='battle'&&released)value.cards.ui[0].pointError='Error: NO_UI_CAMERA';
  return value;
 });
 assert.equal(result.accepted,true);
 assert.equal(result.acceptedLogicFrame,103);
 assert.equal(result.after.cards.ui[0].pointError,'Error: NO_UI_CAMERA');
 assert.equal(f.releases,1);
});
