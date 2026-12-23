# Source notes

- Primary owner: NSW Beachwatch
- Primary source: https://api.beachwatch.nsw.gov.au/public/sites/geojson
- Data licence: Crown copyright, CC BY 4.0 subject to exemptions
- Declared outbound hosts: api.beachwatch.nsw.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [official API guide](https://www.beachwatch.nsw.gov.au/assets/documents/public-api-documentation.pdf)
documents one GeoJSON collection for all sites without a site name parameter.
Filtering and limiting happen locally. `paging_complete` covers that one
response. There is no independent upstream total. On 23 December 2026 both
the API and the [GeoRSS feed](https://api.beachwatch.nsw.gov.au/public/sites/rss)
listed 246 sites. Newcastle Beach, North Wollongong Beach, Terrigal Beach,
Terrigal Lagoon and Shelley Beach (Moruya Heads) agreed across the feeds.

Beachwatch publishes daily forecasts at 06:00 and 13:30 with possible
intermediate updates. As a local freshness check the CLI withholds prior-day
forecasts, and allows 30 minutes after each scheduled Sydney update before
withholding earlier forecasts. For sites labelled “Forecast not available”
the timestamp can follow request time, so it is omitted. The sample date is
the observation timestamp supplied by the feed, independent of forecast time.

The fixture is a three-site extract of NSW Beachwatch GeoJSON on 23 December
2026 under the feed conditions in SKILL.md. Run `scripts/test_contract.py`
offline for parser, spatial, date and error checks. `scripts/smoke_test.py`
checks the fixture and makes one live request. `scripts/provenance.py`
provides output and bounding box helpers.

Exit codes are 2 for invalid input or no match, 3 for missing time zone
data, 4 for blocks and rate limits, 5 for unavailable service and 6 for
invalid or incomplete data.
