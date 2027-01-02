---
name: au-apra-banks
description: "Australian banks and credit unions on APRA’s Financial Claims Scheme list. Find the institution listed for a trading name or look up other names under a bank. Does not determine account coverage or eligibility."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "money-and-business"
  thecolab.source_owner: "Australian Prudential Regulation Authority"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://www.apra.gov.au/financial-claims-scheme/banks-building-societies-and-credit-unions/list-authorised-deposit-taking"
  thecolab.allowed_domains: "www.apra.gov.au"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# APRA banking names

Use Python 3.10+ from the library root. Each call reads one public Australian
Prudential Regulation Authority (APRA) Financial Claims Scheme (FCS) page.

```bash
python3 skills/au-apra-banks/scripts/cli.py list --name "Up Bank" --json
python3 skills/au-apra-banks/scripts/cli.py list --name Qudos
python3 skills/au-apra-banks/scripts/cli.py list --name BankSA --json
```

Omit `--name` for the whole page. The filter looks for a substring in each
label, ignoring case and treating punctuation as spaces. Return every match.
Quote `adi_entry` in full, including any previous name, trading name or
service note. `listed_under_entry` contains only names nested under that
authorised deposit-taking institution (ADI) on the page. A star denotes a
restricted ADI. Do not infer the current status of former names.

Report APRA's list date (`meta.latest_data`), UTC retrieval time, source URL
and `meta.scope`. The update date has no time of day. Flag data over 90 days
old as potentially stale. Counts are top-level entries returned and listed
on this single page. APRA may omit other names and excludes subsidiary and
third-party names. No match means unknown. Never infer whether a product
or balance is covered, or calculate a payout.

See [source notes](references/source-notes.md) for parsing, tests and errors.
© Australian Prudential Regulation Authority 2024. [APRA copyright](https://www.apra.gov.au/copyright)
applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) except for
the Commonwealth Coat of Arms, APRA and APRA Connect logos and protected
third-party material. Results regroup and filter the published list.
