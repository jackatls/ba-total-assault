'use strict';
// Update only version fields; keep existing accounts, keys and resource tables.
const fs = require('node:fs'), path = require('node:path'), crypto = require('node:crypto');
const {identifyMetadata} = require('./client-build.cjs');
const work = path.resolve(__dirname,'../.local');
const read = p => JSON.parse(fs.readFileSync(p,'utf8').replace(/^\uFEFF/,''));
const mode = process.argv[2] || '--plan';
if (!['--plan','--apply'].includes(mode)) throw Error('Use --plan or --apply. Restart the local server after applying.');
const install = read(path.join(work,'install.json'));
const target = path.join(install.gameDirectory,'BlueArchive_Data/il2cpp_data/Metadata/global-metadata.dat');
const statePath = path.join(work,'private/gateway-key-state.json');
const digest = crypto.createHash('sha256').update(fs.readFileSync(target)).digest('hex');
const {version,build} = identifyMetadata(digest,target,fs.existsSync(statePath)?read(statePath):null);
const filename = path.join(work,'server/Config/Config.json');
const config = read(filename);
if (!config.ServerConfiguration) throw Error('Existing server configuration is required.');
const requested = {GameVersion:version,AuthCurrentVersion:build,VersionId:`${build}-local`,OverrideVersionId:`${build}-local`};
const before = Object.fromEntries(Object.keys(requested).map(k=>[k,config.ServerConfiguration[k]]));
const changed = Object.keys(requested).some(k=>requested[k]!==before[k]);
let backup = null;
if (mode==='--apply' && changed) {
  backup=filename+'.before-version-'+Date.now()+'.json';
  fs.copyFileSync(filename,backup,fs.constants.COPYFILE_EXCL);
  Object.assign(config.ServerConfiguration,requested);
  fs.writeFileSync(filename,JSON.stringify(config,null,2));
}
console.log(JSON.stringify({mode,before,requested,changed,backup,restartRequired:mode==='--apply'&&changed}));
