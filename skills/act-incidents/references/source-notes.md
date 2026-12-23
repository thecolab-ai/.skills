# Source notes

- Primary owner: ACT Emergency Services Agency
- Primary source: https://data.esa.act.gov.au/feeds/esa-cap-incidents.xml
- Data licence: CC BY 4.0
- Declared outbound hosts: data.esa.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

[ESA Warnings & Alerts](https://data.esa.act.gov.au/be-emergency-ready/warnings-alerts)
links the CAP report and a parallel GeoRSS dispatch feed updated every
60 seconds. The GeoRSS channel and item zone labels differed during
daylight saving. Use the CAP dateTimeSent with numeric offset for latest_data
and require a report no more than five minutes old or two minutes ahead.
No caching. Call and update times come from the dispatch description.
They can differ from CAP sent. Retain the local clock text to avoid
guessing an offset during the autumn change of clocks.

One EDXL distribution contains public ACT ESA incident messages. Require
distinct identifiers, incident parameters, labelled dispatch details,
a valid circle and unexpired messages. Empty, stale, malformed, paged or
truncated reports fail with code 6. Input errors use 2, access refusals and
rate limits use 4 and network failures use 5. Treat failures as unknown.

The fixture contains two ACT Emergency Services Agency storm damage
listings, trimmed and reformatted from the 23 December 2026 CAP report
under CC BY 4.0.
