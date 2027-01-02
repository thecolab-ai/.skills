---
name: nz-marlborough-planned-outages
description: "Planned power cuts in Marlborough: is the power going off on my street in Blenheim, Seddon, Renwick, Picton, Rarangi, Canvastown or the Marlborough Sounds, on what day, between what hours, how many customers and why. Reads the Marlborough Lines list of upcoming planned outages. No unplanned or live faults, no restoration times, no address or ICP check, and no other lines companies."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "utilities"
  thecolab.source_owner: "Marlborough Lines Limited"
  thecolab.source_type: "commercial"
  thecolab.auth: "none"
  thecolab.access_mode: "html-readonly"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "html-readonly"
  thecolab.pack: "nz-commercial-web"
  thecolab.source_url: "https://www.marlboroughlines.co.nz/upcoming-planned-outages"
  thecolab.allowed_domains: "www.marlboroughlines.co.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Marlborough planned outages

Read the [planned outage list](https://www.marlboroughlines.co.nz/upcoming-planned-outages) of Marlborough Lines, which
runs the power lines in Marlborough.

```bash
python3 skills/nz-marlborough-planned-outages/scripts/cli.py planned
python3 skills/nz-marlborough-planned-outages/scripts/cli.py planned --match "Wither Road" --json
python3 skills/nz-marlborough-planned-outages/scripts/cli.py planned --match Seddon --match Ward
python3 skills/nz-marlborough-planned-outages/scripts/cli.py planned --from 2027-01-11 --to 2027-01-15
```

- Without dates, it lists outages from today on.
- `--match` looks for whole words in the area and street names. Case and short forms such as "Rd" do not matter.
- For a town such as Blenheim, run it without `--match` and read the areas. The list uses suburb names such as Witherlea
  and Redwoodtown.

## Reporting

- Give the day, the printed time, the area and the streets. Times are New Zealand time.
- The page prints no year. The skill works it out from the weekday. `date_printed` holds the original words.
- `start` and `end` are the planned period. Work can be moved, cancelled or finish early.
- `customers_affected` is a count of connections, not people. It is null when the page gives no number.
- A street that is not listed may still lose power. Marlborough Lines asks people to check the email from their power
  retailer.
- An empty list is a real answer when the notes say that the table was published with no outages in it.
- If `partial` is true, read out the rows in `skipped`. They hold the printed text.
- If a note says STALE, say that the list may not have been updated.

Not covered: faults and power cuts happening now. Send people to the
[live outage map](https://outagemap.marlboroughlines.co.nz/) or the 24-hour fault line, 03 577 7007. For other regions use
`nz-utility-outages`.

Marlborough Lines publishes no terms or licence for this list. Credit it and link to the page.

Exit codes: 2 bad input, 4 blocked or rate limited, 5 network failure, 6 the source changed.

`scripts/source.py` reads the page and `scripts/provenance.py` builds the output. `scripts/test_contract.py` runs offline
with `scripts/offline.py`. `scripts/smoke_test.py` also checks the live page. See
[source notes](references/source-notes.md).
