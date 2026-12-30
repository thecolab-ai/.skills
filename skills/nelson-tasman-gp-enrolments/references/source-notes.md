# Nelson Bays GP directory

- Source: https://www.nbph.org.nz/services/find-a-gp
- Fees: https://www.nbph.org.nz/services/gp-fees-table
- Authentication: none
- Last verified: 2026-12-27

The directory and both fee tables contain alternative labels hidden by
the site's styles. The patients wrapper selects the limited label when
it has the limited class. Otherwise the ordinary new patient or closed
indicator is visible. Do not copy suppressed text. Treat conflicting
visible signals as unknown. A hidden note alone does not contradict a
visible welcome label. Phone numbers come from the contact block on each
card. Missing or ambiguous numbers stay null.
Match exact practice names in all three sets and
use the displayed address instead of the hidden locality tag. Preserve
fee labels even if a dollar sign is omitted. Fixtures retain trimmed
markup with example values.

A damaged practice or missing fee group excludes that practice from
the join. Report named skips once per practice across both tables. An
inconclusive filter on partial data, no usable practices, or a change
to the table headings gives exit 6.
