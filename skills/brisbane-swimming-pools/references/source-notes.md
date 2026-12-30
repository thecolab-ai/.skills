# Council swimming pool inventory

- Authentication: none
- Last verified: 2026-12-27
- [Council dataset metadata](https://data.brisbane.qld.gov.au/api/explore/v2.1/catalog/datasets/swimming-pools)

latest_data is last-updated-custom, the annual inventory update date
in Brisbane. The CLI rejects future records and warns when the update is overdue using
update-due-custom. retrieved_at uses UTC. The fixture contains two
records from the 26 November 2026 update, attributed as in SKILL.md.

The CLI requests up to 100 records in name order. It requires the
metadata count, total_count and actual page size to agree before local
filtering. If the inventory grows beyond one page the CLI fails.
Return null for missing details. Skip invalid names, duplicate listings or
invalid coordinates with a warning. Fail if no readable pool remains.
The [robots.txt](https://data.brisbane.qld.gov.au/robots.txt) disallows
automated access to this API path. Check that your use is allowed.
Exit 2 covers filter misses in populated data and invalid options, 4 blocked or rate limited,
5 a network outage and 6 changed, future or incomplete data.

A verified empty pool inventory exits 0 with `results: []`. Unreadable data still exits 6.
