#!/usr/bin/env python3
"""Market Lens V4.27: ChinaBond (CCDC) government yield curve, 10Y point.

Usage (from economic-dashboard repository root):
  python3 update_cgb10_chinabond_v427.py --check  # read-only, no JSON modified
  python3 update_cgb10_chinabond_v427.py --apply  # validated, atomic JSON write

First installation: fetches 2016-12-01 to latest available ChinaBond trading day
in short non-overlapping intervals. Later runs: query an overlapping recent window,
verify it against the persisted historical observations, append only new official
published values. No interpolations, synthetic points, or assumed holidays.

WARNING: This is the 10-year maturity *point* on the published ChinaBond government
bond valuation yield curve, NOT a traded on-the-run bond's market quote.
Only standard-library modules and system curl required.
"""
from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
from html.parser import HTMLParser
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from urllib.parse import urlencode

ENDPOINT = "https://yield.chinabond.com.cn/cbweb-pbc-web/pbc/historyQuery"
SOURCE_PAGE = "https://yield.chinabond.com.cn/cbweb-pbc-web/pbc/showHistory?locale=en_US"
CURVE_NAME = "中债国债收益率曲线"
FIRST_DATE = date(2016, 12, 1)
OUTPUT = Path("data/cgb10_chinabond.json")
WINDOW_DAYS = 100  # Shorter than official one-year maximum, avoids overly large responses.
OVERLAP_DAYS = 70  # Verify last observations when refreshing.
MIN_BACKFILL_OBSERVATIONS = 1900
MAX_STALENESS_DAYS = 14  # Prevent labeling an outdated published rate as current.
# Checked against the official ChinaBond site during the 2026-12-08 probe.
CHECKPOINTS = {
    "2016-12-01": 2.9893,
    "2016-12-09": 3.0853,
    "2026-11-27": 1.5972,
    "2026-12-07": 1.5484,
}
UA = "Mozilla/5.0 (compatible; MarketLens-ChinaBond/4.27)"


class TableRows(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []
        self.current_row = None
        self.cell_parts = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.current_row = []
        elif tag in ("td", "th") and self.current_row is not None:
            self.cell_parts = []

    def handle_data(self, data):
        if self.cell_parts is not None:
            self.cell_parts.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell_parts is not None:
            self.current_row.append(" ".join("".join(self.cell_parts).split()))
            self.cell_parts = None
        elif tag == "tr" and self.current_row is not None:
            if self.current_row:
                self.rows.append(self.current_row)
            self.current_row = None
            self.cell_parts = None


def today_in_china():
    return datetime.now(timezone(timedelta(hours=8))).date()


def query_window(start: date, end: date):
    params = {
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "gjqx": "0", "qxId": "hzsylqx", "locale": "cn_ZH",
    }
    url = ENDPOINT + "?" + urlencode(params)
    proc = subprocess.run(
        ["curl", "-fLsS", "--compressed", "--retry", "2", "--retry-delay", "1",
         "--connect-timeout", "12", "--max-time", "45", "-A", UA, url],
        capture_output=True, timeout=165, check=False,
    )
    if proc.returncode or len(proc.stdout) < 400:
        raise ValueError(
            f"ChinaBond request failed {start}..{end}: curl={proc.returncode}, "
            f"bytes={len(proc.stdout)}, stderr={proc.stderr.decode(errors='replace')[:160]}"
        )
    document = proc.stdout.decode("utf-8", errors="replace")
    parser = TableRows()
    parser.feed(document)
    headers = [r for r in parser.rows if len(r) >= 10 and r[0] in ("曲线名称", "Yield Curve Name")]
    if not headers or not any(re.fullmatch(r"10\s*(?:年|Y|Yr)", r[8], re.I) for r in headers):
        raise ValueError(f"Unrecognized 10Y column header for {start}..{end}; refusing positional extraction")
    found = {}
    for row in parser.rows:
        if len(row) < 10 or row[0] != CURVE_NAME:
            continue
        raw_day = row[1]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_day):
            raise ValueError(f"Bad government curve day: {raw_day!r}")
        day = date.fromisoformat(raw_day)
        if not start <= day <= end:
            raise ValueError(f"ChinaBond returned date outside requested window: {day}")
        raw = row[8].strip().replace("%", "")
        if not re.fullmatch(r"\d+(?:\.\d+)?", raw):
            raise ValueError(f"Bad 10Y rate on {day}: {raw!r}")
        value = float(raw)
        if not math.isfinite(value) or not 0.0 < value < 15.0:
            raise ValueError(f"Implausible 10Y rate on {day}: {value}")
        if raw_day in found:
            raise ValueError(f"Duplicate official day in query response: {raw_day}")
        found[raw_day] = value
    if not found:
        raise ValueError(f"No ChinaBond government 10Y observations in window {start}..{end} (HTTP bytes={len(proc.stdout)})")
    return found


def get_windows(start, end):
    day = start
    while day <= end:
        finish = min(day + timedelta(days=WINDOW_DAYS - 1), end)
        yield day, finish
        day = finish + timedelta(days=1)


def load_prior(today):
    if not OUTPUT.exists():
        return None
    old = json.loads(OUTPUT.read_text(encoding="utf-8"))
    if (not isinstance(old, dict) or old.get("series") != "CGB10_CN"
            or old.get("source_id") != "CCDC_CHINABOND_GOVERNMENT_YIELD_CURVE"):
        raise ValueError(f"Existing file is not the recognized ChinaBond 10Y schema: {OUTPUT}")
    points = old.get("points")
    if not isinstance(points, list) or not points:
        raise ValueError("Existing ChinaBond JSON has no valid observations")
    old_values = {}
    for row in points:
        if not isinstance(row, dict) or set(row) != {"date", "value"}:
            raise ValueError("Existing JSON contains unexpected point fields")
        raw_date, raw_value = row["date"], row["value"]
        if not isinstance(raw_date, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_date):
            raise ValueError(f"Bad persisted date: {raw_date}")
        day = date.fromisoformat(raw_date)
        if day > today or day < FIRST_DATE:
            raise ValueError(f"Persisted date out of permitted bounds: {day}")
        if (isinstance(raw_value, bool) or not isinstance(raw_value, (int, float))
                or not math.isfinite(raw_value) or not 0 < raw_value < 15):
            raise ValueError(f"Persisted rate invalid on {day}")
        if raw_date in old_values:
            raise ValueError(f"Duplicate persisted day {raw_date}")
        old_values[raw_date] = float(raw_value)
    if list(old_values) != sorted(old_values):
        raise ValueError("Persisted dates out of order")
    if old.get("as_of") != max(old_values) or old.get("start_date") != min(old_values):
        raise ValueError("Persisted data date metadata does not match points")
    return old_values


def verify_quality(observations, today, first_install):
    if not observations:
        raise ValueError("No data")
    days = sorted(date.fromisoformat(day) for day in observations)
    if days[0] < FIRST_DATE or days[-1] > today:
        raise ValueError(f"Unexpected historical bounds: {days[0]}..{days[-1]}")
    if first_install:
        if days[0] > FIRST_DATE + timedelta(days=7):
            raise ValueError(f"10Y backfill starts too late: {days[0]}")
        if len(days) < MIN_BACKFILL_OBSERVATIONS:
            raise ValueError(f"10Y backfill incomplete: {len(days)} records, expect at least {MIN_BACKFILL_OBSERVATIONS}")
    if (today - days[-1]).days > MAX_STALENESS_DAYS:
        raise ValueError(f"ChinaBond data too stale: last={days[-1]}, today={today}")
    # Validating against fixed known official observations prevents accidental curve/column changes.
    for day, expected in CHECKPOINTS.items():
        if date.fromisoformat(day) > today:
            continue
        actual = observations.get(day)
        if actual is None or abs(actual - expected) > 0.000051:
            raise ValueError(f"Official reference mismatch on {day}: {actual} vs {expected}")
    if first_install:
        gaps = [(a, b, (b - a).days) for a, b in zip(days, days[1:]) if (b - a).days > 20]
        if gaps:
            raise ValueError(f"Unusually long historical data gap (no synthetic fill): {gaps[:5]}")
    return days[0], days[-1]


def build_json(observations):
    ordered_days = sorted(observations)
    return {
        "series": "CGB10_CN",
        "country": "CN",
        "instrument": "ChinaBond Government Bond Yield Curve (10-year maturity point, YTM)",
        "source": "China Central Depository & Clearing Co. (CCDC / ChinaBond)",
        "source_id": "CCDC_CHINABOND_GOVERNMENT_YIELD_CURVE",
        "source_url": SOURCE_PAGE,
        "rate_definition": "Published fitted government bond yield-curve rate at exactly 10 years; not a single benchmark bond's yield",
        "unit": "percent_per_annum",
        "frequency": "trading_day_observations_only",
        "start_date": ordered_days[0],
        "as_of": ordered_days[-1],
        "points": [{"date": day, "value": observations[day]} for day in ordered_days],
    }


def atomic_write(obj):
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(obj, ensure_ascii=False, indent=2) + "\n"
    fd, name = tempfile.mkstemp(prefix=".cgb10_cn_", suffix=".tmp", dir=OUTPUT.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, OUTPUT)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def main():
    cli = argparse.ArgumentParser(description="V4.27 ChinaBond 10Y official yield-curve collector")
    modes = cli.add_mutually_exclusive_group(required=True)
    modes.add_argument("--check", action="store_true", help="Verify official data without writing files")
    modes.add_argument("--apply", action="store_true", help="Write verified JSON atomically")
    args = cli.parse_args()

    today = today_in_china()
    prior = load_prior(today)
    first_install = prior is None
    start = FIRST_DATE if first_install else max(FIRST_DATE, date.fromisoformat(max(prior)) - timedelta(days=OVERLAP_DAYS))
    windows = list(get_windows(start, today))
    print("=== Market Lens V4.27 | ChinaBond CGB 10Y ===", flush=True)
    print("Source: CCDC ChinaBond Government Yield Curve / 10Y maturity point", flush=True)
    print("Definition: fitted yield-curve 10Y, not a specific 10-year benchmark bond", flush=True)
    print(f"Mode: {'CHECK (read-only)' if args.check else 'APPLY (atomic JSON)'}", flush=True)
    print(f"Source windows: {len(windows)}, from {start} through {today}", flush=True)
    observed = dict(prior or {})
    fetched = {}
    for index, (a, b) in enumerate(windows, 1):
        chunk = query_window(a, b)
        for day, value in chunk.items():
            if day in fetched:
                raise ValueError(f"Unexpected duplicate day in downloaded windows: {day}")
            if day in observed and abs(observed[day] - value) > 0.000051:
                raise ValueError(f"Official history revision {day}: saved {observed[day]} vs now {value}; no overwrite")
            fetched[day] = value
        print(f"[{index:02d}/{len(windows):02d}] {a} .. {b}: {len(chunk)} official dates", flush=True)
    # On a refresh, refuse silently treating an incomplete API response as success.
    if prior is not None:
        previously_in_window = [day for day in prior if start.isoformat() <= day <= today.isoformat()]
        lost = sorted(set(previously_in_window) - set(fetched))
        if lost:
            raise ValueError(f"Previously verified dates absent from fresh source response: {lost[:8]}")
    observed.update(fetched)
    first, last = verify_quality(observed, today, first_install)
    document = build_json(observed)
    state = "first install" if first_install else "unchanged" if len(observed) == len(prior) else f"append {len(observed)-len(prior)}"
    print(f"History: {len(observed)} real dates; {first} .. {last}", flush=True)
    print(f"Latest 10Y: {observed[last.isoformat()]:.4f}% (ChinaBond published maturity point)", flush=True)
    print(f"Existing data state: {state}", flush=True)
    if args.check:
        print("PASS --check (no files changed)")
    elif prior is not None and document == json.loads(OUTPUT.read_text(encoding="utf-8")):
        print("PASS --apply (no content change)")
    else:
        atomic_write(document)
        print(f"PASS --apply -> {OUTPUT} ({OUTPUT.stat().st_size} bytes)")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"FAIL: {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)
