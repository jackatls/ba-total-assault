'use strict';
const {test} = require('node:test');
const assert = require('node:assert/strict');
const {identifyMetadata} = require('./client-build.cjs');
const old = 'dabc629e989728a8083ec9eac551e07aa41406d55facd535c071a4dd860ce3b0';
const current = 'ec57615a030212c463ed81c3ea29c4bb561fce269ef56920075795e29f16c626';
const target = 'test-client/global-metadata.dat';
test('Steam update selects the new original even with an old patch receipt', () => {
  const state = {target, patchedSha256:'old-patched', originalSha256:old, clientVersion:'1.96.480345'};
  assert.equal(identifyMetadata(current,target,state).build,485453);
  assert.equal(identifyMetadata(old,target,null).build,480345);
});
test('patched metadata requires the exact receipt, path, original and matching version', () => {
  const state = {target,patchedSha256:'patched',originalSha256:current,clientVersion:'1.96.485453'};
  assert.equal(identifyMetadata('patched',target,state).version,'1.96.485453');
  for (const invalid of [null,{...state,target:'another-client/metadata.dat'},
    {...state,originalSha256:'unknown'},{...state,patchedSha256:'different'},
    {...state,clientVersion:'1.96.480345'}]) {
    assert.throws(()=>identifyMetadata('patched',target,invalid));
  }
  assert.throws(()=>identifyMetadata('constructor',target,null));
});
