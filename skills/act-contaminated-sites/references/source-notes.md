# ACT open-data register

- Primary source: https://www.data.act.gov.au/Environment/Register-of-contaminated-sites/ecgf-jdca
- Authentication: none
- Last verified: 2026-12-23

Checked 23 December 2026. Dataset ecgf-jdca had 255 rows dated 3 June 2026 UTC. This is a dated extract with no guaranteed refresh interval. The CLI flags snapshots older than 366 days as a conservative local limit. It does not retrieve the separate interactive service, private records, audit reports or land searches.

The first request reads the [view metadata](https://www.data.act.gov.au/api/views/ecgf-jdca.json), including rowsUpdatedAt, licence and non-null column counts. After one second the [data request](https://www.data.act.gov.au/resource/ecgf-jdca.json?$select=*,%3Aid,%3Aupdated_at&$limit=1001) asks for one extra row beyond the supported maximum of 1,000. Row count, portal row identities, field counts and row timestamps are checked before filtering. The portal row identity differs from the nullable register ID.

The [CSV](https://www.data.act.gov.au/resource/ecgf-jdca.csv?$limit=1000) confirmed site 7408 has Strathnairn only in its current division field. Site 6539 has a multi-block current entry. Four JSON rows from this dataset form the trimmed fixture. Attribution and terms are in SKILL.md.

The ACT data portal’s robots.txt asks for one second between requests.
