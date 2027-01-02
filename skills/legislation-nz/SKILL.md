---
name: legislation-nz
description: "Finds and quotes New Zealand Acts, regulations, Bills and other secondary legislation from legislation.govt.nz: search by title or content, fetch a regulation or section by number with its text, status (in force, repealed, replaced, not yet commenced), history note and as-at date, and list which clauses changed since a date. Also lists rules published by agencies, such as codes of welfare, with the agency link. Use for 'what does regulation 26 of the freshwater standards say', 'is this section still in force' or 'what changed in this Act since June'. Not legal advice, and not council plans or bylaws, or court decisions."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "New Zealand Parliamentary Counsel Office"
  thecolab.source_type: "official"
  thecolab.auth: "mixed"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.legislation.govt.nz"
  thecolab.allowed_domains: "api.legislation.govt.nz,catalogue.data.govt.nz,www.legislation.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "gated"
  thecolab.maintainer: "@adam91holt"
---

# New Zealand Legislation

## Goal

Use official New Zealand Legislation sources to resolve legislation records, quote current or point-in-time sections, list versions, inspect current Bills, and check recent publication/update feeds.

## Quick triage

Use this when:
- A user cites an Act or regulation by year/number and needs exact text
- A finding needs a current "as at" section citation from legislation.govt.nz
- A workflow needs to check versions or amendments since a date
- A user asks for Bills currently before Parliament
- A task needs to distinguish keyless web/XML access from the keyed PCO API

Do not use this for:
- Legal advice or statutory interpretation beyond quoting/checking source text
- Non-NZ legislation
- Unofficial commentary, case law, or policy guidance

## CLI

```bash
python3 skills/legislation-nz/scripts/cli.py search "Grocery Industry" --type act --json
python3 skills/legislation-nz/scripts/cli.py search "Animal Welfare" --type regulation --json
python3 skills/legislation-nz/scripts/cli.py get-act 2003/52 --json
python3 skills/legislation-nz/scripts/cli.py get-act secondary-legislation_agency-drafted_~2025_~273369 --json
python3 skills/legislation-nz/scripts/cli.py get-section "regulation 2020/174" 26 --json
python3 skills/legislation-nz/scripts/cli.py changes 2020/174 --type regulation --since 2024-06-01 --json
python3 skills/legislation-nz/scripts/cli.py get-section 2003/52 9C --json
python3 skills/legislation-nz/scripts/cli.py get-section 1993/105 "Schedule 7" --json
python3 skills/legislation-nz/scripts/cli.py get-section 1993/105 "Schedule 7 clause 1" --json
python3 skills/legislation-nz/scripts/cli.py versions 2003/52 --json
python3 skills/legislation-nz/scripts/cli.py updates --since 2026-07-01 --json
python3 skills/legislation-nz/scripts/cli.py list-bills --json
python3 skills/legislation-nz/scripts/cli.py sources --json
```

Commands:

- `search QUERY [--type act|bill|regulation|secondary-legislation] [--field title|content] [--source auto|web|api] [--limit N] [--json]`
- `get-act ACT_ID [--type act|bill|regulation] [--version YYYY-MM-DD|latest] [--sections-limit N|--all-sections] [--json]`
- `get-section ACT_ID SECTION [--type act|bill|regulation] [--version YYYY-MM-DD|latest] [--json]`
- `versions ACT_ID [--type act|bill|regulation] [--version YYYY-MM-DD|latest] [--limit N] [--json]`
- `changes ACT_ID --since YYYY-MM-DD [--to YYYY-MM-DD] [--type act|bill|regulation] [--text] [--json]` lists clauses added, removed, repealed or reworded in one Act or regulation; `--text` adds the wording before and after
- `updates --since YYYY-MM-DD [--type act|bill|regulation|secondary-legislation] [--limit N] [--json]`
- `list-bills [QUERY] [--all-statuses] [--limit N] [--json]`
- `sources` or `datasets` for source metadata and caveats

`ACT_ID` can be a `year/number` pair such as `2003/52`, a regulation number such as `regulation 2020/174`, `SR 1999/391`, `LI 2020/174` or `SL 2025/316`, a work/version id such as `act_public_2003_52`, or a canonical legislation.govt.nz URL. Acts and regulations share numbers: a bare pair is read as an Act first and as a regulation only if there is no such Act, and `act.type_note` says which happened. Name the type when you know it.

`SECTION` accepts a body section label (`9C`), a schedule (`Schedule 7`, `sch 7`, `sched 7`), or a clause within a schedule (`Schedule 7 clause 1`, `sch 7 cl 1`). Schedules live in a separate XML tree from body sections, so they must be asked for by name. Bare numeric labels always resolve to the body section first — `get-section 1993/105 7` returns s7 "Control defined", not Schedule 7. Each `get-section` result carries a `kind` field of `section`, `schedule`, or `schedule-clause`; each `get-act` (including `--all-sections`) entry carries `kind` of `section` or `schedule-clause`, qualifies schedule clause labels as `Schedule N clause M`, and includes a `schedule` field naming the parent schedule. Check `kind` before quoting a result as a section.

## Status: read this before quoting

`get-section` returns `provision_status`, `provision_status_reason`, `as_at`, `last_change` and `history_notes`. Quote the status and the as-at date with the text.

| `provision_status` | Meaning |
|---|---|
| `in_force` | The instrument is labelled in force, its commencement clause leaves nothing to start later, and the clause is not marked as ended. If `last_change.operation` is `replaced`, this is the replacement text. |
| `repealed` | The source marks the clause, or the Part holding it, as repealed or revoked. The text is usually empty. |
| `not_in_force` | The whole instrument is revoked, repealed or not in force. Clause text can still appear. |
| `commencement_unconfirmed` | The start of this clause is not settled: the commencement clause has a future or relative date, an Order in Council, an exception or wording this skill does not read, or the clause states its own start. Quote `act.commencement.text` and work out the start from it; do not call the clause law in force, or say it is not. |
| `historical_version` | You asked for an earlier `--version`. |
| `unknown` | The status could not be read. Say so. |

`other_notes` holds the drafters' notes on the clause, including changes already made that take effect later.

Agency-published rules (codes of welfare, aviation rules, residue limits and similar) appear in search with `agency_published: true`. `get-act` returns their listed status, empowering Act and the agency's document link, but there is no text here. The site calls this list a pilot that may be incomplete or wrong, and older editions can stay listed as in force, so confirm on the agency's site.

These commands quote the law. They do not say whether anyone complies with it.

## Source Behaviour

- `get-act` and `get-section` use keyless official XML format URLs from legislation.govt.nz.
- `search`, `versions`, and `list-bills` use keyless official legislation.govt.nz web pages by default. `search` gives `total` and `complete`; `versions` reads the newest 50.
- `changes` compares dated official XML, clause by clause. It refuses (`history_not_covered`) if the text in force on `--since` is older than those 50 versions.
- `updates` uses the official public web-feed generator and parses the returned Atom feed. On 22 December 2026 the generator answered with a bot challenge from NZ and overseas, so expect `upstream_bot_protection`; use `changes` on a known instrument instead.
- The site blocks many networks outside New Zealand.
- robots.txt disallows `/items/` and URLs with a query string. `search`, `list-bills` and `updates` use such addresses, one request per command and no paging. `get-act`, `get-section`, `versions` and `changes` do not. For regular or bulk searching use the PCO developer API key.
- Licence: "there is no copyright in New Zealand legislation", including agency-published legislation, though limits may apply where overseas copyright is asserted, and material incorporated by reference is separate (<https://www.legislation.govt.nz/copyright/>).
- `search --source api` uses the PCO developer API and requires `LEGISLATION_NZ_API_KEY` or `PCO_API_KEY`.
- Network calls time out after 10 seconds by default. Upstream blocks, bot challenges, missing API keys, and parse failures are surfaced as explicit non-stacktrace errors.

## Resources

- CLI: `scripts/cli.py`
- Smoke test: `scripts/smoke_test.py`
- Source notes and caveats: `references/api-notes.md`
