---
name: nz-customs-border-performance
description: "Yearly New Zealand Customs border figures from the newest annual report: guns, firearm parts, weapons, drugs, illicit tobacco and undeclared cash intercepted, import and export transactions processed, share cleared within five minutes, baggage searches, and how many travellers complete the arrival declaration online, each beside its target and the year before. Does not cover daily or monthly figures, single seizures, passenger counts by airport, or import and export trade values."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "government"
  thecolab.source_owner: "New Zealand Customs Service"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-download"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-download"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://www.customs.govt.nz/about-us/corporate-publications"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ Customs border performance

Finds the newest annual report on the Customs
[publications page](https://www.customs.govt.nz/about-us/corporate-publications) and reads a fixed set of figures from the PDF.
Run from this skill's folder. Python 3.10+, no key. The report is about 7 MB, so allow about 15 seconds.

```bash
python3 scripts/cli.py find firearms --json
python3 scripts/cli.py find "arrival declaration"
python3 scripts/cli.py find OC1.03
python3 scripts/cli.py list --topic interceptions
python3 scripts/cli.py reports
```

- `find WORDS` returns figures that have all the words in their name, id or note.
- `list` prints every figure. Topics: `measures` (numbered targets and results), `interceptions`, `trade` and
  `travellers` (five years of arriving air travellers).
- `reports` lists the annual reports on the page. Only the newest is read.

## Reading the answer

- Years run from 1 July to 30 June. Give the year with every number. Some earlier columns cover less
  than a year, such as "January – June 2025", so do not compare those as full years.
- `value` is the report's own text, with its unit and words such as "over" or "nearly".
- Use the report's words. "Intercepted", "seized" and "detained" mean different things to Customs.
- `status` marks preliminary drug figures. They may change in the next report.
- `standard` is the target for the reporting year. Give it beside the result and let the person judge.
- An id such as OC3.07 can stand for two measures in one report and for something else in another
  year. Name the measure, not only the id.
- `source_url` opens the PDF at the right page. `quote` holds the sentence that a figure came from.
- If `meta.partial` is true, `meta.skipped` names the figures that could not be read.
- No match means only that this skill does not read such a figure. The report covers much more.

## Terms

[CC BY 4.0](https://www.customs.govt.nz/about-us/about-this-website/copyright), credit the New Zealand Customs Service.

How the PDF is read is in `references/source-notes.md`. Checks: `scripts/test_contract.py` (offline) and
`scripts/smoke_test.py` (live).
