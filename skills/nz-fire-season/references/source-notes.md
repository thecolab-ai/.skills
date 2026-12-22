# Source notes

- Primary owner: Fire and Emergency New Zealand (FENZ)
- Primary source: https://utility.arcgis.com/usrsvcs/servers/b381ba9bdd4046c2b71a6b1a1e39da78/rest/services/FENZ/MapServer
- Declared outbound hosts: utility.arcgis.com, services1.arcgis.com
- Authentication: none
- Last verified: 2026-12-22

## Layers

| Layer | What it holds | Seen 2026-12-22 |
| --- | --- | --- |
| `FENZ/MapServer/27` "Zone Status" | permanent zones and season | 203 zones: 90 Open, 68 Restricted, 37 Prohibited, 8 Defence |
| `FENZ/MapServer/26` "Temporary Zone Status" | short-term zones with start and end dates | 2 rows, 1 in force (Rangitata huts, Prohibited) |
| `Section_52_Localities_v2_view/FeatureServer/0` | active Section 52 bans | 24 bans |

The `FENZ/MapServer` address is an ArcGIS proxy for the public item
`b381ba9bdd4046c2b71a6b1a1e39da78` ("FENZ Fire Season Status"), which FENZ describes
as the service behind Check It's Alright. If it stops answering, look up that item's
`url` at `https://www.arcgis.com/sharing/rest/content/items/<id>?f=json`.

The same service lists layers of individual fires and permits. This skill never
requests them. `UPDATED_BY` on the zone layer holds staff names, so the skill asks
for named fields only and copies only those.

## Parsing rules

- `SEASON` must be Open, Restricted, Prohibited or Defence. Anything else is exit 6.
- Section 52 activity fields are 1 = allowed, 0 = not allowed (from the layer's own
  labels, such as "Fireworks Allowed?"). Empty means not stated.
- The Section 52 view holds active bans only, so `Section52` must be 1.
- `STARTDATE` and `ENDDATE` decide whether a temporary zone is in force.
- `status` needs all three layers. If one fails, the command fails, because a season
  without its bans would mislead.

## Season meanings

The wording in `season_meaning` follows FENZ's page "What are the fire seasons"
(https://www.fireandemergency.nz/outdoor-and-rural-fire-safety/what-are-the-fire-seasons/).
On 2026-12-22 that site blocked direct requests from two machines, so the wording was
read through a search engine's copy.

## Terms

Section 52 item licence text: "CC BY-NC 4.0". The season item has no licence text and
credits "Fire and Emergency New Zealand". The hosts' robots.txt files set no limits on
these paths, and checkitsalright.nz disallows nothing.
