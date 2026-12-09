#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""마켓렌즈 V4.5 — 미국 연준 FOMC 공식 회의 결정 자동 수집.

- 공식 연준 FOMC 보도자료 아카이브 -> 개별 성명서 -> 공식 회의일정.
- 연방기금금리 목표범위의 행동(동결/인상/인하)과 목표범위, 링크 추출.
- FRED DFEDTARL/DFEDTARU에서 수집한 data/fed_target.json과 교차검증.
- 검증 실패 시 기존 JSON을 절대로 덮어쓰지 않음.
- Python 표준 라이브러리와 macOS/GitHub Actions의 curl만 사용.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

BASE = 'https://www.federalreserve.gov'
ARCHIVE = BASE + '/newsevents/pressreleases/{year}-press-fomc.htm'
CALENDAR = BASE + '/monetarypolicy/fomccalendars.htm'
ROOT = Path(__file__).resolve().parent
FED_FILE = ROOT / 'data' / 'fed_target.json'
OUTPUT = ROOT / 'data' / 'fomc_decision.json'
STATEMENT_PATH = re.compile(r'^/newsevents/pressreleases/monetary(\d{8})a\.htm$', re.I)
MONTHS = dict(zip('January February March April May June July August September October November December'.split(), range(1, 13)))
REPLACE_DASHES = str.maketrans({'‑': '-', '–': '-', '—': '-', '−': '-', '‒': '-', '\xa0': ' '})


class PageText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.text = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'noscript'):
            self.skip += 1
        elif tag in ('p', 'h1', 'h2', 'h3', 'h4', 'h5', 'li', 'div', 'br'):
            self.text.append('\n')

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'noscript'):
            self.skip = max(0, self.skip - 1)
        elif tag in ('p', 'h1', 'h2', 'h3', 'h4', 'h5', 'li', 'div'):
            self.text.append('\n')

    def handle_data(self, data):
        if not self.skip:
            self.text.append(data)


class StatementLinks(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.items = []
        self.href = None
        self.label = []

    def handle_starttag(self, tag, attrs):
        if tag == 'a':
            self.href = dict(attrs).get('href')
            self.label = []

    def handle_data(self, data):
        if self.href is not None:
            self.label.append(data)

    def handle_endtag(self, tag):
        if tag == 'a' and self.href is not None:
            self.items.append((self.href, ' '.join(self.label).strip()))
            self.href = None
            self.label = []


def plain(html: str) -> str:
    p = PageText()
    p.feed(html)
    return ''.join(p.text).translate(REPLACE_DASHES)


def download(url: str) -> str:
    if not url.startswith(BASE + '/'):
        raise ValueError('연준 공식 도메인이 아닌 URL은 요청하지 않습니다.')
    curl = shutil.which('curl')
    if not curl:
        raise RuntimeError('curl이 필요합니다. macOS 또는 Ubuntu에 기본 설치되어 있습니다.')
    cmd = [curl, '--fail', '--silent', '--show-error', '--location',
           '--connect-timeout', '12', '--max-time', '50', '--retry', '2',
           '--retry-delay', '2', '--header', 'Accept: text/html',
           '--user-agent', 'Mozilla/5.0 (compatible; MarketLensFOMC/1.0; public-data collector)', url]
    ret = subprocess.run(cmd, capture_output=True, check=False, timeout=165)
    if ret.returncode:
        raise RuntimeError(f'공식 발표 자료 다운로드 실패 ({ret.returncode}): '
                           + ret.stderr.decode('utf-8', 'replace').strip()[:250])
    if not 2000 <= len(ret.stdout) <= 4_000_000:
        raise ValueError(f'연준 페이지 크기가 예상 범위를 벗어났습니다: {url} ({len(ret.stdout)}bytes)')
    return ret.stdout.decode('utf-8-sig', errors='replace')


def archive_links(html: str, year: int, today: dt.date) -> list[tuple[str, str]]:
    p = StatementLinks()
    p.feed(html)
    found = {}
    for href, label in p.items:
        if not re.search(r'Federal Reserve issues FOMC statement', ' '.join(label.split()), re.I):
            continue
        url = urljoin(BASE + '/newsevents/pressreleases/', href)
        parsed = urlsplit(url)
        if parsed.netloc != 'www.federalreserve.gov' or parsed.scheme != 'https':
            continue
        match = STATEMENT_PATH.fullmatch(parsed.path)
        if not match:
            continue
        day = dt.date.fromisoformat(match.group(1)[:4] + '-' + match.group(1)[4:6] + '-' + match.group(1)[6:])
        if day.year != year or day > today:
            continue
        found[day.isoformat()] = BASE + parsed.path
    return sorted(found.items(), reverse=True)


def fraction_rate(text: str) -> float:
    token = text.strip().replace(' ', '-').translate(REPLACE_DASHES)
    if '/' not in token:
        return float(token)
    if '-' in token:
        whole, fraction = token.split('-', 1)
    else:
        whole, fraction = '0', token
    num, den = fraction.split('/', 1)
    if int(den) == 0:
        raise ValueError('정책금리 분모 0')
    return float(whole) + int(num) / int(den)


RATE_TOKEN = r'(\d{1,2}(?:\s*-\s*\d{1,2}/\d{1,2}|\s+\d{1,2}/\d{1,2}|\.\d+)?)'
DECISION_RE = re.compile(
    r'\bCommittee\s+decided\s+to\s+(maintain|leave|keep|raise|increase|lower|reduce|decrease)\b'
    r'.{0,240}?target\s+range\s+for\s+the\s+federal\s+funds\s+rate\b.{0,160}?'
    r'\b(?:at|to)\s+' + RATE_TOKEN + r'\s+to\s+' + RATE_TOKEN + r'\s+percent\b',
    re.I | re.S)


def statement_parse(html: str, date: str, url: str) -> dict:
    txt = re.sub(r'\s+', ' ', plain(html))
    if 'Federal Reserve issues FOMC statement' not in txt:
        raise ValueError('FOMC 공식 정책성명서가 아닌 자료입니다: ' + date)
    # Only the Committee's actual decision clause, never dissenting voters' preferences.
    match = DECISION_RE.search(txt)
    if not match:
        raise ValueError('FOMC 결정 문장/목표금리 범위를 해석하지 못함: ' + date)
    verb = match.group(1).lower()
    action = 'hold' if verb in ('maintain', 'leave', 'keep') else 'hike' if verb in ('raise', 'increase') else 'cut'
    lower, upper = round(fraction_rate(match.group(2)), 4), round(fraction_rate(match.group(3)), 4)
    if not (0 <= lower <= upper <= 25 and 0 < upper - lower <= 1.0):
        raise ValueError('목표범위의 하한·상한이 잘못됨: ' + date)
    return dict(date=date, action=action, lower=lower, upper=upper, statement_url=url)


def schedule_dates(html: str, today: dt.date) -> list[str]:
    text = plain(html)
    # The Fed's HTML calendar has one heading per year, then month and meeting day range.
    blocks = re.split(r'(?i)\b(20\d{2})\s+FOMC\s+Meetings\b', text)
    dates = set()
    for i in range(1, len(blocks) - 1, 2):
        year = int(blocks[i])
        if not (today.year - 1 <= year <= today.year + 2):
            continue
        content = blocks[i + 1]
        # Months and day ranges are consecutive text items in each year's section.
        expr = r'(?m)^\s*(' + '|'.join(MONTHS.keys()) + r')\s*\n\s*\*?\s*(\d{1,2})\s*[-–]\s*(\d{1,2})\s*\*?\s*(?:\n|$)'
        for match in re.finditer(expr, content):
            month, start, finish = match.groups()
            try:
                end = dt.date(year, MONTHS[month], int(finish))
                if int(finish) < int(start):
                    # Cross-month meeting. Latest day belongs to following month.
                    mm = MONTHS[month] + 1
                    end = dt.date(year + (mm > 12), (mm - 1) % 12 + 1, int(finish))
                dates.add(end.isoformat())
            except ValueError:
                continue
    if not dates:
        raise ValueError('Fed 공식 FOMC 일정에서 회의 종료일을 추출하지 못했습니다.')
    return sorted(dates)


def nearly(a: float, b: float) -> bool:
    return abs(a - b) <= .0001


def validate_fed(file: Path) -> dict:
    data = json.loads(file.read_text(encoding='utf-8'))
    if data.get('series') != 'FED' or not isinstance(data.get('points'), list) or len(data['points']) < 60:
        raise ValueError('Fed 공식 시계열 JSON 파일을 확인할 수 없습니다.')
    obs = data['points']
    if any(not isinstance(item.get('lower'), (float, int)) or not isinstance(item.get('upper'), (float, int)) for item in obs):
        raise ValueError('Fed 공식 금리 시계열 구조가 올바르지 않습니다.')
    if data.get('as_of') != obs[-1]['date']:
        raise ValueError('Fed 금리 관측일이 일치하지 않습니다.')
    # Derived fields are optional in older compatible snapshots.
    data['lower'] = obs[-1]['lower']
    data['upper'] = obs[-1]['upper']
    return data


def effective_date_for(last: dict, before: dict, fed: dict) -> str:
    changed = fed.get('last_change')
    if not changed or not nearly(changed['upper_bp'], 100 * (last['upper'] - before['upper'])):
        raise ValueError('최근 FOMC 금리 변경 내역이 FRED 시계열과 일치하지 않습니다.')
    effective_date = changed['date']
    lag = (dt.date.fromisoformat(effective_date) - dt.date.fromisoformat(last['date'])).days
    if not (0 <= lag <= 7):
        raise ValueError('FOMC 결정일과 금리 적용일의 차이가 비정상적입니다.')
    if not (nearly(fed['last_change'].get('previous_upper'), before['upper']) and
            nearly(fed['last_change'].get('previous_lower'), before['lower'])):
        raise ValueError('이전 목표범위가 연준 성명서와 FRED 시계열에서 일치하지 않습니다.')
    return effective_date


def build(fomc_pages: dict[str, str], fed: dict, calendar_html: str, today: dt.date) -> dict:
    # Annual press-release archives are the authority for recognizing a new meeting.
    links = []
    for year, html in fomc_pages.items():
        links.extend(archive_links(html, int(year), today))
    links = sorted(dict(links).items(), reverse=True)
    if len(links) < 3:
        raise ValueError('금리 결정 이력 확인에 필요한 FOMC 성명서가 부족합니다.')
    # Keep crawling back until both the previous meeting and the last actual change are found.
    meetings = []
    last_pair = None
    for date, url in links[:24]:
        item = statement_parse(download(url), date, url)
        meetings.append(item)
        if len(meetings) >= 2:
            newer, older = meetings[-2], meetings[-1]
            delta_lo = round((newer['lower'] - older['lower']) * 100, 4)
            delta_hi = round((newer['upper'] - older['upper']) * 100, 4)
            if not nearly(delta_lo, delta_hi):
                raise ValueError('하한과 상한의 변경폭이 서로 다릅니다.')
            if newer['action'] != ('hold' if nearly(delta_hi, 0) else 'hike' if delta_hi > 0 else 'cut'):
                raise ValueError('연준 발표의 정책 방향과 이전 회의 대비 금리 변경폭이 다릅니다: ' + newer['date'])
            newer['change_bp'] = delta_hi
            if not nearly(delta_hi, 0) and last_pair is None:
                last_pair = (newer, older)
                break
    if not last_pair or len(meetings) < 2:
        raise ValueError('최근 금리 변경회의를 공식 성명서에서 확인하지 못했습니다.')
    latest = meetings[0]
    if not nearly(latest['lower'], fed['lower']) or not nearly(latest['upper'], fed['upper']):
        raise ValueError('새 FOMC 발표는 발견됐지만 FRED의 최신 금리와 아직 일치하지 않습니다. 다음 갱신 때 재확인합니다.')
    last, before = last_pair
    changed_at = effective_date_for(last, before, fed)
    dates = schedule_dates(calendar_html, today)
    next_scheduled = next((x for x in dates if x > latest['date']), None)
    if not next_scheduled:
        raise ValueError('공식 FOMC 일정에서 다음 회의 날짜를 확인하지 못했습니다. 기존 자료를 보호합니다.')
    return {
        'series': 'FOMC',
        'source': 'Board of Governors of the Federal Reserve System - FOMC statements',
        'checked_on': today.isoformat(),
        'next_scheduled_decision_date': next_scheduled,
        'latest_meeting': {
            'date': latest['date'], 'action': latest['action'], 'change_bp': latest['change_bp'],
            'lower': latest['lower'], 'upper': latest['upper'], 'statement_url': latest['statement_url']
        },
        'last_change_meeting': {
            'date': last['date'], 'effective_date': changed_at, 'action': last['action'],
            'change_bp': last['change_bp'], 'before_lower': before['lower'], 'before_upper': before['upper'],
            'after_lower': last['lower'], 'after_upper': last['upper'], 'statement_url': last['statement_url']
        }
    }


def main():
    print('연준 FOMC 공식 발표문 자동 수집 시작 (Fed 금리 시계열 교차검증)', flush=True)
    today = dt.datetime.now(dt.timezone.utc).date()
    fed = validate_fed(FED_FILE)
    pages = {}
    for year in (today.year, today.year - 1):
        print('  연준 공식 FOMC 성명서 목록:', year, flush=True)
        pages[str(year)] = download(ARCHIVE.format(year=year))
    print('  연준 공식 회의 일정 확인...', flush=True)
    schedule = download(CALENDAR)
    result = build(pages, fed, schedule, today)
    previous = json.loads(OUTPUT.read_text(encoding='utf-8')) if OUTPUT.exists() else {}

    # Record the first verification time only when a genuinely NEW meeting
    # replaces a previously verified meeting. Never restart the 24h timer
    # on subsequent daily collection runs.
    current_meeting = result['latest_meeting']
    prior_meeting = previous.get('latest_meeting') or {}
    old_date = prior_meeting.get('date')
    new_date = current_meeting['date']

    if old_date and new_date < old_date:
        raise ValueError('Official meeting date moved backwards; preserve prior verified JSON')

    if old_date == new_date:
        stamp = prior_meeting.get('first_verified_at_utc')
        if isinstance(stamp, str) and stamp:
            current_meeting['first_verified_at_utc'] = stamp
    elif old_date and new_date > old_date:
        current_meeting['first_verified_at_utc'] = (
            dt.datetime.now(dt.timezone.utc)
            .isoformat(timespec='seconds')
            .replace('+00:00', 'Z')
        )

    # Don't make a new commit every day if the verified meeting and calendar haven't changed.
    compare_keys = ('latest_meeting', 'last_change_meeting', 'next_scheduled_decision_date')
    if all(result.get(k) == previous.get(k) for k in compare_keys):
        print('성공: 기존 FOMC 결과가 최신입니다. 데이터 변경 없음.')
    else:
        OUTPUT.parent.mkdir(exist_ok=True)
        temp = OUTPUT.with_suffix('.json.tmp')
        try:
            temp.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
            os.replace(temp, OUTPUT)
        finally:
            temp.unlink(missing_ok=True)
        print('성공: 새로운 FOMC 공식 회의 결과 저장:', OUTPUT)
    latest = result['latest_meeting']
    action = {'hold': '동결', 'hike': '인상', 'cut': '인하'}[latest['action']]
    print(f"  최근 FOMC {latest['date']} · {action} ({latest['change_bp']:+g}bp) · {latest['lower']:.2f}~{latest['upper']:.2f}%")
    print('  공식 성명서:', latest['statement_url'])
    print('  다음 예정 FOMC 결정일:', result['next_scheduled_decision_date'])


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('FOMC 자동 수집/검증 실패 — 기존 회의 결과 파일은 변경하지 않았습니다:', exc, file=sys.stderr)
        sys.exit(1)
