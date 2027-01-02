---
name: au-headspace-centres
description: "Find headspace youth mental health services in Australia by centre name, suburb, postcode, outreach area or state. Returns public directory addresses and local centre links. Cannot confirm hours, referrals, vacancies or crisis support."
license: MIT
metadata:
  thecolab.country: "au"
  thecolab.region: "national"
  thecolab.category: "health"
  thecolab.source_owner: "headspace National Youth Mental Health Foundation Ltd"
  thecolab.source_type: "community"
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
  thecolab.source_url: "https://headspace.org.au/headspace-centres/"
  thecolab.allowed_domains: "headspace.org.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Australian headspace centre directory

Find youth mental health service listings and local information pages in the [national directory](https://headspace.org.au/headspace-centres/). The site can time out on cloud servers. Use a home connection in that case. No sign-in required.

## Usage

Run with Python 3.10+ from the skill folder.

```sh
python3 scripts/cli.py Morwell
python3 scripts/cli.py Newman --state WA --json
python3 scripts/cli.py --postcode 0811 --json
```

Search a case-insensitive substring in the name or address. A centre name may start with `headspace`. Postal addresses can use a state code and omit commas. If you include commas, the directory first looks for that punctuation within the other filters. If there are no such matches, it treats commas as spaces. The `--state` filter accepts a full name or abbreviation. Four-digit postcodes match exactly. Keep leading zeros. Supply at least one filter. All must match.

## Limits

Keep the full address wording. It can describe temporary premises or an outreach region instead of a physical centre. A null postcode means unknown. Exact postcode searches miss such entries. Use the local link for details. The directory cannot confirm availability, opening times, referrals or emergency support.

JSON returns all matches in page order. Metadata gives directory and match counts, missing postcode count, UTC retrieval time, source and attribution. The single page has no data date or independent total. Freshness and completeness beyond that page are unknown. See [source notes](references/source-notes.md).

Invalid input or no match in a populated section exits 2, access restrictions 4, network failures 5 and changed or missing content 6.

## Attribution

© headspace National Youth Mental Health Foundation Ltd. Reproduced with the permission of headspace from [Find a centre – Australia wide](https://headspace.org.au/headspace-centres/). Keep this acknowledgement and source with excerpts. The [website terms](https://headspace.org.au/terms-and-conditions/) require the copyright notice for whole documents and acknowledgement of permission with source identification for parts. No separate commercial licence verified.

The robots.txt rules exclude search and account pages and some query strings. This lookup uses the public centre directory.

A malformed card or duplicate centre link leaves a partial directory. Report `skipped_count` and `skipped` when present. A miss with skipped cards exits 6. An empty state section leaves coverage unknown. In a partial response, report `unknown_states` alongside verified matches. A search that includes an unknown state and finds no matches exits 6.
