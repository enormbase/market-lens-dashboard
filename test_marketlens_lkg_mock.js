/* Test-only in-memory IndexedDB substitute. Never loaded by production HTML. */
function mlMockIndexedDB(backing){
  const clone=v=>v===undefined?undefined:structuredClone(v);
  return {open(){const req={};setTimeout(()=>{req.result={objectStoreNames:{contains:()=>true},createObjectStore(){},transaction(){const tx={};return Object.assign(tx,{objectStore(){return {get(key){const r={};setTimeout(()=>{r.result=clone(backing.get(key));r.onsuccess?.();setTimeout(()=>tx.oncomplete?.(),0);},0);return r;},put(record,key){backing.set(key,clone(record));}};}});}};req.onsuccess?.();},0);return req;}};
}
if(typeof module!=='undefined')module.exports=mlMockIndexedDB;
