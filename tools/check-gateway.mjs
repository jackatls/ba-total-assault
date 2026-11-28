import fs from 'node:fs';
import {gzipSync, crc32} from 'node:zlib';
import {randomBytes} from 'node:crypto';
import assert from 'node:assert/strict';

const base = 'http://127.0.0.1:5000';
const report = {checkedAt:new Date().toISOString(), scope:'Local server protocol checks only; no Unity gameplay or battle simulation', checks:[]};
let session;
async function request(protocol, fields={}) {
  const body = Buffer.from(JSON.stringify({Protocol:protocol, ...(session ? {SessionKey:session} : {}), ...fields}));
  const header = Buffer.alloc(10);
  header.writeUInt32LE(crc32(body),0);
  const length = Buffer.alloc(4); length.writeInt32LE(body.length);
  const encoded = Buffer.concat([length,gzipSync(body)]);
  for(let i=0;i<encoded.length;i++) encoded[i] ^= 0xd9;
  const form = new FormData();
  form.set('mx',new Blob([header,encoded]),'request.bin');
  const response = await fetch(base+'/api/gateway',{method:'POST',body:form,signal:AbortSignal.timeout(60000)});
  assert.equal(response.status,200,protocol+' HTTP');
  const envelope = await response.json();
  if(envelope.protocol !== protocol) throw new Error(protocol+': unexpected response protocol '+envelope.protocol+'; '+String(envelope.error?.message||envelope.reason||''));
  const packet = typeof envelope.packet === 'string' ? JSON.parse(envelope.packet) : envelope.packet;
  assert.ok(packet,protocol+' packet missing');
  return packet;
}
async function check(name,run) {
  try {
    const detail=await run(); report.checks.push({name,passed:true,detail});
    console.log(name+': passed');
  } catch(error) {
    report.checks.push({name,passed:false,error:error.message});
    throw error;
  } finally { fs.writeFileSync('E:/bawork/runtime/gateway-checks.json',JSON.stringify(report,null,2)); }
}
try {
  const selected=await (await fetch(base+'/api/admin/account/selected')).json();
  assert.equal(selected.selectedAccountId,2,'Expected the local RaidLocal account');
  const account=await (await fetch(base+'/api/admin/account/2/detail')).json();
  assert.equal(account.nickname,'RaidLocal');
  await check('Account_CheckNexon',async()=>{
    const packet=await request('Account_CheckNexon',{
      EnterTicket:Buffer.from(account.publisherAccountId+'/local-protocol-test').toString('base64'),
      ClientGeneratedKey:randomBytes(16).toString('base64'),ClientGeneratedIV:randomBytes(16).toString('base64')
    });
    session=packet.SessionKey;
    assert.equal(session?.AccountServerId,2);
    return {localAccountId:session.AccountServerId};
  });
  await check('Account_Auth',async()=>{
    const p=await request('Account_Auth',{Version:0});
    assert.equal(p.CurrentVersion,480345);
    assert.ok(p.AccountDB);
    return {currentVersion:p.CurrentVersion};
  });
  await check('Account_LoginSync',async()=>{
    const p=await request('Account_LoginSync');
    return {responseFields:Object.keys(p).length};
  });
  await check('Character_List',async()=>{
    const p=await request('Character_List');
    assert.ok(p.CharacterDBs?.length>=6);
    return {characters:p.CharacterDBs.map(c=>({id:c.UniqueId,level:c.Level}))};
  });
  await check('Echelon_List',async()=>{
    const p=await request('Echelon_List');
    assert.ok(Array.isArray(p.EchelonDBs));
    return {echelons:p.EchelonDBs.length};
  });
  await check('Raid_Lobby',async()=>{
    const p=await request('Raid_Lobby');
    assert.ok(p.RaidLobbyInfoDB?.SeasonId>0);
    return {seasonId:p.RaidLobbyInfoDB.SeasonId};
  });
  if(process.argv.includes('--practice')) {
    const list=await request('Raid_List');
    assert.equal(list.EnterRaidDBs?.length ?? 0,0,'An existing raid is active; do not replace it');
    let raidId;
    try {
      await check('Raid_CreateBattle practice',async()=>{
        const p=await request('Raid_CreateBattle',{RaidUniqueId:1,Difficulty:0,IsPractice:true,Tags:[]});
        raidId=p.RaidDB?.ServerId;
        assert.ok(raidId>0);
        assert.equal(p.RaidDB.IsPractice,true);
        assert.ok(p.RaidBattleDB?.CurrentBossHP>0);
        return {stageId:1,bossHp:p.RaidBattleDB.CurrentBossHP,practice:true};
      });
      await check('Raid_EnterBattle practice',async()=>{
        const p=await request('Raid_EnterBattle',{RaidServerId:raidId,RaidUniqueId:1,IsPractice:true,EchelonId:0});
        assert.equal(p.RaidDB?.ServerId,raidId);
        assert.ok(p.RaidBattleDB?.CurrentBossHP>0);
        return {serverResponseValid:true,unityBattleEntered:false};
      });
    } finally {
      if(raidId) {
        await request('Raid_GiveUp',{RaidServerId:raidId,IsPractice:true});
        await check('Practice cleanup',async()=>{
          const p=await request('Raid_List');
          assert.equal(p.EnterRaidDBs?.length ?? 0,0);
          return {activeRaids:0};
        });
      }
    }
  }
} catch(error) {console.error(error.message);process.exitCode=1;}
