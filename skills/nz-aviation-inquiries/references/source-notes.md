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
- `https://taic.org.nz/inquiry/ao-2024-007`: one inquiry. An unknown number answers HTTP 404.
- Robots excludes `/search/` and `/admin/` paths, not these.

## Parameters

| Parameter | Use |
|---|---|
| `field_mode[9]=9` | aviation (262 rail, 261 maritime) |
| `type=investigation` | inquiries, not recommendations |
| `field_jurisdiction[11]=11` | New Zealand (10 is overseas inquiries TAIC assists) |
| `field_status[259]=259` | in progress (260 published) |
| `field_date[min]`, `field_date[max]` | date it happened |
| `search_api_fulltext` | all words, whole words only, anywhere in the record or report. No `OR`, no `*` |
| `sort_by` | `incident` newest event first, `latest` newest report first |

## Traps

- `field_published_date[min]` is accepted and ignored. The skill filters report dates itself.
- AO-2026-002 is in progress with a published date and a button reading "Download full
  report". The file is the interim report.
- 36 of 422 aviation inquiries are "published" with the note that TAIC discontinued them and
  wrote no report. 39 more list no report file, some because the report went to another state.
- AO-2016-007, AO-2017-009 and AO-2017-010 are finished, but link only to an interim report.
- "Last updated" at the foot of an inquiry page is the day the page was made. The register's
  `changed` time is used instead.
- Some register numbers carry a trailing space. Some end in a letter (AO-1990-013T,
  AO-2015-002R).
- AO-2007-010 has an incident date in 2005 in the register. It is passed on as published.

Checked 2026-12-30: all 422 records parsed, and 25 inquiry pages from 1990 to 2026.
