#!/usr/bin/env python3
"""Market Lens V4.25: PBOC official overnight reverse-repo rate collector (v2).

Examples:
    python3 update_pboc_overnight.py --check
    python3 update_pboc_overnight.py --apply

No invented daily observations, no carrying rates across non-observation days.
Run --check first. --apply modifies ONLY data/pboc_overnight.json.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
import time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

ROOT = "https://www.pbc.gov.cn/zhengcehuobisi/125207/125213/125431/125475/"
FIRST_DATE = "2026-11-02"
OUT = Path("data/pboc_overnight.json")
SERIES = "PBOC_ON"
MAX_PAGES = 200  # Stop as soon as a listing page crosses the 2026-11-02 boundary.


class VisibleHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.links: list[tuple[str, str]] = []
        self.hidden = 0
        self.href: str | None = None
        self.anchor: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style"}:
            self.hidden += 1
        if tag == "a" and self.hidden == 0:
            self.href = dict(attrs).get("href")
            self.anchor = []

    def handle_data(self, data):
        if self.hidden:
            return
        self.parts.append(data)
        if self.href is not None:
            self.anchor.append(data)

    def handle_endtag(self, tag):
        if tag == "a":
            if self.href:
                self.links.append(("".join(self.anchor).strip(), self.href))
            self.href = None
            self.anchor = []
        if tag in {"script", "style"} and self.hidden:
            self.hidden -= 1

    @property
    def body(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self.parts))


def fetch(url: str) -> VisibleHTML:
    if not url.startswith(ROOT) or urlparse(url).hostname != "www.pbc.gov.cn":
        raise ValueError(f"Untrusted source URL: {url}")
    p = subprocess.run(
        ["curl", "-fLsS", "--compressed", "--retry", "2", "--retry-delay", "1",
         "--connect-timeout", "10", "--max-time", "30", "-A", "Mozilla/5.0", url],
        capture_output=True,
    )
    if p.returncode != 0 or len(p.stdout) < 500:
        raise RuntimeError(
            f"PBOC source unreachable ({url}); curl={p.returncode}; "
            + p.stderr.decode(errors="replace")[:160]
        )
    raw = p.stdout
    decoded = None
    for enc in ("utf-8", "gb18030"):
        try:
            candidate = raw.decode(enc)
        except UnicodeDecodeError:
            continue
        if "公开市场" in candidate or "中国人民银行" in candidate:
            decoded = candidate
            break
    if decoded is None:
        raise RuntimeError("PBOC response did not contain recognizable Chinese text")
    page = VisibleHTML()
    page.feed(decoded)
    return page


def get_links(page: VisibleHTML, listing_url: str) -> list[str]:
    urls = []
    for title, href in page.links:
        if "公开市场业务交易公告" not in title or "第" not in title:
            continue
        url = urljoin(listing_url, href)
        if re.search(r"/20\d{2}\d{2}\d{2}\d+/index\.html$", url) and url not in urls:
            urls.append(url)
    return urls


def announcement_date(url: str) -> str:
    m = re.search(r"/(20\d{2})(\d{2})(\d{2})\d+/index\.html$", url)
    if not m:
        raise ValueError(f"Unknown official announcement URL date: {url}")
    return dt.date(int(m[1]), int(m[2]), int(m[3])).isoformat()


def parse_detail(doc: VisibleHTML, url: str) -> dict | None:
    body = doc.body
    # The official '公开市场业务交易公告' feed also includes central-bank
    # bill auctions (央行票据) and other instruments. Those notices are NOT
    # overnight reverse-repo observations and may use different date layouts.
    # Classify by the actual instrument BEFORE enforcing its data schema.
    if "隔夜逆回购操作" not in body:
        return None

    match = re.search(r"(20\d{2})年\s*(\d{1,2})月\s*(\d{1,2})日\s*中国人民银行", body)
    if not match:
        raise RuntimeError(f"Official announcement date not found in body: {url}")
    date = dt.date(int(match[1]), int(match[2]), int(match[3])).isoformat()
    if date != announcement_date(url):
        raise RuntimeError(f"URL/body date mismatch at {url}: {date}")
    if date < FIRST_DATE:
        return None  # Pre-reform 7-day policy rate is a separate series.

    # Rate is directly alongside '隔夜' in the operation details table.
    # HTML splits characters into separate cells, e.g. '隔夜 1. 25 %'.
    rates = re.findall(r"隔夜\s*(\d{1,2})\s*[.．]\s*(\d{1,3})\s*%", body)
    parsed_rates = {float(f"{whole}.{fraction}") for whole, fraction in rates}
    if len(parsed_rates) != 1:
        raise RuntimeError(f"Expected one overnight operation rate at {url}; found {sorted(parsed_rates)}")
    rate = next(iter(parsed_rates))
    if not (0.0 < rate < 15.0):
        raise RuntimeError(f"Implausible PBOC overnight operation rate: {rate}")
    return {"date": date, "value": rate, "source_url": url}


def collect() -> list[dict]:
    found: dict[str, dict] = {}
    skipped_other_instruments = 0
    earliest_page = None
    for page_no in range(1, MAX_PAGES + 1):
        url = ROOT + ("index.html" if page_no == 1 else f"17081-{page_no}.html")
        listing = fetch(url)
        links = get_links(listing, url)
        if len(links) < 1:
            raise RuntimeError(f"No announcement links on listing page {page_no}: {url}")
        print(f"목록 {page_no}페이지: 공고 {len(links)}건 발견", flush=True)
        for link in links:
            date_hint = announcement_date(link)
            earliest_page = min(date_hint, earliest_page) if earliest_page else date_hint
            if date_hint < FIRST_DATE:
                continue
            parsed = parse_detail(fetch(link), link)
            if parsed is None:
                skipped_other_instruments += 1
                print(f"  대상 외 공고 제외: {link.rsplit('/', 2)[-2]}", flush=True)
                continue
            earlier = found.get(parsed["date"])
            if earlier and earlier["value"] != parsed["value"]:
                raise RuntimeError(f"Conflicting official values for {parsed['date']}")
            found[parsed["date"]] = parsed
            time.sleep(0.10)  # Keep the official website request rate modest.
        if earliest_page < FIRST_DATE:
            break
    print(f"대상 외 공고 제외 합계: {skipped_other_instruments}건", flush=True)
    points = [found[k] for k in sorted(found)]
    if len(points) < 10 or points[0]["date"] != FIRST_DATE:
        raise RuntimeError(f"Incomplete post-reform history: {len(points)} points; first={points[0]['date'] if points else 'none'}")
    if points[-1]["date"] > dt.date.today().isoformat():
        raise RuntimeError("Future-dated observations are not allowed")
    return points


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true", help="Read-only source collection + verification")
    mode.add_argument("--apply", action="store_true", help="Update only data/pboc_overnight.json")
    args = parser.parse_args()

    points = collect()
    old = None
    if OUT.exists():
        old = json.loads(OUT.read_text(encoding="utf-8"))
        if old.get("series") != SERIES or not isinstance(old.get("points"), list):
            raise RuntimeError(f"Existing JSON identity mismatch: {OUT}")
        old_by_date = {p["date"]: p["value"] for p in old["points"]}
        new_by_date = {p["date"]: p["value"] for p in points}
        for date, value in old_by_date.items():
            if date not in new_by_date:
                raise RuntimeError(f"Refusing to lose a previously verified observation: {date}")
            if value != new_by_date[date]:
                raise RuntimeError(f"Official historical observation changed at {date}: {value} -> {new_by_date[date]}")

    latest = points[-1]
    print(f"검증한 익일물 금리: {len(points)}개 실측 공고")
    print(f"최초: {points[0]['date']} {points[0]['value']:.2f}%")
    print(f"최신: {latest['date']} {latest['value']:.2f}%")
    print(f"최신 공고: {latest['source_url']}")
    print("정책금리 변경일:")
    for prev, current in zip(points, points[1:]):
        if current["value"] != prev["value"]:
            print(f" - {current['date']}: {prev['value']:.2f}% -> {current['value']:.2f}%")
    if args.check:
        print("[검사 완료] 파일 수정 없음. --apply는 아직 실행하지 않아도 됩니다.")
        return

    payload = {
        "series": SERIES,
        "country": "CN",
        "instrument": "PBOC_overnight_reverse_repo_policy_rate",
        "source": "People's Bank of China: open market operations announcements",
        "unit": "percent_per_annum",
        "start_date": FIRST_DATE,
        "as_of": latest["date"],
        "points": [{"date": p["date"], "value": p["value"]} for p in points],
        "latest_source_url": latest["source_url"],
    }
    output = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    if OUT.exists() and OUT.read_text(encoding="utf-8") == output:
        print(f"변경 없음: {OUT}")
    else:
        # Commit safety is handled by Git; script modifies one data file only.
        tmp = OUT.with_suffix(".json.tmp")
        tmp.write_text(output, encoding="utf-8")
        tmp.replace(OUT)
        print(f"공식 데이터 저장 완료: {OUT}")


if __name__ == "__main__":
    try:
        main()
    except Exception as err:
        print(f"[중단] 공식 출처 수집·검증 실패: {err}", file=sys.stderr)
        sys.exit(1)
