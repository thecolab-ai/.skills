# Source notes

- Primary owner: Access Canberra
- Primary source: https://www.data.act.gov.au/Land-Planning-and-Housing/Villages-that-operate-under-the-Retirement-Village/7qrk-iwxd
- Data licence: Village-supplied content. No dataset-specific licence stated.
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The [metadata](https://www.data.act.gov.au/api/views/7qrk-iwxd.json) gives the provider, rowsUpdatedAt and column counts. The [public data endpoint](https://www.data.act.gov.au/resource/7qrk-iwxd.json) supplies one bounded page of listings. Wait one second between requests. No caching. Flag snapshots over 30 days old. Reject a changed provider, more than 200 rows, wrong row counts or unexplained field count differences. Withhold malformed rows, all copies of duplicate IDs and rows dated ahead of the snapshot. Report positions and names where available. No update frequency is promised. The age limit is a local check.

The 19 December 2026 UTC snapshot had 41 entries, 25 without operators. Suburbs have leading whitespace and some names have non-breaking spaces. Both Narrabundah postcodes disagreed with the [Australia Post locality listing](https://auspost.com.au/postcode/narrabundah). Return only the street component after checking the suffix against the suburb. Email addresses are excluded. The code displays supplied website text without contacting third parties.

Access Canberra attributes content to the villages. The [ACT Government terms](https://www.act.gov.au/copyright) exclude third-party content unless expressly licensed. The fixture uses synthetic listings in a trimmed copy of the row structure.

The ACT data portal’s robots.txt asks for one second between requests.

The live projection with `$where=1=0` returned `empty.json`. The unfiltered directory had 41 rows. The zero-count metadata in the test is simulated. The CLI requires all six field counts to agree with the rows.
