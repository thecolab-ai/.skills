# Source notes

- Primary owner: Land Air Water Aotearoa
- Primary source: https://www.lawa.org.nz
- Declared outbound hosts: www.lawa.org.nz
- Access mode: public-api-and-downloads
- Authentication: none
- Last verified: 2026-12-22

The skill is read-only unless its SKILL.md metadata explicitly declares mutations. Live results must retain source and retrieval-time context. A blocked, unavailable, or changed source is an explicit failure state, never an empty successful dataset.

## Data files

`https://www.lawa.org.nz/download-data` links the current workbooks. File names and media folders change with each release, so the CLI reads the link from the page every time and rebuilds its local copy when the link changes.

| Command | File (22 December 2026) | Rows | Newest sample |
|---|---|---|---|
| `air` | lawa-air-quality_download-data_v2.xlsx | 302,450 | 2025-12-31 |
| `lakes` | lawa-lake-quality-dataset_2nov2026.xlsx | 144,556 | 2025-12-29 |
| `groundwater` | lawa-groundwater-quality-dataset_27oct2026.xlsx | 213,180 | 2025-12-22 |
| `estuaries` | lawa-estuary-health-monitoring-dataset_oct2026.xlsx | 21,154 | 2026-05-15 |
| `swim-history` | lawa-recreational-water-quality-monitoring-data-2020-2026_3nov2026.xlsx | 99,133 | 2026-08-12 |

Parser assumptions, all checked on every read:

- One sheet per table, found by name; columns found by header text.
- Dates are Excel serial numbers with no time zone. The lake file adds a `Timezone` column, but its UTC labels look wrong: Bay of Plenty and Otago rows marked UTC are mostly timed 8 am to 3 pm. Times are shown as printed. LAWA says groundwater times may be NZDT, NZST or UTC.
- The air file has 8 site, indicator and day combinations with two different readings, all on 2024-05-30. Groundwater and swimming files also repeat a site, indicator and time with different results.
- `LAWA-104163` is on the air trend sheet but has no sample rows. Every lake and groundwater site on a state, trend or TLI sheet has samples.
- A year or period that is not blank, `NA` or a whole number above zero is an error (exit 6).
- `LAWA-103116` is filed under both Waitematā Harbour (Central) and (Upper), and `LAWA-100113` under the towns Auckland City Centre (to 2022) and Queen Street (from 2023).
- `TLI_Score` of -99 means not calculated. The TLI sheet repeats rows and files some lakes under a neighbouring site's id, so rows are matched on id and name.
- Groundwater `SiteID` and `CouncilSiteID` contain landowner names and street addresses in some regions. They are never read.

LAWA's terms: many datasets are CC BY 4.0, some rows state no licence, and those "should not be assumed to be open-licensed". The CLI returns each site's `row_licences`.
