# Source notes

- Primary owner: Transport Accident Investigation Commission
- Primary source: https://taic.org.nz/inquiries-recommendations
- Declared outbound hosts: taic.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-30

## Addresses

- `https://taic.org.nz/inquiries-recommendations?type=recommendation`: the register, and the
  form that names each recipient number.
- `https://taic.org.nz/inquiries-recommendations-map`: the same search as JSON, 12 records a
  page, `page` counted from zero. It answers `[]` for no match and past the last page.
- `https://taic.org.nz/recommendation/02926`: one recommendation, 029/26. An unknown number
  answers HTTP 404.

## Parameters

`field_mode[9]=9` (aviation), `type=recommendation`, `sort_by=latest`, `field_recipient_name`
(CAA is 264, MOT & CAA is 601) and `search_api_fulltext` (all words, whole words, no `OR` or
`*`). Issue dates are filtered by the skill.

## Traps

- 001/25 to 004/25 are held twice. The skill lists each address once, so its counts are lower
  than the site's: 640 recommendations against 644 results on 2026-12-30.
- Recipient 430 is missing from the form. Its page (007/17) shows "FAA", so the skill names it and checks recipient IDs locally across the aviation register. The site returns no rows for the 430 filter.
- `field_summary` stops at the last full sentence within 600 characters. 019/13 is about twice
  as long on its own page.
- 014/16 and 015/16 point to an inquiry with no address. `inquiries` is empty for them.
- One 1990 record is numbered "no ID114". Some have a letter, such as 049b/90.

Checked 2026-12-30: all 644 results parsed, and 27 pages from 1990 to 2026 agreed with the
list on recipient, date and inquiry.
