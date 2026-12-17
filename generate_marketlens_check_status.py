#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Create a *deployment-only* file describing the last completed JSON audit.

The timestamp means 'this workflow checked the stored file', NOT 'the
source published a new observation' and not necessarily successful source
re-access. The separate collector outcome is represented explicitly.
"""
import argparse
import hashlib
import datetime as dt
import json
import os
import re
from pathlib import Path
from zoneinfo import ZoneInfo

# ML_V4303_ECB_DECISION
# ML_V4304_BOJ_DECISION
SOURCE_FOR_FILE = {
    'us3m.json': 'us', 'us2y.json': 'us', 'us5y.json': 'us',
    'us10y.json': 'us', 'us30y.json': 'us', 'curve_us.json': 'us',
    'curve_jp.json': 'jp', 'curve_kr.json': 'kr',
    'bok_rate.json': 'bok', 'bok_decision.json': 'bok_decision', 'bok_calendar.json': 'bok_calendar', 'cd91.json': 'cd', 'call_kr.json': 'call',
    'fed_target.json': 'fed', 'fomc_decision.json': 'fomc', 'sofr.json': 'sofr', 'effr.json': 'effr',
    'tona.json': 'tona', 'boj_policy.json': 'boj', 'boj_decision.json': 'boj_decision',
    'rba_policy.json': 'rba', 'ecb_dfr.json': 'ecb', 'ecb_decision.json': 'ecb_decision', 'estr.json': 'estr', 'bund10.json': 'bund', 'rba_decision.json': 'rba_decision',
    'pboc_overnight.json': 'pboc', 'pboc_7day.json': 'pboc_7day', 'pboc_documents.json': 'pboc_documents', 'lpr_cn.json': 'lpr',
    'cgb10_chinabond.json': 'cgb10',
}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--audit-log', required=True)
    p.add_argument('--output', required=True)
    p.add_argument('--data-dir', default='data')
    p.add_argument('--stored-audit-log', help='Successful audit log for the final stored files after rollback')
    args=p.parse_args()
    contents=Path(args.audit_log).read_text(encoding='utf-8') if Path(args.audit_log).exists() else ''
    found={}
    for state, name in re.findall(r'^\[(확인|주의|미검사|오류)\]\s+([\w-]+\.json)\s*$', contents, re.M):
        found[name] = (state == '확인')
    # Do not turn all data green on a failed/missing audit.
    audit_ok = os.getenv('ML_AUDIT_RESULT', '') == 'success'
    # An attention/warning is not a structurally invalid stored file. On rollback,
    # the separately successful restored-data audit, not the failed candidate log,
    # establishes which bytes may be retained in the browser.
    stored_contents = Path(args.stored_audit_log).read_text(encoding='utf-8') if args.stored_audit_log else contents if audit_ok else ''
    stored_states = {name: state for state, name in re.findall(r'^\[(확인|주의|미검사|오류)\]\s+([\w-]+\.json)\s*$', stored_contents, re.M)}
    if set(stored_states) != set(SOURCE_FOR_FILE) or any(v not in ('확인','주의') for v in stored_states.values()):
        raise ValueError('Final stored JSON audit evidence missing or invalid')
    statuses={}
    for fname, src in SOURCE_FOR_FILE.items():
        # Emit all registered entries even when the candidate audit fails or a file is absent.
        # On rollback the candidate outcomes never turn restored data green.
        outcome=os.getenv('ML_SOURCE_'+src.upper(), '').lower()
        statuses[fname] = {
            'sha256': hashlib.sha256((Path(args.data_dir)/fname).read_bytes()).hexdigest(),
            'audit_ok': bool(found.get(fname, False) and audit_ok),
            'storage_verified': True,
            'collector_outcome': outcome if outcome in ('success', 'failure', 'skipped') else 'unknown',
        }
    checked=dt.datetime.now(ZoneInfo('Asia/Seoul'))
    result={
        'schema': 1, 'content_binding': 'sha256-v1', 'checked_at_kst': checked.isoformat(timespec='seconds'),
        'date_kst': checked.date().isoformat(),
        'meaning': 'Workflow step outcome plus audit of stored JSON; NOT an assertion that upstream published new observations or that a network download succeeded',
        'files': statuses,
    }
    target=Path(args.output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(f'Published {target}: {len(statuses)} audited file statuses, audit={audit_ok}')
    for fname, st in sorted(statuses.items()):
        print(f'  {fname}: audit={st["audit_ok"]} collector={st["collector_outcome"]}')

if __name__=='__main__': main()
