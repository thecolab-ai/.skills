---
name: act-fishing-rules
description: "Look up ACT, Australia recreational fishing size and daily limits, seasons, protected fish and crayfish, yabby rules and restrictions for trout, open and prohibited waters around Canberra. Excludes real-time closures, licences and legal clearance."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "act"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "ACT Government"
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
  thecolab.source_url: "https://www.act.gov.au/environment/animals-and-plants/animals/wildlife-management/fish/recreational-fishing-in-the-act"
  thecolab.allowed_domains: "www.act.gov.au"
  thecolab.last_verified: "2026-12-27"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# ACT fishing rules

The [ACT robots.txt](https://www.act.gov.au/robots.txt) sets `Crawl-delay: 20` for general crawlers. Wait at least 20 seconds between requests to www.act.gov.au, including separate runs.

Search the [ACT Government recreational fishing guide](https://www.act.gov.au/environment/animals-and-plants/animals/wildlife-management/fish/recreational-fishing-in-the-act)
by part of a species or group label. Alternative names from the guide's
image descriptions include yellowbelly, brown trout and rainbow trout.
Either trout returns the same combined row. Omit the label for all groups.

```bash
python3 skills/act-fishing-rules/scripts/cli.py cod --json
python3 skills/act-fishing-rules/scripts/cli.py "Golden Perch" --json
python3 skills/act-fishing-rules/scripts/cli.py yabby
```

- Report the page update date and category with each match. Keep Trout
  Cod separate from Murray Cod. The guide's asterisk points to the cod
  comparison. Quote the guide's `description` and `cod_comparison` separately
  where present. Leave identification to the reader. Images are on the page.
- Include size in cm, daily limits and season wording together where listed.
  Protected species and yabbies have narrative rules. Missing fields mean
  unlisted. Preserve combined limits and river exceptions.
- Every lookup includes all water and group notes in `meta.rules` and
  the map link in `meta.map_url`. Keep applicable restrictions alongside
  the species, including catch-and-release areas, prohibited waters,
  trout closures, gear and reserve exceptions. Googong has separate NSW rules.
- The guide cannot establish current local closures or legal clearance.
  Do not calculate allowances or give legal advice. Dates use Canberra
  local time (AEST/AEDT). Retrieval is UTC. See [source notes](references/source-notes.md).

## Reuse and checks

Credit © Australian Capital Territory. The [copyright notice](https://www.act.gov.au/copyright)
applies [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) unless
otherwise indicated. Exclusions include logos and third-party material.
Indicate changes and avoid implying endorsement. This extract reformats
and filters text, omitting illustrations.

Run `scripts/test_contract.py` offline and `scripts/smoke_test.py` for
fixtures and a live lookup. `scripts/provenance.py` formats provenance.

Warnings name incomplete or withdrawn species rows. A miss with any
skipped rows, a broken cod comparison or missing shared rules exits 6.
