# Source notes

- Owner/source: MBIE Jobs Online
- Primary source: https://www.mbie.govt.nz/business-and-employment/employment-and-skills/labour-market-reports-data-and-analysis/jobs-online
- Authentication: none
- Last verified: 2026-12-22
- Parsed export: `Jobs Online - All unadjusted quarterly data consolidated`, newest quarter found at run time (September 2026 when last verified)
- CSV schema: `ACTUAL_DATE`, `KEYA` geography, `KEYBB` published series, `AVI_SUM` index
- Access: public and read-only; hosts `mbie.govt.nz`, `www.mbie.govt.nz`

Each `KEYBB` label is classified against MBIE's industry, ANZSCO occupation-group and skill-level
vocabularies, and the `dimension` is retained on every row. Industry and occupation commands require
that dimension, so they cannot silently cross-match the wrong family. Unknown future labels remain
`unknown` and are excluded from those filters.

AVI values are indices based on raw unweighted online advertisements, not vacancy or hiring counts. Current quarterly data are not seasonally adjusted, so MBIE recommends annual comparisons. Schema changes fail closed.

The export URL carries the quarter, for example `...-consolidated-september-2026.csv`. The CLI reads the link from the
index page; when that page returns its Incapsula challenge (it did from two networks on 22 December 2026) it tries the
same name for each quarter from today back, eight at most. Only HTTP 404 moves on to an older quarter. A blocked or
failed request stops with an error, and a file whose newest date does not match its name is refused.
