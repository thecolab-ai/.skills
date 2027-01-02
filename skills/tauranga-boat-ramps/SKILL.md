---
name: tauranga-boat-ramps
description: "Look up Tauranga City Council public boat ramp locations in New Zealand, with vessel limits, facilities, published tide conditions, launch charges and access notices. No live status, tide forecast, safety verdicts or bookings."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "bay-of-plenty"
  thecolab.place: "tauranga"
  thecolab.category: "sport-and-recreation"
  thecolab.source_owner: "Tauranga City Council"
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
  thecolab.source_url: "https://www.tauranga.govt.nz/parks-and-recreation/marine-and-boating"
  thecolab.allowed_domains: "www.tauranga.govt.nz"
  thecolab.last_verified: "2026-12-23"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Tauranga public boat ramps

Read the public ramp list on [Tauranga City Council's marine page](https://www.tauranga.govt.nz/parks-and-recreation/marine-and-boating).
The page is undated. **Current access, safety and conditions are unknown.**
Do not infer that a boat can launch or a facility is open.

```bash
python3 scripts/cli.py --ramp "Sulphur Point"
python3 scripts/cli.py --ramp Pilot --json
python3 scripts/cli.py --ramp Kulim --json
```

Omit `--ramp` for all council ramps. It matches a substring of the ramp label including any street address, ignoring case and macrons. Keep distinct ramps at the same park separate.

- Give the full description with the label. Retain access restrictions, damage, parking, headroom and tidal qualifiers. Keep vessel length, displacement, weight and combined weight distinct. Preserve local hours (Pacific/Auckland).
- Cite `meta.launch_conditions` only for launching. It says nothing about storage or parking fees. Preserve `meta.pilot_bay_and_mauao_notices` when reporting those areas, including possible return restrictions. Treat them as published wording, never a current safety assessment.
- Cite Tauranga City Council, `meta.source_url` and UTC `retrieved_at`. Counts are listed ramps (`total`) and filtered matches (`matched`). No live tides, alert subscription, alternative moorings or booking data. See [source notes](references/source-notes.md).

[Terms of use](https://www.tauranga.govt.nz/terms-of-use) restrict use to personal, informational and non-commercial purposes. Reproduce accurately, avoid derogatory or misleading use, and credit Tauranga City Council and copyright. External content retains its own rights. Do not frame, reproduce or reformat council material on another site without express written permission.
