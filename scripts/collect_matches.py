#!/usr/bin/env python3
"""Collect licensed OpenFootball JSON datasets, normalize kickoff times to JST, and retain approved official-page links."""
from __future__ import annotations
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config/official_sources.json"
DATA = ROOT / "data/matches.json"
STATUS = ROOT / "data/collection_status.json"
JST = ZoneInfo("Asia/Tokyo")
UA = "SoccerLiveJapanBot/1.0 (+https://soccerlivejapan.github.io/; public dataset sync)"

def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default

def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + chr(10), encoding="utf-8")
    tmp.replace(path)

def walk_json(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk_json(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk_json(child)

def as_text(value):
    if isinstance(value, dict):
        return value.get("name") or value.get("alternateName") or ""
    if isinstance(value, list):
        return as_text(value[0]) if value else ""
    return str(value or "").strip()

def parse_event(event, source):
    typ = event.get("@type", [])
    types = typ if isinstance(typ, list) else [typ]
    if not any(str(t).lower() == "sportsevent" for t in types):
        return None
    start = event.get("startDate")
    home = as_text(event.get("homeTeam"))
    away = as_text(event.get("awayTeam"))
    if not start or not home or not away:
        return None
    try:
        dt = datetime.fromisoformat(str(start).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        dt = dt.astimezone(JST)
    except ValueError:
        return None
    raw_status = str(event.get("eventStatus", "")).lower()
    if any(x in raw_status for x in ("eventcancelled", "postponed")):
        status = "postponed"
    elif any(x in raw_status for x in ("eventcompleted", "finished", "completed")):
        status = "finished"
    else:
        status = "scheduled"
    record = {
        "id": f'{source["id"]}:{dt.strftime("%Y%m%dT%H%M")}:{home}:{away}',
        "source": source["id"],
        "competition": source["competition"],
        "home": home,
        "away": away,
        "kickoff_jst": dt.isoformat(timespec="minutes"),
        "status": status,
        "official_url": source.get("official_url", source["url"]),
        "last_verified_jst": datetime.now(JST).isoformat(timespec="seconds")
    }
    hs, aws = event.get("homeTeamScore"), event.get("awayTeamScore")
    if status == "finished" and hs is not None and aws is not None:
        try:
            record["home_score"], record["away_score"] = int(hs), int(aws)
        except (TypeError, ValueError):
            pass
    return record

def fetch_official_html(source):
    parsed = urlparse(source["url"])
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    robots = RobotFileParser(robots_url)
    try:
        robots.read()
    except (URLError, OSError) as exc:
        raise RuntimeError(f"Could not verify robots.txt: {exc}")
    if not robots.can_fetch("SoccerLiveJapanBot", source["url"]):
        raise RuntimeError("Blocked by robots.txt; existing records retained")
    req = Request(source["url"], headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"})
    with urlopen(req, timeout=25) as response:
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        html = response.read(5_000_000).decode("utf-8", errors="replace")
    blocks = re.findall(r"""<script[^>]+type=["']application/ld\+json["'][^>]*>(.*?)</script\s*>""", html, re.I | re.S)
    events = {}
    for block in blocks:
        try:
            payload = json.loads(block.strip())
        except json.JSONDecodeError:
            continue
        for node in walk_json(payload):
            record = parse_event(node, source)
            if record:
                events[record["id"]] = record
    if not events:
        raise RuntimeError("No valid official SportsEvent JSON-LD; existing records retained")
    return list(events.values())

def fetch_openfootball(source, now):
    req = Request(source["url"], headers={"User-Agent": UA, "Accept": "application/json"})
    with urlopen(req, timeout=30) as response:
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        payload = json.loads(response.read(12_000_000).decode("utf-8"))
    matches = payload.get("matches")
    if not isinstance(matches, list) or not matches:
        raise RuntimeError("Dataset contains no matches; existing records retained")
    league_tz = ZoneInfo(source["timezone"])
    records = []
    skipped = 0
    for match in matches:
        try:
            date_text = str(match["date"])
            time_text = str(match.get("time") or "").strip()
            if not time_text:
                skipped += 1
                continue
            local_dt = datetime.fromisoformat(f"{date_text}T{time_text}").replace(tzinfo=league_tz)
            kickoff_utc = local_dt.astimezone(timezone.utc)
            score = match.get("score")
            ft = score.get("ft") if isinstance(score, dict) else None
            final = isinstance(ft, list) and len(ft) == 2 and all(isinstance(x, int) and x >= 0 for x in ft)
            if final:
                if kickoff_utc > now:
                    skipped += 1
                    continue
                status = "finished"
            else:
                if kickoff_utc <= now:
                    # No final score and kickoff has passed: do not guess whether it is live, delayed or abandoned.
                    skipped += 1
                    continue
                status = "scheduled"
            home, away = str(match.get("team1") or "").strip(), str(match.get("team2") or "").strip()
            if not home or not away:
                skipped += 1
                continue
            kickoff_jst = local_dt.astimezone(JST)
            record = {
                "id": f'{source["id"]}:{date_text}:{time_text}:{home}:{away}',
                "source": source["id"],
                "competition": source["competition"],
                "home": home,
                "away": away,
                "kickoff_jst": kickoff_jst.isoformat(timespec="minutes"),
                "status": status,
                "official_url": source["official_url"],
                "data_provider": source["data_source"],
                "data_source_url": source["url"],
                "data_license": source["license"],
                "last_verified_jst": datetime.now(JST).isoformat(timespec="seconds")
            }
            if final:
                record["home_score"], record["away_score"] = int(ft[0]), int(ft[1])
            records.append(record)
        except (KeyError, TypeError, ValueError, OverflowError):
            skipped += 1
    if not records:
        raise RuntimeError("No valid upcoming fixtures or confirmed FT results; existing records retained")
    return records, skipped

def main():
    config = read_json(CONFIG, {})
    existing = read_json(DATA, {"matches": []})
    old = existing.get("matches", []) if isinstance(existing, dict) else []
    if not isinstance(old, list):
        old = []
    by_source = {}
    for item in old:
        if isinstance(item, dict) and item.get("source"):
            by_source.setdefault(item["source"], []).append(item)
    now = datetime.now(timezone.utc)
    report = {"updated_at_jst": datetime.now(JST).isoformat(timespec="seconds"), "timezone": "Asia/Tokyo", "sources": []}
    changed = False
    for source in config.get("sources", []):
        if not source.get("enabled", True):
            report["sources"].append({"id": source["id"], "status": "link_only", "records": len(by_source.get(source["id"], [])), "message": source.get("note", "Automated collection is disabled.")})
            print("[LINK ONLY] " + source["id"])
            continue
        try:
            time.sleep(1)
            if source.get("collection_mode") == "openfootball_json":
                records, skipped = fetch_openfootball(source, now)
                message = f"OpenFootball JSON parsed; {skipped} live/ambiguous/invalid entries omitted"
            else:
                records = fetch_official_html(source)
                message = "Official page structured data parsed"
            by_source[source["id"]] = records
            changed = True
            report["sources"].append({"id": source["id"], "status": "updated", "records": len(records), "message": message})
            print(f'[OK] {source["id"]}: {len(records)} records')
        except Exception as exc:
            report["sources"].append({"id": source["id"], "status": "retained", "records": len(by_source.get(source["id"], [])), "message": str(exc)[:240]})
            print(f'[KEEP] {source["id"]}: {exc}')
    merged = [item for source_items in by_source.values() for item in source_items]
    merged.sort(key=lambda x: x.get("kickoff_jst", ""))
    if changed:
        write_json(DATA, {"updated_at_jst": report["updated_at_jst"], "timezone": "Asia/Tokyo", "matches": merged})
    elif not DATA.exists():
        write_json(DATA, {"timezone": "Asia/Tokyo", "matches": []})
    write_json(STATUS, report)
    updated = sum(1 for item in report["sources"] if item["status"] == "updated")
    print(f"Collection complete: {updated}/{len(report['sources'])} sources updated; {len(merged)} total records.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
