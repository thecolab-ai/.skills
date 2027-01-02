---
name: nz-hansard
description: "Search official New Zealand Hansard from 2003 on: what MPs said in the House, debates on a topic or bill, an MP's speeches, and oral questions with ministers' answers. Gives the full text of a debate with each speaker as published. Does not cover written questions, party votes, bill status, or select committee hearings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "New Zealand Parliament"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://hansard.parliament.nz/"
  thecolab.allowed_domains: "hansard.parliament.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Hansard

Search and read the official record of debates in the New Zealand House of Representatives, from
Parliament's public JSON feed. Read-only and keyless.

## Commands

```bash
# latest published sittings, or one sitting's full transcript
python3 scripts/cli.py latest --limit 5 --json
python3 scripts/cli.py latest --date 2026-09-23 --json
# search every debate since 2003 (quote a phrase)
python3 scripts/cli.py search '"emergency housing"' --from 2026-01-01 --json
# search the full text of the latest five sittings
python3 scripts/cli.py search housing --sittings 5 --json
# an MP's speeches and the oral questions they asked
python3 scripts/cli.py speaker "Chlöe Swarbrick" --parliament 54 --json
# oral questions and answers on a sitting date
python3 scripts/cli.py oral-questions --date 2026-09-23 --json
# debates headed with a bill's name
python3 scripts/cli.py bill "Building Amendment Bill" --json
# full text of one debate, using an id from any command
python3 scripts/cli.py debate 2026-09-23-finance --json
```

- `--limit N` (1–100, default 50) and `--page N` bound results. `total` is the full count and
  `complete: false` means there is more.
- `--from`, `--to` (sitting dates, inclusive) and `--parliament N` narrow the archive.
- `search`, `speaker` and `bill` return index records without text. Pass an `id` to `debate`, or use
  `--date YYYY-MM-DD` or `--sittings N` (1–20) to get full text straight away.
- With `--date` or `--sittings`, `search` needs every word, and quoted words together, somewhere in the debate.
- Bad dates and unknown or ambiguous MP names exit 2. With `--date` or `--sittings`, an MP who is known but did not speak gives no results.

## Coverage and interpretation

- The feed holds 222,038 records from February 2003 (47th Parliament). The first warning gives the
  newest published sitting; the 55th Parliament had none on 22 December 2026.
- `transcript_status` is `official` (Final), `corrected`, or `provisional` (Draft).
  `status_as_published` keeps the feed's word.
- Quotes and attribution must stay tied to the official transcript. `speaker_as_published` is the
  exact label. A turn holds every paragraph Parliament tagged to that speaker; votes and notes such
  as "Bill read a first time" are in the debate `text` only.
- `on_behalf_of` is set when a member spoke for someone else, and `addressed_to` when they asked a minister.
- `speaker` lists oral questions under the MP who asked. For a minister's answers, use
  `speaker NAME --date` or `--sittings`.
- `bill` checks the newest 1,000 debates that mention the name and says `PARTIAL` if there are more.
- Do not infer a speaker's position beyond the retrieved words.

## Reuse terms

Unconfirmed. Parliament's copyright page is behind a bot wall and could not be read on
22 December 2026. Check with Parliament before republishing or using the data commercially.

## Resources

- `scripts/cli.py`: commands; `scripts/hansard_transcript.py`: transcript parser
- `scripts/test_contract.py`: offline contract, feed and parser tests
- `scripts/smoke_test.py`: fixture check and bounded live probe
- `tests/fixtures/`: trimmed 2010 and 2026 transcripts and one search record
- `references/source-notes.md`: endpoints, filters and traps
