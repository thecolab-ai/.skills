# Source notes

- Primary owner: GeoNet (GNS Science)
- Primary source: https://api.geonet.org.nz/
- Hosts: `api.geonet.org.nz`
- Authentication: none
- Last verified: 2026-12-30

## Endpoints

- `/intensity/strong/processed/{publicID}`: one feature per station, plus event metadata.
  The [API documentation](https://api.geonet.org.nz/) states PGA in %g and PGV in cm/second.
- `/quake/{publicID}`: origin time and review quality. The station product has no time.
- `/quake?MMI=3`: the newest 100 events that may have been felt, about a month's worth.

## Checked on 30 December 2026

- 2016p858000 (Kaikōura), 3366146 (Darfield 2010), 3468575 (Christchurch 2011),
  2013p613797 (Seddon), 2020p666015 (217 stations) and 2026p976927 (six stations) all answer.
- Of the 14 newest felt events only the one above magnitude 4 had a product.
  2026p946277 was larger and still had none.
- 18 of the 100 newest events were marked `deleted`.

## Traps

- HTTP 204 with no body means no processed product.
- An unknown but well-formed ID returns HTTP 200 with no features from `/quake`.
- One of the 217 stations for 2020p666015 has vertical values only.
- Other GeoNet strong-motion products use other units.
- `/intensity?type=measured` (the last 60 minutes) has no station names or times, so it is not used.
- robots.txt disallows /p/, /news/, /assets/ and /network/, none of which is used here.
