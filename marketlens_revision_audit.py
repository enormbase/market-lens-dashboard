"""V4.32.2 observation change tracking. No network or project writes by default.
The report records stored data differences, not independent source authentication.
"""
from __future__ import annotations
import hashlib
import json
import math
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

VALUE_FILES = frozenset('bok_rate boj_policy rba_policy ecb_dfr call_kr cd91 sofr effr tona estr bund10 pboc_overnight cgb10_chinabond us3m us2y us5y us10y us30y pboc_7day'.split())
CURVES = frozenset(('curve_kr','curve_us','curve_jp'))
METADATA = frozenset('bok_calendar bok_decision boj_decision ecb_decision fomc_decision rba_decision pboc_documents'.split())
STRICT = frozenset(('pboc_overnight','pboc_7day','lpr_cn'))
REGISTERED = {n+'.json' for n in VALUE_FILES|CURVES|METADATA|{'fed_target','lpr_cn'}}
KST = timezone(timedelta(hours=9))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def observation_map(name, doc):
    """Explicit schema; key = (date, representation, field). No implicit imputation."""
    stem = name.removesuffix('.json')
    out = {}
    def add(day, kind, field, value):
        if not isinstance(day,str) or date.fromisoformat(day).isoformat()!=day:
            raise ValueError('invalid observation date')
        if not isinstance(value,(int,float)) or isinstance(value,bool) or not math.isfinite(value):
            raise ValueError('invalid numeric observation')
        k=(day,kind,field)
        if k in out: raise ValueError('duplicate observation key')
        out[k]=value
    if stem in VALUE_FILES|{'fed_target','lpr_cn'}:
        fields = ('lower','upper') if stem=='fed_target' else ('lpr_1y','lpr_5y_plus') if stem=='lpr_cn' else ('value',)
        for row in doc['points']:
            for field in fields: add(row['date'],'points',field,row[field])
    elif stem in CURVES:
        for row in doc['snapshots']:
            for field in doc['tenors']: add(row['date'],'curve',field,row['rates'][field])
        if stem=='curve_kr':
            for field,rows in doc['tenor_history'].items():
                for row in rows: add(row['date'],'independent_tenor',field,row['value'])
    elif stem not in METADATA:
        raise ValueError('unregistered observation schema: '+name)
    return out


def compare(name, old, new):
    before,after=observation_map(name,old),observation_map(name,new)
    previous_latest={}
    for day,kind,field in before:
        previous_latest[kind,field]=max(day,previous_latest.get((kind,field),day))
    added=sorted(after.keys()-before.keys())
    backfill=[k for k in added if k[0]<=previous_latest.get(k[1:],'')]
    def row(k,op):
        return dict(date=k[0],representation=k[1],field=k[2],kind=op,old=before.get(k),new=after.get(k))
    revisions=[row(k,'revision') for k in sorted(before.keys()&after.keys()) if before[k]!=after[k]]
    deleted=[row(k,'deletion') for k in sorted(before.keys()-after.keys())]
    policy='strict_append_only' if name.removesuffix('.json') in STRICT else 'metadata_only' if name.removesuffix('.json') in METADATA else 'revision_allowed_with_audit'
    return {'policy':policy,'before_values':len(before),'after_values':len(after),
            'added_count':len(added),'added_first':added[0][0] if added else None,'added_last':added[-1][0] if added else None,
            'backfill_count':len(backfill),'backfills':[row(k,'backfill') for k in backfill],
            'revisions':revisions,'deletions':deleted}


def policy_errors(change):
    errors=[]
    if change['deletions']:errors.append(f"previous official observation values lost: {len(change['deletions'])}")
    if change['policy']=='strict_append_only' and (change['revisions'] or change['backfills']):
        errors.append('strict history requires separate official correction review; revision/backfill rejected')
    return errors


def changed(change):
    return bool(change['added_count'] or change['revisions'] or change['deletions'])


def validate_lpr(doc, today):
    from update_lpr_cn_v426 import CFETS_ANCHORS, START, MIN_COUNT, FIRST_FLOOR
    rows=doc['points']; anchors=doc['cfets_verified_announcements']
    required={'2026-09-20','2026-11-20'}
    if not isinstance(anchors,dict) or not required<=set(anchors) or not set(anchors)<=set(CFETS_ANCHORS):
        raise ValueError('LPR registered CFETS anchors missing or unknown')
    dates={r['date'] for r in rows}
    if len(rows)<MIN_COUNT or rows[0]['date']!=START or rows[-1]['date']<FIRST_FLOOR:
        raise ValueError('LPR minimum official coverage invalid')
    for day,url in anchors.items():
        if day not in dates or date.fromisoformat(day)>today or day>doc['as_of'] or url!=CFETS_ANCHORS[day]:
            raise ValueError('LPR CFETS anchor date/source mismatch')
        if not re.fullmatch(r'https://www\.chinamoney\.com\.cn/chinese/rdgz/'+day.replace('-','')+r'/\d+\.html',url):
            raise ValueError('LPR CFETS URL date mismatch')
    if doc['cfets_latest_independently_verified_date']!=max(anchors):
        raise ValueError('LPR latest independent anchor mismatch')
    for r in rows:
        if date.fromisoformat(r['date']).weekday()>=5 and r['date'] not in anchors:
            raise ValueError('LPR weekend announcement without verified anchor')
        for field in ('lpr_1y','lpr_5y_plus'):
            v=r[field]
            if not isinstance(v,(int,float)) or isinstance(v,bool) or not math.isfinite(v) or not 0<v<15 or abs(v*20-round(v*20))>1e-6:
                raise ValueError('LPR rate must be a valid 0.05% increment')


def report_for(folder, baseline, results, require_collector=False):
    """Called after structural/group audit. Include rejected candidates without approving them."""
    from audit_marketlens_v4171 import load_strict_json
    from generate_marketlens_check_status import SOURCE_FOR_FILE
    if REGISTERED!=set(SOURCE_FOR_FILE):raise ValueError('observation registry must match source registry')
    files={}
    for r in results:
        n=r['name']; source=SOURCE_FOR_FILE.get(n)
        outcome=os.getenv('ML_SOURCE_'+source.upper(),'unknown') if source else 'unknown'
        if outcome not in ('success','failure','skipped'):outcome='unknown'
        item={'collector':source,'collector_outcome':outcome,'change':None,'before_sha256':None,'candidate_sha256':None}
        try:
            p=folder/n; q=baseline/n
            item.update(before_sha256=digest(q),candidate_sha256=digest(p))
            old,new=load_strict_json(q),load_strict_json(p)
            item['change']=compare(n,old,new)
            item['source_metadata']={k:new[k] for k in ('series','source','source_url','api_url','series_key','latest_source_url','cfets_reference_url') if isinstance(new.get(k),str)}
            c=item['change']
            metadata_changed=n=='lpr_cn.json' and any(old.get(k)!=new.get(k) for k in ('cfets_verified_announcements','cfets_latest_independently_verified_date'))
            if require_collector and (changed(c) or metadata_changed) and outcome!='success':
                r['errors'].append('observation or LPR anchor changes require successful collector outcome; candidate not approved')
            r['notes'].append(f"Observation fields: added {c['added_count']} (backfill {c['backfill_count']}), revised {len(c['revisions'])}, deleted {len(c['deletions'])}")
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError,OSError) as exc:
            item['extraction_error']=str(exc)[:200]
            r['errors'].append('Observation difference unavailable: '+str(exc)[:180])
        item['audit_state']='error' if r['errors'] else 'warning' if r['warnings'] else 'uncovered' if not r['covered'] else 'ok'
        item['errors']=list(r['errors']);item['warnings']=list(r['warnings'])
        files[n]=item
    approved=len(results)==len(REGISTERED) and set(files)==REGISTERED and all(not r['errors'] and r['covered'] for r in results)
    return {'schema':1,'checked_at_kst':datetime.now(KST).isoformat(timespec='seconds'), 'collector_evidence_required':require_collector,
            'candidate_accepted':approved,'meaning':'Stored numeric differences and audit/collector outcomes only; not independent official correction authentication.', 'files':files}


def persist_accepted(report, folder, baseline, history, run_id, attempt):
    """Only accepted candidate with matching exact bytes. No-op on unchanged/rejected runs."""
    if not report.get('candidate_accepted'):return None
    if report.get('schema')!=1 or report.get('collector_evidence_required') is not True or set(report['files'])!=REGISTERED:
        raise ValueError('invalid acceptance report')
    if not re.fullmatch(r'[0-9]+',run_id) or not re.fullmatch(r'[0-9]+',attempt):raise ValueError('invalid run identifier')
    from audit_marketlens_v4171 import load_strict_json
    selected={}
    for n,item in report['files'].items():
        if item['audit_state'] not in ('ok','warning') or item['candidate_sha256']!=digest(folder/n) or item['before_sha256']!=digest(baseline/n):
            raise ValueError('accepted report does not bind final/baseline bytes: '+n)
        c=compare(n,load_strict_json(baseline/n),load_strict_json(folder/n))
        if c!=item['change'] or policy_errors(c) or (changed(c) and item['collector_outcome']!='success'):
            raise ValueError('accepted report change evidence invalid: '+n)
        if c['revisions'] or c['backfills']:selected[n]=item
    if not selected:return None
    history.mkdir(parents=True,exist_ok=True)
    path=history/f'{run_id}-{attempt}.json'
    record={k:v for k,v in report.items() if k!='files'}
    record.update(run_id=run_id,run_attempt=attempt,files=selected)
    text=json.dumps(record,ensure_ascii=False,indent=2,allow_nan=False)+'\n'
    # Never overwrite an existing audit event, even on a retry.
    with path.open('x',encoding='utf-8') as f:f.write(text)
    return path


if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--report',required=True,type=Path);p.add_argument('--data-dir',required=True,type=Path);p.add_argument('--baseline-dir',required=True,type=Path);p.add_argument('--history-dir',required=True,type=Path)
    args=p.parse_args()
    report=json.loads(args.report.read_text())
    if report.get('candidate_accepted') is not True:raise ValueError('CI expected an accepted candidate report')
    path=persist_accepted(report,args.data_dir,args.baseline_dir,args.history_dir,os.environ['GITHUB_RUN_ID'],os.environ['GITHUB_RUN_ATTEMPT'])
    print('Accepted historical revisions recorded: '+str(path) if path else 'No accepted historical changes to record.')
