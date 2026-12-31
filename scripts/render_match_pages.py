#!/usr/bin/env python3
"""Pre-render verified fixture and final-result summaries into the static HTML pages."""
from __future__ import annotations

import html
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "data/matches.json"
STATUS_PATH = ROOT / "data/collection_status.json"
JST = ZoneInfo("Asia/Tokyo")
TEAM_NAMES_PATH = ROOT / "data/team_names_ja.json"
try:
    TEAM_NAMES_JA = json.loads(TEAM_NAMES_PATH.read_text(encoding="utf-8"))
except (OSError, json.JSONDecodeError):
    TEAM_NAMES_JA = {}

def team_name_ja(value: str) -> str:
    return TEAM_NAMES_JA.get(value, value)

START = "<!-- PRERENDERED_MATCH_DATA_START -->"
END = "<!-- PRERENDERED_MATCH_DATA_END -->"
SCHEDULE_DAYS = 14
RESULT_LIMIT = 20


def read_json(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def safe_text(value, limit=120):
    if not isinstance(value, str):
        return ""
    value = value.strip()
    if not value or len(value) > limit:
        return ""
    return value


def parse_jst(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(JST)
    except ValueError:
        return None


def valid_record(item, now):
    if not isinstance(item, dict):
        return None
    status = item.get("status")
    if status not in ("scheduled", "finished"):
        return None
    home = safe_text(item.get("home"))
    away = safe_text(item.get("away"))
    competition = safe_text(item.get("competition"), 80)
    kickoff = parse_jst(item.get("kickoff_jst"))
    official_url = item.get("official_url")
    parsed_url = urlparse(official_url) if isinstance(official_url, str) else None
    if not home or not away or not competition or not kickoff:
        return None
    if not parsed_url or parsed_url.scheme != "https" or not parsed_url.netloc:
        return None
    if status == "finished":
        hs, aws = item.get("home_score"), item.get("away_score")
        if type(hs) is not int or type(aws) is not int or not (0 <= hs <= 30 and 0 <= aws <= 30):
            return None
        if kickoff > now:
            return None
    return {
        "id": safe_text(item.get("id"), 300),
        "competition": competition,
        "home": home,
        "away": away,
        "kickoff": kickoff,
        "status": status,
        "official_url": official_url,
        "home_score": item.get("home_score"),
        "away_score": item.get("away_score"),
    }


def date_label(value):
    weekdays = ["月", "火", "水", "木", "金", "土", "日"]
    return f"{value.year}年{value.month}月{value.day}日（{weekdays[value.weekday()]}）"


def time_label(value):
    return value.strftime("%H:%M")


def render_itemlist_jsonld(records, kind, list_name):
    """Expose match summaries as a generic ItemList, not Event rich-result markup."""
    if not records:
        return ""
    items = []
    for position, record in enumerate(records, start=1):
        home = team_name_ja(record["home"])
        away = team_name_ja(record["away"])
        name = f'{record["competition"]}: {home} vs {away}'
        description = f'{record["competition"]}の{home}対{away}。開催日時は日本時間（JST）です。'
        if kind == "results":
            description += f' 最終スコア：{record["home_score"]} - {record["away_score"]}。'
        item = {
            "@type": "ListItem",
            "position": position,
            "name": name,
            "description": description,
            "url": record["official_url"],
        }
        items.append(item)
    payload = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": list_name,
        "description": "確認済みの試合情報一覧です。各試合の詳細と最新情報は大会公式ページをご確認ください。",
        "numberOfItems": len(items),
        "itemListOrder": "https://schema.org/ItemListOrderAscending",
        "itemListElement": items,
    }
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    encoded = encoded.replace(chr(60) + chr(47), chr(60) + chr(92) + chr(47))
    return '<script type="application/ld+json">' + encoded + '<' + '/script>'

def render_rows(records, kind):
    by_day = defaultdict(lambda: defaultdict(list))
    for item in records:
        by_day[item["kickoff"].date()][item["competition"]].append(item)

    chunks = []
    for day in sorted(by_day):
        chunks.append(f'<h3 class="pre-rendered-date">{date_label(day)}</h3>')
        for competition in sorted(by_day[day]):
            games = sorted(by_day[day][competition], key=lambda x: x["kickoff"])
            rows = []
            for game in games:
                home = html.escape(team_name_ja(game["home"]), quote=True)
                away = html.escape(team_name_ja(game["away"]), quote=True)
                league = html.escape(game["competition"], quote=True)
                url = html.escape(game["official_url"], quote=True)
                if kind == "results":
                    value = f'<strong class="match-score">{game["home_score"]} - {game["away_score"]}</strong>'
                    vs = "FT"
                else:
                    value = f'<span class="match-time">{time_label(game["kickoff"])}</span>'
                    vs = "VS"
                rows.append(
                    '<article class="data-match">'
                    f'<div class="data-match-league">{league}</div>'
                    f'<div class="data-match-teams"><strong>{home}</strong>'
                    f'<span class="match-vs">{vs}</span><strong>{away}</strong></div>'
                    f'{value}<a class="official-source-link" href="{url}" '
                    'target="_blank" rel="noopener noreferrer">公式情報 ↗</a>'
                    '</article>'
                )
            chunks.append(
                '<section class="league-match-box">'
                f'<h4 class="league-match-title">{html.escape(competition)}'
                f'<small>{len(games)} 試合</small></h4>'
                f'<div class="league-match-items">{"".join(rows)}</div>'
                '</section>'
            )
    return "".join(chunks)


def render_section(records, kind, updated_at, stale_sources=None):
    if kind == "fixtures":
        title = "今後14日間の確認済み試合日程"
        intro = "以下は公開データで確認できた今後14日間の予定です。キックオフ時刻は日本時間（JST）。変更の可能性があるため、観戦前に大会公式情報もご確認ください。"
        empty = "現在、今後14日間に掲載できる確認済み日程はありません。大会公式サイトで最新情報をご確認ください。"
        ident = "prerendered-fixtures"
    else:
        title = "掲載データ内の直近確定試合結果"
        latest_result_date = date_label(max(item["kickoff"].date() for item in records)) if records else "該当なし"
        intro = f"保存済みデータ内の直近20件以内の確定結果です。収録されている最新結果の日付は{latest_result_date}です。この日付以降の結果を網羅するものではありません。ライブスコアや未確定の途中経過は含みません。"
        empty = "現在、掲載できる確定結果はありません。未確認のスコアは表示しません。"
        ident = "prerendered-results"
    update_note = ""
    if updated_at:
        update_note = f'<p class="panel-footnote">収集確認日時：{html.escape(updated_at)}（日本時間。各試合の開催・結果を個別に再確認した日時ではありません）</p>'
    stale_sources = stale_sources or []
    stale_note = ""
    if stale_sources:
        names = "、".join(html.escape(name) for name in stale_sources)
        stale_note = (
            '<p class="panel-footnote" role="status">'
            f'確定結果の更新遅れを検出したリーグ：{names}。'
            '該当リーグの確定結果は前回の確認済みデータを維持しています。今後の試合日程は別途更新できる場合があります。'
            '最新の日程・結果は各大会の公式情報をご確認ください。</p>'
        )
    body = render_rows(records, kind) if records else f'<p>{empty}</p>'
    structured_data = render_itemlist_jsonld(records, kind, title)
    return (
        structured_data +
        f'<section class="info-card prerendered-match-data" id="{ident}" '
        f'aria-labelledby="{ident}-title">'
        f'<h2 id="{ident}-title">{title}</h2><p>{intro}</p>'
        f'{update_note}{stale_note}{body}</section>'
    )


def render_league_fixtures(records, competition, official_url):
    title = f"{competition} 2026/27シーズン 確定済み試合日程"
    intro = (
        "公開された大会日程から、開催日・キックオフ時刻・対戦カードを独自に整理した予定です。"
        "時刻は日本時間（JST）。日程変更や未確定の試合は公式発表をご確認ください。"
    )
    body = render_rows(records, "fixtures") if records else "<p>現在掲載できる確定済みの今後の試合日程はありません。</p>"
    structured_data = render_itemlist_jsonld(records, "fixtures", title)
    return (
        structured_data +
        '<section class="info-card prerendered-match-data league-fixture-data" '
        f'aria-label="{html.escape(title, quote=True)}">'
        f'<h2>{html.escape(title)}</h2><p>{intro}</p>'
        f'{body}<p class="panel-footnote"><a href="{html.escape(official_url, quote=True)}" '
        'target="_blank" rel="noopener noreferrer">大会公式の日程・変更情報 ↗</a></p></section>'
    )


def replace_marked_section(path: Path, section: str):
    content = path.read_text(encoding="utf-8")
    if START not in content or END not in content:
        raise RuntimeError(f"Missing prerender marker in {path.name}")
    pattern = re.compile(re.escape(START) + r"[\s\S]*?" + re.escape(END))
    replacement = START + section + END
    updated, count = pattern.subn(lambda _: replacement, content, count=1)
    if count != 1:
        raise RuntimeError(f"Could not replace prerender block in {path.name}")
    if updated != content:
        path.write_text(updated, encoding="utf-8")
        return True
    return False


def update_sitemap(today, changed_pages):
    """Update lastmod only for pages whose rendered HTML actually changed."""
    path = ROOT / "sitemap.xml"
    old = path.read_text(encoding="utf-8")
    content = old
    allowed_pages = {"matches.html", "results.html", "j1.html", "j2.html", "j3.html", "mls.html"}
    for page in sorted(set(changed_pages)):
        if page not in allowed_pages:
            raise RuntimeError(f"Unexpected sitemap page: {page}")
        url = f"https://soccerlivejapan.github.io/{page}"
        pattern = re.compile(r"(<url>\s*<loc>" + re.escape(url) + r"</loc>)([\s\S]*?)(</url>)")
        match = pattern.search(content)
        if not match:
            raise RuntimeError(f"Missing {page} in sitemap.xml")
        middle = match.group(2)
        if re.search(r"<lastmod>.*?</lastmod>", middle):
            middle = re.sub(r"<lastmod>.*?</lastmod>", f"<lastmod>{today}</lastmod>", middle)
        else:
            middle = f"<lastmod>{today}</lastmod>" + middle
        content = content[:match.start()] + match.group(1) + middle + match.group(3) + content[match.end():]
    if content != old:
        path.write_text(content, encoding="utf-8")
        return True
    return False

def main():
    now = datetime.now(JST)
    status_payload = read_json(STATUS_PATH) if STATUS_PATH.exists() else {}
    sources = status_payload.get("sources", []) if isinstance(status_payload, dict) else []
    has_successful_collection = any(
        isinstance(source, dict) and source.get("status") in ("updated", "schedule_updated")
        for source in sources
    )
    has_stale_source = any(
        isinstance(source, dict) and (
            source.get("status") == "stale" or source.get("results_stale") is True
        )
        for source in sources
    )
    matches_path = ROOT / "matches.html"
    results_path = ROOT / "results.html"
    first_render = START not in matches_path.read_text(encoding="utf-8") or START not in results_path.read_text(encoding="utf-8")
    if not has_successful_collection and not has_stale_source and not first_render:
        print("No source updated successfully and no freshness warning changed; existing HTML and sitemap retained.")
        return 0

    payload = read_json(DATA_PATH)
    raw_records = payload.get("matches") if isinstance(payload, dict) else None
    if not isinstance(raw_records, list):
        raise RuntimeError("matches.json has no valid matches array")

    valid = []
    seen = set()
    for item in raw_records:
        record = valid_record(item, now)
        if not record:
            continue
        if record["id"] and record["id"] in seen:
            continue
        if record["id"]:
            seen.add(record["id"])
        valid.append(record)

    fixtures = sorted(
        (item for item in valid if item["status"] == "scheduled" and now <= item["kickoff"] <= now + timedelta(days=SCHEDULE_DAYS)),
        key=lambda item: item["kickoff"],
    )[:200]
    results = sorted(
        (item for item in valid if item["status"] == "finished"),
        key=lambda item: item["kickoff"],
        reverse=True,
    )[:RESULT_LIMIT]

    updated_at = status_payload.get("collected_at_jst") or status_payload.get("updated_at_jst", "")
    stale_sources = [
        source.get("competition") or source.get("id", "")
        for source in sources
        if isinstance(source, dict)
        and (source.get("status") == "stale" or source.get("results_stale") is True)
        and source.get("records", 0) > 0
    ]
    changed_pages = set()
    if replace_marked_section(matches_path, render_section(fixtures, "fixtures", updated_at, stale_sources)):
        changed_pages.add("matches.html")
    league_pages = {
        "j1.html": ("J1リーグ", "j1-2027", "https://www.jleague.jp/news/article/35576/"),
        "j2.html": ("J2リーグ", "j2-2027", "https://www.jleague.jp/news/article/35576/"),
        "j3.html": ("J3リーグ", "j3-2027", "https://www.jleague.jp/news/article/35576/"),
        "mls.html": ("MLS", "mls", "https://www.mlssoccer.com/news/2027-mls-sprint-season-schedule-unveiled"),
    }
    for page_name, (competition, source_id, official_url) in league_pages.items():
        page_path = ROOT / page_name
        source_records = [
            item for item in valid
            if item["status"] == "scheduled"
            and item.get("id", "").startswith(source_id + ":")
            and item["kickoff"] > now
        ]
        marker_start = "<!-- PRERENDERED_LEAGUE_FIXTURES_START -->"
        marker_end = "<!-- PRERENDERED_LEAGUE_FIXTURES_END -->"
        page_content = page_path.read_text(encoding="utf-8")
        if marker_start not in page_content or marker_end not in page_content:
            raise RuntimeError(f"Missing league fixture markers in {page_name}")
        page_section = marker_start + render_league_fixtures(
            sorted(source_records, key=lambda item: item["kickoff"]), competition, official_url
        ) + marker_end
        page_updated, page_count = re.subn(
            re.escape(marker_start) + r"[\s\S]*?" + re.escape(marker_end),
            lambda _: page_section, page_content, count=1
        )
        if page_count != 1:
            raise RuntimeError(f"Could not update league fixtures in {page_name}")
        if page_updated != page_content:
            page_path.write_text(page_updated, encoding="utf-8")
            changed_pages.add(page_name)
    if replace_marked_section(results_path, render_section(results, "results", updated_at, stale_sources)):
        changed_pages.add("results.html")
    sitemap_changed = update_sitemap(now.date().isoformat(), changed_pages)
    changed = bool(changed_pages) or sitemap_changed

    print(
        f"Pre-render complete: {len(fixtures)} upcoming fixtures, "
        f"{len(results)} confirmed results; files_changed={changed}"
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"Pre-render failed: {exc}", file=sys.stderr)
        sys.exit(1)
