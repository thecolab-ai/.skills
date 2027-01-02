---
name: nz-ministers
description: "Find out who is the Minister of anything in the New Zealand Government: look up a portfolio (health, finance, housing), list every minister with acting roles and the list's date, and get a minister's profile, diary, releases and speeches, or the latest government announcements. Read-only. Does not cover MPs who aren't ministers, party spokespeople, or past ministers."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "New Zealand Government"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "true"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "24h"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.beehive.govt.nz"
  thecolab.allowed_domains: "www.beehive.govt.nz, www.dpmc.govt.nz"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "gated"
  thecolab.maintainer: "@adam91holt"
---

# NZ Ministers

Look up who holds each portfolio from the official **Ministerial List** (dpmc.govt.nz), and
ministers' profiles, press releases and speeches from **beehive.govt.nz**. Read-only; no login,
account, or API key.

## Use this when

- A user asks **who the Minister of something is**, or wants the full list of ministers
- A user asks **what portfolios a known minister holds** (lookup is by minister name or slug)
- A user wants a **minister's profile** (roles, biography, latest diary, recent articles)
- A user wants a minister's **roles & responsibilities** (portfolios + position)
- A user wants **all articles by a minister** (releases, speeches, features)
- A user wants a minister's **diary / calendar** (latest published ministerial diary)
- A user wants the **latest government announcements** site-wide

## Do not use this for

- Party spokespeople, former ministers, or who held a portfolio on an earlier date
- Drafting, editing, or sending anything (read-only)
- General NZ news — use the `nz-news` skill
- Parliamentary bills/Hansard, MP voting records, or electorate data
- Defeating CAPTCHAs or bot walls — challenges are treated as blocked states

## Commands

```bash
cli=skills/nz-ministers/scripts/cli.py

# Who holds a portfolio, including acting and associate ministers
python3 $cli portfolio health
python3 $cli portfolio "Minister of Finance" --json

# Every minister with every role
python3 $cli list --json

# Latest government releases/speeches — KEYLESS, no browser needed
python3 $cli latest --limit 10
python3 $cli latest --type speech --json

# A minister's full profile: roles, biography, latest diary, recent articles
python3 $cli minister hon-simeon-brown --browser --json
python3 $cli minister "Simeon Brown" --browser

# Roles & responsibilities (portfolios + position)
python3 $cli roles hon-simeon-brown --browser --json

# Latest published ministerial diary (calendar) + archive link
python3 $cli diary hon-simeon-brown --browser --json

# All releases/speeches by a minister
python3 $cli articles hon-simeon-brown --limit 20 --browser --json
```

### Arguments

- `portfolio <name>` — `--json`
- `list` — `--json`
- `latest` — `--limit N`, `--type {release,speech,feature}`, `--json`
- `minister <slug|name>` — `--browser`, `--json`
- `roles <slug|name>` — `--browser`, `--json`
- `diary <slug|name>` — `--browser`, `--json`
- `articles <slug|name>` — `--limit N`, `--type {release,speech,feature}`, `--browser`, `--json`

A minister is identified by slug (`hon-simeon-brown`, `rt-hon-christopher-luxon`,
`hon-dr-shane-reti`) or plain name (`"Simeon Brown"`, `"Shane Reti"`); the CLI tries the
`hon-` / `rt-hon-` / `hon-dr-` honorific forms.

## Reading a portfolio answer

- **Always give the list's date** (`list_date`): the list is a snapshot, not today's position.
- **Always say "Acting"** when `acting` is true. The list says acting arrangements cover portfolios
  held by ministers who left office after the 2026 General Election.
- A portfolio can have more than one row: a minister, an acting minister, associates and
  Parliamentary Under-Secretaries. `position` tells them apart, and `rank` says who is in Cabinet.
- `similar_portfolios` names near matches that were left out, such as Mental Health for `health`.
- `listed_as` keeps the list's two columns: warranted portfolios and other responsibilities.
- dpmc.govt.nz refuses some networks outside New Zealand. That is reported as `blocked` (exit 4).

## Bot protection & `--browser`

On beehive.govt.nz only the latest-releases RSS feed is openly accessible. `portfolio` and `list` don't use it. Minister pages are behind
**Incapsula** bot protection, so `minister`, `roles`, `diary`, and `articles` need a
browser to clear the challenge **once**:

- Pass `--browser` to launch [CloakBrowser](https://github.com/CloakHQ/CloakBrowser),
  clear the wall, and cache the clearance cookies (~5-minute TTL in a temp file).
- After that, those commands work over **plain HTTP from the cache** — no browser —
  until the cookies expire.
- Without clearance, those commands return a machine-readable blocked state
  (exit 4 with `"blocked": true` for `clearance_required`, `clearance_expired`,
  `cloakbrowser_not_installed` if CloakBrowser is missing, or `browser_blocked`;
  `browser_session_limit` (exit 76) if its licence session limit is in use; or
  `browser_launch_failed` (exit 1) if it cannot start for another reason);
  `latest` always works regardless.

The **full ministerial-diary archive** is rendered by a JavaScript search on beehive;
`diary` returns the latest diary (title, date, PDF) directly plus the `archive_url`
for the complete history.

## Reuse terms

The Ministerial List is Crown copyright, licensed CC BY 4.0 unless stated otherwise, excluding logos
and design (https://www.dpmc.govt.nz/copyright-and-licensing). Attribute it to the Department of the
Prime Minister and Cabinet.

## Resources

- CLI entrypoint: `scripts/cli.py`; Ministerial List parser: `scripts/ministerial_list.py`
- Smoke test: `scripts/smoke_test.py`
- Source, bot-protection, parsing, and blocked-state details: `references/api-notes.md`

## Notes

- Beehive data are live snapshots; releases reflect current site content.
- Use NZ English in any summaries you build from the output (organisation, colour).
- `--json` on every command gives machine-readable output for agent chaining.
