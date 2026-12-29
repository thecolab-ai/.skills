# Source notes

- Primary owner: ACT Government
- Primary source: https://www.data.act.gov.au/d/de4w-gbt3
- Data licence: CC BY 4.0
- Declared outbound hosts: www.data.act.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

Use the Socrata view metadata for the publisher, licence, rowsUpdatedAt
and schema. Query /resource/de4w-gbt3.json by exact COLA number and
occupation, first for a count and then for eight fields. Respect the
one-second crawl delay between requests. A mismatch or 100 or more rows
fails closed. Multiple classes can appear for one licence. Keep the
published status even when an expiry date looks inconsistent.

The fixtures trim the metadata and five ACT Government corporate licence
rows to the fields used here. Credit ACT Government under CC BY 4.0.

Run scripts/test_contract.py offline and scripts/smoke_test.py live.
A verified zero-row lookup exits 0 and leaves licence status unknown. It is
accepted only while the register metadata still lists the Builder occupation.
The portal can serve an empty register for a time during a refresh, which exits 6.
Exit 2 indicates invalid input, 4 blocked access, 5 network
failure and 6 changed or incomplete data.
