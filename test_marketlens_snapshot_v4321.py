#!/usr/bin/env python3
"""Offline manifest/Pages contract tests. All writes are to temporary copies."""
import hashlib,json,os,shutil,subprocess,sys,tempfile,unittest
from pathlib import Path
from validate_marketlens_pages import validate, AssetRefs
from generate_marketlens_check_status import SOURCE_FOR_FILE
ROOT=Path(__file__).resolve().parent
class SnapshotTests(unittest.TestCase):
    def test_manifest_and_pages(self):
        with tempfile.TemporaryDirectory() as temp:
            site=Path(temp)/'site';site.mkdir();(site/'.nojekyll').touch()
            shutil.copy2(ROOT/'index.html',site/'index.html')
            parser=AssetRefs();parser.feed((ROOT/'index.html').read_text())
            for name in parser.refs:
                dest=site/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,dest)
            shutil.copytree(ROOT/'data',site/'data',ignore=shutil.ignore_patterns('refresh_status.json'))
            log=Path(temp)/'audit.log'
            result=subprocess.run([sys.executable,'-B',str(ROOT/'audit_marketlens_v4171.py'),'--data-dir',str(ROOT/'data'),'--baseline-dir',str(ROOT/'data')],capture_output=True,text=True,check=True)
            log.write_text(result.stdout)
            env={**os.environ,'ML_AUDIT_RESULT':'success',**{'ML_SOURCE_'+s.upper():'unknown' for s in SOURCE_FOR_FILE.values()}}
            manifest=site/'data/refresh_status.json'
            command=[sys.executable,'-B',str(ROOT/'generate_marketlens_check_status.py'),'--audit-log',str(log),'--output',str(manifest),'--data-dir',str(ROOT/'data')]
            subprocess.run(command,env=env,check=True,capture_output=True)
            original=manifest.read_bytes();status=json.loads(original)
            self.assertEqual(set(status['files']),set(SOURCE_FOR_FILE));self.assertEqual(status['content_binding'],'sha256-v1')
            for name,entry in status['files'].items():
                self.assertEqual(entry['sha256'],hashlib.sha256((ROOT/'data'/name).read_bytes()).hexdigest())
                self.assertEqual(entry['collector_outcome'],'unknown');self.assertTrue(entry['storage_verified'])
            validate(ROOT,site)
            for mutate in (lambda s:s['files']['sofr.json'].update(sha256='0'*64),lambda s:s.pop('content_binding'),lambda s:s['files'].pop('effr.json'),lambda s:s.update(date_kst='2000-01-01')):
                corrupt=json.loads(original);mutate(corrupt);manifest.write_text(json.dumps(corrupt))
                with self.assertRaises(ValueError):validate(ROOT,site)
            manifest.write_bytes(original)
            target=site/'data/sofr.json';raw=target.read_bytes();target.write_bytes(raw+b' ')
            with self.assertRaises(ValueError):validate(ROOT,site)
            target.write_bytes(raw);validate(ROOT,site)
            env['ML_AUDIT_RESULT']='failure';self.assertNotEqual(subprocess.run(command,env=env,capture_output=True).returncode,0)
            subprocess.run(command+['--stored-audit-log',str(log)],env=env,check=True,capture_output=True)
            self.assertTrue(all(not e['audit_ok'] for e in json.loads(manifest.read_bytes())['files'].values()))
            validate(ROOT,site)
if __name__=='__main__':unittest.main(verbosity=2)
