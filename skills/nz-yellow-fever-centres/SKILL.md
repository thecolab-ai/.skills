---
name: nz-yellow-fever-centres
description: "Look up authorised yellow fever vaccination centres in New Zealand by name, address or region, with Health NZ patient restrictions and areas explicitly listed without centres. No bookings, vaccine stock, travel requirements or clinical advice."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "health"
  thecolab.source_owner: "Health New Zealand | Te Whatu Ora"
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
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.healthnz.govt.nz/health-topics/immunisations/vaccines-aotearoa/yellow-fever-vaccine/authorised-yellow-fever-vaccination-centres"
  thecolab.allowed_domains: "www.healthnz.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ authorised yellow fever vaccination centres

Read [Health New Zealand's directory](https://www.healthnz.govt.nz/health-topics/immunisations/vaccines-aotearoa/yellow-fever-vaccine/authorised-yellow-fever-vaccination-centres)
to look up listed names, patient restrictions, street addresses and
regions. Run from this directory. Search matches part of any of these
fields, ignoring case, apostrophes and macrons.

    python3 scripts/cli.py --json
    python3 scripts/cli.py --find Waitemata
    python3 scripts/cli.py --find "West Coast" --json

- Keep restrictions attached to centre names. Some centres only
  vaccinate registered patients. Confirm access with the centre.
  No appointments, stock checks, entry rules or medical advice.
- Distinguish an explicit no_centres_notice from a failed search.
  Use returned_centres for the number of matched centres. The
  returned and total entry counts also include absence statements.
  Give skipped names if partial. No other absence can be inferred.
- Cite the directory URL, Health NZ update date, age in NZ calendar
  days and retrieval time in UTC. The directory can change.

[robots.txt](https://www.healthnz.govt.nz/robots.txt) disallows automated
access to this path for general crawlers. Check that your use is allowed.
Some connections get HTTP 403. The skill uses only the public page.

Credit Health New Zealand | Te Whatu Ora. Under its
[copyright terms](https://www.healthnz.govt.nz/copyright), the text is
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Exclusions
include photographs, illustrations, logos and third-party material.
The skill extracts and filters text, normalises spacing and removes link
icons. Include the licence link and note changes. No endorsement implied.
See [source notes](references/source-notes.md).
