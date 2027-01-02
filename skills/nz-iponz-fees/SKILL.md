---
name: nz-iponz-fees
description: "What IPONZ charges for a New Zealand trade mark, patent or design: application, search and preliminary advice, examination, renewal, maintenance, excess claims, opposition, hearing and restoration fees, plus international PCT patent filing and search fees. Amounts in NZD excluding GST with the conditions IPONZ prints beside them. No totals worked out, no attorney costs, no plant variety right or geographical indication fees, no examination waiting times."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "government"
  thecolab.source_owner: "Intellectual Property Office of New Zealand"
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
  thecolab.source_url: "https://www.iponz.govt.nz/get-ip/trade-marks/fees/"
  thecolab.allowed_domains: "www.iponz.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# IPONZ fees

Reads IPONZ's fee pages for [trade marks](https://www.iponz.govt.nz/get-ip/trade-marks/fees/),
[patents](https://www.iponz.govt.nz/get-ip/patents/fees/) and
[designs](https://www.iponz.govt.nz/get-ip/designs/fees/) live. Run from the skill folder.

```sh
python3 scripts/cli.py show trade-mark --json
python3 scripts/cli.py show patent --find renewal
python3 scripts/cli.py show patent --find "international" --json   # PCT filing and search fees
python3 scripts/cli.py show design
python3 scripts/cli.py show --find opposition --json               # all three pages
```

`--find` keeps fees whose name, section or conditions contain all the words given. "PCT" finds the whole international section.

## Reading the answer

- Amounts are NZD without GST. Pass on `meta.gst_statement`: IPONZ adds GST where the applicant or
  requestor is in New Zealand. Give the published amount and do not add GST or totals yourself.
- Quote `amount_text`, not just `nzd`. Trade mark fees are per class, and the excess claims fee is
  "$120 for each 5th claim over 25".
- Three trade mark application fees exist. The two reduced ones depend on the text in `item` and
  `conditions`. State those conditions and do not judge whether the user qualifies.
- `kind: reduction` is taken off a PCT fee. It is not a charge.
- "PCT - Entry into national phase" (applying in New Zealand) and the "International fees" sections
  (filing a PCT application through IPONZ) are different things.
- `fees_updated` is the date IPONZ gives. PCT fees are revised separately from the domestic schedule.
  The designs page shows no date, so say that.
- `meta.section_notes` holds IPONZ's own remarks for the sections returned.
- If `meta.partial` is true, report what `meta.skipped` lists, which can be a whole page. An empty
  `results` with exit 0 means nothing matched `--find`.

Exit codes: 2 bad request, 4 blocked, 5 IPONZ unreachable, 6 page changed.

## Terms

Crown copyright. Free reproduction is allowed
[for personal or in-house use](https://www.iponz.govt.nz/about-iponz/copyright/) when accurate, current,
not misleading and acknowledged. See [source notes](references/source-notes.md).
Checks: `scripts/test_contract.py` (offline) and `scripts/smoke_test.py` (one live question).
