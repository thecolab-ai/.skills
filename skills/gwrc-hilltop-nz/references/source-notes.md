# Source notes: council Hilltop servers

- Primary owner: the eleven councils below
- Primary source: https://hilltop.gw.govt.nz/data.hts (default council)
- Declared outbound hosts: see `thecolab.allowed_domains` in `SKILL.md`
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-22, every server from a New Zealand address

## Query surface

All servers run the same software and answer these with XML:

- `?Service=Hilltop&Request=SiteList&Location=LatLong[&Measurement=Flow][&Collection=NAME]`
- `?Service=Hilltop&Request=MeasurementList&Site=NAME`
- `?Service=Hilltop&Request=CollectionList`
- `?Service=Hilltop&Request=GetData&Site=NAME&Measurement=NAME&TimeInterval=PT72H`
- `?Service=Hilltop&Request=GetData&Collection=NAME[&Method=Total|Average&Interval=1 hour]`

Spaces must be `%20`; `+` fails on some requests. Errors come back as `<Error>` with
HTTP 200. An empty interval request on a collection returns each series' last value.

## Servers and collections in use

| Key | Address | Rainfall | Rivers | Soil moisture | Groundwater | Flow / level units |
|---|---|---|---|---|---|---|
| gwrc | https://hilltop.gw.govt.nz/data.hts | `Rainfall` | `River and Stream Levels` | `Climate` | `Groundwater Levels` | m³/sec, some l/s / mm |
| hbrc | https://data.hbrc.govt.nz/Envirodata/EMAR.hts | `HBRC_Rainfall` | `HBRC_Flow` | `Fire Weather` | `GWL_for_Ensemble_Stats` | l/s / none |
| marlborough | https://hydro.marlborough.govt.nz/data.hts | `Rainfall2` | `Rivers` | sites with `Soil Moisture` | `Groundwater2` | m3/sec / mm |
| northland | https://hilltop.nrc.govt.nz/data.hts | `Rainfall` | `Rivers_flows_levels` | `Climate_soil` | `Groundwater_levels` | m3/s, some l/s / mm |
| tasman | https://envdata.tasman.govt.nz/data.hts | `ActiveTDCrainSites` | `WebRiverLevel`, `ActiveFlowSites` | not used | not used | m3/sec / mm |
| horizons | https://hilltopserver.horizons.govt.nz/data.hts | `Rainfall` | `Flow`, `River Level` | `SoilMoisture` | `Groundwater-Telemetered` | l/s, one m³/s / mm |
| gisborne | http://hilltop.gdc.govt.nz/data.hts | `GDC_Rainfall` | `GDC_RiverLevel` | `GDC_Soil` | `GDC_SWL_MASL` | cumecs / m |
| southland | http://odp.es.govt.nz/data.hts | `ODP_Rainfall` | `ODP_Flow` | `ODP_SoilMoisture` | sites with `Groundwater` | m3/sec / mm |
| westcoast | https://hilltop.wcrc.govt.nz/data.hts | `WCRC_PublicLive_RainfallRaw` | `WCRC_PublicLive_StageFlowRaw` | none | none | m3/sec / mm |
| taranaki | https://extranet.trc.govt.nz/getdata/merged.hts | `WebRainfall` | `WebRivers` | `WebSoil` | none | m³/sec / m |
| nelson | https://envdata.nelson.govt.nz/data.hts | `rainfall` | `water_level` | none | none | m3/sec / mm |

Traps:

- **A wrong file name is not an error.** The server answers with its default file and the
  same `<Agency>`. Until 2026-12-22 this skill asked Hawke's Bay for `/Envirodata/data.hts`
  and got private water meters, some with negative flow. `EMAR.hts` is the file the
  council's open-data page links to. The CLI checks that known river and rain sites are
  present and the smoke test asks each council for a named river site.
- Marlborough's `Rainfall` collection holds one-hour running totals. `Rainfall2` holds the
  increments that can be added up. Its server refuses dates over ten years old.
- West Coast's `WebRainfall` and `WebFlow` stopped in July and October 2026.
- Horizons' `Flow` includes `Predicted Flow` dated up to three days ahead.
- Nelson's newest rain reading was 4 November 2026, and one river site was current.
- `Daily Compliance Flow`, `Stage 2` and backup sensors are skipped in `rivers`.

## Clocks, checked on 2026-12-22

Hilltop prints times with no offset. Two tests were run on every server:

1. The newest reading was compared with the real time. At 13:24 NZST (14:24 on the wall)
   the newest measured value was between 13:10 and 13:22 everywhere but West Coast and
   Nelson. (Horizons and Tasman each also had a calculated series dated ahead.)
2. Readings were requested for 01:30 to 03:30 on 27 September 2026. That morning clocks
   jumped from 2am to 3am, so a daylight-time gauge has no reading between them. Every
   series with regular data had them, bar one each in Hawke's Bay and Taranaki. This also
   covers Nelson, whose data was too old for test 1.

So ten servers use NZ standard time (UTC+12) all year. **West Coast is mixed**: 28 series
ran through the missing hour and 36 did not, some gauges differed between 2025 and 2026,
and two sites printed 14:10 and 14:14 at 13:27 NZST. No rule separates them, so the CLI adds
an offset only when the other reading is impossible.

## Totals and comparisons

`Interval=1 day` returns one row per day stamped at the midnight that ends it, plus a
leading row for the day before the window, which is not counted. Days with no record are
missing from the answer, not zero. A day with partial data still counts as recorded.
Checked against the sum of raw readings at Tauherenikau at Racecourse from 1 September to
21 December: 272.6 mm in 2026 and 169.8 mm in 2017, both matching. The 24-hour rainfall
totals matched raw sums at one gauge each in Hawke's Bay, Taranaki, Horizons and West Coast.

`Method=Total` is used when the source is marked `Incremental` (rain), otherwise
`Average`. Hilltop may interpolate across a gap the council has not marked as one.

`TimeInterval` counts back from a gauge's last record, not from now, so closed gauges
answer with old data. That is why every reading is aged against the real time.

## Private data

Site lists also hold water meters, consent numbers (`ATH-` at Horizons), trade-waste
customers and bores labelled with landowner names and addresses (mostly Gisborne and
Tasman). `scripts/councils.py` limits most councils' site lists to the collections above,
cuts bore labels to the bore number, and refuses water-use measurements and collections.
For groundwater, a label that is neither a number nor on the public-place list is withheld.

## Reuse terms, read 2026-12-22

The terms below are for council websites unless noted. None names its Hilltop server.

| Council | What it says | Commercial use |
|---|---|---|
| gwrc | "licensed for re-use under a Creative Commons Attribution 4.0 International Licence" ([water takes page](https://www.gw.govt.nz/your-region/resource-consents/water-takes-and-bores/)) | Yes |
| hbrc | Time series data is "provided under the open data Creative Commons By 4.0 attribution licence" ([open data page](https://hbrc.govt.nz/our-council/open-data/time-series-data)) | Yes |
| horizons | "may be used for personal and business purposes"; not "copy or republish any substantial amount" without written consent ([terms](https://www.horizons.govt.nz/terms-and-conditions/)) | Yes, with that limit |
| gisborne | "not permitted to copy and sell or exploit for commercial purposes"; "non-commercial personal or internal business purposes" allowed ([terms](https://www.gdc.govt.nz/terms-and-conditions)). A separate [environmental data page](https://www.gdc.govt.nz/terms-and-conditions/environmental-data-terms-and-conditions) disclaims liability and asks users to indemnify the council | No |
| southland | Non-commercial entities may reproduce accurately with acknowledgement and a link; commercial entities "are not allowed to reproduce, copy, adapt, distribute or otherwise use the Content, without first obtaining the written consent" ([terms](https://www.es.govt.nz/terms-of-use), which name www.es.govt.nz and envdata.es.govt.nz, not odp.es.govt.nz) | Written consent |
| taranaki | "personal, informational and non-commercial purposes only" ([terms](https://www.trc.govt.nz/council/contact-us/about-this-website/)) | No |
| nelson | May view and "download a single copy" for "personal, non-commercial use"; "No content or images from this site may be reproduced or modified without prior written consent" ([terms](https://www.nelson.govt.nz/terms-conditions/copyright)) | Written consent |
| westcoast | The [terms page](https://www.wcrc.govt.nz/council/terms-and-conditions) covers online payments only; no data terms found | Unknown |
| northland | Free for government and non-commercial organisations with acknowledgement; "Commercial organisations, businesses and trade organisations require permission" ([copyright](https://www.nrc.govt.nz/copyright/)) | Permission |
| tasman | "personal and non-commercial purposes free of charge" with acknowledgement, unless otherwise stated ([terms](https://www.tasman.govt.nz/my-council/about-us/terms-and-conditions/website-terms-of-use)) | No |
| marlborough | "personal and non-commercial use" under the main site terms, from research on 2026-12-22; not re-read | No |

robots.txt on the server hosts, checked the same day: **Tasman's disallows everything** for
every agent, so nothing was added for it and it is left out of the live smoke test. Hawke's
Bay's explains content signals but sets none and disallows nothing. Taranaki's returned 503.
The other eight have none.
Waikato is left out because its terms may need written consent. The river fixture in
`tests/fixtures/` is a trimmed Hawke's Bay response (CC BY 4.0); the others are synthetic.
