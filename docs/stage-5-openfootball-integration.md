# Stage 5 — OpenFootball dataset integration

## Decision
Use OpenFootball's published `football.json` files as the first API-free dataset source for five overseas leagues. Keep official league pages as visitor reference links. Do not enable Japan J1 collection until a current 2026 season file and its provenance are verified.

## Verified files
- Premier League: `2026-27/en.1.json` (380 matches)
- Bundesliga: `2026-27/de.1.json` (306 matches)
- La Liga: `2026-27/es.1.json` (380 matches)
- Serie A: `2026-27/it.1.json` (380 matches)
- Ligue 1: `2026-27/fr.1.json` (306 matches)
- Japan J1: `asia/japan/2025_jp1.txt` exists (2025 season, 380 matches); candidate 2026 J1 file was not found in the repository paths checked. Do not publish the stale 2025 schedule as current.

## License and provenance
OpenFootball's `football.json` repository declares its data, schema and scripts public domain and includes CC0-1.0. The CC0 text disclaims warranties and does not clear third-party rights. A recent OpenFootball help issue specifically asks about provenance and CC0 scope for the Japan 2024 J1 dataset; this project therefore keeps Japan disabled pending a current dataset and provenance clarification. Treat the upstream dataset as an attributed data source and verify corrections against official league sources.

## Collector behavior
- No sports-data API; download the published raw JSON files.
- Interpret kickoff date/time in each competition's local timezone and convert to Asia/Tokyo.
- Entries without an exact kickoff time are omitted rather than assigned a fabricated time; this currently reduces the number of upcoming fixtures available for some leagues.
- Show only future scheduled matches and records with a valid `score.ft` final score.
- Omit entries whose kickoff has passed but which have no final score; this avoids displaying live or ambiguous states.
- Do not infer scores from half-time or unqualified score fields.
- If a source fails or returns no valid records, retain its previous records.
- Official competition pages remain the visitor-facing verification links.
- Existing schedule workflow remains every six hours.

## Limitations
OpenFootball states that the latest-season JSON is regenerated daily from upstream Football.TXT, but upstream Football.TXT updates are not automatically daily. Therefore a daily generated file is not proof that every fixture has been refreshed. Monitor source update dates and verify schedule changes with official competition pages.
