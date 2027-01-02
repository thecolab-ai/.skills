---
name: nz-visiting-yacht-clearance
description: "List the New Zealand ports and marinas Customs approves for yachts and small craft arriving from or leaving for overseas (Opua, Marsden Cove, Westhaven, Picton, Lyttelton and others), with dated notices such as Nelson or Tauranga being unavailable, and the published steps: advance notice of arrival (NZCS 340), C1B and C2B forms, notice hours, temporary import entry (TIE) and stay limits. Not for cruise ships, commercial shipping, marina bookings, weather, tides or domestic boating."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.category: "travel"
  thecolab.source_owner: "New Zealand Customs Service"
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
  thecolab.source_url: "https://www.customs.govt.nz/travel-to-and-from-new-zealand/travel-by-sea/travel-to-and-from-new-zealand-by-small-craft"
  thecolab.allowed_domains: "www.customs.govt.nz"
  thecolab.last_verified: "2026-12-30"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# Yacht and small craft clearance in New Zealand

Reads Customs' page on travelling to and from New Zealand by small craft.

```bash
python3 skills/nz-visiting-yacht-clearance/scripts/cli.py ports arrival
python3 skills/nz-visiting-yacht-clearance/scripts/cli.py ports --place tauranga --json
python3 skills/nz-visiting-yacht-clearance/scripts/cli.py ports departure --place nelson
python3 skills/nz-visiting-yacht-clearance/scripts/cli.py steps before
python3 skills/nz-visiting-yacht-clearance/scripts/cli.py steps changes --json
```

`ports` gives three kinds of result:

| `kind` | What it is |
|---|---|
| `port` | One line of the published arrival or departure list, with its conditions |
| `notice` | A dated update, for example a port that cannot take yachts at present |
| `guidance` | The other text beside the list |

- `ports arrival` and `ports departure` narrow the list and guidance. Notices from both
  parts are always given, because one notice can cover both directions.
- `--place` keeps every line that names a place. Macrons and case do not matter. If the place
  is not on a list, a note says so with the page's rule about approved ports.
- `steps` takes `changes`, `before`, `en-route`, `arrival`, `stay` or `departure` and gives
  every published part of that stage.

## Reading the answer

- Always give the notices with the ports. A port can be on the departure list while a
  notice says it cannot take arrivals.
- Keep the conditions in brackets, such as length and beam limits, "booking required" and
  "specified clients only".
- `notice_date` is the date Customs printed. A notice stays in force as its own wording
  says. The skill does not work out whether it has ended.
- Customs says the first place of arrival must be an approved port, and departure must be from
  a designated one. For a place that is not listed, say so and give that rule from the notes.
- Some process changes start on a later date. Give the date with the change.
- `latest_data` is the later of the page's own update line and the site's change date.

Do not decide whether a vessel or crew will be cleared, fill in forms or send anything.
Forms are given as links. See `references/source-notes.md` for how the page is read.

## Terms

Customs publishes this under the [Creative Commons Attribution 4.0 licence](https://creativecommons.org/licenses/by/4.0/):
[copyright](https://www.customs.govt.nz/about-us/about-this-website/copyright) and
[terms of use](https://www.customs.govt.nz/about-us/about-this-website/terms-of-use).
Keep this attribution: "This work is based on/includes New Zealand Customs data which is
licensed by New Zealand Customs Service for re-use under the Creative Commons Attribution
4.0 International licence." Logos and third-party material are not covered. Customs says
the site is general information, not legal advice, and may change without notice.
