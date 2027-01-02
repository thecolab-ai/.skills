# Source notes

- Primary owner: GeoNet
- Primary source: https://www.geonet.org.nz/volcano/cameras
- Data licence: CC BY 3.0 New Zealand. Credit GeoNet and its sponsors
- Declared outbound hosts: images.geonet.org.nz, www.geonet.org.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-30

## Feeds

All under `https://images.geonet.org.nz/volcano/cameras/`, no key. JSON and pictures are both served as
`application/octet-stream`.

| Address | Content |
|---|---|
| `all.json` | every camera, grouped by volcano |
| `images/<camera>.json` | about 100 recent pictures from one camera |
| `latest/<camera>.jpg` | newest picture, with `m-` and `t-` versions for medium and thumbnail |

## Cameras on 30 December 2026

| Volcano | Camera ids |
|---|---|
| Ruapehu | `ruapehunorth`, `ruapehueast`, `ruapehusouth` |
| Ngauruhoe | `ngauruhoe`, `ngauruhoetongariro` |
| Tongariro | `tongariro`, `ngauruhoetongariro`, `tongarirotemaaricrater` |
| Taranaki | `taranaki` |
| Whakaari/White Island | `tekaha`, `whakatane` |
| Kermadec Islands | `raoulisland` |

## Behaviour

- A camera that sees two volcanoes appears twice in the feed and once in the answer.
- Positions in the feed are latitude first.
- Times are published as New Zealand local time with NZDT or NZST, Raoul Island included.
- A camera with an unreadable time or missing link is skipped, named and counted. A note names cameras whose newest picture
  is more than an hour old.
- Dataset DOI: `10.21420/vq6s-w222`. robots.txt allows everything.
