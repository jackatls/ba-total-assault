'use strict';
const path=require('node:path');
function dependency(name){return require(require.resolve(name,{paths:[process.env.BA_VISION_MODULES||path.resolve(__dirname,'../../../tools/vision'),__dirname]}));}
const VOCAB='1234567890:.';
function decode(data){
  let text='',previous=-1,confidence=1,chars=0;
  for(let t=0;t<20;t++){
    const row=Array.from(data.subarray(t*13,t*13+13));let best=0;for(let j=1;j<13;j++)if(row[j]>row[best])best=j;
    const probability=1/row.reduce((sum,v)=>sum+Math.exp(v-row[best]),0);
    if(best!==12&&best!==previous){text+=VOCAB[best];confidence=Math.min(confidence,probability);chars++;}previous=best;
  }
  const valid=/^\d{2}:[0-5]\d\.\d{3}$/.test(text);
  return {text,confidence:chars?confidence:0,remainingMs:valid?(Number(text.slice(0,2))*60+Number(text.slice(3,5)))*1000+Number(text.slice(6)):null};
}
function tensorPixels(image,roi){
  const {width,height,data}=image,{x,y,width:w,height:h}=roi;
  if(![x,y,w,h].every(Number.isFinite)||x<0||y<0||w<=0||h<=0||x+w>width||y+h>height)throw Error('INVALID_TIMER_ROI');
  // TimerV10's content is 165x32 grayscale, left aligned in a 320x32 black canvas.
  const output=new Float32Array(32*320);
  for(let dy=0;dy<32;dy++)for(let dx=0;dx<165;dx++){
    const sx=Math.max(x,Math.min(x+w-1,x+(dx+.5)*w/165-.5)),sy=Math.max(y,Math.min(y+h-1,y+(dy+.5)*h/32-.5));
    const x0=Math.floor(sx),y0=Math.floor(sy),x1=Math.min(width-1,x0+1),y1=Math.min(height-1,y0+1),a=sx-x0,b=sy-y0;
    const gray=(px,py)=>{const i=(py*width+px)*4;return .299*data[i]+.587*data[i+1]+.114*data[i+2];};
    output[dy*320+dx]=((1-b)*((1-a)*gray(x0,y0)+a*gray(x1,y0))+b*((1-a)*gray(x0,y1)+a*gray(x1,y1)))/255;
  }
  return output;
}
async function createTimer(model){
  const ort=dependency('onnxruntime-node');
  const session=await ort.InferenceSession.create(model,{executionProviders:['cpu'],intraOpNumThreads:1,interOpNumThreads:1,graphOptimizationLevel:'all'});
  return {async read(image,roi){const began=performance.now(),input=tensorPixels(image,roi),output=await session.run({timer:new ort.Tensor('float32',input,[1,1,32,320])});return {...decode(output.logits.data),elapsedMs:performance.now()-began};},close:()=>session.release()};
}
module.exports={createTimer,decode,tensorPixels,dependency};
