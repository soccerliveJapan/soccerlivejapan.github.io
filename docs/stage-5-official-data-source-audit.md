# Stage 5 — Official match-data source audit

Date: 2026-12-31

## Objective

Restore reliable match listings without using a sports-data API, while respecting source access rules and redistribution rights.

## Current repository state

- `data/matches.json` currently contains an empty `matches` array.
- The previous collector only parsed `SportsEvent` JSON-LD from official pages.
- The previous run found no usable JSON-LD for J.League, Premier League and Ligue 1; LaLiga returned HTTP 404; Serie A redirected; UEFA was blocked by robots.txt; Bundesliga was paused because first- and second-division fixtures were mixed.
- Therefore no verified records were available to display.

## Rights and access audit

The following official terms were reviewed on 2026-12-31:

- J.League's terms and copyright notice restrict reproduction of site content without the rights holder's permission:
  - https://www.jleague.jp/general/kiyaku/
  - https://www.jleague.jp/sp/general/copyright.html?mode=pc
- Premier League terms reserve copyright/database rights and prohibit creating or redistributing a database from website material without prior written approval. Its FAQ directs match-data and fixture-feed permission requests to Football DataCo:
  - https://www.premierleague.com/en/terms-and-conditions
  - https://www.premierleague.com/en/about/faq/other
- LaLiga terms restrict reproduction/distribution and commercial exploitation of site content without authorization:
  - https://www.laliga.com/en-GB/legal/legal-web

This project is intended for public publishing. Merely being publicly viewable, reachable by a browser, or permitted by robots.txt does not establish permission to republish a league's fixture database.

## Stage 5 implementation

- Changed every unapproved league source to `enabled: false` and `collection_mode: "link_only"`.
- Kept official source URLs available for visitor navigation.
- Added policy flags requiring written permission or an explicit open-data licence before automated collection and republication.
- Updated the collector to report disabled sources as `link_only` rather than silently skipping them.
- Existing verified records remain preserved; no synthetic fixture or score is inserted.
- No match-data API is used.

## Source status

| Competition | Current mode | Reason |
|---|---|---|
| J.League | Link only | Reuse permission not verified |
| Premier League | Link only | Written approval required for fixture database reuse |
| LaLiga | Link only | Reuse permission not verified |
| Serie A | Link only | Reuse permission not verified; prior redirect issue |
| Bundesliga | Link only | Reuse permission and division validation required |
| Ligue 1 | Link only | Reuse permission not verified |
| UEFA Champions League | Link only | robots.txt previously blocked collector; permission not verified |

## What is required to populate the match list

For each competition, one of the following is required:

1. Written permission/license explicitly allowing automated retrieval and public redistribution of fixture/result data; or
2. A source with an explicit open-data licence allowing this use, including commercial/public website redistribution.

Once an approved source is available, a competition-specific adapter can be implemented and tested. Validation must check competition identity, home/away teams, kickoff time, JST conversion, postponed/cancelled states, final-score confirmation, duplicate IDs, and failure-safe retention.

## Preserved project rules

- No sports-data API.
- JST display.
- Scheduled fixtures and confirmed final results only.
- No live scores.
- Failed source updates never erase prior verified records.
- The eventual implementation must remain portable to the planned standalone WordPress theme; collection logic should be separated from theme presentation.
