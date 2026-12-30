# Source notes

- Primary owner: NZ On Air
- Primary source: https://www.nzonair.govt.nz/search/?search_type=decisions
- Data licence: © NZ On Air, https://www.nzonair.govt.nz/copyright-and-terms-use/
- Declared outbound hosts: www.nzonair.govt.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Use the funding decisions tab of the public search with `search_type=decisions`,
`ordering=-date`, `q` and one-based `p`. The parameter `page` alone repeats
page 1. At verification the final two unfiltered pages returned HTTP 500.
Report such failures as gaps in coverage. Never infer zero decisions.
Check pagination against the result total. The HTML detail panels
can omit the decision month, including for Discoverability awards.
Check descending order only across dated decisions. A malformed date
or missing amount makes that card unverifiable. No update cadence is
assumed. The fixture trims a [TVNZ query](https://www.nzonair.govt.nz/search/?search_type=decisions&q=TVNZ)
from © NZ On Air to decision fields.

On page one, try the original query first, then up to three distinct
variants for punctuation and spacing, Maori to Māori, and plain text
without accents or quotes. Stop on the first non-empty page or error.
Later pages use the supplied term unchanged. Each page's total and URL
belong to one spelling. The source does not offer a combined count.
The source's `Synopsis` field is optional. Preserve the wording and
decode HTML entities.
