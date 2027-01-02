---
name: nz-parliament
description: "Look up New Zealand Parliament bills, written questions to ministers, and petitions from Parliament's public feeds. Use for what bills are before Parliament, a bill's stage, sponsor or which Parliament it belongs to, what a minister said in reply to a written question, which MP asked, and which petitions are open, have the most signatures or got a response. Read-only and keyless. Does not cover MP lists, votes, debates or oral questions (Hansard), select committees, or searching petitions by who started them."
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
  thecolab.risk: "low"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://bills.parliament.nz"
  thecolab.allowed_domains: "bills.parliament.nz, petitions.parliament.nz, questions.parliament.nz, selectcommittees.parliament.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Parliament

Look up bills, written questions to ministers, and petitions from the New Zealand
Parliament's public JSON feeds. Keyless, read-only; no login, account, or API key.

## Use this when

- A user asks **what bills are before Parliament**, or to search bills by keyword
- A user wants a **bill's current stage**, stage timeline, sponsor, or which Parliament it belongs to
- A user asks **what a minister said** in reply to a written question, or what an MP has asked
- A user asks **which petitions are open**, have the most signatures, or what happened to one

## Do not use this for

- Debates, speeches and oral questions: use `nz-hansard`
- Party votes and divisions: use `nz-parliament-votes`
- Select committee submissions and reports: use `nz-select-committees`
- MPs and electorates (`nz-mps-electorates`) or ministers (`nz-ministers`)
- The text of enacted law: use `legislation-nz`
- Finding petitions by who started them: not supported, and petitioners' names are never returned

## Commands

```bash
cli=skills/nz-parliament/scripts/cli.py

# Bills the site lists as "current", with the Parliament each belongs to
python3 $cli bills --limit 30 --json

# Search all bills by keyword
python3 $cli bills --keyword climate --all

# One bill's detail and stage timeline (by bill number or id)
python3 $cli bill 353-1 --parliament 54   # bill numbers restart each Parliament

# Written questions to ministers, with replies
python3 $cli questions '"emergency housing"' --from 2026-01-01 --json
python3 $cli questions "dunedin hospital" --minister "Simeon Brown"
python3 $cli question 41385 2026 --json

# Petitions
python3 $cli petitions --status open --sort signatures --limit 10
python3 $cli petitions "lung cancer" --json
python3 $cli petition d245fb8b-cbc1-491d-cceb-08df087aadbc --json
```

### Arguments

- `bills`: `-k/--keyword TEXT`, `--all`, `--limit N` (1–50, default 20), `--page N`, `--json`
- `bill <ref>`: a bill number (e.g. `353-1`), exact title, or bill id (GUID); `--parliament N`;
  `--json`. A number or title that matches several bills exits 2 and lists the candidates.
- `questions [QUERY]`: `--minister NAME`, `--member NAME` (the MP who asked), `--from`, `--to`
  (release dates, inclusive), `--parliament N`, `--limit N` (1–50, default 10), `--page N`, `--json`
- `question NUMBER YEAR`: `--json`
- `petitions [QUERY]`: `--status` (`open`, `closed-for-signatures`, `select-committee`,
  `referred-to-minister`, `reported`, `lapsed`), `--parliament N`, `--sort date|signatures`,
  `--limit N` (1–50, default 20), `--page N`, `--json`
- `petition ID`: `--json`

Put double quotes inside the query to search for a phrase. `--minister` takes a person's name;
the feed has no working portfolio filter, so put a title in the query (`'"Minister of Health"'`).

## Reading the answers

- **"Current" bills.** The bills site keeps bills from earlier Parliaments under its "current" tab.
  Check `parliament`, `current_parliament` and `from_current_parliament` on every bill. Whether an
  older bill has been reinstated is **not checked**: say so instead of calling it current.
- **Filters.** The feeds ignore a filter they don't know and return everything. The CLI tests each
  filter it uses and stops with an error if the feed ignored it.
- **Dates.** `latest_data` is the release date of the newest question in the feed. A new Parliament
  can have no questions yet. Dates and times are New Zealand time.
- **Petitions.** The feed still labels a petition "Open" after signing ends. `status` corrects this
  from the closing date; `status_as_published` keeps the feed's label.
- `complete: false` means there are more pages; `total` is the full count.
- The sponsoring MP appears in `bill` detail, not in the list.

## Reuse terms

CC BY 4.0, from an archived copy of Parliament's copyright page dated 28 October 2025. The live page is
behind a bot wall, so check it before republishing or using the data commercially.

## Resources

- CLI entrypoint: `scripts/cli.py`, with questions and petitions in `scripts/parliament_feeds.py`
- Tests: `scripts/test_contract.py` (offline), `scripts/smoke_test.py` (live)
- API endpoints, response shapes, and scope: `references/api-notes.md`, `references/source-notes.md`
