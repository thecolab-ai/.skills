# Source notes

- Primary owner: Radio One 91FM
- Primary source: https://www.r1.co.nz/programme
- Data licence: Copyright Radio One. All rights reserved.
- Declared outbound hosts: www.r1.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

The weekly page includes seven day columns and links to individual
programmes. Use visible time, title and DJ spans, including line breaks.
Check weekday order and matching show paths. Preserve the Māori heading
in `day_maori`. Flag non-consecutive times. Count malformed slots in the
weekly total and report them separately. If no match can be verified on a
damaged grid, exit 6. Separate weekday pages confirmed the labels. The month
header may advance independently of any changes to the weekly schedule.

The fixture keeps a trimmed day with a substituted show name and no
presenter. Tests expand the structure across the week. Invalid filters or
no matches exit 2, access refusals 4, network failures 5 and unverifiable
schedules 6.

A verified empty listing exits 0. A filter miss on a populated list still exits 2.
