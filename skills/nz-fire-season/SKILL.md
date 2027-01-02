---
name: nz-fire-season
description: "Look up New Zealand's outdoor fire season and fire bans for a place: open, restricted (permit needed) or prohibited (total fire ban), plus extra bans on fireworks, campfires, bonfires, BBQs or mowers. Use for \"can I light a fire here\", \"is there a fire ban in Marlborough\", \"do I need a fire permit\" or \"are fireworks banned\". Returns what Fire and Emergency New Zealand publishes, not a go-ahead. Does not cover today's fire danger level, DOC land rules, council smoke rules or current fires."
license: MIT
compatibility: "Requires Python 3.10+ and network access for live data"
metadata:
  thecolab.country: "nz"
  thecolab.region: "national"
  thecolab.category: "law-and-safety"
  thecolab.source_owner: "Fire and Emergency New Zealand"
  thecolab.source_type: "official"
  thecolab.auth: "none"
  thecolab.access_mode: "public-api"
  thecolab.data_class: "public"
  thecolab.writes: "false"
  thecolab.browser: "false"
  thecolab.risk: "medium"
  thecolab.cache_ttl: "none"
  thecolab.schema_version: "1"
  thecolab.skill_type: "public-api"
  thecolab.pack: "nz-public-data"
  thecolab.source_url: "https://utility.arcgis.com/usrsvcs/servers/b381ba9bdd4046c2b71a6b1a1e39da78/rest/services/FENZ/MapServer"
  thecolab.allowed_domains: "utility.arcgis.com, services1.arcgis.com"
  thecolab.last_verified: "2026-12-22"
  thecolab.health: "healthy"
  thecolab.maintainer: "@adam91holt"
---

# NZ fire season

Fire seasons, permit zones and extra bans from the map layers behind FENZ's
"Check It's Alright" site.

## Commands

```bash
python3 skills/nz-fire-season/scripts/cli.py status --lat -43.73 --lon 170.10
python3 skills/nz-fire-season/scripts/cli.py zones --region "Te Ihu" --season prohibited --json
python3 skills/nz-fire-season/scripts/cli.py zones --name Marlborough
python3 skills/nz-fire-season/scripts/cli.py restrictions --name fireworks --json
```

- `status --lat N --lon N` — the zone and season at a point, any temporary zone in
  force, and any Section 52 ban. Use this for any question about a place.
- `zones [--name TEXT] [--district NAME] [--region NAME] [--season NAME]` — FENZ's
  fire zones and their seasons.
- `restrictions [--name TEXT]` — active Section 52 bans, with what each allows and
  does not allow.

All commands take `--json`. Times are UTC.

## Answering

- **Use coordinates for a town.** Zone names are not towns. `zones --name Wanaka`
  finds only "Otago/Wanaka Islands", which can be Prohibited while the town, in
  "Otago/Lakes", is Restricted.
- **Report the season and the bans together.** An Open or Restricted zone can still
  have a Section 52 ban, for example on fireworks.
- **Quote the comment on a ban.** FENZ can leave a ban published after the end date
  in its own comment, and the comment and the allowed list can disagree. Say so and
  send the user to FENZ.
- `last_updated` is when FENZ last changed that zone's record. An old date is normal
  for a zone that stays Open.
- `season: unknown` means no zone covers the point. Do not read it as Open.
- Do not tell anyone it is safe or legal to light a fire. Give the published season
  and point to https://www.checkitsalright.nz/ for the final check and permits.

## Not covered

Public conservation land has its own fire rules (check DOC). Council bylaws, smoke
rules, the daily fire danger level and individual permits are not here either.
For past callouts use `fenz-incidents-nz`; for satellite heat detections use
`nz-fire-hotspots`.

## Terms

- Section 52 bans: **CC BY-NC 4.0, non-commercial**, credit Fire and Emergency New
  Zealand ([item](https://www.arcgis.com/home/item.html?id=dc91ba42a1a3478aafcc3bbcb4104584)).
- Fire seasons: the public
  [item](https://www.arcgis.com/home/item.html?id=b381ba9bdd4046c2b71a6b1a1e39da78)
  states no licence. FENZ's website default is CC BY-NC-ND 4.0, so check with FENZ
  before commercial use.

## Resources

- `scripts/cli.py`, `scripts/test_contract.py`, `scripts/smoke_test.py`
- `references/source-notes.md` — layers, fields and traps
