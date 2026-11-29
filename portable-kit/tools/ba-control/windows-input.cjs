'use strict';
const {spawn}=require('node:child_process'),path=require('node:path'),readline=require('node:readline');
function createInput(pid){
 const child=spawn('powershell.exe',['-NoProfile','-ExecutionPolicy','Bypass','-File',path.join(__dirname,'windows-input.ps1'),'-GamePid',String(pid)],{windowsHide:true,stdio:['pipe','pipe','pipe']});
 let sequence=0,stderr='',closed=false;const pending=new Map();
 const rejectAll=e=>{for(const p of pending.values()){clearTimeout(p.timer);p.reject(e);}pending.clear();};
 child.stderr.on('data',b=>stderr=(stderr+b).slice(-3000));child.on('error',rejectAll);child.on('exit',()=>{closed=true;rejectAll(Error('INPUT_HELPER_EXITED '+stderr));});
 readline.createInterface({input:child.stdout}).on('line',line=>{let r;try{r=JSON.parse(line)}catch{return;}const p=pending.get(r.id);if(!p)return;pending.delete(r.id);clearTimeout(p.timer);r.ok?p.resolve(r.result):p.reject(Error(r.error));});
 function call(op,args={}){if(closed)return Promise.reject(Error('INPUT_HELPER_CLOSED'));const id=++sequence;return new Promise((resolve,reject)=>{const timer=setTimeout(()=>{pending.delete(id);reject(Error('INPUT_HELPER_TIMEOUT'));child.stdin.end();},15000);pending.set(id,{resolve,reject,timer});child.stdin.write(JSON.stringify({id,op,...args})+'\n');});}
 return {call,async close(){try{await call('release')}finally{child.stdin.end();}}};
}
module.exports={createInput};
