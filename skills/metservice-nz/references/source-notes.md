# Source notes

- Primary owner: MetOcean Solutions
- Primary source: https://forecast-v2.metoceanapi.com/point/time
- Declared outbound hosts: alerts.metservice.com,aviationweather.gov,forecast-v2.metoceanapi.com,www.metservice.com
- Public warnings feed: https://alerts.metservice.com/cap/atom (CC BY 4.0 CAP Atom feed; no API key required)
- Access mode: public-api
- Authentication: api-key
- Last verified: 2026-12-22 (warnings and airport observations; forecasts need a key and were not run)

The skill is read-only unless its SKILL.md metadata explicitly declares mutations. Live results must retain source and retrieval-time context. A blocked, unavailable, or changed source is an explicit failure state, never an empty successful dataset.

## Airport observations

`https://aviationweather.gov/api/data/metar?ids=NZWN,...&format=json&hours=3` returns
METAR reports as JSON: `obsTime` (Unix time), `temp` and `dewp` in °C, `wspd` and `wgst`
in knots, `wdir` in degrees or `VRB`, `altim` in hPa. The CLI converts wind to km/h. An
empty HTTP 204 means no reports. Research saw one 502 on a first request, so the CLI
retries once.

Checked 2026-12-22 over 72 hours: seven NZ airports reported every hour or half hour.
Nine more are listed with a location (Gisborne, Hokitika, Invercargill, Kaikōura, New
Plymouth, Paraparaumu, Rotorua, Tauranga, Whenuapai) but returned nothing.

Terms: National Weather Service information is "in the public domain, unless specifically
noted otherwise, and may be used without charge for any lawful purpose", provided it is not
presented as your own or as an endorsement (https://www.weather.gov/disclaimer). The API
page asks for requests "limited in scope and frequency" (https://aviationweather.gov/data/api/).
Open-Meteo was considered and not used: its free service is for non-commercial use only.
