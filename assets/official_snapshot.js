/* V4.32.1: one verified deployment snapshot per page. No demo fallback. */
(()=>{'use strict';
const specs = {
  "boj_decision.json": {
    "series": "BOJ_MEETING",
    "country": "JP"
  },
  "boj_policy.json": {
    "series": "BOJ_POLICY",
    "country": "JP",
    "fields": [
      "value"
    ]
  },
  "bok_calendar.json": {
    "series": "BOK_CALENDAR",
    "country": "KR"
  },
  "bok_decision.json": {
    "series": "BOK_MEETING"
  },
  "bok_rate.json": {
    "series": "BOK",
    "country": "KR",
    "fields": [
      "value"
    ]
  },
  "bund10.json": {
    "series": "BUND10",
    "country": "DE",
    "unit": "percent_per_annum",
    "fields": [
      "value"
    ]
  },
  "call_kr.json": {
    "series": "CALL_KR",
    "country": "KR",
    "fields": [
      "value"
    ]
  },
  "cd91.json": {
    "series": "CD91",
    "country": "KR",
    "fields": [
      "value"
    ]
  },
  "cgb10_chinabond.json": {
    "series": "CGB10_CN",
    "country": "CN",
    "unit": "percent_per_annum",
    "fields": [
      "value"
    ]
  },
  "curve_jp.json": {
    "series": "JP_CURVE",
    "country": "JP",
    "tenors": [
      "1Y",
      "2Y",
      "3Y",
      "5Y",
      "7Y",
      "10Y",
      "20Y",
      "30Y",
      "40Y"
    ]
  },
  "curve_kr.json": {
    "series": "KR_CURVE",
    "country": "KR",
    "tenors": [
      "1Y",
      "2Y",
      "3Y",
      "5Y",
      "10Y",
      "20Y",
      "30Y",
      "50Y"
    ]
  },
  "curve_us.json": {
    "series": "US_CURVE",
    "country": "US",
    "tenors": [
      "1M",
      "3M",
      "6M",
      "1Y",
      "2Y",
      "3Y",
      "5Y",
      "7Y",
      "10Y",
      "20Y",
      "30Y"
    ]
  },
  "ecb_decision.json": {
    "series": "ECB_MEETING",
    "country": "EA"
  },
  "ecb_dfr.json": {
    "series": "ECB_DFR",
    "country": "EA",
    "fields": [
      "value"
    ]
  },
  "effr.json": {
    "series": "EFFR",
    "unit": "percent",
    "fields": [
      "value"
    ]
  },
  "estr.json": {
    "series": "ESTR",
    "country": "EA",
    "fields": [
      "value"
    ]
  },
  "fed_target.json": {
    "series": "FED",
    "fields": [
      "lower",
      "upper"
    ]
  },
  "fomc_decision.json": {
    "series": "FOMC"
  },
  "lpr_cn.json": {
    "series": "LPR_CN",
    "country": "CN",
    "unit": "percent_per_annum",
    "fields": [
      "lpr_1y",
      "lpr_5y_plus"
    ]
  },
  "pboc_7day.json": {
    "series": "PBOC",
    "country": "CN",
    "unit": "percent_per_annum",
    "schema": 1,
    "fields": [
      "value"
    ]
  },
  "pboc_documents.json": {
    "series": "PBOC_DOCUMENTS",
    "country": "CN",
    "schema": 1
  },
  "pboc_overnight.json": {
    "series": "PBOC_ON",
    "country": "CN",
    "unit": "percent_per_annum",
    "fields": [
      "value"
    ]
  },
  "rba_decision.json": {
    "series": "RBA_DECISION",
    "country": "AU"
  },
  "rba_policy.json": {
    "series": "RBA_POLICY",
    "country": "AU",
    "fields": [
      "value"
    ]
  },
  "sofr.json": {
    "series": "SOFR",
    "unit": "percent",
    "fields": [
      "value"
    ]
  },
  "tona.json": {
    "series": "TONA",
    "unit": "%",
    "fields": [
      "value"
    ]
  },
  "us10y.json": {
    "series": "UST10",
    "fields": [
      "value"
    ]
  },
  "us2y.json": {
    "series": "UST2",
    "fields": [
      "value"
    ]
  },
  "us30y.json": {
    "series": "UST30",
    "fields": [
      "value"
    ]
  },
  "us3m.json": {
    "series": "UST3M",
    "fields": [
      "value"
    ]
  },
  "us5y.json": {
    "series": "UST5",
    "fields": [
      "value"
    ]
  }
};
const cache=new Map(),verified=new Set(),failures=new Map(),retained=new Map(),records=new Map();
let manifestPromise;
function dateOK(s){return typeof s==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(s)&&Number.isFinite(Date.parse(s+'T00:00:00Z'))&&new Date(s+'T00:00:00Z').toISOString().slice(0,10)===s;}
function rowsOK(rows,check){if(!Array.isArray(rows)||rows.length<2)throw Error('Missing observations');let prev='';for(const row of rows){if(!row||!dateOK(row.date)||row.date<=prev||!check(row))throw Error('Invalid observation, order or duplicate');prev=row.date;}return prev;}
function validate(name,doc){const s=specs[name];if(!s||!doc||typeof doc!=='object'||Array.isArray(doc))throw Error('Unknown official data');
 for(const k of ['series','country','unit','schema'])if(k in s&&doc[k]!==s[k])throw Error('Official identity mismatch: '+k);
 if(s.fields){const last=rowsOK(doc.points,p=>s.fields.every(k=>Number.isFinite(p[k]))&&(name!=='fed_target.json'||(p.lower<=p.upper&&p.upper-p.lower<=1)));if(doc.as_of!==last)throw Error('Observation date mismatch');}
 if(s.tenors){if(!Array.isArray(doc.tenors)||JSON.stringify(doc.tenors)!==JSON.stringify(s.tenors))throw Error('Tenor identity mismatch');const last=rowsOK(doc.snapshots,p=>s.tenors.every(t=>Number.isFinite(p.rates?.[t])));if(doc.as_of!==last)throw Error('Curve observation date mismatch');if(name==='curve_kr.json'){if(!doc.tenor_history)throw Error('Missing tenor histories');for(const t of s.tenors){if(rowsOK(doc.tenor_history[t],p=>Number.isFinite(p.value))<last)throw Error('Tenor history behind curve');const map=new Map(doc.tenor_history[t].map(p=>[p.date,p.value]));if(doc.snapshots.some(p=>!map.has(p.date)||Math.abs(map.get(p.date)-p.rates[t])>0.00001))throw Error('Tenor history mismatch');}}}
 return doc;
}
async function download(name){
 // Bound the entire transfer, not just receipt of HTTP headers. A stalled network
 // must not indefinitely hide an already verified local series.
 const controller=typeof AbortController==='function'?new AbortController():null;
 let timer;try{return await Promise.race([(async()=>{const response=await fetch('data/'+name+'?mlsnapshot='+Date.now(),{cache:'no-store',...(controller?{signal:controller.signal}:{})});if(!response.ok)throw Error('HTTP '+response.status+' '+name);return await response.arrayBuffer();})(),new Promise((_,reject)=>{timer=setTimeout(()=>{controller?.abort();reject(Error('NetworkError: transfer timeout'));},15000);})]);}finally{clearTimeout(timer);}
}
async function manifest(){if(!manifestPromise)manifestPromise=(async()=>{const raw=await download('refresh_status.json'),m=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(raw));if(m?.schema!==1||m.content_binding!=='sha256-v1'||!dateOK(m.date_kst)||typeof m.checked_at_kst!=='string'||!m.checked_at_kst.endsWith('+09:00')||m.checked_at_kst.slice(0,10)!==m.date_kst||!Number.isFinite(Date.parse(m.checked_at_kst))||!m.files||Object.keys(m.files).length!==Object.keys(specs).length||Object.keys(specs).some(k=>!m.files[k]||!/^([a-f0-9]{64})$/.test(m.files[k].sha256)||typeof m.files[k].audit_ok!=='boolean'||m.files[k].storage_verified!==true||!['success','failure','skipped','unknown'].includes(m.files[k].collector_outcome)))throw Error('Missing verified snapshot manifest');return m;})();return manifestPromise;}
// Per-file last-known-good storage, scoped to this site path. Never write a failed download.
const dbName='marketlens-official-v4321:'+String(globalThis.location?.pathname||'/').replace(/index\.html$/,'');
let dbPromise;
function db(){if(!globalThis.indexedDB)return Promise.resolve(null);if(!dbPromise)dbPromise=new Promise(resolve=>{let req;try{req=indexedDB.open(dbName,1);}catch(_){resolve(null);return;}const timer=setTimeout(()=>resolve(null),1800);req.onupgradeneeded=()=>{if(!req.result.objectStoreNames.contains('files'))req.result.createObjectStore('files');};req.onsuccess=()=>{clearTimeout(timer);resolve(req.result);};req.onerror=req.onblocked=()=>{clearTimeout(timer);resolve(null);};});return dbPromise;}
async function stored(name){try{const d=await db();if(!d)return null;return await new Promise(resolve=>{const timer=setTimeout(()=>resolve(null),1800);const r=d.transaction('files','readonly').objectStore('files').get(name);r.onsuccess=()=>{clearTimeout(timer);resolve(r.result||null);};r.onerror=()=>{clearTimeout(timer);resolve(null);};});}catch(_){return null;}}
async function save(name,record){try{const d=await db();if(!d)return;await new Promise(resolve=>{const tx=d.transaction('files','readwrite'),store=tx.objectStore('files'),r=store.get(name);const timer=setTimeout(()=>resolve(),1800);r.onsuccess=()=>{const old=r.result;if(old&&Date.parse(old.checkedAt)>Date.parse(record.checkedAt))return;if(old?.sha256===record.sha256&&Date.parse(old.lastSuccess)>Date.parse(record.lastSuccess||'1970-01-01'))record.lastSuccess=old.lastSuccess;store.put(record,name);};tx.oncomplete=tx.onerror=tx.onabort=()=>{clearTimeout(timer);resolve();};});}catch(_){/* Storage unavailable: keep verified data in memory. */}}
async function decode(name,bytes,expected){if(!globalThis.crypto?.subtle)throw Error('Secure context required for SHA-256');const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');if(digest!==expected)throw Error('Official data snapshot SHA-256 mismatch');return validate(name,JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(bytes)));}
async function load(name){if(name==='refresh_status.json')return manifest();if(!specs[name])throw Error('Unregistered official file');if(!cache.has(name))cache.set(name,(async()=>{try{const m=await manifest(),bytes=await download(name),info=m.files[name],d=await decode(name,bytes,info.sha256);
 const previous=await stored(name);if(previous?.auditOK===true&&Date.parse(previous.checkedAt)>Date.parse(m.checked_at_kst)){if(await decode(name,previous.bytes,previous.sha256).then(()=>true,()=>false))throw Error('Older deployment snapshot');}const record={bytes,sha256:info.sha256,checkedAt:m.checked_at_kst,lastSuccess:info.audit_ok&&info.collector_outcome==='success'?m.checked_at_kst:previous?.sha256===info.sha256?previous.lastSuccess||null:null,auditOK:info.storage_verified===true};
 records.set(name,record);verified.add(name);if(record.auditOK)await save(name,record);return d;
 }catch(e){failures.set(name,String(e.message||e));const old=await stored(name);if(old?.auditOK===true&&typeof old.sha256==='string'&&/^[a-f0-9]{64}$/.test(old.sha256)&&Number.isFinite(Date.parse(old.checkedAt))){try{const d=await decode(name,old.bytes,old.sha256);retained.set(name,old);records.set(name,old);return d;}catch(_){/* Never trust corrupt storage. */}}throw e;}})());return cache.get(name);}
window.mlOfficialFetch=async function(path){const name=String(path).split('?')[0].replace(/^\.\//,'').replace(/^data\//,'');const d=await load(name);return {ok:true,status:200,json:async()=>JSON.parse(JSON.stringify(d))};};
window.mlOfficialSnapshot={verified:name=>verified.has(name),failure:name=>failures.get(name)||null,retained:name=>retained.has(name),record:name=>{const r=records.get(name);return r?{checkedAt:r.checkedAt,lastSuccess:r.lastSuccess,auditOK:r.auditOK}:null;},validate};
})();
