# Source notes

- Primary owner: Transport Accident Investigation Commission
- Primary source: https://taic.org.nz/inquiries-recommendations
- Declared outbound hosts: taic.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Addresses

- `https://taic.org.nz/inquiries-recommendations`: the register people see.
- `https://taic.org.nz/inquiries-recommendations-map`: the same search as JSON, 12 records a
  page, `page` counted from zero. It answers exactly `[]` for no match and past the last page.
  The skill reads until it sees `[]`, so a short page cannot cut an answer off.
- `https://taic.org.nz/inquiry/mo-2024-205`: one inquiry.
- Robots excludes `/search/` and `/admin/` paths, not these.

## Parameters

| Parameter | Use |
|---|---|
| `field_mode[262]=262`, `field_mode[261]=261` | rail, maritime |
| `type=investigation` | inquiries, not recommendations |
| `field_jurisdiction[11]=11` | New Zealand (10 is overseas inquiries TAIC assists) |
| `field_status[259]=259` | in progress (260 published) |
| `field_date[min]`, `field_date[max]` | date it happened |
| `search_api_fulltext` | all words, whole words only, anywhere in the record or report. No `OR`, no `*` |
| `sort_by` | `incident` newest event first, `latest` newest report first |

## Traps

- `field_published_date[min]` is accepted and ignored. The skill filters report dates itself.
- MO-2024-205 has its final report, dated 2026-12-18, but the status still reads "In progress".
  It is treated as final because the stage is Publication and the file is not named interim.
- RO-2026-104, RO-2026-105 and MO-2026-201 are open. Their interim reports sit behind a button
  reading "Download full report". MO-2026-201 gives no date for it.
- MO-2011-201 is finished, but its main link is the interim report.
- 114 of 694 are "published" with the note that TAIC discontinued them and wrote no report.
- "Last updated" at the foot of an inquiry page is the day the page was made. The register's
  `changed` time is used instead.
- 125 records have no map point. MO-2026-202 is far south-east of New Zealand.
- CMS editor numbers in the feed are dropped.

Checked 2026-12-30: all 694 records parsed, and 26 inquiry pages from 1993 to 2026.
