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
        "source_fetched_at_jst": datetime.now(JST).isoformat(timespec="seconds")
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
        source_last_modified = response.headers.get("Last-Modified")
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
                "source_fetched_at_jst": datetime.now(JST).isoformat(timespec="seconds")
            }
            if final:
                record["home_score"], record["away_score"] = int(ft[0]), int(ft[1])
            records.append(record)
        except (KeyError, TypeError, ValueError, OverflowError):
            skipped += 1
    if not records:
        raise RuntimeError("No valid upcoming fixtures or confirmed FT results; existing records retained")
    dates = [item["kickoff_jst"][:10] for item in records]
    finished_dates = [item["kickoff_jst"][:10] for item in records if item["status"] == "finished"]
    today_jst = now.astimezone(JST).date()
    upcoming_45d = sum(
        1 for item in records
        if item["status"] == "scheduled"
        and today_jst <= datetime.fromisoformat(item["kickoff_jst"]).date()
        <= today_jst + __import__("datetime").timedelta(days=45)
    )
    metadata = {
        "source_last_modified": source_last_modified,
        "source_revision": source.get("source_revision"),
        "source_revision_at": source.get("source_revision_at"),
        "dataset_latest_match_date": max(dates) if dates else None,
        "dataset_latest_finished_date": max(finished_dates) if finished_dates else None,
        "upcoming_45d_count": upcoming_45d,
        "records_count": len(records),
        "skipped_count": skipped,
    }
    return records, skipped, metadata

def fetch_openfootball_text(source, now):
    req = Request(source["url"], headers={"User-Agent": UA, "Accept": "text/plain"})
    with urlopen(req, timeout=30) as response:
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        source_last_modified = response.headers.get("Last-Modified")
        content = response.read(5_000_000).decode("utf-8-sig", errors="replace")

    league_tz = ZoneInfo(source["timezone"])
    date_context = None
    records = []
    skipped = 0
    date_pattern = re.compile(r"^(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+[A-Za-z]{3}\s+\d{1,2}(?:\s+\d{4})?$")
    fixture_pattern = re.compile(r"^(.+?)\s+v\s+(.+?)$", re.I)
    result_pattern = re.compile(r"^(.+?)\s+(\d{1,2})-(\d{1,2})(?:\s+\([^)]*\))?\s+(.+?)$")

    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("#", "=", "▪", "(")):
            continue
        if date_pattern.match(line):
            try:
                if re.search(r"\s\d{4}$", line):
                    parsed_date = datetime.strptime(line, "%a %b %d %Y").date()
                else:
                    year = date_context.year if date_context else now.astimezone(league_tz).year
                    parsed_date = datetime.strptime(f"{line} {year}", "%a %b %d %Y").date()
                    if date_context and parsed_date.month < date_context.month and date_context.month - parsed_date.month > 6:
                        parsed_date = parsed_date.replace(year=year + 1)
                date_context = parsed_date
            except ValueError:
                date_context = None
            continue
        if date_context is None:
            continue

        timed = re.match(r"^(\d{1,2}:\d{2})\s+(.+)$", line)
        if not timed:
            # The source has some matches without a kickoff time; do not invent one.
            continue
        time_text, detail = timed.group(1), timed.group(2).strip()
        fixture = fixture_pattern.match(detail)
        result = result_pattern.match(detail)
        if fixture:
            home, away = fixture.group(1).strip(), fixture.group(2).strip()
            score = None
        elif result:
            home, hs, aws, away = result.groups()
            home, away = home.strip(), away.strip()
            score = (int(hs), int(aws))
        else:
            skipped += 1
            continue
        try:
            local_dt = datetime.combine(
                date_context, datetime.strptime(time_text, "%H:%M").time()
            ).replace(tzinfo=league_tz)
        except ValueError:
            skipped += 1
            continue
        kickoff_utc = local_dt.astimezone(timezone.utc)
        if score is not None:
            if kickoff_utc > now:
                skipped += 1
                continue
            status = "finished"
        else:
            if kickoff_utc <= now:
                skipped += 1
                continue
            status = "scheduled"
        if not home or not away or len(home) > 90 or len(away) > 90:
            skipped += 1
            continue
        kickoff_jst = local_dt.astimezone(JST)
        record = {
            "id": f'{source["id"]}:{date_context.isoformat()}:{time_text}:{home}:{away}',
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
            "source_fetched_at_jst": datetime.now(JST).isoformat(timespec="seconds"),
        }
        if score is not None:
            record["home_score"], record["away_score"] = score
        records.append(record)

    if not records:
        raise RuntimeError("No valid timed fixtures or confirmed results in Football.TXT; existing records retained")
    dates = [item["kickoff_jst"][:10] for item in records]
    finished_dates = [item["kickoff_jst"][:10] for item in records if item["status"] == "finished"]
    today_jst = now.astimezone(JST).date()
    from datetime import timedelta
    upcoming_45d = sum(
        1 for item in records
        if item["status"] == "scheduled"
        and today_jst <= datetime.fromisoformat(item["kickoff_jst"]).date()
        <= today_jst + timedelta(days=45)
    )
    metadata = {
        "source_last_modified": source_last_modified,
        "source_revision": source.get("source_revision"),
        "source_revision_at": source.get("source_revision_at"),
        "dataset_latest_match_date": max(dates) if dates else None,
        "dataset_latest_finished_date": max(finished_dates) if finished_dates else None,
        "upcoming_45d_count": upcoming_45d,
        "records_count": len(records),
        "skipped_count": skipped,
    }
    return records, skipped, metadata

def load_manual_fixtures(source, now):
    """Load independently structured factual fixture fields maintained in the repository."""
    fixture_path = ROOT / source["fixture_file"]
    payload = read_json(fixture_path, {})
    if not isinstance(payload, dict) or not isinstance(payload.get("fixtures"), list):
        raise RuntimeError("Manual fixture file is invalid; existing records retained")
    records = []
    skipped = 0
    for fixture in payload["fixtures"]:
        try:
            if fixture.get("source") != source["id"]:
                continue
            date_text = str(fixture["date"])
            time_text = str(fixture["time"])
            home = str(fixture["home"]).strip()
            away = str(fixture["away"]).strip()
            local_dt = datetime.fromisoformat(f"{date_text}T{time_text}").replace(tzinfo=JST)
            if local_dt.astimezone(timezone.utc) <= now:
                continue
            if not home or not away or len(home) > 90 or len(away) > 90:
                skipped += 1
                continue
            records.append({
                "id": f'{source["id"]}:{date_text}:{time_text}:{home}:{away}',
                "source": source["id"],
                "competition": source["competition"],
                "home": home,
                "away": away,
                "kickoff_jst": local_dt.isoformat(timespec="minutes"),
                "status": "scheduled",
                "official_url": source["official_url"],
                "data_provider": source["data_source"],
                "data_source_url": source["source_document_url"],
                "source_fetched_at_jst": datetime.now(JST).isoformat(timespec="seconds"),
            })
        except (KeyError, TypeError, ValueError):
            skipped += 1
    if not records:
        raise RuntimeError("No future confirmed manual fixtures found; existing records retained")
    return records, skipped, {
        "verified_at": payload.get("verified_at"),
        "source_document_url": source["source_document_url"],
        "records_count": len(records),
        "skipped_count": skipped,
        "upcoming_45d_count": sum(
            1 for item in records
            if (datetime.fromisoformat(item["kickoff_jst"]).date() - now.astimezone(JST).date()).days <= 45
        ),
    }

def merge_openfootball_records(previous, incoming):
    """Replace the current schedule, but never discard previously confirmed final results."""
    finals = {}
    for item in previous + incoming:
        if isinstance(item, dict) and item.get("status") == "finished":
            key = item.get("id")
            if key:
                finals[key] = item
    scheduled = {
        item["id"]: item for item in incoming
        if isinstance(item, dict) and item.get("status") == "scheduled" and item.get("id")
    }
    return list(finals.values()) + list(scheduled.values())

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
    collected_at = datetime.now(JST).isoformat(timespec="seconds")
    report = {
        "updated_at_jst": collected_at,
        "collected_at_jst": collected_at,
        "timezone": "Asia/Tokyo",
        "freshness_policy": "Fixture freshness and final-result freshness are evaluated independently. Future fixtures may be refreshed from a valid feed even when its latest final result is older than 30 days; prior confirmed results are retained until the results feed is fresh.",
        "sources": [],
    }
    changed = False
    for source in config.get("sources", []):
        if not source.get("enabled", True):
            report["sources"].append({"id": source["id"], "status": "link_only", "records": len(by_source.get(source["id"], [])), "message": source.get("note", "Automated collection is disabled.")})
            print("[LINK ONLY] " + source["id"])
            continue
        try:
            time.sleep(1)
            metadata = {}
            collection_mode = source.get("collection_mode")
            if collection_mode == "manual_fixtures":
                records, skipped, metadata = load_manual_fixtures(source, now)
                by_source[source["id"]] = merge_openfootball_records(by_source.get(source["id"], []), records)
                message = "Confirmed future fixture fields loaded from the independently maintained schedule file"
            elif collection_mode == "openfootball_json":
                records, skipped, metadata = fetch_openfootball(source, now)
            elif collection_mode == "openfootball_txt":
                records, skipped, metadata = fetch_openfootball_text(source, now)
            else:
                records = fetch_official_html(source)
                metadata = {}
                by_source[source["id"]] = records
                message = "Official page structured data parsed"

            if collection_mode in ("openfootball_json", "openfootball_txt"):
                latest_finished = metadata.get("dataset_latest_finished_date")
                stale_days = None
                if latest_finished:
                    stale_days = (now.astimezone(JST).date() - datetime.fromisoformat(latest_finished).date()).days
                if stale_days is None or stale_days > 30:
                    previous = by_source.get(source["id"], [])
                    incoming_schedule = [item for item in records if item.get("status") == "scheduled"]
                    reason = "No confirmed final result in source" if stale_days is None else f"Latest confirmed result is {stale_days} days old"
                    if incoming_schedule:
                        # Fixture freshness and final-result freshness are independent.
                        # Keep the previous verified finals, but still publish future fixtures
                        # from the current feed; an old last-final date must not hide the schedule.
                        by_source[source["id"]] = merge_openfootball_records(previous, incoming_schedule)
                        report["sources"].append({
                            "id": source["id"], "competition": source.get("competition", source["id"]),
                            "status": "schedule_updated", "results_stale": True,
                            "records": len(by_source[source["id"]]), "incoming_records": len(records),
                            "incoming_schedule_records": len(incoming_schedule),
                            **metadata,
                            "message": f"Upcoming fixtures refreshed; previous confirmed results retained because {reason.lower()}."
                        })
                        changed = True
                        print(f'[SCHEDULE] {source["id"]}: {len(incoming_schedule)} upcoming fixtures; previous results retained ({reason})')
                        continue
                    report["sources"].append({
                        "id": source["id"], "competition": source.get("competition", source["id"]), "status": "stale",
                        "results_stale": True, "records": len(previous), "incoming_records": len(records),
                        **metadata, "message": f"{reason}; existing records retained because no future fixtures were available."
                    })
                    print(f'[STALE] {source["id"]}: {reason}; no upcoming fixtures')
                    continue
                by_source[source["id"]] = merge_openfootball_records(by_source.get(source["id"], []), records)
                message = f"Fresh public dataset parsed; {skipped} ambiguous/untimed/invalid entries omitted; prior confirmed results preserved"
            changed = True
            report["sources"].append({
                "id": source["id"], "competition": source.get("competition", source["id"]), "status": "updated",
                "records": len(by_source[source["id"]]), **metadata, "message": message
            })
            print(f'[OK] {source["id"]}: {len(by_source[source["id"]])} records')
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
    stale = sum(1 for item in report["sources"] if item["status"] == "stale")
    print(f"Collection complete: {updated} updated, {stale} stale, {len(merged)} total records.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
