'use strict';
function buildReport(audit,events,cancelled=false){
 const accepted=events.events.filter(event=>event.battleId===audit.battleId&&event.kind==='skill_used');
 const consumed=new Set(),matches=[],unmatched=[];
 for(const event of accepted){
  // One native input cannot explain two accepted casts. Prefer the latest
  // preceding call, preserving earlier superseded/cancelled calls as unmatched.
  const candidates=audit.inputs.map((input,index)=>({input,index})).filter(({input,index})=>
   !consumed.has(index)&&String(input.card.CharacterId)===String(event.data.CharacterId)&&
   input.card.SkillGroupId===event.data.GroupId&&input.clock.logicFrame<=event.logicFrame&&
   input.clock.unityFrame<=event.unityFrame);
  const candidate=candidates.at(-1);
  if(candidate){consumed.add(candidate.index);matches.push({inputIndex:candidate.index,eventSequence:event.sequence});}
  else unmatched.push(event);
 }
 const unassignedInputIndices=audit.inputs.map((_,i)=>i).filter(i=>!consumed.has(i));
 return {timingIsDiagnostic:true,cancelled,logicUpdates:audit.updates.length,unitySamples:audit.render.length,
  nativeInputCalls:audit.inputs.length,acceptedSkillEvents:accepted.length,matches,unmatchedAcceptedEvents:unmatched,
  unassignedInputIndices,eventGap:events.gap,errors:audit.errors,limitReached:audit.limitReached,
  observedEventCoveragePassed:!audit.errors.length&&!events.gap&&!unmatched.length,
  completeInputCaptureVerified:false,uiEquivalenceVerified:false,completeWorldEquivalenceVerified:false};
}
module.exports={buildReport};
