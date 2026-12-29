#!/usr/bin/env python3
"""Import CC0 OpenFootball JSON fixtures/results; no sports API is used."""
from __future__ import annotations
import json, logging, os, tempfile
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ROOT=Path(__file__).resolve().parents[1]
CONFIG_PATH=ROOT/"config"/"openfootball_sources.json"
DATA_PATH=ROOT/"data"/"matches.json"
USER_AGENT="SoccerLiveJapanDataImporter/1.0 (+https://github.com/soccerliveJapan/soccerlivejapan.github.io)"
LOG=logging.getLogger("openfootball-importer")

def load_json(path:Path, default:Any)->Any:
    if not path.exists(): return default
    with path.open("r",encoding="utf-8") as handle: return json.load(handle)

def fetch_json(url:str)->dict[str,Any]:
    request=Request(url,headers={"User-Agent":USER_AGENT,"Accept":"application/json"})
    with urlopen(request,timeout=30) as response:
        raw=response.read(5_000_001)
    if len(raw)>5_000_000: raise ValueError("Source file exceeds 5 MB safety limit")
    payload=json.loads(raw.decode("utf-8"))
    if not isinstance(payload,dict) or not isinstance(payload.get("matches"),list):
        raise ValueError("Unexpected OpenFootball JSON structure")
    return payload

def current_european_season()->str:
    today=datetime.now(ZoneInfo("UTC")).date()
    start_year=today.year if today.month>=7 else today.year-1
    return f"{start_year}-{(start_year+1)%100:02d}"

def kickoff_value(date_value:str,time_value:str,timezone_name:str)->str:
    if not time_value: return date_value
    local=datetime.strptime(f"{date_value} {time_value}","%Y-%m-%d %H:%M")
    local=local.replace(tzinfo=ZoneInfo(timezone_name))
    return local.astimezone(ZoneInfo("Asia/Tokyo")).isoformat(timespec="minutes")

def normalize_match(match:dict[str,Any],source:dict[str,Any])->dict[str,Any]|None:
    date_value=str(match.get("date") or "").strip()
    home=str(match.get("team1") or "").strip()
    away=str(match.get("team2") or "").strip()
    if not date_value or not home or not away: return None
    datetime.strptime(date_value,"%Y-%m-%d")
    time_value=str(match.get("time") or "").strip()
    kickoff=kickoff_value(date_value,time_value,source["timezone"])
    score_data=match.get("score")
    full_time=score_data.get("ft") if isinstance(score_data,dict) else None
    finished=(isinstance(full_time,list) and len(full_time)==2
              and all(isinstance(value,int) and value>=0 for value in full_time))
    score=f"{full_time[0]} - {full_time[1]}" if finished else ""
    round_name=str(match.get("round") or "")
    stable_key="|".join((round_name,home,away))
    return {
      "id":f"openfootball:{source['id']}:{stable_key}",
      "source_id":source["id"],"source_name":"OpenFootball (CC0)",
      "source_url":source["url"],"league":source["league"],
      "kickoff":kickoff,"home":home,"away":away,
      "status":"finished" if finished else "scheduled","score":score,
      "round":round_name,"updated_at":datetime.now(ZoneInfo("UTC")).isoformat()
    }

def save_atomically(path:Path,payload:dict[str,Any])->None:
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,temp_name=tempfile.mkstemp(prefix=f".{path.name}.",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as handle:
            json.dump(payload,handle,ensure_ascii=False,indent=2); handle.write("\n")
        os.replace(temp_name,path)
    finally:
        if os.path.exists(temp_name): os.unlink(temp_name)

def main()->int:
    logging.basicConfig(level=logging.INFO,format="%(levelname)s: %(message)s")
    config=load_json(CONFIG_PATH,{"sources":[]})
    current=load_json(DATA_PATH,{"schema_version":1,"matches":[],"last_successful_update":None})
    existing={item["id"]:item for item in current.get("matches",[])
              if isinstance(item,dict) and item.get("id")}
    successful_sources=0; imported=0
    for source in config.get("sources",[]):
        if not source.get("enabled"): continue
        try:
            source_url=source["url"].format(season=current_european_season())
            runtime_source={**source,"url":source_url}
            source_data=fetch_json(source_url)
            records=[normalize_match(item,runtime_source) for item in source_data["matches"] if isinstance(item,dict)]
            records=[item for item in records if item]
            if not records: raise ValueError("No valid match records in source")
            successful_sources+=1; imported+=len(records)
            for record in records: existing[record["id"]]=record
            LOG.info("Imported %d matches from %s",len(records),source["league"])
        except Exception as exc:
            LOG.error("Source failed (%s): %s; keeping existing records",source.get("id"),exc)
    if successful_sources==0:
        LOG.warning("No source succeeded; dataset left unchanged"); return 0
    payload={
      "schema_version":1,"last_successful_update":datetime.now(ZoneInfo("UTC")).isoformat(),
      "matches":sorted(existing.values(),key=lambda item:(item.get("kickoff",""),item.get("league",""))),
      "collection_summary":{"successful_sources":successful_sources,
                            "records_collected_this_run":imported,"provider":"OpenFootball (CC0)"},
      "attribution":{"name":"OpenFootball","url":"https://github.com/openfootball/football.json",
                     "license":"CC0-1.0"}
    }
    save_atomically(DATA_PATH,payload)
    LOG.info("Saved %d total matches (%d imported this run)",len(existing),imported)
    return 0

if __name__=="__main__": raise SystemExit(main())
