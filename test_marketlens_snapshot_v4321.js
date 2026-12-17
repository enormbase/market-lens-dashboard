/* Native Node WebCrypto tests, actual stored bytes, isolated mutations only. */
'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm'),{webcrypto,createHash}=require('node:crypto');
const ROOT=__dirname,script=fs.readFileSync(path.join(ROOT,'assets/official_snapshot.js'),'utf8');
const base=Object.fromEntries(fs.readdirSync(path.join(ROOT,'data')).filter(n=>n.endsWith('.json')&&n!=='refresh_status.json').map(n=>[n,fs.readFileSync(path.join(ROOT,'data',n))]));
const sha=b=>createHash('sha256').update(b).digest('hex');
function fixture(mutator,matching=true,manifestMutator,backing){
 const files={...base},status={schema:1,content_binding:'sha256-v1',checked_at_kst:'2026-12-17T12:00:00+09:00',date_kst:'2026-12-17',files:Object.fromEntries(Object.entries(base).map(([n,b])=>[n,{sha256:sha(b),audit_ok:true,storage_verified:true,collector_outcome:'success'}]))};
 if(mutator)mutator(files);if(matching)for(const [n,b] of Object.entries(files))status.files[n].sha256=sha(b);if(manifestMutator)manifestMutator(status);
 files['refresh_status.json']=Buffer.from(JSON.stringify(status));const count={};const context={window:{},crypto:webcrypto,TextDecoder,Uint8Array,setTimeout,clearTimeout, indexedDB:backing?require('./test_marketlens_lkg_mock.js')(backing):undefined,fetch:async u=>{const name=u.split('?')[0].slice(5);count[name]=(count[name]||0)+1;const b=files[name];return b?new Response(b):new Response('',{status:404});}};vm.createContext(context);vm.runInContext(script,context);return {api:context.window.mlOfficialSnapshot,read:async n=>(await context.window.mlOfficialFetch('data/'+n)).json(),count};
}
function change(files,n,mut){const d=JSON.parse(files[n]);mut(d);files[n]=Buffer.from(JSON.stringify(d));}
for(const n of Object.keys(base))test('verified actual bytes '+n,async()=>{const f=fixture();const doc=await f.read(n);assert.equal(JSON.stringify(doc),JSON.stringify(JSON.parse(base[n])));assert(f.api.verified(n));});
test('one manifest and one source read, returned objects isolated',async()=>{const f=fixture();const [a,b]=await Promise.all([f.read('sofr.json'),f.read('sofr.json')]);a.points[0].value=999;assert.notEqual(a.points[0].value,b.points[0].value);assert.equal(f.count['sofr.json'],1);assert.equal(f.count['refresh_status.json'],1);});
for(const name of ['sofr.json','effr.json','fed_target.json','curve_kr.json','ecb_decision.json','pboc_7day.json'])test('changed bytes cannot use green manifest: '+name,async()=>{const f=fixture(files=>files[name]=Buffer.concat([files[name],Buffer.from(' ')]),false);await assert.rejects(f.read(name),/SHA-256 mismatch/);assert(!f.api.verified(name));});
for(const [name,mut] of [
 ['sofr.json',d=>d.points[10].value='INVALID'],['effr.json',d=>d.points[10].value=null],['sofr.json',d=>d.points[10].date=d.points[9].date],['sofr.json',d=>d.points[10].date='2020-02-30'],['sofr.json',d=>d.points.reverse()],['sofr.json',d=>d.as_of='2000-01-01'],['sofr.json',d=>d.series='OTHER'],['fed_target.json',d=>d.points[10].lower=d.points[10].upper+1],['lpr_cn.json',d=>delete d.points[10].lpr_5y_plus],['curve_jp.json',d=>delete d.snapshots[10].rates['40Y']],['curve_kr.json',d=>delete d.tenor_history['50Y']],['curve_kr.json',d=>d.tenor_history['2Y'].find(p=>p.date===d.snapshots[10].date).value=99]
])test('structural reject even with matching fixture digest: '+name+' '+mut.toString(),async()=>{const f=fixture(files=>change(files,name,mut));await assert.rejects(f.read(name));assert(!f.api.verified(name));});
test('missing file rejected independently; other file remains valid',async()=>{const f=fixture(files=>delete files['sofr.json'],false);await assert.rejects(f.read('sofr.json'));assert(!f.api.verified('sofr.json'));await f.read('effr.json');assert(f.api.verified('effr.json'));});
test('old manifest without binding rejected',async()=>{const f=fixture(null,true,m=>delete m.content_binding);await assert.rejects(f.read('sofr.json'));});
test('incorrect manifest date rejected',async()=>{const f=fixture(null,true,m=>m.date_kst='2026-12-16');await assert.rejects(f.read('sofr.json'));});
test('collector failure/attention may retain validated actual bytes',async()=>{const f=fixture(null,true,m=>{m.files['sofr.json'].collector_outcome='failure';m.files['sofr.json'].audit_ok=false;});await f.read('sofr.json');assert(f.api.verified('sofr.json'));});

// The shared backing simulates a second browser session. Native IDB is a separate deployment check.
test('LKG: cache all actual bytes and recover after missing manifest',async()=>{
 const storage=new Map();const first=fixture(null,true,null,storage);await Promise.all(Object.keys(base).map(n=>first.read(n)));assert.equal(storage.size,31);
 const second=fixture(null,true,m=>delete m.content_binding,storage);for(const n of Object.keys(base)){assert.equal(JSON.stringify(await second.read(n)),JSON.stringify(JSON.parse(base[n])));assert(second.api.retained(n));assert(!second.api.verified(n));assert(second.api.record(n).lastSuccess);}
});
test('LKG: missing and damaged candidates retain original history, no cache poisoning; healthy reload recovers',async()=>{
 const storage=new Map(),name='sofr.json';const good=fixture(null,true,null,storage);await good.read(name);const before=storage.get(name);
 for(const mut of [f=>delete f[name],f=>change(f,name,d=>d.points[10].value='INVALID'),f=>f[name]=Buffer.concat([f[name],Buffer.from(' ')])]){
  const bad=fixture(mut,false,null,storage);assert.equal(JSON.stringify(await bad.read(name)),JSON.stringify(JSON.parse(base[name])));assert(bad.api.retained(name));assert(!bad.api.verified(name));assert.equal(storage.get(name).sha256,before.sha256);
 }
 const structural=fixture(f=>change(f,name,d=>d.points[10].value='INVALID'),true,null,storage);await structural.read(name);assert(structural.api.retained(name));assert.equal(storage.get(name).sha256,before.sha256);
 const restored=fixture(null,true,null,storage);await restored.read(name);assert(restored.api.verified(name));assert(!restored.api.retained(name));
});
test('LKG: corrupt stored bytes cannot be used when network absent',async()=>{const storage=new Map(),name='sofr.json';await fixture(null,true,null,storage).read(name);storage.get(name).bytes=new Uint8Array([1,2,3]).buffer;const bad=fixture(f=>delete f[name],false,null,storage);await assert.rejects(bad.read(name));assert(!bad.api.retained(name));});
test('LKG: successful content audit after collector failure retains real values but cannot manufacture last successful date',async()=>{const storage=new Map(),name='sofr.json';const first=fixture(null,true,m=>m.files[name].collector_outcome='failure',storage);await first.read(name);assert.equal(first.api.record(name).lastSuccess,null);assert.equal(storage.size,1);const good=fixture(null,true,null,storage);await good.read(name);const failed=fixture(null,true,m=>m.files[name].collector_outcome='failure',storage);await failed.read(name);assert.equal(failed.api.record(name).lastSuccess,'2026-12-17T12:00:00+09:00');});
test('LKG: newer audited local snapshot not replaced by older CDN response',async()=>{const storage=new Map(),name='sofr.json';await fixture(null,true,null,storage).read(name);const old=fixture(null,true,m=>{m.checked_at_kst='2026-12-16T12:00:00+09:00';m.date_kst='2026-12-16';},storage);await old.read(name);assert(old.api.retained(name));assert.equal(storage.get(name).checkedAt,'2026-12-17T12:00:00+09:00');});
test('LKG: unverified publication manifest cannot authorize new bytes',async()=>{const f=fixture(null,true,m=>m.files['sofr.json'].storage_verified=false);await assert.rejects(f.read('sofr.json'));assert(!f.api.verified('sofr.json'));});
