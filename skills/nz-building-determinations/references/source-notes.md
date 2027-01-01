# Source notes

- Primary owner: Ministry of Business, Innovation and Employment
- Primary source: https://www.building.govt.nz/resolving-problems/resolution-options/determinations/determinations-issued
- Data licence: Crown copyright, CC BY 4.0 unless otherwise indicated
- Declared outbound hosts: www.building.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

## Register behaviour

The CLI reads the website’s GET search form, no login or cache. Topic and clause searches read the current options first, then request the selected page. It checks echoed selections, the advertised count, page number and next link. Choices and the register have no published refresh date. Each decision has a date of issue, independent of the UTC retrieval time. The register may change between calls.

For short decision numbers, retry once with a three-digit suffix only
after an explicit first-page miss. Keep any selected filters, validate
the second response independently and record both URLs. Earlier decisions
may use two digits. Keywords otherwise go to the register as supplied.
Keep the page boundaries and count verified before skipping any individual
unreadable decisions. Preserve the advertised total and next page, and
identify skips by number, title or position. Fail if no decision survives
a non-empty page. Unreadable filter options are also reported.

The fixture excerpts are adapted from MBIE determinations 2026/051 and 2002/10 under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The former includes the keyword highlight markup. The latter shows an older entry without a summary.

The [no-match sample](https://www.building.govt.nz/resolving-problems/resolution-options/determinations/determinations-issued?keyword=zzqxxqzz947513&topic=&action_doSearch=Search) on 26 December 2026 showed an explicit no-results panel without a count. The fixture retains that panel with shortened filter lists. A confirmed first-page miss exits 0 with empty results. A bare zero count or missing panel exits 6.

JSON uses `scripts/provenance.py`. Exit 2 means invalid input or an out-of-range page, 4 blocked or rate limited, 5 unavailable and 6 changed or incomplete results.
