# Greater Geelong tree layers

- Source: https://www.geelongdataexchange.com.au/explore/dataset/plaprodplacestreepoints_prod/
- Removal records: https://www.geelongdataexchange.com.au/explore/dataset/trees-removed/
- Authentication: none
- Last verified: 2026-12-27

Read metadata and a single Explore API v2.1 page from the selected layer.
Common names and multi-word genera first resolve exact spellings via the
grouped JSON export of that field, capped at 2,500 labels. The portal's terms page at https://www.geelongdataexchange.com.au/terms/terms-and-conditions/
listed no additional terms at verification. latest_data is data_processed.
A client check rejects future timestamps and warns if processing was over 90 days ago.

Use total_count to reject short pages and stop at the portal window.
Order by tree ID then map coordinates in Trees or object ID for removals.
The data can change between requests. A skipped row still advances
the offset. An unreadable page, a repeated removal object ID or a row
contradicting a filter fails even if another field is malformed.
The address sentinel NOT AVAIL becomes null. Inventory height_range carries
its own unit. The removal table has edit_date to year precision and
arch_descr. The CLI makes no inference about when a tree was removed.
The same tree ID can appear with different species and suburbs.

The two-row inventory fixture selects fields from City of Greater
Geelong (CC BY 3). Removal tests use simulated rows. Run
scripts/test_contract.py offline and scripts/smoke_test.py for a live
check. A verified zero succeeds. Invalid filters and offsets past the end exit 2, access refusals 4, network
failures 5 and future-dated or changed responses 6.

Both records endpoints returned empty.json for tree_id=2147483647 on
26 December 2026. Verify the final dataset path, filters and paging parameters.
