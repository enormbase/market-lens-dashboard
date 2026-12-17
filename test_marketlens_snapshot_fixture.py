"""Offline browser transport; real stored bytes, synthetic status, no external traffic."""
import hashlib,json
from datetime import datetime,timezone,timedelta
from urllib.parse import urlsplit


def payload(root, outcomes=None):
    files={f'data/{p.name}':p.read_bytes() for p in (root/'data').glob('*.json') if p.name!='refresh_status.json'}
    now=datetime.now(timezone(timedelta(hours=9)))
    manifest={'schema':1,'content_binding':'sha256-v1','checked_at_kst':now.isoformat(),'date_kst':now.date().isoformat(), 'files':{}}
    for name,raw in files.items():
        f=name.split('/')[-1]
        audit,outcome=(outcomes or {}).get(f,(True,'unknown'))
        manifest['files'][f]={'sha256':hashlib.sha256(raw).hexdigest(),'audit_ok':audit,'storage_verified':True,'collector_outcome':outcome}
    files['data/refresh_status.json']=json.dumps(manifest).encode()
    return files


def open_page(page,html,files,storage=None):
    # Browser sandbox blocks localhost navigation. Use exact bytes and a real
    # Python SHA-256 bridge for insecure about:blank only; production uses WebCrypto.
    import base64
    page.expose_function('mlFixtureDigest',lambda encoded:list(hashlib.sha256(base64.b64decode(encoded)).digest()))
    encoded={k:base64.b64encode(v).decode() for k,v in files.items()}
    init='<script>const fixtureBytes='+json.dumps(encoded)+r''';
    if(!crypto.subtle)Object.defineProperty(crypto,'subtle',{value:{digest:async(algorithm,bytes)=>{if(algorithm!=='SHA-256')throw Error('unexpected digest');const a=new Uint8Array(bytes);let binary='';for(let i=0;i<a.length;i+=16384)binary+=String.fromCharCode(...a.subarray(i,i+16384));return new Uint8Array(await mlFixtureDigest(btoa(binary))).buffer;}}});
    window.fetch=async function(u){const k=String(u).split('?')[0].replace(/^\.\//,'');const raw=fixtureBytes[k];if(!raw)return new Response('',{status:404});return new Response(Uint8Array.from(atob(raw),c=>c.charCodeAt(0)),{status:200});};</script>'''
    if storage is not None:
        mock=(__import__('pathlib').Path(__file__).parent/'test_marketlens_lkg_mock.js').read_text()
        seed=json.dumps(storage)
        init+='<script>'+mock+';window.fixtureStorage=new Map(Object.entries('+seed+').map(([k,v])=>[k,{...v,bytes:Uint8Array.from(atob(v.bytes),c=>c.charCodeAt(0)).buffer}]));Object.defineProperty(window,"indexedDB",{value:mlMockIndexedDB(window.fixtureStorage)});</script>'
    page.route('**/*',lambda r:r.abort())
    page.set_content(html.replace('<head>','<head>'+init,1),wait_until='load')
