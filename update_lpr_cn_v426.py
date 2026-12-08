#!/usr/bin/env python3
"""Market Lens V4.26: collect China LPR 1Y and 5Y+ monthly observations.

Usage:
  python3 update_lpr_cn_v426.py --check    # read-only
  python3 update_lpr_cn_v426.py --apply    # atomic write, after validation

Bank of China provides the long official-bank historical table; selected
public CFETS announcements are independently cross-checked. For future months,
new BOC-published entries are identified as BOC-published, not as independently
CFETS-announcement-verified, until an additional announcement URL is supplied.
"""
import argparse
import datetime as dt
import html
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

BOC_URL = "https://www.boc.cn/fimarkets/lilv/fd32/201310/t20131031_2591219.html"
CFETS_ANCHORS = {
    "2026-09-20": "https://www.chinamoney.com.cn/chinese/rdgz/20260920/3420412.html",
    "2026-11-20": "https://www.chinamoney.com.cn/chinese/rdgz/20261120/3453464.html",
}
OUTPUT = Path("data/lpr_cn.json")
START = "2019-08-20"
MIN_COUNT = 88
FIRST_FLOOR = "2026-11-20"
HEADERS = ("2026-09-20", "2026-11-20")
USER_AGENT = "Mozilla/5.0 (compatible; MarketLens-LPR/4.26)"


def fetch(url):
    proc = subprocess.run(
        ["curl", "-fLsS", "--compressed", "--retry", "2", "--connect-timeout", "12",
         "--max-time", "40", "-A", USER_AGENT, url],
        capture_output=True,
        timeout=60,
        check=False,
    )
    if proc.returncode or len(proc.stdout) < 400:
        error = proc.stderr.decode("utf-8", "replace")[:230]
        raise ValueError(f"HTTP fetch failed for {url}: curl={proc.returncode}, size={len(proc.stdout)}; {error}")
    return proc.stdout


def decode(raw):
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeError:
            pass
    raise ValueError("Website character encoding unsupported")


def strip_cell(cell):
    cell = re.sub(r"<[^>]*>", " ", cell, flags=re.S)
    return re.sub(r"\s+", "", html.unescape(cell)).replace("\uff05", "%")


def extract_boc(raw):
    source = decode(raw)
    result = []
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr\s*>", source, flags=re.I | re.S):
        cells = re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]\s*>", row, flags=re.I | re.S)
        values = [strip_cell(cell) for cell in cells]
        if len(values) < 3 or not re.fullmatch(r"20\d{2}-\d{2}-\d{2}", values[0]):
            continue
        if not all(re.fullmatch(r"\d+(?:\.\d+)?%", value) for value in values[1:3]):
            raise ValueError(f"Invalid BOC LPR rate format at {values[0]}: {values[1:3]}")
        result.append({"date": values[0], "lpr_1y": round(float(values[1][:-1]), 2),
                       "lpr_5y_plus": round(float(values[2][:-1]), 2)})
    return sorted(result, key=lambda row: row["date"])


def month_idx(day):
    d = dt.date.fromisoformat(day)
    return d.year * 12 + d.month


def validate_boc(rows):
    if len(rows) < MIN_COUNT:
        raise ValueError(f"Only {len(rows)} BOC rows, expected at least {MIN_COUNT}")
    if rows[0]["date"] != START:
        raise ValueError(f"Unexpected historical start {rows[0]['date']}, expected {START}")
    if rows[-1]["date"] < FIRST_FLOOR:
        raise ValueError(f"Source appears stale, newest={rows[-1]['date']}")
    seen = set()
    today_cn = (dt.datetime.now(dt.timezone(dt.timedelta(hours=8)))).date()
    for index, row in enumerate(rows):
        day = row["date"]
        date = dt.date.fromisoformat(day)
        month = day[:7]
        if date > today_cn:
            raise ValueError(f"Future observation date: {day}")
        if month in seen:
            raise ValueError(f"Duplicate month {month}")
        seen.add(month)
        if index > 0 and month_idx(day) != month_idx(rows[index-1]["date"]) + 1:
            raise ValueError(f"Missing month between {rows[index-1]['date']} and {day}")
        for key in ("lpr_1y", "lpr_5y_plus"):
            rate = row[key]
            if not (0 < rate < 15) or abs(rate * 20 - round(rate * 20)) > 1e-6:
                raise ValueError(f"Implausible/non-0.05% increment rate: {day} {key}={rate}")
    irregular = [row["date"] for row in rows if dt.date.fromisoformat(row["date"]).weekday() >= 5]
    unverified_weekends = set(irregular).difference(CFETS_ANCHORS)
    if unverified_weekends:
        raise ValueError(f"Weekend observations lack an official CFETS announcement: {sorted(unverified_weekends)}")
    return irregular


def clean_cfets(raw):
    text = decode(raw)
    text = re.sub(r"<script\b[^>]*>.*?</script\s*>", "", text, flags=re.I | re.S)
    text = re.sub(r"<style\b[^>]*>.*?</style\s*>", "", text, flags=re.I | re.S)
    return re.sub(r"\s+", "", html.unescape(re.sub(r"<[^>]*>", "", text))).replace("\uff05", "%")


def verify_cfets(date_string, url, expected):
    text = clean_cfets(fetch(url))
    d = dt.date.fromisoformat(date_string)
    if not re.search(rf"{d.year}\u5e740?{d.month}\u67080?{d.day}\u65e5", text):
        raise ValueError(f"CFETS announcement date does not match {date_string}: {url}")
    one = re.search(r"1\u5e74\u671fLPR\u4e3a(\d+(?:\.\d+)?)%", text, re.I)
    five = re.search(r"5\u5e74\u671f\u4ee5\u4e0aLPR\u4e3a(\d+(?:\.\d+)?)%", text, re.I)
    if not one or not five:
        raise ValueError(f"CFETS LPR numbers not present in announcement: {url}")
    observed = (round(float(one.group(1)), 2), round(float(five.group(1)), 2))
    target = (expected["lpr_1y"], expected["lpr_5y_plus"])
    if observed != target:
        raise ValueError(f"BOC / CFETS disagreement on {date_string}: {target} vs {observed}")
    return observed


def validate_old(path, rows):
    if not path.exists():
        return "first install"
    old = json.loads(path.read_text(encoding="utf-8"))
    if old.get("series") != "LPR_CN" or not isinstance(old.get("points"), list):
        raise ValueError(f"Refuse to overwrite unrecognized existing JSON: {path}")
    previous = old["points"]
    if len(previous) > len(rows):
        raise ValueError("Source has fewer rows than current dataset; existing history preserved")
    if rows[:len(previous)] != previous:
        raise ValueError("Historical record changed or disappeared; manual review required")
    return "unchanged" if len(previous) == len(rows) else f"append {len(rows)-len(previous)} month(s)"


def build(rows):
    latest = rows[-1]["date"]
    independently_checked_latest = latest if latest in CFETS_ANCHORS else max(
        (anchor for anchor in CFETS_ANCHORS if anchor <= latest), default=None)
    return {
        "series": "LPR_CN",
        "country": "CN",
        "instrument": "China Loan Prime Rate (LPR), 1Y and over-5Y",
        "source": "Bank of China (LPR table published by National Interbank Funding Center / CFETS)",
        "source_url": BOC_URL,
        "cfets_reference_url": "https://www.chinamoney.com.cn/chinese/bklpr/",
        "cfets_verified_announcements": dict(CFETS_ANCHORS),
        "cfets_latest_independently_verified_date": independently_checked_latest,
        "as_of": latest,
        "start_date": START,
        "unit": "percent_per_annum",
        "frequency": "monthly_announcement_only",
        "points": rows,
    }


def atomic_save(path, document):
    path.parent.mkdir(parents=True, exist_ok=True)
    content = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
    fd, temp_name = tempfile.mkstemp(prefix=".lpr_cn_", suffix=".json.tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(content)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.remove(temp_name)


def main():
    parser = argparse.ArgumentParser(description="V4.26 China LPR monthly official-bank collector")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Do not write")
    mode.add_argument("--apply", action="store_true", help="Write validated JSON atomically")
    args = parser.parse_args()

    print("=== Market Lens V4.26 | LPR 1Y + 5Y+ ===", flush=True)
    rows = extract_boc(fetch(BOC_URL))
    weekends = validate_boc(rows)
    by_date = {row["date"]: row for row in rows}
    for day, url in CFETS_ANCHORS.items():
        if day not in by_date:
            raise ValueError(f"Missing official anchor observation {day}")
        rates = verify_cfets(day, url, by_date[day])
        print(f"CFETS cross-check PASS: {day} -> {rates[0]:.2f}% / {rates[1]:.2f}%")
    state = validate_old(OUTPUT, rows)
    print(f"History: {len(rows)} month(s), {rows[0]['date']} -> {rows[-1]['date']}")
    print(f"Latest LPR: 1Y {rows[-1]['lpr_1y']:.2f}%, 5Y+ {rows[-1]['lpr_5y_plus']:.2f}%")
    print(f"Weekend announcements: {weekends or 'none'} (cross-checked where applicable)")
    print(f"Existing data state: {state}")
    latest = rows[-1]["date"]
    if latest not in CFETS_ANCHORS:
        print("NOTE: latest month is from the BOC-published official-bank table; ")
        print("      newest CFETS individual announcement is not independently checked yet.")
    document = build(rows)
    if args.check:
        print("PASS --check (no files changed)")
    else:
        if state == "unchanged":
            print("PASS --apply (no content change)")
        else:
            atomic_save(OUTPUT, document)
            print(f"PASS --apply -> {OUTPUT} ({OUTPUT.stat().st_size} bytes)")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        sys.exit(1)
