#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# MARKETLENS_US_FRESHNESS_GUARD_V1: cross-tenor observation-day audit and selective retry
"""Market Lens: FRED / Federal Reserve H.15 Treasury constant-maturity yields.

Fetches official FRED graph CSV using curl (works on macOS and GitHub Actions),
validates ALL five series before publishing any JSON, preserves existing
JSON files on network or validation failure.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
SERIES = {
    "UST3M": ("DGS3MO", "us3m.json", "3개월"),
    "UST2": ("DGS2", "us2y.json", "2년"),
    "UST5": ("DGS5", "us5y.json", "5년"),
    "UST10": ("DGS10", "us10y.json", "10년"),
    "UST30": ("DGS30", "us30y.json", "30년"),
}
FRED_GRAPH_BASE = "https://fred.stlouisfed.org/graph/fredgraph.csv?id="
FRED_SERIES_BASE = "https://fred.stlouisfed.org/series/"
SOURCE = "Federal Reserve Board H.15 via FRED, Federal Reserve Bank of St. Louis"


def curl_csv(fred_id: str, *, refresh: bool = False) -> str:
    if not shutil.which("curl"):
        raise RuntimeError("curl 실행 프로그램을 찾을 수 없습니다.")
    url = FRED_GRAPH_BASE + fred_id
    command = [
        "curl", "-fLsS", "--connect-timeout", "15", "--max-time", "60",
        "--retry", "2"
    ]
    if refresh:
        # Request a fresh response. A CDN may still serve cached content;
        # therefore always validate actual observation dates after retry.
        command.extend(["-H", "Cache-Control: no-cache", "-H", "Pragma: no-cache"])
    command.append(url)
    result = subprocess.run(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=195,
        check=False,
    )
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"FRED {fred_id} 다운로드 실패 (curl {result.returncode}): {message}")
    return result.stdout.decode("utf-8-sig", errors="strict")

def parse_csv(csv_text: str, fred_id: str, today: dt.date) -> list[dict]:
    reader = csv.DictReader(io.StringIO(csv_text))
    if not reader.fieldnames or "observation_date" not in reader.fieldnames or fred_id not in reader.fieldnames:
        raise ValueError(f"{fred_id}: CSV 열 이름이 예상과 다릅니다. {reader.fieldnames}")
    start_year = today.year - 11  # Jan 1 of year-11: >10 calendar years of history
    by_date = {}
    for record in reader:
        day = (record.get("observation_date") or "").strip()
        raw = (record.get(fred_id) or "").strip()
        if not raw or raw == ".":
            continue  # weekends, holidays, missing observations
        try:
            parsed_day = dt.date.fromisoformat(day)
            value = float(raw)
        except ValueError:
            continue
        if parsed_day.year < start_year or parsed_day > today:
            continue
        if not (0 <= value <= 30):
            continue
        by_date[day] = round(value, 5)
    points = [{"date": date, "value": value} for date, value in sorted(by_date.items())]
    if len(points) < 100:
        raise ValueError(f"{fred_id}: 유효한 최근 6개 연도 자료가 부족합니다. ({len(points)}건)")
    latest = dt.date.fromisoformat(points[-1]["date"])
    if (today - latest).days > 14:
        raise ValueError(f"{fred_id}: 최근 관측일이 너무 오래됐습니다 ({latest}).")
    return points


def collect(today: dt.date | None = None) -> dict:
    today = today or dt.datetime.now(dt.timezone.utc).date()
    now_utc = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    output = {}
    for series_name, (fred_id, filename, label) in SERIES.items():
        print(f"FRED H.15 미국 국채 {label}({fred_id}) 수집 중...", flush=True)
        points = parse_csv(curl_csv(fred_id), fred_id, today)
        print(f"  검증 완료: {len(points):,}건 / {points[-1]['date']} / {points[-1]['value']:.2f}%", flush=True)
        output[filename] = {
            "series": series_name,
            "source": SOURCE,
            "source_url": FRED_SERIES_BASE + fred_id,
            "updated_utc": now_utc,
            "as_of": points[-1]["date"],
            "points": points,
        }

    # Never regress a series if the new FRED CSV is older than an existing
    # verified local JSON (temporary CDN cache / source consistency issue).
    for series_name, (_, filename, label) in SERIES.items():
        path = DATA / filename
        if not path.is_file():
            continue
        try:
            previous = json.loads(path.read_text(encoding="utf-8"))
            prior_points = previous.get("points")
            if (previous.get("series") != series_name or
                    not isinstance(prior_points, list) or len(prior_points) < 100 or
                    not isinstance(prior_points[-1], dict)):
                continue
            prior_date = prior_points[-1].get("date")
            if previous.get("as_of") != prior_date or not isinstance(prior_date, str):
                continue
            parsed_date = dt.date.fromisoformat(prior_date)
            if parsed_date > today:
                continue
            if prior_date > output[filename]["as_of"]:
                output[filename] = previous
                print(f"::warning title=US Treasury rollback prevented::"
                      f"{label}({filename}): 이번 FRED 응답이 기존 관측일보다 오래되어 "
                      f"{prior_date} 자료를 유지합니다.", flush=True)
        except (ValueError, TypeError, OSError, json.JSONDecodeError) as exc:
            print(f"기존 {filename} 검증 불가: {exc}. 새 공식 자료를 사용합니다.", flush=True)

    # A common observation day normally exists for H.15 maturities. When one
    # or more series lag, retry ONLY those maturities using no-cache headers.
    newest = max(obj["as_of"] for obj in output.values())
    behind = [(fred_id, filename, label)
              for fred_id, filename, label in SERIES.values()
              if output[filename]["as_of"] < newest]
    if behind:
        print(f"미국 국채 최신 관측일 불일치: 최선두 {newest}; "
              f"지연 만기 {', '.join(label for _, _, label in behind)} 재조회", flush=True)
    for fred_id, filename, label in behind:
        try:
            points = parse_csv(curl_csv(fred_id, refresh=True), fred_id, today)
            candidate_date = points[-1]["date"]
            if candidate_date >= output[filename]["as_of"]:
                output[filename] = {
                    **output[filename],
                    "points": points,
                    "as_of": candidate_date,
                    "updated_utc": now_utc,
                }
            print(f"  재조회 {label}: {output[filename]['as_of']} "
                  f"/ {output[filename]['points'][-1]['value']:.2f}%", flush=True)
        except Exception as exc:
            # Valid first-pass observations remain usable; do not lose them.
            print(f"  재조회 {label} 실패: {exc}. 최초 검증 자료 유지.", flush=True)

    final_dates = {filename: obj["as_of"] for filename, obj in output.items()}
    if len(set(final_dates.values())) > 1:
        details = ", ".join(
            f"{label}={final_dates[filename]}"
            for _, filename, label in SERIES.values()
        )
        print(f"::warning title=FRED H15 observation dates differ::"
              f"미국 국채 만기별 최신 관측일 불일치(재조회 후에도 유지): {details}. "
              f"공식값을 유지하며 날짜를 임의로 맞추지 않았습니다.", flush=True)
    else:
        print(f"미국 국채 5종 공통 최신 관측일 확인: "
              f"{next(iter(final_dates.values()))}", flush=True)
    return output

def save_validated(output: dict) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    staged = {}
    try:
        for name, obj in output.items():
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=DATA,
                prefix=".marketlens-", suffix=".tmp", delete=False
            ) as f:
                json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
                staged[name] = Path(f.name)
        for name, staged_file in staged.items():
            os.replace(staged_file, DATA / name)
            obj = output[name]
            print(f"저장 완료: data/{name} / {obj['as_of']} / {obj['points'][-1]['value']:.2f}%", flush=True)
    finally:
        for path in staged.values():
            path.unlink(missing_ok=True)


def main() -> int:
    try:
        output = collect()  # all five valid before writing
        save_validated(output)
        print("성공: 미국 국채금리 5종의 공식 FRED H.15 데이터 수집 완료.")
        return 0
    except Exception as exc:
        print(f"수집 실패: {exc}\n기존 data/us*.json 파일은 유지했습니다.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
