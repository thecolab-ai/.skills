# Indigenous plant database

- Source: https://www.geelongdataexchange.com.au/explore/dataset/indigenous-plant-database/
- Authentication: none
- Last verified: 2026-12-27

Read metadata and the selected fields of the full JSON export via
www.geelongdataexchange.com.au. At verification the publisher described
21 zones but the 295 records contained only 19 distinct zone strings.
Use only published tags. Do not equate missing tags with absence.
latest_data is data_processed. Reject exports with changed counts,
1 to 249 entries or future timestamps. Skip malformed records and
all entries sharing a duplicate botanical name. If none can be verified
or a filter misses in a partial export, exit 6. Warn if processing was
over 366 days ago. Paging runs locally.

The small fixture uses field structure and selected plant facts with
placeholder nursery labels. No photographs, credits or prose are copied.
Run scripts/test_contract.py offline and scripts/smoke_test.py for a live
check. Bad or unmatched filters exit 2, access refusals 4, network failures
5 and future-dated or  changed data 6.

A zero catalogue count and empty export together give an empty success (exit 0). A filter miss in a populated export still exits 2.

The 26 December 2026 JSON export with botanical_name="ZZZQXYV987654"
returned the empty.json fixture. The full export had 295 records. Only
accept an empty export when the catalogue independently reports zero.
