---
name: logan-bin-days
description: "Look up Logan City Council bin collection days in Queensland, Australia by suburb, street or starting house number. Read wheelie bin weekdays and recycling and green waste week labels. Does not calculate future dates or confirm service, holiday changes or large bin collections."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "au"
  thecolab.region: "qld"
  thecolab.place: "logan"
  thecolab.category: "environment-and-weather"
  thecolab.source_owner: "Logan City Council"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "low"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "au-public-data"
  thecolab.source_url: "https://services5.arcgis.com/ZUCWDRj8F77Xo351/ArcGIS/rest/services/Logan_City_Bin_Collection/FeatureServer/0"
  thecolab.allowed_domains: "services5.arcgis.com"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Logan City bin days

Use this skill for Logan in Queensland. The council inventory covers
domestic and commercial wheelie bins and excludes bulk or industrial
bins over 240 litres. Run from the skill folder.

```bash
python3 scripts/cli.py --suburb 'Logan Central'
python3 scripts/cli.py --suburb 'Logan Central' --street 'Albert Street' --json
```

- Supply a full `--suburb` and optionally an exact `--street` including
  street type. With both, `--number` matches the starting house number
  field only. It cannot resolve numbers inside ranges or distinguish units.
  The selected filters go to the council's ArcGIS service.
- Show **every** schedule and its matching record count together. Counts
  are source records. One schedule can cover many properties. Never choose
  the most frequent group as a particular property's service.
- The weekday is local Brisbane AEST (UTC+10 year round). Preserve Week 1
  and Week 2 labels as published. A null recycling or green waste week is
  unknown. Do not infer eligibility or dates. The inventory cannot verify
  current service, collection times or holiday changes.
- All groups are returned together. See `references/source-notes.md` for
  freshness, completeness and layer details. Run `scripts/test_contract.py`
  offline and `scripts/smoke_test.py` for one live check.

[Logan City Bin Collection](https://www.arcgis.com/home/item.html?id=4ac9cadfa957477ebc60de72e351e359),
Logan City Council, [CC BY 3.0 Australia](https://creativecommons.org/licenses/by/3.0/au/).
Credit the council and identify this output as filtered, grouped and reformatted.
