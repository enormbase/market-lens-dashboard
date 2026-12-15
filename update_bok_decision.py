#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Market Lens V4.30.2 — verified BOK Monetary Policy Board decision collector.

Sources: the Bank of Korea's official monetary policy RSS and release HTML,
         cross-checked against the existing official ECOS base-rate JSON.

  python3 update_bok_decision.py --check  # network + validation, never writes
  python3 update_bok_decision.py --apply  # atomic write of bok_decision.json only

No invented meeting actions, historical values, release dates or policy rates.
A new release ahead of the ECOS rate observation is held pending, not applied.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import parse_qs, urlparse
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
OUT = HERE / 'data' / 'bok_decision.json'
POLICY = HERE / 'data' / 'bok_rate.json'
RSS = 'https://www.bok.or.kr/portal/bbs/P0000559/news.rss?menuNo=200690'
KST = ZoneInfo('Asia/Seoul')
TITLE = re.compile(r'^\s*통화정책방향\s*\(\s*(20\d{2})\.(\d{1,2})\.(\d{1,2})\s*\)\s*$')
POLICY_SENTENCE = re.compile(r'금융통화위원회는\s*다음\s*통화정책방향\s*결정시까지\s*한국은행\s*기준금리를')
RATE = r'(\d{1,2}(?:\.\d{1,3})?)'
CHANGE = re.compile(r'현재의\s*' + RATE + r'\s*%\s*(?:수준에서|에서)\s*'
                    + RATE + r'\s*%\s*로\s*(상향|하향)\s*조정하여')
HOLD = re.compile(r'현재의\s*' + RATE + r'\s*%\s*(?:수준에서|에서)\s*유지하여')


def official_link(raw: str) -> str:
    p = urlparse(raw)
    args = parse_qs(p.query)
    if (p.scheme != 'https' or p.hostname != 'www.bok.or.kr'
            or p.path != '/portal/bbs/P0000559/view.do'
            or not re.fullmatch(r'\d{4,15}', (args.get('nttId') or [''])[0])
            or (args.get('menuNo') or [''])[0] != '200690'):
        raise RuntimeError('RSS item does not link to the official BOK monetary-policy release')
    return ('https://www.bok.or.kr/portal/bbs/P0000559/view.do?nttId='
            + args['nttId'][0] + '&menuNo=200690')


def download(url: str) -> bytes:
    if url != RSS:
        official_link(url)
    run = subprocess.run(
        ['curl', '-fLsS', '--compressed', '--connect-timeout', '12',
         '--max-time', '45', '--retry', '2', '--retry-delay', '2',
         '-A', 'Mozilla/5.0', url], capture_output=True, timeout=150)
    if run.returncode or not (300 < len(run.stdout) < 3_000_000):
        raise RuntimeError(f'BOK official source unavailable (curl={run.returncode})')
    return run.stdout


class Visible(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'noscript'):
            self.skip += 1
        if tag in ('p', 'div', 'br', 'li', 'h1', 'h2'):
            self.parts.append(' ')

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript') and self.skip:
            self.skip -= 1
        if tag in ('p', 'div', 'li'):
            self.parts.append(' ')

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)

    def text(self) -> str:
        return re.sub(r'\s+', ' ', ''.join(self.parts).replace('\u00a0', ' ')).strip()


def find_latest(xml: bytes) -> dict:
    try:
        items = ElementTree.fromstring(xml).findall('.//item')
    except ElementTree.ParseError as exc:
        raise RuntimeError('BOK RSS invalid XML') from exc
    candidates = []
    for item in items:
        title = (item.findtext('title') or '').strip()
        match = TITLE.fullmatch(title)
        if not match:
            continue  # minutes, speeches, reports and unrelated releases are excluded
        meeting = date(*map(int, match.groups()))
        if meeting > datetime.now(KST).date():
            continue
        pub = item.findtext('pubDate') or ''
        try:
            published = parsedate_to_datetime(pub).astimezone(KST).date()
        except (TypeError, ValueError) as exc:
            raise RuntimeError('BOK RSS monetary policy item has invalid publication date') from exc
        if published < meeting:
            raise RuntimeError('BOK monetary policy RSS published before its stated meeting date')
        link = official_link((item.findtext('link') or '').strip())
        candidates.append({'date': meeting.isoformat(), 'statement_url': link})
    if not candidates:
        raise RuntimeError('No dated BOK monetary policy direction release in official RSS')
    latest_day = max(x['date'] for x in candidates)
    latest = [x for x in candidates if x['date'] == latest_day]
    if len({x['statement_url'] for x in latest}) != 1:
        raise RuntimeError('Ambiguous multiple official BOK releases for latest meeting date')
    return latest[0]


def parse_decision(html: bytes, chosen: dict) -> dict:
    try:
        body = html.decode('utf-8-sig')
    except UnicodeError as exc:
        raise RuntimeError('BOK release is not UTF-8') from exc
    doc = Visible()
    doc.feed(body)
    text = doc.text()
    if ('통화정책방향(' + chosen['date'].replace('-', '.') + ')') not in text:
        # Allow single-digit month/day formatting in the release title.
        y, m, d = map(int, chosen['date'].split('-'))
        if f'통화정책방향({y}.{m}.{d})' not in text:
            raise RuntimeError('BOK release page title does not match RSS meeting date')
    anchor = POLICY_SENTENCE.search(text)
    if not anchor:
        raise RuntimeError('BOK official policy decision sentence not found')
    # Only the leading policy-vote sentence, never competing outlook and dissent texts.
    statement = text[anchor.end():anchor.end() + 260]
    action_change = CHANGE.search(statement)
    action_hold = HOLD.search(statement)
    if bool(action_change) == bool(action_hold):
        raise RuntimeError('Cannot uniquely parse BOK official action from decision sentence')
    if action_change:
        before, after = float(action_change.group(1)), float(action_change.group(2))
        word = action_change.group(3)
        if (after > before and word != '상향') or (after < before and word != '하향') or after == before:
            raise RuntimeError('BOK rate change contradicts announcement direction')
        action = 'hike' if after > before else 'cut'
    else:
        before = after = float(action_hold.group(1))
        action = 'hold'
    if not (0 <= before <= 20 and 0 <= after <= 20):
        raise RuntimeError('BOK announced rate outside plausible range')
    bp = round((after - before) * 100, 2)
    if abs(bp) > 200:
        raise RuntimeError('Implausible BOK decision rate change')
    return {'date': chosen['date'], 'action': action, 'change_bp': bp,
            'before': before, 'after': after, 'statement_url': chosen['statement_url']}


def check_ecos(meeting: dict, data=None) -> None:
    if data is None:
        data = json.loads(POLICY.read_text(encoding='utf-8'))
    points = data.get('points') or []
    if (data.get('series') != 'BOK' or data.get('country') != 'KR'
            or len(points) < 12 or data.get('as_of') != points[-1].get('date')):
        raise RuntimeError('Existing official ECOS base-rate history is missing or malformed')
    if data['as_of'] < meeting['date']:
        raise RuntimeError('Official BOK meeting precedes latest ECOS observation; keep prior verified decision')
    actual = float(points[-1]['value'])
    if abs(actual - meeting['after']) > 0.001:
        raise RuntimeError(f'BOK decision {meeting["after"]:.2f}% not yet confirmed by official ECOS {actual:.2f}%; preserve old JSON')
    if meeting['action'] != 'hold':
        changes = [(a, b) for a, b in zip(points, points[1:])
                   if float(a['value']) != float(b['value'])]
        start = meeting['date']
        end = (date.fromisoformat(start) + timedelta(days=7)).isoformat()
        if not changes or not (start <= changes[-1][1]['date'] <= end
                   and abs(float(changes[-1][0]['value']) - meeting['before']) < .001
                   and abs(float(changes[-1][1]['value']) - meeting['after']) < .001):
            raise RuntimeError('BOK change not found in matching ECOS observation window; preserve old JSON')


# ML_V43074B: a verified announcement is not an ECOS observation.
MEETING_FIELDS = ('date','action','before','after','change_bp','statement_url')
def reconcile(old, new_meeting, data, today, now=None):
    new_meeting = dict(new_meeting)
    previous = old.get('latest_confirmed') or {}
    old_day = previous.get('date')
    md = date.fromisoformat(new_meeting['date'])
    if md > today or (old_day and new_meeting['date'] < old_day):
        raise RuntimeError('BOK official decision chronology invalid')
    saved_pending = old.get('pending_meeting')
    if saved_pending and any(saved_pending.get(k) != new_meeting.get(k) for k in MEETING_FIELDS):
        raise RuntimeError('BOK pending announcement changed or regressed; manual review required')
    if old_day == new_meeting['date'] and any(previous.get(k) != new_meeting.get(k) for k in MEETING_FIELDS):
        raise RuntimeError('Same-date BOK evidence changed; manual review required')
    # The pending branch accepts only an explicitly announced change from the
    # last verified rate, with a validated unchanged official series baseline.
    points = data.get('points') or []
    if (data.get('series') != 'BOK' or data.get('country') != 'KR' or len(points) < 12
            or data.get('as_of') != points[-1].get('date')):
        raise RuntimeError('BOK series identity/as_of invalid')
    import math
    days = [date.fromisoformat(p['date']) for p in points]
    if days != sorted(set(days)) or days[-1] > today or any(type(p['value']) not in (int,float) or not math.isfinite(p['value']) or not 0 <= p['value'] <= 20 for p in points):
        raise RuntimeError('BOK series chronology/rates invalid')
    if (old_day and old_day < new_meeting['date'] and new_meeting['action'] in ('hike','cut')
            and abs(float(points[-1]['value'])-new_meeting['before']) < .001):
        if (abs(previous['after']-new_meeting['before']) >= .001
                or not md-timedelta(days=7) <= days[-1] <= md+timedelta(days=7)
                or today > md+timedelta(days=7)):
            raise RuntimeError('BOK pending baseline/age invalid; recheck required')
        check_ecos(previous, data)
        if any(abs(p['value']-new_meeting['before'])>=.001 for p in points if p['date']>=old_day):
            raise RuntimeError('BOK policy series changed since verified decision')
        pending = dict(new_meeting, effective_date=None, series_as_of=data['as_of'])
        return dict(old, pending_meeting=pending)
    check_ecos(new_meeting, data)
    if old_day == new_meeting['date']:
        if previous.get('first_verified_at_utc'):
            new_meeting['first_verified_at_utc'] = previous['first_verified_at_utc']
    elif old_day:
        new_meeting['first_verified_at_utc'] = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat(timespec='seconds').replace('+00:00','Z')
    return {'series':'BOK_MEETING','source':'Bank of Korea monetary-policy press RSS and official release; ECOS cross-check',
            'latest_confirmed':new_meeting,
            'note':'Official monetary policy statement parsed and cross-checked against BOK ECOS. Publication date and observation date are distinct.'}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--apply', action='store_true')
    args = p.parse_args()
    old = json.loads(OUT.read_text(encoding='utf-8')) if OUT.exists() else {}
    if old and (old.get('series') != 'BOK_MEETING' or not isinstance(old.get('latest_confirmed'), dict)):
        raise RuntimeError('Existing BOK decision JSON identity mismatch; refusing update')
    chosen = find_latest(download(RSS))
    new_meeting = parse_decision(download(chosen['statement_url']), chosen)
    data = json.loads(POLICY.read_text(encoding='utf-8'))
    payload = reconcile(old,new_meeting,data,datetime.now(KST).date())
    if payload.get('pending_meeting'):
        print('PENDING: official BOK announcement; ECOS not yet confirmed; effective date not independently established')
    print('공식 발표:', new_meeting['date'], new_meeting['action'],
          f"{new_meeting['before']:.2f}% → {new_meeting['after']:.2f}%",
          new_meeting['statement_url'])
    if args.check:
        print('PASS: 공식 RSS·발표문 검증, ECOS 반영 대기; 파일 수정 없음' if payload.get('pending_meeting') else 'PASS: 공식 RSS·발표문·ECOS 교차검증 완료, 파일 수정 없음')
        return
    output = json.dumps(payload, ensure_ascii=False, indent=2) + '\n'
    if OUT.exists() and OUT.read_text(encoding='utf-8') == output:
        print('공식 결정 기록 변경 없음')
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=OUT.parent,
                                     prefix='.bok-decision-', suffix='.tmp', delete=False) as f:
        f.write(output)
        temp = Path(f.name)
    temp.replace(OUT)
    print('공식 결정 저장:', OUT)


if __name__ == '__main__':
    main()
