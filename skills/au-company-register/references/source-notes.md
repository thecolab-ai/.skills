# ASIC extract selection

- Primary source: https://data.gov.au/data/dataset/7b8656f9-606d-4337-af29-66b89b2eeefb
- Authentication: none
- Last verified: 2026-12-23

Read the [CKAN package](https://data.gov.au/data/api/3/action/package_show?id=7b8656f9-606d-4337-af29-66b89b2eeefb)
before looking up records. The package also contains a PDF and a ZIP.
Use the active CSV resource `5c3914e6-413e-4a2c-b890-bf8efe3eabf2` and take
the extract minute from its description. Upload timestamps can differ.
The freshness window allows three days beyond one weekly cycle and a
one-day difference ahead of UTC for Australian calendar dates.

The DataStore API accepts exact JSON filters. Order by `_id` for paging
within this snapshot only. Identifiers remain text. DataStore can provide a
next link even after the last result, so check the unestimated total instead.
