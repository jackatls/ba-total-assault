'use strict';
const path = require('node:path');
const builds = Object.freeze({
  'dabc629e989728a8083ec9eac551e07aa41406d55facd535c071a4dd860ce3b0': '1.96.480345',
  'ec57615a030212c463ed81c3ea29c4bb561fce269ef56920075795e29f16c626': '1.96.485453',
});
function identifyMetadata(actualSha256, target, state) {
  let originalSha256 = actualSha256;
  if (!Object.hasOwn(builds, actualSha256)) {
    if (!state || state.patchedSha256 !== actualSha256 || typeof state.target !== 'string' ||
        path.resolve(state.target) !== path.resolve(target)) throw Error('UNSUPPORTED_CLIENT_METADATA');
    originalSha256 = state.originalSha256;
  }
  if (!Object.hasOwn(builds, originalSha256)) throw Error('UNSUPPORTED_CLIENT_METADATA');
  const version = builds[originalSha256];
  if (state && actualSha256 === state.patchedSha256 && state.clientVersion && state.clientVersion !== version) {
    throw Error('CLIENT_VERSION_STATE_MISMATCH');
  }
  return {version, build: Number(version.split('.').at(-1)), originalSha256};
}
module.exports = {identifyMetadata};
