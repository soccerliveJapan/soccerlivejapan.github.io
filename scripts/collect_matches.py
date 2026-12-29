#!/usr/bin/env python3
"""Collect fixtures/results only from explicitly approved public HTML sources.

No sports data API is used. A source remains disabled until its owner has
confirmed that automated collection and reuse are permitted.
"""
from __future__ import annotations

import json
import logging
import os
import re
import tempfile
import time
import urllib.robotparser
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config" / "match_sources.json"
DATA_PATH = ROOT / "data" / "matches.json"
USER_AGENT = "SoccerLiveJapanBot/1.0 (+https://github.com/soccerliveJapan/soccerlivejapan.gitjub.io)"
LOG = logging.getLogger("match-collector")


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def fetch_html(url: str, timeout: int = 20) -> str:
    request = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html"})
    with urlopen(request, timeout=timeout) as response:
        content_type = response.headers.get("Content-Type", "")
        if "text/html" not in content_type and "application/xhtml+xml" not in content_type:
            raise ValueError(f"Unsupported content type: {content_type}")
        return response.read(5_000_001).decode(response.headers.get_content_charset() or "utf-8", errors="replace")


def robots_allows(url: str) -> bool:
    parts = urlparse(url)
    robots_url = f"{parts.scheme}://{parts.netloc}/robots.txt"
    parser = urllib.robotparser.RobotFileParser()
    parser.set_url(robots_url)
    try:
        parser.read()
    except Exception as exc:
        raise RuntimeError(f"Cannot verify robots.txt for {parts.netloc}: {exc}") from exc
    return parser.can_fetch(USER_AGENT, url)


def text_of(node: Any) -> str:
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip() if node else ""


def extract_source(source: dict[str, Any]) -> list[dict[str, Any]]:
    url = source["url"]
    if not source.get("enabled") or not source.get("permission_confirmed"):
        LOG.info("Skipping unapproved/disabled source: %s", source.get("name", url))
        return []
    if not robots_allows(url):
        raise PermissionError(f"robots.txt disallows collection: {url}")

    html = fetch_html(url)
    soup = BeautifulSoup(html, "html.parser")
    selectors = source["selectors"]
    rows = soup.select(selectors["match"])
    found: list[dict[str, Any]] = []

    for row in rows:
        home = text_of(row.select_one(selectors["home"]))
        away = text_of(row.select_one(selectors["away"]))
        date_node = row.select_one(selectors["date"])
        date_value = date_node.get("datetime") or text_of(date_node) if date_node else ""
        if not home or not away or not date_value:
            continue

        status = text_of(row.select_one(selectors["status"])).lower()
        # Ignore live/in-play entries: only scheduled or completed matches are stored.
        if any(word in status for word in ("live", "in play", "開催中", "試合中", "前半", "後半")):
            continue

        score = ""
        if status in {s.lower() for s in source.get("finished_status_values", ["finished", "ft", "終了", "試合終了"])}:
            score = text_of(row.select_one(selectors["score"]))

        external_id = row.get("data-match-id") or row.get("id") or ""
        stable_key = external_id or f"{date_value}|{home}|{away}"
        found.append({
            "id": f"{source['id']}:{stable_key}",
            "source_id": source["id"],
            "source_name": source.get("name", source["id"]),
            "source_url": url,
            "league": source["league"],
            "kickoff": date_value,
            "home": home,
            "away": away,
            "status": "finished" if score else "scheduled",
            "score": score,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        })
    return found


def save_atomically(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    config = load_json(CONFIG_PATH, {"sources": []})
    current = load_json(DATA_PATH, {"schema_version": 1, "matches": [], "last_successful_update": None})
    existing = {item["id"]: item for item in current.get("matches", []) if isinstance(item, dict) and item.get("id")}
    successful_sources = 0
    new_records = 0

    for source in config.get("sources", []):
        if not source.get("enabled") or not source.get("permission_confirmed"):
            continue
        try:
            records = extract_source(source)
            if records:
                successful_sources += 1
                new_records += len(records)
                for record in records:
                    existing[record["id"]] = record
            else:
                LOG.warning("No valid records extracted from %s; existing data retained", source.get("name"))
        except Exception as exc:
            LOG.error("Source failed (%s): %s; existing data retained", source.get("name"), exc)
        time.sleep(float(source.get("delay_seconds", 3)))

    # Never replace a populated data file with an empty result after source failures.
    if successful_sources == 0 or not existing:
        LOG.warning("No successful source data. Keeping current dataset unchanged.")
        return 0

    payload = {
        "schema_version": 1,
        "last_successful_update": datetime.now(timezone.utc).isoformat(),
        "matches": sorted(existing.values(), key=lambda item: (item.get("kickoff", ""), item.get("league", ""))),
        "collection_summary": {
            "successful_sources": successful_sources,
            "records_collected_this_run": new_records,
        },
    }
    save_atomically(DATA_PATH, payload)
    LOG.info("Saved %d total matches (%d collected this run)", len(existing), new_records)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
