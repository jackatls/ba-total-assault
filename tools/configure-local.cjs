const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const root = path.resolve(__dirname, '..');
const work = path.join(root, '.local');
const install = JSON.parse(fs.readFileSync(path.join(work, 'install.json'), 'utf8').replace(/^\uFEFF/, ''));
const server = path.join(work, 'server');
const configDir = path.join(server, 'Config');
const sha = file => crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const expected = 'dabc629e989728a8083ec9eac551e07aa41406d55facd535c071a4dd860ce3b0';
const metadata = path.join(install.gameDirectory, 'BlueArchive_Data/il2cpp_data/Metadata/global-metadata.dat');
const metadataHash = sha(metadata);
const patchStateFile = path.join(work, 'private', 'gateway-key-state.json');
const patchState = fs.existsSync(patchStateFile) ? JSON.parse(fs.readFileSync(patchStateFile,'utf8')) : null;
if (metadataHash !== expected && (!patchState || metadataHash !== patchState.patchedSha256 || path.resolve(patchState.target) !== path.resolve(metadata))) throw Error('Unsupported or modified client metadata. This kit requires the verified 480345 build; restore your original client before preparing a new install.');
fs.mkdirSync(configDir, {recursive:true});
fs.mkdirSync(path.join(work,'private'), {recursive:true});
const publicFile = path.join(configDir,'GatewayPublicKey.pem');
const privateFile = path.join(configDir,'GatewayPrivateKey.pem');
const marker = path.join(work,'private','gateway-key-generated.json');
if (!fs.existsSync(marker)) {
  if (patchState) throw Error('Patched client state exists but local key marker is missing; preserve the existing key pair or restore first.');
  const keys = crypto.generateKeyPairSync('rsa',{modulusLength:4096,publicKeyEncoding:{type:'spki',format:'pem'},privateKeyEncoding:{type:'pkcs8',format:'pem'}});
  fs.writeFileSync(privateFile, keys.privateKey);
  fs.writeFileSync(publicFile, keys.publicKey);
  fs.writeFileSync(marker,JSON.stringify({publicKeySha256:sha(publicFile)},null,2));
} else {
  const recorded = JSON.parse(fs.readFileSync(marker,'utf8'));
  if (recorded.publicKeySha256 !== sha(publicFile)) throw Error('Gateway public key changed. Do not republish over an initialized server directory.');
  const actualPublic = crypto.createPublicKey(fs.readFileSync(privateFile)).export({type:'spki',format:'pem'});
  if (actualPublic.trim() !== fs.readFileSync(publicFile,'utf8').trim()) throw Error('Gateway key pair mismatch.');
}
const resources = ['Preload/TableBundles/ExcelDB.db','Preload/TableBundles/Excel.zip','GameData/TableBundles/HexaMap.zip','GameData/TableBundles/TableBoardMapData.zip'];
const sourceResources = path.join(install.gameDirectory,'BlueArchive_Data/StreamingAssets/PUB/Resource');
const custom = path.join(server,'Resources/Custom');
fs.mkdirSync(custom,{recursive:true});
for (const relative of resources) {
  const file=path.join(sourceResources,relative);
  if (!fs.existsSync(file) || fs.statSync(file).size<512) throw Error('Missing or incomplete game resource: '+relative);
  fs.copyFileSync(file,path.join(custom,path.basename(relative)));
}
const configFile=path.join(configDir,'Config.json');
const previous=fs.existsSync(configFile)?JSON.parse(fs.readFileSync(configFile,'utf8').replace(/^\uFEFF/,'')):{};
const config={...previous,ServerConfiguration:{...previous.ServerConfiguration,
 GameVersion:'1.96.480345',AuthCurrentVersion:480345,ClientInstallDirectory:install.gameDirectory,
 HostAddress:'127.0.0.1',HostPort:String(install.apiPort||5000),GatewayPort:String(install.gatewayPort||5100),EnableGateway:true,
 AutoPatchClientMetadata:false,AutoPatchClientSteamOffline:false,AutoPatchClientGamescaleIas:false,AutoPatchClientInfaceConfig:false,
 AutoManageGrap64:false,AutoPatchClientBanners:false,AutoPatchClientStoreUrl:false,
 AutoCheckVersion:false,AutoUpdateVersion:false,AutoUpdateResources:false,UseCustomExcel:true,
 OverrideVersionId:'480345-local',OverrideCdnBaseUrl:`http://127.0.0.1:${install.apiPort||5000}/local-resources`,
 WorldRaidCoordinatorUrl:'',RegionDisplayText:'',SQLProvider:'SQLite3',SQLConnectionString:'Data Source=shittim.sqlite3',
 BypassAuthentication:false,UseEncryption:false,ExcelDbSqlCipherKey:'',
 PacketLogging:{RequestPacket:true,ResponsePacket:false,WireDump:false}
}};
fs.writeFileSync(configFile,JSON.stringify(config,null,2));
const api=`http://127.0.0.1:${install.apiPort||5000}/api/`,gateway=`http://127.0.0.1:${install.gatewayPort||5100}/api/`;
const groups=[{Name:'review',ApiUrl:api,GatewayUrl:gateway,DisableWebviewBanner:true,NXSID:'stage-review'},
 {Name:'stage-beta',ApiUrl:api,GatewayUrl:gateway,DisableWebviewBanner:true,NXSID:'stage-beta'},
 {Name:'live',ApiUrl:api,GatewayUrl:gateway,OverrideConnectionGroups:['kr','tw','asia','na','global'].map(Name=>({Name,ApiUrl:api,GatewayUrl:gateway,NXSID:'live-'+Name}))}];
fs.writeFileSync(path.join(configDir,'ServerInfoConfig.json'),JSON.stringify({DefaultConnectionGroup:'live',DefaultConnectionMode:'no',ConnectionGroupsJson:JSON.stringify(groups),Desc:'1.96.480345'},null,2));
fs.writeFileSync(path.join(work,'prepared.json'),JSON.stringify({clientVersion:'1.96.480345',originalMetadataSha256:expected,resources:resources.map(r=>({path:r,sha256:sha(path.join(sourceResources,r))})),publicKeySha256:sha(publicFile)},null,2));
console.log('Prepared version-locked configuration, four resource files and a local RSA key pair. Secret values omitted.');
