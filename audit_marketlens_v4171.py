#!/usr/bin/env python3
"""Market Lens V4.30.7.5 — read-only local JSON quality audit.

Usage: python3 audit_marketlens_v4171.py [--data-dir data] [--max-daily-age 7] [--baseline-dir previous_data]
Standard-library only. No network or Git. Writes only an explicitly requested report outside data directories.
Checks stored structure and internal consistency; not official-data authenticity.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import marketlens_revision_audit as revisions

KST = timezone(timedelta(hours=9))
DATE_KEYS = ("date", "observation_date", "observationDate", "time", "timestamp", "TIME", "DATE")
VALUE_KEYS = ("value", "rate", "y", "VALUE", "value_percent", "yield")
DAILY_PREFIXES = ('bund10', 'estr', "cd91", "call_kr", "effr", "sofr", "tona", "us3m", "us2y", "us5y", "us10y", "us30y")
CURVE_NAMES = {"curve_kr.json", "curve_us.json", "curve_jp.json"}
DECISION_NAMES = {"bok_decision.json", "fomc_decision.json", "ecb_decision.json", "boj_decision.json"}


def parse_day(raw):
    if isinstance(raw, date) and not isinstance(raw, datetime):
        return raw
    if not isinstance(raw, str):
        return None
    s = raw.strip()
    if re.fullmatch(r"\d{8}", s):
        try:
            return datetime.strptime(s, "%Y%m%d").date()
        except ValueError:
            return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).date()
    except ValueError:
        return None


def finite(raw):
    """Return real number, or None; never treat bool/NaN/Inf as real."""
    if raw is None or isinstance(raw, bool) or isinstance(raw, (dict, list)):
        return None
    try:
        val = float(str(raw).replace(",", ""))
        return val if math.isfinite(val) else None
    except (ValueError, TypeError):
        return None


def record(name, today):
    return {"name": name, "today": today, "errors": [], "warnings": [], "notes": [], "covered": True}


def check_date(value, where, out, *, allow_future=False):
    d = parse_day(value)
    if d is None:
        out["errors"].append(f"{where}: 날짜 누락 또는 형식 오류 ({str(value)[:48]})")
    elif d > out["today"] and not allow_future:
        out["warnings"].append(f"{where}: 미래 날짜 {d}")
    return d


def check_rate(value, where, out, *, mandatory=True):
    x = finite(value)
    if x is None and mandatory:
        out["errors"].append(f"{where}: 유효하지 않은 금리 값")
    return x


def check_age(out, recent, max_age):
    if recent and out["name"].startswith(DAILY_PREFIXES):
        age = (out["today"] - recent).days
        if age > max_age:
            out["warnings"].append(f"마지막 일별 관측일 {recent}, {age}일 경과 (공휴일·발표 지연 확인)")


def duplicates_for_day(rows, out, label, keys):
    """Date uniqueness and numeric conflicts for historical series."""
    by_date = defaultdict(list)
    valid_dates = []
    bad_day = 0
    for row in rows:
        if not isinstance(row, dict):
            bad_day += 1
            continue
        raw = next((row.get(k) for k in DATE_KEYS if k in row), None)
        d = parse_day(raw)
        if d is None:
            bad_day += 1
            continue
        if d > out["today"]:
            out["warnings"].append(f"{label}: 미래 관측일 {d}")
        valid_dates.append(d)
        by_date[d].append(tuple(row.get(k) for k in keys))
    if bad_day:
        out["errors"].append(f"{label}: 날짜 또는 항목 형식 오류 {bad_day}건")
    conflict = sum(len({repr(x) for x in vals}) > 1 for vals in by_date.values())
    repeats = sum(len(vals) > 1 for vals in by_date.values())
    if conflict:
        out["errors"].append(f"{label}: 같은 날짜에 서로 다른 관측값 {conflict}건")
    elif repeats:
        out["warnings"].append(f"{label}: 중복 관측일 {repeats}건")
    return valid_dates


def check_standard(data, out, max_age):
    if isinstance(data, dict):
        rows = next((data[k] for k in ("points", "observations", "history", "data")
                     if isinstance(data.get(k), list)), None)
    elif isinstance(data, list):
        rows = data
    else:
        rows = None
    if not isinstance(rows, list):
        out["covered"] = False
        out["warnings"].append("알 수 없는 JSON 구조: 관측치 상세 검증 미실시")
        return
    if not rows:
        out["errors"].append("관측치 목록이 비어 있음")
        return
    dates, bad_dates, bad_values, missing_value_keys = [], 0, 0, 0
    by_date = defaultdict(list)
    for row in rows:
        if not isinstance(row, dict):
            bad_dates += 1
            continue
        raw = next((row.get(k) for k in DATE_KEYS if k in row), None)
        d = parse_day(raw)
        if d is None:
            bad_dates += 1
            continue
        dates.append(d)
        if d > out["today"]:
            out["warnings"].append(f"미래 관측일 {d}")
        key = next((k for k in VALUE_KEYS if k in row), None)
        if key is None:
            missing_value_keys += 1
            value = None
        else:
            value = finite(row[key])
            if value is None:
                bad_values += 1
        by_date[d].append(value)
    if bad_dates:
        out["errors"].append(f"날짜 형식 오류 {bad_dates}건")
    if bad_values:
        out["warnings"].append(f"숫자가 없거나 유효하지 않은 관측치 {bad_values}건")
    if missing_value_keys:
        out["warnings"].append(f"값 필드 미인식 {missing_value_keys}건 (해당 값은 검증하지 못함)")
    conflicts = sum(len(set(v)) > 1 for v in by_date.values())
    duplicates = sum(len(v) > 1 for v in by_date.values())
    if conflicts:
        out["errors"].append(f"같은 날짜에 서로 다른 값 {conflicts}건")
    elif duplicates:
        out["warnings"].append(f"중복 날짜 {duplicates}건")
    if not dates:
        out["errors"].append("유효 관측일 없음")
        return
    latest = max(dates)
    out["notes"].append(f"관측 기간 {min(dates)} ~ {latest} / {len(rows)}행")
    if isinstance(data, dict) and data.get("as_of") is not None:
        as_of = check_date(data["as_of"], "as_of", out)
        if as_of and as_of != latest:
            out["warnings"].append(f"as_of {as_of} ≠ 실제 마지막 관측일 {latest}")
    check_age(out, latest, max_age)


def tenor_label(x):
    if isinstance(x, str):
        return x.strip()
    if isinstance(x, dict):
        for k in ("id", "key", "tenor", "maturity", "label", "name", "code"):
            if isinstance(x.get(k), str) and x[k].strip():
                return x[k].strip()
    return None


def rates_signature(rates, tenors):
    if isinstance(rates, dict):
        # Dictionary is preferred; validate numeric or explicit null entries.
        return {str(k): v for k, v in rates.items()}, None
    if isinstance(rates, list):
        if len(rates) != len(tenors):
            return {}, f"rates 배열 길이 {len(rates)} ≠ 만기 수 {len(tenors)}"
        names = [tenor_label(t) or f"#{i}" for i, t in enumerate(tenors)]
        return dict(zip(names, rates)), None
    return {}, f"rates 타입 오류 ({type(rates).__name__})"


def check_curve(data, out, max_age):
    if not isinstance(data, dict):
        out["errors"].append("수익률곡선 최상위 객체 형식 오류")
        return
    tenors, snapshots = data.get("tenors"), data.get("snapshots")
    if not isinstance(tenors, list) or not tenors:
        out["errors"].append("tenors 목록 누락 또는 비어 있음")
        return
    if not isinstance(snapshots, list) or not snapshots:
        out["errors"].append("snapshots 목록 누락 또는 비어 있음")
        return
    labels = [tenor_label(t) for t in tenors]
    if all(labels) and len(set(labels)) != len(labels):
        out["errors"].append("만기 이름 중복")
    date_map, numeric_at_date = defaultdict(list), {}
    invalid_dates, invalid_rates, bad_shape, empty_days = 0, 0, 0, 0
    example = []
    for snap in snapshots:
        if not isinstance(snap, dict):
            bad_shape += 1
            continue
        d = parse_day(snap.get("date"))
        if d is None:
            invalid_dates += 1
            continue
        raw_rates, why = rates_signature(snap.get("rates"), tenors)
        if why:
            bad_shape += 1
            if len(example) < 3:
                example.append(f"{d}: {why}")
            continue
        if d > out["today"]:
            out["warnings"].append(f"미래 곡선 관측일 {d}")
        sig = []
        valid = 0
        for tenor, raw in raw_rates.items():
            if raw is None or str(raw).strip() in ("", "-", "."):
                sig.append((tenor, None))
                continue  # Legitimate absent tenor, especially historical dates.
            val = finite(raw)
            if val is None:
                invalid_rates += 1
                sig.append((tenor, "INVALID"))
            else:
                valid += 1
                sig.append((tenor, val))
        if not valid:
            empty_days += 1
        date_map[d].append(tuple(sorted(sig)))
        numeric_at_date[d] = valid
    if invalid_dates:
        out["errors"].append(f"곡선 관측일 형식 오류 {invalid_dates}건")
    if bad_shape:
        out["errors"].append(f"곡선 rates 구조/길이 오류 {bad_shape}건; 예: {'; '.join(example)}")
    if invalid_rates:
        out["warnings"].append(f"유효하지 않은 만기 금리 값 {invalid_rates}건")
    if empty_days:
        out["warnings"].append(f"모든 만기 값이 비어 있는 날짜 {empty_days}건")
    duplicates = sum(len(v) > 1 for v in date_map.values())
    conflicts = sum(len({repr(x) for x in v}) > 1 for v in date_map.values())
    if conflicts:
        out["errors"].append(f"동일 날짜 곡선 값 충돌 {conflicts}건")
    elif duplicates:
        out["warnings"].append(f"중복 곡선 관측일 {duplicates}건")
    if not date_map:
        out["errors"].append("유효한 곡선 관측일 없음")
        return
    latest = max(date_map)
    count_today = numeric_at_date.get(latest, 0)
    out["notes"].append(f"{len(tenors)}개 만기 / {len(snapshots)}일 / 최신 관측일 {latest} (유효 금리 {count_today}개)")
    as_of = check_date(data.get("as_of"), "as_of", out)
    if as_of and as_of != latest:
        out["warnings"].append(f"곡선 as_of {as_of} ≠ 마지막 snapshot {latest}")
    if count_today == 0:
        out["errors"].append("최신 수익률곡선에 유효 금리 없음")
    elif count_today < max(1, len(tenors) // 2):
        out["warnings"].append(f"최신 수익률곡선 만기 데이터 부족: {count_today}/{len(tenors)}")
    # Only advisory. Last curve observation can lag due to exchanges/holidays.
    if (out["today"] - latest).days > max_age:
        out["warnings"].append(f"곡선 마지막 관측일 {latest}: 발표/휴일 확인 필요")


def check_fed_target(data, out):
    if not isinstance(data, dict):
        out["errors"].append("Fed 정책금리 최상위 객체 오류")
        return
    rows = data.get("points")
    if not isinstance(rows, list) or not rows:
        out["errors"].append("Fed 정책금리 points 누락 또는 비어 있음")
        return
    dmap, invalid, inversions, missing = defaultdict(list), 0, 0, 0
    for r in rows:
        if not isinstance(r, dict):
            invalid += 1
            continue
        day = parse_day(r.get("date"))
        if day is None:
            invalid += 1
            continue
        lower, upper = finite(r.get("lower")), finite(r.get("upper"))
        if lower is None or upper is None:
            missing += 1
        elif lower > upper:
            inversions += 1
        dmap[day].append((lower, upper))
    if invalid:
        out["errors"].append(f"Fed 시계열 날짜/형식 오류 {invalid}건")
    if missing:
        out["warnings"].append(f"상·하한 숫자 검증 불가 관측치 {missing}건")
    if inversions:
        out["errors"].append(f"Fed 하한 > 상한 {inversions}건")
    conflicts = sum(len(set(v)) > 1 for v in dmap.values())
    duplicates = sum(len(v) > 1 for v in dmap.values())
    if conflicts:
        out["errors"].append(f"Fed 동일 날짜 금리 범위 충돌 {conflicts}건")
    elif duplicates:
        out["warnings"].append(f"Fed 중복 관측일 {duplicates}건")
    if not dmap:
        out["errors"].append("Fed 유효 관측일 없음")
        return
    latest = max(dmap)
    low, high = finite(data.get("lower")), finite(data.get("upper"))
    if low is None or high is None or low > high:
        out["errors"].append("Fed 최신 상한·하한 메타데이터 오류")
    as_of = check_date(data.get("as_of"), "as_of", out)
    if as_of and as_of != latest:
        out["warnings"].append(f"Fed as_of {as_of} ≠ 시계열 마지막 날짜 {latest}")
    latest_obs = dmap[latest][-1]
    if None not in latest_obs and low is not None and high is not None:
        if abs(latest_obs[0] - low) > 0.011 or abs(latest_obs[1] - high) > 0.011:
            out["warnings"].append(f"상단 최신 범위 {low}~{high}% ≠ 마지막 시계열 {latest_obs[0]}~{latest_obs[1]}%")
    change = data.get("last_change")
    if isinstance(change, dict):
        check_date(change.get("date"), "last_change.date", out)
        for k in ("lower_bp", "upper_bp"):
            if k in change and finite(change[k]) is None:
                out["warnings"].append(f"last_change.{k} 비수치")
    else:
        out["warnings"].append("last_change 구조 확인 필요")
    out["notes"].append(f"Fed 상·하한 시계열 {len(rows)}행 / 최신 {latest} / {low}~{high}%")


def compare_change(before, after, change_bp, action, label, out):
    x, y, bp = finite(before), finite(after), finite(change_bp)
    if x is None or y is None or bp is None:
        return
    calculated = (y - x) * 100.0
    if abs(calculated - bp) > 1.01:
        out["warnings"].append(f"{label}: 계산 {calculated:+.1f}bp ≠ change_bp {bp:+.1f}bp")
    if action == "hold" and (abs(bp) > 0.1 or abs(y - x) > 0.01):
        out["warnings"].append(f"{label}: 동결인데 금리 변경으로 기록됨")
    if action in ("hike", "raise") and bp < 0:
        out["warnings"].append(f"{label}: 인상인데 change_bp가 음수")
    if action in ("cut", "lower") and bp > 0:
        out["warnings"].append(f"{label}: 인하인데 change_bp가 양수")


def check_bok_decision(data, out):
    if not isinstance(data, dict) or not isinstance(data.get("latest_confirmed"), dict):
        out["errors"].append("한국은행 latest_confirmed 누락/형식 오류")
        return
    m = data["latest_confirmed"]
    check_date(m.get("date"), "latest_confirmed.date", out)
    before = check_rate(m.get("before"), "latest_confirmed.before", out)
    after = check_rate(m.get("after"), "latest_confirmed.after", out)
    bp = check_rate(m.get("change_bp"), "latest_confirmed.change_bp", out)
    action = str(m.get("action", "")).lower()
    if not action:
        out["warnings"].append("latest_confirmed.action 누락")
    compare_change(before, after, bp, action, "한국은행 결정", out)
    url = m.get("statement_url")
    if not isinstance(url, str) or not url.startswith("https://"):
        out["warnings"].append("한국은행 공식 발표문 URL 확인 필요")
    out["notes"].append(f"최근 등록 결정 {m.get('date')} / {action} / {before}→{after}%")
    out["notes"].append("저장된 공식 발표·ECOS 이력 일치 검사; 실제 최신 발표 여부는 수집기에서 별도 확인")


# ML_V43051_FOMC_PENDING — stored announcement vs. official FRED observations.
def check_bok_rba_pending(data,out,data_dir,bank):
    if 'pending_meeting' not in data:return
    try:
        p=data['pending_meeting']; m=data['latest_confirmed' if bank=='BOK' else 'latest_meeting']; today=out['today']
        def day(v):
            d=parse_day(v)
            if not isinstance(v,str) or d is None or str(d)!=v:raise ValueError('date')
            return d
        d,a,old=(day(p['date']),day(p['series_as_of']),day(m['date']))
        if not old<d<=today or a>today or p['effective_date'] is not None or 'first_verified_at_utc' in p:raise ValueError('chronology or unverified timestamp')
        if any(type(p[k]) not in (float,int) or not math.isfinite(p[k]) for k in ('before','after','change_bp')):raise ValueError('number shape')
        b,c,bp=(p[k] for k in ('before','after','change_bp'))
        if not (0<=b<=20 and 0<=c<=20 and 0<abs(bp)<=200 and abs((c-b)*100-bp)<.001 and abs(b-m['after'])<.001 and ((p['action']=='hike' and bp>0) or (p['action']=='cut' and bp<0))):raise ValueError('transition')
        if bank=='BOK':
            if not re.fullmatch(r'https://www\.bok\.or\.kr/portal/bbs/P0000559/view\.do\?nttId=\d{4,15}&menuNo=200690',p['statement_url']) or not d-timedelta(days=7)<=a<=d+timedelta(days=7):raise ValueError('BOK official URL or observation window')
            policy=json.loads((data_dir/'bok_rate.json').read_text(encoding='utf-8-sig'))
            if policy.get('series')!='BOK' or policy.get('country')!='KR':raise ValueError('ECOS identity')
        else:
            u=re.fullmatch(r'https://www\.rba\.gov\.au/media-releases/(20\d{2})/mr-(\d{2})-\d{2}\.html',p['statement_url'])
            if not u or u[1]!=str(d.year) or u[2]!=d.strftime('%y') or a>d or a<day(data['last_change_decision']['effective_date']) or not d<day(data['next_scheduled_meeting_start'])<=day(data['next_scheduled_decision_date']):raise ValueError('RBA official URL or schedule')
            policy=json.loads((data_dir/'rba_policy.json').read_text(encoding='utf-8-sig'))
            if policy.get('series')!='RBA_POLICY' or policy.get('country')!='AU':raise ValueError('RBA series identity')
        rows=policy['points']; matching=[r for r in rows if r['date']==str(a)]
        if len(matching)!=1 or abs(float(matching[0]['value'])-b)>=.001:raise ValueError('saved baseline not found')
        if today>d+timedelta(days=7) or abs(float(rows[-1]['value'])-b)>=.001 or (bank=='RBA' and day(rows[-1]['date'])>d) or (bank=='BOK' and any(abs(float(r['value'])-b)>=.001 for r in rows if r['date']>=str(old))):
            out['warnings'].append(bank+' pending announcement needs reconfirmation against series/date')
        out['notes'].append(f'{bank} official announcement {d} / {p["action"]} / {b}→{c}% ({bp:+g}bp); effective date not independently established; series as of {a}; pending')
    except (KeyError,TypeError,ValueError,IndexError,OSError,OverflowError) as exc:
        out['errors'].append(bank+' pending: '+str(exc)[:120])


def check_fomc_pending(data,out,data_dir):
    if not isinstance(data,dict):return
    errors,warnings=out['errors'],out['warnings']
    latest=data.get('latest_meeting')
    if not isinstance(latest,dict):return
    def day(x):
        d=parse_day(x)
        return d if isinstance(x,str) and d and str(d)==x else None
    def num(x):return isinstance(x,(int,float)) and not isinstance(x,bool) and math.isfinite(x)
    def close(x,y):return num(x) and num(y) and abs(x-y)<.0001
    def rng(lo,hi):return num(lo) and num(hi) and 0<=lo<hi<=25 and hi-lo<=1
    def url(d,suffix):return 'https://www.federalreserve.gov/newsevents/pressreleases/monetary'+d.strftime('%Y%m%d')+suffix+'.htm'
    def same_pair(row,lo,hi):return isinstance(row,dict) and close(row.get('lower'),lo) and close(row.get('upper'),hi)
    try:
        fed=json.loads((data_dir/'fed_target.json').read_text(encoding='utf-8'))
        rows=fed['points']; last=rows[-1]; obs=day(last['date'])
        if not obs or fed.get('as_of')!=last['date'] or not same_pair(last,fed.get('lower'),fed.get('upper')):
            raise ValueError('invalid FRED latest metadata')
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError) as exc:
        errors.append('FOMC FRED evidence unavailable: '+str(exc)[:100]);return
    if 'pending_meeting' not in data:
        if not same_pair(last,latest.get('lower'),latest.get('upper')):
            # A collector may fail after FRED advances. Do not roll back valid FRED or unrelated series.
            warnings.append('FOMC verified snapshot and latest FRED range differ; official decision recheck required')
        return
    p=data['pending_meeting']
    if not isinstance(p,dict):errors.append('FOMC pending meeting invalid');return
    d,e,n,f,old=(day(x) for x in (p.get('date'),p.get('effective_date'),p.get('next_scheduled_decision_date'),p.get('fred_as_of'),latest.get('date')))
    lo,hi,bl,bh,bp=(p.get(k) for k in ('lower','upper','before_lower','before_upper','change_bp'))
    a=p.get('action')
    ok=bool(d and e and n and f and old and old<d<=out['today'] and n>d and f<e and 0<=(e-d).days<=7 and (d-f).days<=7 and rng(lo,hi) and rng(bl,bh) and close(bl,latest.get('lower')) and close(bh,latest.get('upper')) and close((lo-bl)*100,bp) and close((hi-bh)*100,bp) and ((a=='hike' and bp>0) or (a=='cut' and bp<0)) and p.get('statement_url')==url(d,'a') and p.get('implementation_url')==url(d,'a1') and 'first_verified_at_utc' not in p)
    if not ok:errors.append('FOMC pending evidence invalid (date/range/action/official links)');return
    # Verify the prior observed value at the stored reference date, not a synthetic point.
    evidence=[r for r in rows if r.get('date')==str(f)]
    if len(evidence)!=1 or not same_pair(evidence[0],bl,bh):
        warnings.append('FOMC pending reference no longer matches FRED history; recheck required');return
    if obs<f or obs>=e or not same_pair(last,bl,bh):
        warnings.append('FOMC pending snapshot needs recheck against updated FRED; do not treat as confirmed');return
    if (out['today']-e).days>4:
        warnings.append('FOMC pending delay exceeded safety window; manual recheck required');return
    out['notes'].append(f'FOMC announcement verified separately: {d} / {a} / {lo}~{hi}% ({bp:+g}bp), effective {e}; FRED pending, as of {obs}; next {n}')
    out['notes'].append('Pending is not a new FRED observation or fully verified meeting.')


def check_fomc_decision(data, out):
    if not isinstance(data, dict):
        out["errors"].append("FOMC 최상위 객체 오류")
        return
    latest, change = data.get("latest_meeting"), data.get("last_change_meeting")
    if not isinstance(latest, dict) or not isinstance(change, dict):
        out["errors"].append("FOMC 최근 회의/마지막 변경 회의 구조 누락")
        return
    ld = check_date(latest.get("date"), "latest_meeting.date", out)
    cd = check_date(change.get("date"), "last_change_meeting.date", out)
    check_date(change.get("effective_date"), "last_change_meeting.effective_date", out)
    checked = check_date(data.get("checked_on"), "checked_on", out)
    scheduled = data.get("next_scheduled_decision_date")
    if scheduled is not None:
        sd = check_date(scheduled, "next_scheduled_decision_date", out, allow_future=True)
        if sd and checked and sd < checked:
            out["warnings"].append(f"다음 회의일 {sd}이 점검일 {checked}보다 과거임")
    if cd and ld and cd > ld:
        out["errors"].append("마지막 변경 회의일이 최근 회의일보다 미래")
    lo = check_rate(latest.get("lower"), "latest_meeting.lower", out)
    hi = check_rate(latest.get("upper"), "latest_meeting.upper", out)
    if lo is not None and hi is not None and lo > hi:
        out["errors"].append("최근 FOMC 금리 하한이 상한보다 큼")
    action = str(latest.get("action", "")).lower()
    bp = finite(latest.get("change_bp"))
    if bp is None:
        out["warnings"].append("latest_meeting.change_bp 숫자 확인 필요")
    elif action == "hold" and abs(bp) > 0.1:
        out["warnings"].append("최근 FOMC 동결 결정의 change_bp가 0이 아님")
    b_lo, a_lo = finite(change.get("before_lower")), finite(change.get("after_lower"))
    b_hi, a_hi = finite(change.get("before_upper")), finite(change.get("after_upper"))
    for start, end, prefix in ((b_lo, b_hi, "변경 전"), (a_lo, a_hi, "변경 후")):
        if start is None or end is None:
            out["warnings"].append(f"FOMC {prefix} 상·하한 수치 확인 필요")
        elif start > end:
            out["errors"].append(f"FOMC {prefix} 하한이 상한보다 큼")
    cb = finite(change.get("change_bp"))
    if cb is not None:
        compare_change(b_lo, a_lo, cb, str(change.get("action", "")).lower(), "FOMC 하한 변동", out)
        compare_change(b_hi, a_hi, cb, str(change.get("action", "")).lower(), "FOMC 상한 변동", out)
    else:
        out["warnings"].append("FOMC last_change_meeting.change_bp 숫자 확인 필요")
    for target, obj in (("latest_meeting", latest), ("last_change_meeting", change)):
        url = obj.get("statement_url")
        if not isinstance(url, str) or not url.startswith("https://"):
            out["warnings"].append(f"{target}.statement_url 확인 필요")
    if checked and ld and checked < ld:
        out["warnings"].append("점검일이 최근 FOMC 회의일보다 빠름")
    out["notes"].append(f"최근 FOMC 회의 {latest.get('date')} / 범위 {lo}~{hi}% / 확인일 {data.get('checked_on')}")
    out["notes"].append("실제 정책 발표의 완전성·최신성은 공식 사이트 대조가 필요함")



# ML_V4305_RBA_DECISION — official decision/calendar evidence and effective-date history.
def check_rba_decision(data,out,data_dir):
    errors,warnings=out['errors'],out['warnings']; today=out['today']
    if not isinstance(data,dict) or data.get('series')!='RBA_DECISION' or data.get('country')!='AU':
        errors.append('RBA decision identity invalid');return
    def day(s):
        d=parse_day(s)
        return d if isinstance(s,str) and d and str(d)==s else None
    def close(a,b):return abs(a-b)<.001
    def meeting(m,label):
        if not isinstance(m,dict):errors.append(label+' missing');return False
        d,e=day(m.get('date')),day(m.get('effective_date')); a=m.get('action')
        b,c,bp=(finite(m.get(k)) for k in ('before','after','change_bp'))
        u=re.fullmatch(r'https://www\.rba\.gov\.au/media-releases/(20\d{2})/mr-(\d{2})-\d{2}\.html',str(m.get('statement_url','')))
        ok=bool(d and e and d<=today and e<=today and u and u[1]==str(d.year) and u[2]==d.strftime('%y') and None not in (b,c,bp))
        if ok:
            ok=all(isinstance(m[k],(int,float)) and not isinstance(m[k],bool) for k in ('before','after','change_bp')) and 0<=b<=20 and 0<=c<=20 and abs(bp)<=200 and close((c-b)*100,bp) and ((a=='hold' and close(bp,0) and e<=d) or (a in ('hike','cut') and (bp>0 if a=='hike' else bp<0) and 0<=(e-d).days<=7))
        if 'first_verified_at_utc' in m:
            try:
                t=datetime.strptime(m['first_verified_at_utc'],'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
                if not d or t.date()<d-timedelta(days=1) or t>datetime.now(timezone.utc)+timedelta(minutes=5):ok=False
            except (ValueError,TypeError):ok=False
        if not ok:errors.append(label+' invalid date/action/rate/official URL/timestamp')
        return bool(ok)
    m,c=data.get('latest_meeting'),data.get('last_change_decision')
    if not (meeting(m,'RBA latest_meeting') & meeting(c,'RBA last_change_decision')):return
    md,cd,eff,start,nxt=(day(v) for v in (m['date'],c['date'],c['effective_date'],data.get('next_scheduled_meeting_start'),data.get('next_scheduled_decision_date')))
    if data.get('calendar_url')!='https://www.rba.gov.au/schedules-events/board-meeting-schedules.html' or data.get('source_url')!='https://www.rba.gov.au/monetary-policy/int-rate-decisions/'+str(md.year)+'/':errors.append('RBA official calendar/index URL invalid')
    if c['action']=='hold' or cd>md or m['effective_date']!=c['effective_date'] or not close(m['after'],c['after']) or not start or not nxt or not md<start<=nxt or (nxt-start).days>7:
        errors.append('RBA decision/effective/next meeting chronology inconsistent');return
    if m['action']=='hold':
        if cd>=md or eff>md:errors.append('RBA hold precedes or coincides with last change decision')
    elif any(m[k]!=c[k] for k in ('date','action','before','after','change_bp','effective_date','statement_url')):errors.append('RBA latest change differs from last change decision')
    if nxt<=today:warnings.append('RBA scheduled meeting reached: latest statement requires reconfirmation')
    try:
        policy=json.loads((data_dir/'rba_policy.json').read_text(encoding='utf-8-sig'))
        if policy.get('series')!='RBA_POLICY' or policy.get('country')!='AU' or policy.get('frequency')!='policy_effective_dates':raise ValueError('policy identity')
        rows=policy['points']; dates=[day(p['date']) for p in rows]; vals=[finite(p['value']) for p in rows]
        if len(rows)<2 or None in dates or None in vals or dates!=sorted(set(dates)) or dates[-1]>today or policy.get('as_of')!=str(dates[-1]) or any(not 0<=v<=20 for v in vals):raise ValueError('policy chronology/rates invalid')
        changes=[i for i in range(1,len(rows)) if not close(vals[i],vals[i-1])]
        matches=[i for i in changes if dates[i]==eff]
        if len(matches)!=1:errors.append('RBA historical change effective date absent in policy history')
        else:
            i=matches[0]
            if not close(vals[i-1],c['before']) or not close(vals[i],c['after']):errors.append('RBA historical decision does not match policy history')
            elif changes[-1]!=i or not close(vals[-1],m['after']):warnings.append('RBA policy history newer than saved decision: latest meeting pending')
        if m['action']=='hold':
            at=[v for d,v in zip(dates,vals) if d<=md]
            if not at or not close(at[-1],m['after']):errors.append('RBA hold does not match historical policy rate')
        # A hold may be announced a day before the official table row; F1 fallback
        # may publish only change dates. Never require a fabricated hold observation.
        out['notes'].append(f'RBA latest official policy record {dates[-1]} (not necessarily a change date)')
    except (OSError,ValueError,TypeError,KeyError,IndexError) as exc:
        errors.append('RBA policy cross-check failed: '+str(exc)[:100])
    out['notes'].append(f"RBA verified meeting {m['date']} / {m['action']} / {m['after']}%; last change {c['date']} (effective {eff}); next {start} ~ {nxt}")
    out['notes'].append('Stored evidence only; upstream authenticity/freshness checked by separate collector')


def check_ecb_dfr(data, out):
    # ECB official policy effective dates, not daily market observations.
    if not isinstance(data,dict) or data.get('series')!='ECB_DFR' or data.get('country')!='EA':
        out['errors'].append('ECB DFR series/country identifier invalid');return
    if data.get('frequency')!='policy_effective_dates':
        out['errors'].append('ECB DFR frequency must be effective dates')
    rows=data.get('points')
    if not isinstance(rows,list) or len(rows)<18:
        out['errors'].append('ECB DFR historical points missing/too short');return
    dates=[]
    for p in rows:
        if not isinstance(p,dict) or not isinstance(p.get('date'),str):
            out['errors'].append('ECB DFR point shape invalid');return
        raw=p['date'];d=parse_day(raw);value=finite(p.get('value'))
        if d is None or len(raw)!=10 or value is None or not -5<=value<=20:
            out['errors'].append('ECB DFR date/rate invalid');return
        dates.append(d)
    if dates!=sorted(set(dates)):
        out['errors'].append('ECB DFR dates unsorted or duplicate')
    if dates[0]>out['today']-timedelta(days=3650):
        out['errors'].append('ECB DFR history shorter than ten years')
    if dates[-1]>out['today']:
        out['errors'].append('ECB DFR future effective date')
    if str(dates[-1])!=data.get('as_of'):
        out['errors'].append('ECB DFR as_of mismatch')
    last=data.get('last_change')
    if isinstance(last,dict):
        before,after,bp=finite(last.get('before')),finite(last.get('after')),finite(last.get('change_bp'))
        if None in (before,after,bp) or abs((after-before)*100-bp)>.02 or str(last.get('date')) not in {str(d) for d in dates}:
            out['errors'].append('ECB DFR last_change inconsistency')
    else:out['warnings'].append('ECB DFR last_change missing')
    if not str(data.get('source_url','')).startswith('https://data.ecb.europa.eu/'):
        out['warnings'].append('ECB official source link requires review')
    out['notes'].append(f'ECB DFR policy history {len(rows)} changes / {dates[0]} to {dates[-1]} / latest {rows[-1]["value"]}%')
    out['notes'].append('This audit validates stored data structure, not upstream announcement freshness')


# ML_V4303_ECB_DECISION — stored evidence and effective-date cross-check.
def check_ecb_decision(data, out, data_dir):
    errors=out['errors']; warnings=out['warnings']
    if not isinstance(data,dict) or data.get('series')!='ECB_MEETING' or data.get('country')!='EA':
        errors.append('ECB decision identity invalid'); return
    if data.get('calendar_url')!='https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html':
        errors.append('ECB calendar URL invalid')
    def day(raw):
        d=parse_day(raw)
        return d if isinstance(raw,str) and d and str(d)==raw else None
    def meeting(m,label):
        if not isinstance(m,dict): errors.append(label+' missing'); return False
        d=day(m.get('date')); eff=day(m.get('effective_date')); a=m.get('action')
        b,c,bp=(finite(m.get(k)) for k in ('before','after','change_bp'))
        u=re.fullmatch(r'https://www\.ecb\.europa\.eu/press/pr/date/(20\d{2})/html/ecb\.mp(\d{6})~[a-f0-9]+\.en\.html',str(m.get('statement_url','')))
        ok=bool(d and d<=out['today'] and u and u[1]==str(d)[:4] and u[2]==d.strftime('%y%m%d') and None not in (b,c,bp))
        if ok:
            ok=(-5<=b<=20 and -5<=c<=20 and abs(bp)<=200 and abs((c-b)*100-bp)<.001 and ((a=='hold' and abs(bp)<.001 and 'effective_date' in m and m['effective_date'] is None) or (a in ('hike','cut') and (bp>0 if a=='hike' else bp<0) and eff and d<=eff<=out['today'] and (eff-d).days<=14)))
        stamp=m.get('first_verified_at_utc')
        if stamp is not None:
            try:
                t=datetime.strptime(stamp,'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
                if not d or t.date()<d-timedelta(days=1) or t>datetime.now(timezone.utc)+timedelta(minutes=5): ok=False
            except (TypeError,ValueError): ok=False
        if not ok: errors.append(label+' invalid date/action/rate/link/timestamp')
        return ok
    m=data.get('latest_confirmed'); c=data.get('last_change_decision')
    if not (meeting(m,'latest_confirmed') & meeting(c,'last_change_decision')): return
    md,cd,eff,nxt=day(m['date']),day(c['date']),day(c['effective_date']),day(data.get('next_meeting'))
    if c['action']=='hold' or cd>md or not nxt or nxt<=md or abs(float(m['after'])-float(c['after']))>.001:
        errors.append('ECB meeting chronology/last change/next meeting inconsistent'); return
    if m['action']=='hold':
        if eff>md: errors.append('ECB hold precedes previous change effective date')
    elif any(m[k]!=c[k] for k in ('date','action','before','after','change_bp','effective_date','statement_url')):
        errors.append('ECB latest change differs from last change decision')
    if nxt<=out['today']: warnings.append('ECB scheduled meeting reached: latest release requires reconfirmation')
    try:
        policy=json.loads((data_dir/'ecb_dfr.json').read_text(encoding='utf-8-sig'))
        if policy.get('series')!='ECB_DFR' or policy.get('country')!='EA': raise ValueError('DFR identity')
        rows=policy['points']; changes=[(a,b) for a,b in zip(rows,rows[1:]) if float(a['value'])!=float(b['value'])]
        matched=[(a,b) for a,b in changes if day(b['date'])==eff]
        if len(matched)!=1 or abs(float(matched[0][0]['value'])-float(c['before']))>.001 or abs(float(matched[0][1]['value'])-float(c['after']))>.001:
            errors.append('ECB historical decision does not match DFR effective date')
        elif changes[-1][1]['date']!=str(eff) or abs(float(rows[-1]['value'])-float(m['after']))>.001:
            # A later verified rate change must not roll back unrelated series just because the statement is pending.
            warnings.append('ECB DFR newer than saved decision: latest meeting pending')
        check_single_policy_pending(data,out,rows,'ECB')
        if m['action']=='hold':
            at=[p for p in rows if day(p['date'])<=md]
            if not at or abs(float(at[-1]['value'])-float(m['after']))>.001: errors.append('ECB hold does not match historical DFR')
    except (OSError,ValueError,TypeError,KeyError,IndexError) as exc:
        errors.append('ECB DFR cross-check failed: '+str(exc)[:100])
    out['notes'].append(f"ECB verified meeting {m['date']} / {m['action']} / {m['after']}%; last change {c['date']} (effective {c['effective_date']}); next {nxt}")
    out['notes'].append('Stored evidence only; upstream authenticity/freshness checked by separate collector')


# V4.30.7.4a: validate stored announcement separately from verified effective/observed rate.
def check_single_policy_pending(data,out,rows,bank):
    if 'pending_meeting' not in data:return
    p=data['pending_meeting']; m=data['latest_confirmed']; today=out['today']
    def fail(msg):out['errors'].append(bank+' pending: '+msg)
    try:
        if not isinstance(p,dict):raise ValueError('shape')
        def day(v):
            d=parse_day(v)
            if not isinstance(v,str) or d is None or str(d)!=v:raise ValueError('date')
            return d
        d,e,a,n=(day(p['date']),day(p['effective_date']),day(p['series_as_of']),day(data['next_meeting']))
        if not day(m['date'])<d<=today or not d<=e<=d+timedelta(days=14 if bank=='ECB' else 30) or not a<e or n<=d:raise ValueError('chronology')
        if any(type(p[k]) not in (float,int) or not math.isfinite(p[k]) for k in ('before','after','change_bp')):raise ValueError('numeric shape')
        b,c,bp=(p[k] for k in ('before','after','change_bp'))
        if not (-5<=b<=20 and -5<=c<=20 and 0<abs(bp)<=200 and abs((c-b)*100-bp)<.001 and abs(b-m['after'])<.001 and ((p['action']=='hike' and bp>0) or (p['action']=='cut' and bp<0))):raise ValueError('transition')
        if 'first_verified_at_utc' in p:raise ValueError('unverified timestamp')
        if bank=='ECB':
            u=re.fullmatch(r'https://www\.ecb\.europa\.eu/press/pr/date/(20\d{2})/html/ecb\.mp(\d{6})~[a-f0-9]+\.en\.html',p['statement_url'])
        else:
            u=re.fullmatch(r'https://www\.boj\.or\.jp/en/mopo/mpmdeci/mpr_(20\d{2})/k(\d{6})[a-z]\.pdf',p['statement_url'])
            if p['previous_statement_url']!=m['statement_url'] or not d<day(data['next_meeting_start'])<=n or a<day(m['date']) or (d-a).days>14:raise ValueError('BOJ prior or next meeting')
        if not u or u[1]!=str(d.year) or u[2]!=d.strftime('%y%m%d'):raise ValueError('official statement URL')
        matching=[r for r in rows if r['date']==str(a)]
        if len(matching)!=1 or abs(float(matching[0]['value'])-b)>=.001:raise ValueError('saved baseline not found')
        if day(rows[-1]['date'])>=e or abs(float(rows[-1]['value'])-b)>=.001 or today>e+timedelta(days=7):
            out['warnings'].append(bank+' pending announcement needs reconfirmation against latest series/date')
        out['notes'].append(f"{bank} official announcement {d} / {p['action']} / {b}→{c}% ({bp:+g}bp); effective {e}; recorded series as of {a}; not yet fully verified")
    except (KeyError,TypeError,ValueError,IndexError,OverflowError) as exc:fail(str(exc))


# ML_V4304_BOJ_DECISION — stored evidence, document chronology and BIS cross-check.
def check_boj_decision(data,out,data_dir):
    errors,warnings=out['errors'],out['warnings']; today=out['today']
    if not isinstance(data,dict) or data.get('series')!='BOJ_MEETING' or data.get('country')!='JP':
        errors.append('BOJ decision identity invalid');return
    if data.get('calendar_url')!='https://www.boj.or.jp/en/mopo/mpmsche_minu/index.htm' or data.get('archive_url')!='https://www.boj.or.jp/en/mopo/mpmsche_minu/past.htm':
        errors.append('BOJ calendar/archive URL invalid')
    def day(s):
        d=parse_day(s)
        return d if isinstance(s,str) and d and str(d)==s else None
    patterns={'statement':r'/en/mopo/mpmdeci/mpr_(20\d{2})/k(\d{6})[a-z]\.pdf','opinions':r'/en/mopo/mpmsche_minu/opinion_(20\d{2})/opi(\d{6})\.pdf','minutes':r'/en/mopo/mpmsche_minu/minu_(20\d{2})/g(\d{6})\.pdf'}
    def pdf_day(url,kind):
        p=re.fullmatch(r'https://www\.boj\.or\.jp'+patterns[kind],str(url))
        if not p:return None
        try:d=datetime.strptime('20'+p[2],'%Y%m%d').date()
        except ValueError:return None
        return d if str(d.year)==p[1] else None
    def meeting(m,label):
        if not isinstance(m,dict):errors.append(label+' missing');return False
        d=day(m.get('date')); eff=day(m.get('effective_date')); a=m.get('action')
        b,c,bp=(finite(m.get(k)) for k in ('before','after','change_bp'))
        prev=pdf_day(m.get('previous_statement_url'),'statement')
        ok=bool(d and d<=today and pdf_day(m.get('statement_url'),'statement')==d and prev and prev<d and None not in (b,c,bp))
        if ok:
            ok=all(isinstance(m[k],(int,float)) and not isinstance(m[k],bool) for k in ('before','after','change_bp')) and -5<=b<=20 and -5<=c<=20 and abs(bp)<=200 and abs((c-b)*100-bp)<.001 and ((a=='hold' and abs(bp)<.001 and 'effective_date' in m and m['effective_date'] is None) or (a in ('hike','cut') and (bp>0 if a=='hike' else bp<0) and eff and d<=eff<=today and (eff-d).days<=30))
        if 'first_verified_at_utc' in m:
            try:
                t=datetime.strptime(m['first_verified_at_utc'],'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
                if not d or t.date()<d-timedelta(days=1) or t>datetime.now(timezone.utc)+timedelta(minutes=5):ok=False
            except (ValueError,TypeError):ok=False
        if not ok:errors.append(label+' invalid date/action/rate/official URL/timestamp')
        return bool(ok)
    m,c=data.get('latest_confirmed'),data.get('last_change_decision')
    if not (meeting(m,'BOJ latest_confirmed') & meeting(c,'BOJ last_change_decision')):return
    md,cd,eff,obs,nxt,start=(day(v) for v in (m['date'],c['date'],c['effective_date'],c.get('first_bis_observation_date'),data.get('next_meeting'),data.get('next_meeting_start')))
    if c['action']=='hold' or cd>md or not obs or not eff or not eff<=obs<=today or (obs-eff).days>7 or not nxt or not start or not md<start<=nxt or abs(m['after']-c['after'])>.001:
        errors.append('BOJ decision/effective/observation/next meeting chronology inconsistent');return
    if m['action']=='hold':
        if obs>=md:errors.append('BOJ hold precedes or coincides with last change observation')
    elif any(m[k]!=c[k] for k in ('date','action','before','after','change_bp','effective_date','statement_url','previous_statement_url')):
        errors.append('BOJ latest change differs from last change decision')
    if nxt<=today:warnings.append('BOJ scheduled meeting reached: latest statement requires reconfirmation')
    for kind in ('opinions','minutes'):
        doc=data.get('latest_'+kind); pending=data.get('next_'+kind)
        if not isinstance(doc,dict):errors.append('BOJ latest '+kind+' missing');continue
        dm,dr=day(doc.get('meeting_date')),day(doc.get('release_date'))
        if not dm or not dr or not dm<=dr<=today or dm>md or pdf_day(doc.get('url'),kind)!=dm:
            errors.append('BOJ latest '+kind+' invalid date or official PDF URL');continue
        if pending is not None:
            if not isinstance(pending,dict):errors.append('BOJ next '+kind+' invalid');continue
            pm,pr=day(pending.get('meeting_date')),day(pending.get('release_date'))
            if not pm or not pr or not dm<pm<=pr or pr<=dr or 'url' not in pending or pending['url'] is not None:
                errors.append('BOJ next '+kind+' invalid schedule or unpublished URL')
            elif pr<today:warnings.append('BOJ '+kind+' scheduled publication passed: verify link')
        out['notes'].append(f'BOJ {kind}: meeting {dm}, published {dr}')
    try:
        policy=json.loads((data_dir/'boj_policy.json').read_text(encoding='utf-8-sig'))
        if policy.get('series')!='BOJ_POLICY' or policy.get('country')!='JP':raise ValueError('BIS identity')
        rows=policy['points']; dates=[day(p['date']) for p in rows]; vals=[finite(p['value']) for p in rows]
        if not rows or None in dates or None in vals or dates!=sorted(set(dates)) or dates[-1]>today or policy.get('as_of')!=str(dates[-1]):raise ValueError('BIS chronology or rates invalid')
        changes=[i for i in range(1,len(rows)) if abs(vals[i]-vals[i-1])>=.001]
        matches=[i for i in changes if dates[i]==obs]
        if len(matches)!=1:errors.append('BOJ last change observation absent in BIS')
        else:
            i=matches[0]
            if not dates[i-1]<eff<=dates[i] or abs(vals[i-1]-c['before'])>=.001 or abs(vals[i]-c['after'])>=.001:errors.append('BOJ historical change does not match BIS')
            elif changes[-1]!=i or abs(vals[-1]-m['after'])>=.001:warnings.append('BIS newer than saved BOJ decision: latest meeting pending')
        check_single_policy_pending(data,out,rows,'BOJ')
        if dates[-1]<md:warnings.append('BIS observation precedes BOJ meeting: reconfirmation needed')
        if m['action']=='hold':
            at=[v for d,v in zip(dates,vals) if d<=md]
            if not at or abs(at[-1]-m['after'])>=.001:errors.append('BOJ hold does not match historical BIS')
    except (OSError,ValueError,TypeError,KeyError,IndexError) as exc:
        errors.append('BOJ BIS cross-check failed: '+str(exc)[:100])
    out['notes'].append(f"BOJ verified meeting {m['date']} / {m['action']} / {m['after']}%; last change {c['date']} (effective {eff}, BIS {obs}); next {start} ~ {nxt}")
    out['notes'].append('Stored evidence only; upstream authenticity/freshness checked by separate collector')


def check_estr(data, out, max_age):
    # ECB €STR time-index means the underlying transaction date, not publication day.
    if not isinstance(data, dict) or data.get('series') != 'ESTR' or data.get('country') != 'EA' or data.get('series_key') != 'EST.B.EU000A2X2A25.WT':
        out['errors'].append('ECB €STR series identity mismatch'); return
    if data.get('frequency') != 'daily_businessweek':
        out['errors'].append('ECB €STR frequency incorrect')
    rows=data.get('points')
    if not isinstance(rows, list) or len(rows)<500:
        out['errors'].append('ECB €STR daily history missing/too short'); return
    dates=[]; seen=set()
    for p in rows:
        if not isinstance(p, dict):
            out['errors'].append('ECB €STR observation shape invalid'); return
        raw=p.get('date'); day=parse_day(raw); val=finite(p.get('value'))
        if not isinstance(raw,str) or len(raw)!=10 or day is None or val is None or not -10<=val<=25:
            out['errors'].append('ECB €STR date or numerical rate invalid'); return
        if day in seen:
            out['errors'].append('ECB €STR duplicate date'); return
        dates.append(day);seen.add(day)
    if dates!=sorted(dates) or str(dates[0])!='2019-10-01':
        out['errors'].append('ECB €STR chronology or start date invalid')
    if str(dates[-1])!=data.get('as_of'):
        out['errors'].append('ECB €STR as_of differs from last trade date')
    if dates[-1]>out['today']:
        out['errors'].append('ECB €STR has a future observation')
    if not str(data.get('source_url','')).startswith('https://data.ecb.europa.eu/data/datasets/EST/'):
        out['warnings'].append('ECB €STR official source URL needs review')
    out['notes'].append(f'ECB €STR official underlying trade dates: {len(rows)} days / {dates[0]} ~ {dates[-1]} / {rows[-1]["value"]}%')
    check_age(out,dates[-1],max_age)

def check_bund10(data, out, max_age):
    # Bundesbank daily current 10Y Bund. Not the euro area's joint debt.
    if not isinstance(data, dict) or any(data.get(k)!=v for k,v in {
        'series':'BUND10','country':'DE',
        'series_key':'BBSSY.D.REN.EUR.A630.000000WT1010.A',
        'frequency':'daily_businessweek','unit':'percent_per_annum'
    }.items()):
        out['errors'].append('Bundesbank official series identity/unit invalid'); return
    pts=data.get('points')
    if not isinstance(pts,list) or len(pts)<1200:
        out['errors'].append('Bundesbank official history missing/short'); return
    dates=[]; seen=set()
    for p in pts:
        if not isinstance(p,dict):
            out['errors'].append('Bundesbank record type invalid'); return
        raw=p.get('date'); day=parse_day(raw); rate=finite(p.get('value'))
        if not isinstance(raw,str) or len(raw)!=10 or day is None or str(day)!=raw or rate is None or not -15<=rate<=25:
            out['errors'].append('Bundesbank date or rate invalid'); return
        if day in seen:
            out['errors'].append('Bundesbank duplicate date'); return
        seen.add(day);dates.append(day)
    if dates!=sorted(dates) or str(dates[0])>'2018-01-01' or data.get('as_of')!=str(dates[-1]):
        out['errors'].append('Bundesbank chronology or coverage mismatch')
    if dates[-1]>out['today']:
        out['errors'].append('Bundesbank future observation')
    out['notes'].append(f'Bundesbank current 10Y Bund: {len(pts)} official dates / {dates[0]} ~ {dates[-1]} / {pts[-1]["value"]}%')
    check_age(out,dates[-1],max_age)

# ML_V4262_LPR_CN_AUDIT: validate *both* monthly LPR rates, never generic value.
def check_lpr_cn(data, out, max_age):
    if not isinstance(data, dict) or data.get("series") != "LPR_CN" or data.get("country") != "CN":
        out["errors"].append("LPR series/country 식별자 오류")
        return
    if data.get("frequency") != "monthly_announcement_only" or data.get("unit") != "percent_per_annum":
        out["errors"].append("LPR 발표주기/금리 단위 오류")
    rows = data.get("points")
    if not isinstance(rows, list) or len(rows) < 2:
        out["errors"].append("LPR 월별 관측값 points 부족/형식 오류")
        return

    dates = []
    seen_dates = set()
    months = set()
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            out["errors"].append(f"LPR points[{i}] 객체 형식 오류")
            continue
        raw_day = row.get("date")
        day = parse_day(raw_day)
        if not isinstance(raw_day, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_day) or day is None or str(day) != raw_day:
            out["errors"].append(f"LPR points[{i}] 발표일 형식 오류")
            continue
        if day > out["today"]:
            out["errors"].append(f"LPR 미래 발표일: {day}")
        if day in seen_dates:
            out["errors"].append(f"LPR 중복 발표일: {day}")
        seen_dates.add(day)
        month = (day.year, day.month)
        if month in months:
            out["errors"].append(f"LPR 동일 월 발표 중복: {day}")
        months.add(month)
        dates.append(day)
        for key in ("lpr_1y", "lpr_5y_plus"):
            raw = row.get(key)
            rate = finite(raw)
            if not isinstance(raw, (int, float)) or isinstance(raw, bool) or rate is None or not 0 < rate < 15:
                out["errors"].append(f"LPR {day} {key}: 금리 누락/비정상 값")

    if not dates:
        out["errors"].append("LPR 유효 발표일 없음")
        return
    if dates != sorted(dates):
        out["errors"].append("LPR 발표일이 오름차순이 아님")
    month_ids = {d.year * 12 + d.month for d in dates}
    missing_months = max(month_ids) - min(month_ids) + 1 - len(month_ids)
    if missing_months > 0:
        out["errors"].append(f"LPR 월별 발표 기록 누락: {missing_months}개월")

    first, last = min(dates), max(dates)
    first_meta = check_date(data.get("start_date"), "LPR start_date", out)
    last_meta = check_date(data.get("as_of"), "LPR as_of", out)
    if first_meta and first_meta != first:
        out["errors"].append(f"LPR start_date {first_meta} != 최초 발표 {first}")
    if last_meta and last_meta != last:
        out["errors"].append(f"LPR as_of {last_meta} != 최신 발표 {last}")
    # Monthly data is not daily data; warn only when a new monthly release is overdue.
    if (out["today"] - last).days > 50:
        out["warnings"].append(f"LPR 최신 발표일 {last}: 월별 갱신 지연 확인")
    if not out["errors"]:
        latest_row = rows[dates.index(last)]
        out["notes"].append(
            f"LPR 1년·5년 이상 각각 {len(rows)}개 월별 발표값 검증 / "
            f"{first} ~ {last} / {latest_row['lpr_1y']:.2f}% · {latest_row['lpr_5y_plus']:.2f}%"
        )

# ML_V4306_PBOC_DOCUMENTS: metadata only; no rate or decision inferred.
def check_pboc_documents(data,out):
    from calendar import monthrange
    errors=out['errors']; today=out['today']
    base='https://www.pbc.gov.cn/zhengcehuobisi/125207/'
    indexes={'report':base+'125227/125957/index.html','meeting':base+'3870933/3870936/index.html'}
    def day(v):
        d=parse_day(v)
        return d if isinstance(v,str) and d and str(d)==v else None
    def official(v,suffix,index=None):
        return isinstance(v,str) and bool(re.fullmatch(r'https://www\.pbc\.gov\.cn/[A-Za-z0-9_/-]+\.(html|pdf)',v)) and v.endswith(suffix) and (index is None or (v.startswith(index[:-len('index.html')]) and v!=index))
    if not isinstance(data,dict) or type(data.get('schema')) is not int or data['schema']!=1 or data.get('series')!='PBOC_DOCUMENTS' or data.get('country')!='CN':
        errors.append('PBOC documents identity invalid');return
    for kind,index in indexes.items():
        if data.get(kind+'_index_url')!=index:errors.append('PBOC '+kind+' index invalid')
        m=data.get('latest_'+kind)
        if not isinstance(m,dict):errors.append('PBOC '+kind+' missing');continue
        y,q=m.get('year'),m.get('quarter');pub=day(m.get('publication_date'))
        if type(y) is not int or type(q) is not int or not 2001<=y<=today.year or not 1<=q<=4 or not pub or pub>today:
            errors.append('PBOC '+kind+' invalid quarter/publication');continue
        qzh='一二三四'[q-1]
        expected=f'{y}年第{qzh}季度中国货币政策执行报告' if kind=='report' else f'中国人民银行货币政策委员会召开{y}年第{qzh}季度例会'
        start=date(y,q*3-2,1); end=date(y,q*3,monthrange(y,q*3)[1])
        ok=m.get('title_zh')==expected and official(m.get('article_url'),'/index.html',index)
        if kind=='report':ok=ok and 0<=(pub-end).days<=180 and official(m.get('pdf_url'),'.pdf')
        else:
            md=day(m.get('meeting_date')); n=m.get('meeting_number')
            ok=ok and bool(md and start<=md<=end+timedelta(days=45) and 0<=(pub-md).days<=45 and type(n) is int and n>0)
        if not ok:errors.append('PBOC '+kind+' official metadata invalid');continue
        if (today-pub).days>180:out['warnings'].append('PBOC '+kind+' publication older than 180 days; reconfirm source')
        out['notes'].append(f'PBOC {kind}: {y} Q{q}, publication {pub}'+(f', meeting {md}, No. {n}' if kind=='meeting' else ''))
    out['notes'].append('Quarterly policy communications, not policy-rate decisions. Stored metadata audit; PDF content not checked.')


def check_bok_calendar(data, out):
    # Same standard-library schema checks as the collector, without network/PDF access.
    previous_flag = sys.dont_write_bytecode
    try:
        sys.dont_write_bytecode = True
        from update_bok_calendar import validate_saved, next_date, iso_day
        validate_saved(data, out['today'])
        upcoming, _ = next_date(data['calendars'], out['today'])
        checked = iso_day(data['checked_on'])
        out['notes'].append(f"BOK official policy-setting calendar: {len(data['calendars'])} years; checked {checked}; next {upcoming or 'unverified'}")
        out['notes'].append('Scheduled dates, not actual decisions. Stored metadata audit; source freshness separate.')
        if (out['today']-checked).days>3:
            out['warnings'].append('BOK calendar verification older than 3 days')
        if not upcoming:
            out['warnings'].append('No upcoming verified BOK schedule; recheck official sources')
    except Exception as exc:
        out['errors'].append('BOK calendar: '+str(exc))
    finally:
        sys.dont_write_bytecode = previous_flag


# ML_V43075: strict validation of the registered production schemas.
# The source identifiers are schema contracts, not evidence that a URL was fetched.
STRICT_IDENTITIES = {'boj_decision.json': {'series': 'BOJ_MEETING', 'country': 'JP'},
 'boj_policy.json': {'series': 'BOJ_POLICY',
                     'country': 'JP',
                     'source_url': 'https://data.bis.org/topics/CBPOL/BIS%2CWS_CBPOL%2C1.0/D.JP'},
 'bok_calendar.json': {'series': 'BOK_CALENDAR', 'country': 'KR'},
 'bok_decision.json': {'series': 'BOK_MEETING'},
 'bok_rate.json': {'series': 'BOK', 'country': 'KR', 'source_url': 'https://ecos.bok.or.kr/'},
 'bund10.json': {'series': 'BUND10',
                 'country': 'DE',
                 'series_key': 'BBSSY.D.REN.EUR.A630.000000WT1010.A',
                 'frequency': 'daily_businessweek',
                 'unit': 'percent_per_annum'},
 'call_kr.json': {'series': 'CALL_KR',
                  'country': 'KR',
                  'source_url': 'https://ecos.bok.or.kr/',
                  'table': '817Y002',
                  'item': '010101000'},
 'cd91.json': {'series': 'CD91',
               'country': 'KR',
               'source_url': 'https://ecos.bok.or.kr/',
               'table': '817Y002',
               'item': '010502000'},
 'cgb10_chinabond.json': {'series': 'CGB10_CN',
                          'country': 'CN',
                          'source_url': 'https://yield.chinabond.com.cn/cbweb-pbc-web/pbc/showHistory?locale=en_US',
                          'frequency': 'trading_day_observations_only',
                          'unit': 'percent_per_annum',
                          'source_id': 'CCDC_CHINABOND_GOVERNMENT_YIELD_CURVE',
                          'instrument': 'ChinaBond Government Bond Yield Curve (10-year maturity point, YTM)'},
 'curve_jp.json': {'series': 'JP_CURVE',
                   'country': 'JP',
                   'source_url': 'https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/index.htm',
                   'tenors': ['1Y', '2Y', '3Y', '5Y', '7Y', '10Y', '20Y', '30Y', '40Y']},
 'curve_kr.json': {'series': 'KR_CURVE',
                   'country': 'KR',
                   'source_url': 'https://ecos.bok.or.kr/',
                   'tenors': ['1Y', '2Y', '3Y', '5Y', '10Y', '20Y', '30Y', '50Y']},
 'curve_us.json': {'series': 'US_CURVE',
                   'country': 'US',
                   'source_url': 'https://fred.stlouisfed.org/graph/?id=DGS1MO,DGS3MO,DGS6MO,DGS1,DGS2,DGS3,DGS5,DGS7,DGS10,DGS20,DGS30',
                   'tenors': ['1M', '3M', '6M', '1Y', '2Y', '3Y', '5Y', '7Y', '10Y', '20Y', '30Y']},
 'ecb_decision.json': {'series': 'ECB_MEETING', 'country': 'EA'},
 'ecb_dfr.json': {'series': 'ECB_DFR',
                  'country': 'EA',
                  'source_url': 'https://data.ecb.europa.eu/data/datasets/FM/FM.B.U2.EUR.4F.KR.DFR.LEV',
                  'frequency': 'policy_effective_dates'},
 'effr.json': {'series': 'EFFR',
               'source_url': 'https://www.newyorkfed.org/markets/reference-rates/effr',
               'frequency': 'US federal funds business day',
               'unit': 'percent',
               'api_url': 'https://markets.newyorkfed.org/api/rates/unsecured/effr/search.json'},
 'estr.json': {'series': 'ESTR',
               'country': 'EA',
               'source_url': 'https://data.ecb.europa.eu/data/datasets/EST/EST.B.EU000A2X2A25.WT',
               'series_key': 'EST.B.EU000A2X2A25.WT',
               'frequency': 'daily_businessweek'},
 'fed_target.json': {'series': 'FED',
                     'source_url': 'https://fred.stlouisfed.org/graph/?id=DFEDTARL,DFEDTARU',
                     'series_ids': ['DFEDTARL', 'DFEDTARU']},
 'fomc_decision.json': {'series': 'FOMC'},
 'lpr_cn.json': {'series': 'LPR_CN',
                 'country': 'CN',
                 'source_url': 'https://www.boc.cn/fimarkets/lilv/fd32/201310/t20131031_2591219.html',
                 'frequency': 'monthly_announcement_only',
                 'unit': 'percent_per_annum',
                 'instrument': 'China Loan Prime Rate (LPR), 1Y and over-5Y',
                 'cfets_reference_url': 'https://www.chinamoney.com.cn/chinese/bklpr/'},
 'pboc_7day.json': {'series': 'PBOC', 'country': 'CN', 'unit': 'percent_per_annum', 'instrument': 'PBOC_7day_reverse_repo_historical_rate'},
 'pboc_documents.json': {'series': 'PBOC_DOCUMENTS', 'country': 'CN'},
 'pboc_overnight.json': {'series': 'PBOC_ON',
                         'country': 'CN',
                         'unit': 'percent_per_annum',
                         'instrument': 'PBOC_overnight_reverse_repo_policy_rate'},
 'rba_decision.json': {'series': 'RBA_DECISION', 'country': 'AU'},
 'rba_policy.json': {'series': 'RBA_POLICY', 'country': 'AU', 'frequency': 'policy_effective_dates'},
 'sofr.json': {'series': 'SOFR',
               'source_url': 'https://www.newyorkfed.org/markets/reference-rates/sofr',
               'frequency': 'US repo business day',
               'unit': 'percent',
               'api_url': 'https://markets.newyorkfed.org/api/rates/secured/sofr/search.json'},
 'tona.json': {'series': 'TONA',
               'source_url': 'https://www.stat-search.boj.or.jp/index_en.html',
               'unit': '%',
               'db': 'FM01',
               'code': 'STRDCLUCON'},
 'us10y.json': {'series': 'UST10', 'source_url': 'https://fred.stlouisfed.org/series/DGS10'},
 'us2y.json': {'series': 'UST2', 'source_url': 'https://fred.stlouisfed.org/series/DGS2'},
 'us30y.json': {'series': 'UST30', 'source_url': 'https://fred.stlouisfed.org/series/DGS30'},
 'us3m.json': {'series': 'UST3M', 'source_url': 'https://fred.stlouisfed.org/series/DGS3MO'},
 'us5y.json': {'series': 'UST5', 'source_url': 'https://fred.stlouisfed.org/series/DGS5'}}

RATE_LIMITS = {
    'bok_rate.json': (0,20), 'boj_policy.json': (-5,30), 'rba_policy.json': (0,20),
    'ecb_dfr.json': (-5,20), 'call_kr.json': (-1,50), 'cd91.json': (-1,50),
    'sofr.json': (0,25), 'effr.json': (0,25), 'tona.json': (-5,30),
    'estr.json': (-5,25), 'bund10.json': (-15,25),
    'pboc_overnight.json': (0,15), 'cgb10_chinabond.json': (0,15),
    **{f: (-5,30) for f in ('us3m.json','us2y.json','us5y.json','us10y.json','us30y.json')},
}


def strict_day(v):
    d = parse_day(v)
    if not isinstance(v,str) or d is None or str(d) != v:
        raise ValueError('invalid ISO date')
    return d


def strict_num(v, low=-100, high=100):
    if type(v) not in (int,float) or not math.isfinite(v) or not low <= v <= high:
        raise ValueError('invalid numeric value or range')
    return v


def near(a,b):
    return abs(a-b)<.001


def strict_rows(rows,today,fields, *, positive=False):
    if not isinstance(rows,list) or len(rows)<2:
        raise ValueError('missing/short observation list')
    days=[]
    for r in rows:
        d=strict_day(r['date'])
        if d>today or (days and d<=days[-1]):
            raise ValueError(f'{d}: future, duplicate or unordered observation')
        days.append(d)
        for key,(lo,hi) in fields.items():
            v=strict_num(r[key],lo,hi)
            if positive and not lo<v<hi:
                raise ValueError(f'{d}: outside positive rate limits')
    return days


def check_last_change(data,fields):
    rows=data['points']; changes=[(a,b) for a,b in zip(rows,rows[1:]) if any(a[k]!=b[k] for k in fields)]
    m=data.get('last_change')
    if not changes:
        if m is not None: raise ValueError('last_change without an observed change')
        return
    a,b=changes[-1]
    if not isinstance(m,dict) or m.get('date')!=b['date']:
        raise ValueError('last_change date differs from actual history')
    expected=({'before':a['value'],'after':b['value'],'change_bp':(b['value']-a['value'])*100}
              if fields==('value',) else {'previous_lower':a['lower'],'previous_upper':a['upper'],
                 'lower_bp':(b['lower']-a['lower'])*100,'upper_bp':(b['upper']-a['upper'])*100})
    if any(not near(strict_num(m.get(k),-5000,5000),v) for k,v in expected.items()):
        raise ValueError('last_change values disagree with observed transition')


def strict_meeting(m,today,lo,hi):
    d=strict_day(m['date']); b=strict_num(m['before'],lo,hi); c=strict_num(m['after'],lo,hi)
    bp=strict_num(m['change_bp'],-200,200)
    action=m['action']
    if d>today or not near((c-b)*100,bp) or not ((action=='hold' and near(bp,0)) or (action=='hike' and bp>0) or (action=='cut' and bp<0)):
        raise ValueError('decision date/action/change mismatch')
    strict_stamp(m,d,today)
    return d


def strict_stamp(m,d,today):
    if 'first_verified_at_utc' not in m:return
    t=datetime.strptime(m['first_verified_at_utc'],'%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=timezone.utc)
    if t.date()<d-timedelta(days=1) or t.astimezone(KST).date()>today or t>datetime.now(timezone.utc)+timedelta(minutes=5):
        raise ValueError('invalid first verification timestamp')


def strict_bok(data,out,folder):
    m=data['latest_confirmed']; d=strict_meeting(m,out['today'],0,20)
    if not re.fullmatch(r'https://www\.bok\.or\.kr/portal/bbs/P0000559/view\.do\?nttId=\d{4,15}&menuNo=200690',m['statement_url']):
        raise ValueError('BOK official statement URL invalid')
    policy=json.loads((folder/'bok_rate.json').read_text(encoding='utf-8-sig'))
    rows=policy['points']; md=str(d); after=m['after']
    if m['action']=='hold':
        at=[r for r in rows if r['date']<=md]
        if not at or not near(at[-1]['value'],after):raise ValueError('BOK hold contradicts saved history')
    else:
        changes=[(a,b) for a,b in zip(rows,rows[1:]) if md<=b['date']<=str(d+timedelta(days=7)) and near(a['value'],m['before']) and near(b['value'],after)]
        if not changes:raise ValueError('BOK verified change missing from ECOS history')
    # A later rate observation can precede statement collection; never roll it back solely for lag.
    if not near(rows[-1]['value'],after) or rows[-1]['date']<md:
        out['warnings'].append('BOK verified decision and latest ECOS need reconfirmation')


def strict_fomc(data,out,folder):
    today=out['today']; m=data['latest_meeting']; c=data['last_change_meeting']
    md,cd,eff,checked=[strict_day(v) for v in (m['date'],c['date'],c['effective_date'],data['checked_on'])]
    if not cd<=md<=checked<=today or not cd<=eff<=today or (eff-cd).days>7:
        raise ValueError('FOMC decision chronology')
    def pair(lo,hi):
        lo,hi=strict_num(lo,0,25),strict_num(hi,0,25)
        if not 0<hi-lo<=1:raise ValueError('FOMC range width invalid')
        return lo,hi
    before=pair(c['before_lower'],c['before_upper']); after=pair(c['after_lower'],c['after_upper']); latest=pair(m['lower'],m['upper'])
    cb=strict_num(c['change_bp'],-200,200); mb=strict_num(m['change_bp'],-200,200)
    if not all(near((b-a)*100,cb) for a,b in zip(before,after)) or not ((c['action']=='hike' and cb>0) or (c['action']=='cut' and cb<0)):
        raise ValueError('FOMC historical change invalid')
    if latest!=after or not ((m['action']=='hold' and near(mb,0) and md>cd and eff<=md) or (md==cd and m['action']==c['action'] and near(mb,cb))):
        raise ValueError('FOMC latest decision inconsistent')
    for obj,d in ((m,md),(c,cd)):
        if obj['statement_url']!='https://www.federalreserve.gov/newsevents/pressreleases/monetary'+d.strftime('%Y%m%d')+'a.htm':
            raise ValueError('FOMC statement URL invalid')
        strict_stamp(obj,d,today)
    if data.get('next_scheduled_decision_date') is not None:
        nxt=strict_day(data['next_scheduled_decision_date'])
        if nxt<=md:raise ValueError('FOMC next meeting chronology')
        if nxt<=today and not data.get('pending_meeting'):out['warnings'].append('FOMC scheduled meeting reached: reconfirm statement')
    rows=json.loads((folder/'fed_target.json').read_text(encoding='utf-8-sig'))['points']
    matches=[(a,b) for a,b in zip(rows,rows[1:]) if b['date']==str(eff)]
    if len(matches)!=1 or tuple(matches[0][0][k] for k in ('lower','upper'))!=before or tuple(matches[0][1][k] for k in ('lower','upper'))!=after:
        raise ValueError('FOMC last change inconsistent with FRED historical observation')


def strict_curve(data,out):
    today=out['today']; tenors=data['tenors']; rows=data['snapshots']; dates=[]
    if not isinstance(rows,list) or len(rows)<2:raise ValueError('curve history missing')
    for r in rows:
        d=strict_day(r['date']); rates=r['rates']
        if d>today or (dates and d<=dates[-1]):raise ValueError('curve chronology invalid')
        dates.append(d)
        if not isinstance(rates,dict) or set(rates)!=set(tenors):raise ValueError('curve tenor keys mismatch')
        # Current collectors save common complete observations; no fake fill. A null is not a numeric observation.
        for t in tenors: strict_num(rates[t],-5,30)
    if data['as_of']!=str(dates[-1]):raise ValueError('curve as_of mismatch')
    if out['name']=='curve_kr.json':
        h=data['tenor_history']
        if set(h)!=set(tenors):raise ValueError('KR independent tenor history missing')
        maps={}
        for t in tenors:
            strict_rows(h[t],today,{'value':(-5,30)})
            maps[t]={r['date']:r['value'] for r in h[t]}
        common=set.intersection(*(set(v) for v in maps.values()))
        if common!={r['date'] for r in rows}:raise ValueError('KR curve common dates disagree with independent histories')
        for r in rows:
            if any(not near(r['rates'][t],maps[t][r['date']]) for t in tenors):raise ValueError('KR curve/tenor value mismatch')
        out['notes'].append(f'KR curve cross-check: {len(common)} common dates, {len(tenors)} independent tenors agree')
        for key in ('history_checked_from','tenor_history_checked_from'):
            if strict_day(data[key])>today:raise ValueError('KR history check date invalid')


def strict_file(data,out,folder):
    n=out['name']; today=out['today']
    if n not in STRICT_IDENTITIES:raise ValueError('unregistered production JSON; register schema first')
    if not isinstance(data,dict):raise ValueError('top-level object required')
    for k,v in STRICT_IDENTITIES[n].items():
        if data.get(k)!=v:raise ValueError(f'identity/source/schema mismatch: {k}')
    if n=='pboc_7day.json':
        from update_pboc_7day import validate
        validate(data,today)
    elif n in RATE_LIMITS:
        dates=strict_rows(data['points'],today,{'value':RATE_LIMITS[n]},positive=n in ('pboc_overnight.json','cgb10_chinabond.json'))
        if data['as_of']!=str(dates[-1]):raise ValueError('as_of differs from last observation')
        if 'start_date' in data and data['start_date']!=str(dates[0]):raise ValueError('start_date mismatch')
        if n in ('pboc_overnight.json','cgb10_chinabond.json'):
            if data.get('start_date')!=('2026-11-02' if n=='pboc_overnight.json' else '2016-12-01'):raise ValueError('official coverage start mismatch')
        if n=='pboc_overnight.json':
            if not re.fullmatch(r'https://www\.pbc\.gov\.cn/zhengcehuobisi/125207/125213/125431/125475/\d+/index\.html',data['latest_source_url']):raise ValueError('PBOC announcement URL invalid')
            from update_pboc_overnight import announcement_date
            if announcement_date(data['latest_source_url'])!=data['as_of']:raise ValueError('PBOC overnight URL date hint disagrees with as_of')
            if (today-dates[-1]).days>7:out['warnings'].append('PBOC overnight announcements need recheck')
        if n in ('bok_rate.json','rba_policy.json','ecb_dfr.json'):check_last_change(data,('value',))
        if n=='rba_policy.json':
            if data['source_url']!='https://www.rba.gov.au/statistics/cash-rate/':raise ValueError('RBA source URL invalid')
            for k in ('observation_as_of','last_f1_observation_as_of'):
                if data.get(k) is not None:
                    stamp=strict_day(data[k])
                    if stamp>today or (k=='observation_as_of' and stamp<dates[-1]):raise ValueError('RBA F1 watermark invalid')
            if data.get('verification_source_url') not in (None,'https://www.rba.gov.au/statistics/tables/'):
                raise ValueError('RBA verification source URL invalid')
        if n in ('bok_rate.json','boj_policy.json','cgb10_chinabond.json') and (today-dates[-1]).days>15:
            out['warnings'].append('Daily policy/market observations need recheck (holiday or publication lag possible)')
    elif n=='fed_target.json':
        dates=strict_rows(data['points'],today,{'lower':(0,25),'upper':(0,25)})
        if any(not 0<r['upper']-r['lower']<=1 for r in data['points']):raise ValueError('Fed invalid observed target range')
        if data['as_of']!=str(dates[-1]) or any(not near(strict_num(data[k],0,25),data['points'][-1][k]) for k in ('lower','upper')):raise ValueError('Fed latest metadata mismatch')
        check_last_change(data,('lower','upper'))
        if (today-dates[-1]).days>15:out['warnings'].append('FRED target range observation needs recheck')
    elif n=='lpr_cn.json':revisions.validate_lpr(data,today)
    elif n in CURVE_NAMES:strict_curve(data,out)
    elif n=='bok_decision.json':strict_bok(data,out,folder)
    elif n=='fomc_decision.json':strict_fomc(data,out,folder)
    elif n in ('ecb_decision.json','boj_decision.json','rba_decision.json'):
        for k in ('latest_meeting' if n=='rba_decision.json' else 'latest_confirmed','last_change_decision'):
            strict_meeting(data[k],today,0 if n=='rba_decision.json' else -5,20)
    # LPR, calendars and PBOC documents retain their dedicated validators below.


def history_keys(data,name):
    if 'points' in data:return {('points',r['date']) for r in data['points']}
    if name in CURVE_NAMES:
        keys={('curve',r['date'],t) for r in data['snapshots'] for t,v in r['rates'].items() if v is not None}
        if name=='curve_kr.json':keys.update(('tenor',t,r['date']) for t,rows in data['tenor_history'].items() for r in rows)
        return keys
    return set()


def check_prior(data,old,out):
    n=out['name']; missing=history_keys(old,n)-history_keys(data,n)
    if missing:raise ValueError(f'previous official observation keys lost: {len(missing)}; example {sorted(missing)[0]}')
    change=revisions.compare(n,old,data)
    problems=revisions.policy_errors(change)
    if problems:raise ValueError('; '.join(problems))
    # Revisions in eligible numeric series are reported; source authenticity remains separate.
    fields={'bok_decision.json':'latest_confirmed','fomc_decision.json':'latest_meeting','ecb_decision.json':'latest_confirmed','boj_decision.json':'latest_confirmed','rba_decision.json':'latest_meeting'}
    if n in fields:
        k=fields[n]; before,after=old[k],data[k]
        if after['date']<before['date']:raise ValueError('verified meeting regressed')
        if after['date']==before['date'] and before.get('first_verified_at_utc')!=after.get('first_verified_at_utc'):
            raise ValueError('same meeting first verification timestamp changed')
        pending=old.get('pending_meeting')
        new_pending=data.get('pending_meeting')
        if pending and new_pending and new_pending['date']<pending['date']:
            raise ValueError('pending meeting regressed')
        if pending and not new_pending and after['date']<pending['date']:
            raise ValueError('pending announcement lost without verification')
    if n=='pboc_7day.json':
        from update_pboc_7day import preserve
        preserve(old,data)
    if n=='pboc_documents.json':
        for k in ('latest_report','latest_meeting'):
            if (data[k]['year'],data[k]['quarter'])<(old[k]['year'],old[k]['quarter']):raise ValueError('PBOC document quarter regressed')


def check_us_curve_group(folder,results):
    by_name={r['name']:r for r in results}
    names={'3M':'us3m.json','2Y':'us2y.json','5Y':'us5y.json','10Y':'us10y.json','30Y':'us30y.json'}
    relevant=['curve_us.json',*names.values()]
    if any(n not in by_name or by_name[n]['errors'] for n in relevant):return
    def load(n):return json.loads((folder/n).read_text(encoding='utf-8-sig'))
    try:
        rows=load('curve_us.json')['snapshots']
        for t,n in names.items():
            values={r['date']:r['value'] for r in load(n)['points']}
            for r in rows:
                if r['date'] not in values or abs(values[r['date']]-r['rates'][t])>1e-6:
                    msg=f'US curve and {n} disagree at {r["date"]}'
                    by_name['curve_us.json']['errors'].append(msg);by_name[n]['errors'].append(msg);break
            else:
                by_name[n]['notes'].append(f'US curve cross-check: {len(rows)} common dates agree; independent latest {max(values)}')
        if not by_name['curve_us.json']['errors']:
            by_name['curve_us.json']['notes'].append(f'US cross-check: {len(rows)} common dates, 5 individual tenors agree; other curve tenors not independently stored')
    except (ValueError,TypeError,KeyError,OSError,AttributeError) as exc:
        by_name['curve_us.json']['errors'].append('US curve cross-check: '+str(exc)[:120])


def load_strict_json(path):
    def unique(pairs):
        result={}
        for k,v in pairs:
            if k in result:raise ValueError('duplicate JSON object key: '+k)
            result[k]=v
        return result
    def reject(raw):raise ValueError('non-finite JSON constant: '+raw)
    return json.loads(path.read_text(encoding='utf-8-sig'),object_pairs_hook=unique,parse_constant=reject)


def _check_file(path, today, max_age, baseline=None):
    out = record(path.name, today)
    try:
        data = load_strict_json(path)
    except Exception as exc:
        out["errors"].append(f"JSON 읽기/파싱 실패: {exc}")
        return out
    name = path.name.lower()
    try:
        strict_file(data,out,path.parent)
        if baseline is not None:
            prior=baseline/path.name
            if not prior.is_file():raise ValueError('previous baseline file missing')
            check_prior(data,load_strict_json(prior),out)
    except (ValueError,TypeError,KeyError,IndexError,OSError,AttributeError,OverflowError) as exc:
        out['errors'].append('V4.30.7.5: '+str(exc)[:220]);return out
    if name in CURVE_NAMES:
        check_curve(data, out, max_age)
    elif name == 'pboc_7day.json':
        out['notes'].append(f"Historical rate {data['start_date']} ~ {data['as_of']}, {len(data['points'])} actual observations; no post-reform rate stitching")
        checked=strict_day(data['latest_checked_notice']['publication_date'])
        out['notes'].append(f'Latest verified OMO notice {checked}; not a new 7-day rate')
        if (today-checked).days>7:out['warnings'].append('PBOC official notice head needs recheck')
    elif name == "pboc_documents.json":
        check_pboc_documents(data, out)
    elif name == "fed_target.json":
        check_fed_target(data, out)
    elif name == "bok_calendar.json":
        check_bok_calendar(data, out)
    elif name == "bok_decision.json":
        check_bok_decision(data, out)
        check_bok_rba_pending(data,out,path.parent,"BOK")
    elif name == "fomc_decision.json":
        check_fomc_decision(data, out)
        check_fomc_pending(data, out, path.parent)
    elif name == "rba_decision.json":
        check_rba_decision(data, out, path.parent)
        check_bok_rba_pending(data,out,path.parent,"RBA")
    elif name == 'boj_decision.json':
        check_boj_decision(data, out, path.parent)
    elif name == 'ecb_decision.json':
        check_ecb_decision(data, out, path.parent)
    elif name == 'ecb_dfr.json':
        check_ecb_dfr(data, out)
    elif name == 'estr.json':
        check_estr(data, out, max_age)
    elif name == 'bund10.json':
        check_bund10(data, out, max_age)
    elif name == 'lpr_cn.json':
        check_lpr_cn(data, out, max_age)
    else:
        check_standard(data, out, max_age)
    return out


def check_file(path,today,max_age,baseline=None):
    try:return _check_file(path,today,max_age,baseline)
    except (ValueError,TypeError,KeyError,IndexError,OSError,AttributeError,OverflowError) as exc:
        out=record(path.name,today);out['errors'].append('Malformed schema: '+str(exc)[:220]);return out


def main():
    p = argparse.ArgumentParser(description="Market Lens V4.30.7.5 comprehensive read-only JSON audit")
    p.add_argument("--data-dir", default="data", help="Path to JSON data directory (default ./data)")
    p.add_argument("--max-daily-age", default=7, type=int, help="Days before advising stale daily/curve data (default 7)")
    p.add_argument("--baseline-dir", help="Previous verified data directory for history preservation checks")
    p.add_argument('--revision-report', type=Path, help='Optional candidate difference report outside data directory')
    p.add_argument('--require-collector-evidence', action='store_true', help='Require successful collector for changed numeric observations (CI)')
    args = p.parse_args()
    baseline = Path(args.baseline_dir).resolve() if args.baseline_dir else None
    if baseline is not None and not baseline.is_dir():
        print("오류: baseline directory missing"); return 2
    folder = Path(args.data_dir).resolve()
    if not folder.is_dir():
        print(f"오류: data 폴더를 찾지 못함: {folder}")
        return 2
    if (args.revision_report or args.require_collector_evidence) and baseline is None:
        p.error('revision report and collector evidence require --baseline-dir')
    if args.require_collector_evidence and not args.revision_report:
        p.error('collector evidence requires --revision-report')
    if args.revision_report:
        target=args.revision_report.resolve()
        if target.is_relative_to(folder) or target.is_relative_to(baseline) or target.exists():
            p.error('report must be a new file outside data and baseline directories')
    files = sorted(set(folder.rglob("*.json")) | {folder/n for n in STRICT_IDENTITIES})
    today = datetime.now(KST).date()
    print(f"마켓렌즈 V4.32.2 — JSON 전체 구조·값 검사")
    print(f"검사일(KST): {today} | {folder} | {len(files)}개 JSON")
    print("-" * 84)
    results = []
    for path in files:
        r = check_file(path, today, args.max_daily_age, baseline)
        if path.parent!=folder:r['errors'].append('Unexpected nested JSON')
        results.append(r)
    check_us_curve_group(folder,results)
    if baseline is not None:
        report=revisions.report_for(folder,baseline,results,args.require_collector_evidence)
        if args.revision_report:
            with target.open('x',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False,indent=2,allow_nan=False)
    for path,r in zip(files,results):
        status = "오류" if r["errors"] else "주의" if r["warnings"] else "미검사" if not r["covered"] else "확인"
        print(f"[{status}] {path.relative_to(folder)}")
        for note in r["notes"]:
            print(f"  · {note}")
        for warn in r["warnings"]:
            print(f"  ! {warn}")
        for err in r["errors"]:
            print(f"  X {err}")
    errors = sum(bool(r["errors"]) for r in results)
    warnings = sum(bool(r["warnings"]) and not r["errors"] for r in results)
    skipped = sum(not r["covered"] for r in results)
    print("-" * 84)
    print(f"요약: 전체 {len(files)}개 | 오류 {errors}개 | 주의 {warnings}개 | 상세 미검사 {skipped}개")
    print("공식 데이터·API·Git·GitHub는 수정하거나 호출하지 않았습니다. 공식 발표의 진위와 최신성 검증은 별도입니다.")
    if args.revision_report:print(f"Candidate revision report: {target}")
    return 1 if errors or skipped else 0


if __name__ == "__main__":
    sys.exit(main())
