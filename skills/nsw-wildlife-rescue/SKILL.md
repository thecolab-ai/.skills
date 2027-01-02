---
name: nsw-wildlife-rescue
description: "Find licensed wildlife rescue and rehabilitation groups in New South Wales, Australia by name, listed operating area or explicit species speciality. Returns published phone labels, websites, maps and species restrictions. No dispatch, availability or nearest-provider matching."
license: MIT
compatibility: "Requires Python 3.10+, IANA time zone data for Australia/Sydney and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "nsw"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "NSW Department of Climate Change, Energy, the Environment and Water"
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
  thecolab.source_url: "https://www.environment.nsw.gov.au/topics/animals-and-plants/native-animals/rehabilitating-native-animals/licensed-wildlife-rehabilitation-providers-in-nsw"
  thecolab.allowed_domains: "www.environment.nsw.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NSW wildlife rescue groups

From this folder, list groups or search by a case-insensitive name fragment
and optional area or species text. All supplied filters must match.

```bash
python3 scripts/cli.py
python3 scripts/cli.py WIRES --json
python3 scripts/cli.py --area "Tweed Valley"
python3 scripts/cli.py --species "marine mammals" --json
```

- Quote the full area wording, species specialities and exclusions, phone
  labels (including admin) and map link if present. Empty phone lists and
  null links mean unknown. An unlabelled phone has no stated role.
- `--species` searches for a word prefix or phrase in each speciality
  before exclusion wording. It cannot infer species from "All species".
  An area match after exclusion wording is flagged in
  `area_match_in_exclusion`. Do not present it as confirmed coverage.
- If `website_host_mismatch` is true, quote both the displayed
  `website_label` and linked `website`. Flag that the hosts differ
  or the displayed label could not be parsed.
- The directory can use broad
  regions and statewide descriptions. No match cannot rule out coverage.
  No animal handling advice, dispatch, hours or live availability.
- Cite the directory URL, attribution, page update date and UTC retrieval
  time. Flag partial results, skipped groups and possible staleness.
  JSON `meta.total` counts all group headings, `returned` counts matches.
  One page is searched locally. Exit 2 means invalid input or no match,
  3 missing time zone data, 4 blocked, 5 unavailable and 6 unverifiable data.

[NSW licensed groups](https://www.environment.nsw.gov.au/topics/animals-and-plants/native-animals/rehabilitating-native-animals/licensed-wildlife-rehabilitation-providers-in-nsw)
are filtered and reformatted. © State of New South Wales (Department of
Climate Change, Energy, the Environment and Water) 2026.
[NSW copyright and disclaimer](https://www.environment.nsw.gov.au/about-us/copyright-and-disclaimer)
applies CC BY 4.0 unless otherwise stated, with exclusions including personal
information, branding and third-party material. See [source notes](references/source-notes.md).

The department’s robots.txt excludes search pages, outside this directory lookup.

A section without readable groups exits 6. No match in a populated section exits 2, or 6 if skipped entries could match.
