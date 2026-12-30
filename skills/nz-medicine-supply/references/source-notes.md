# Source notes

- Primary owner: Pharmac | Te Pātaka Whaioranga
- Primary source: https://www.pharmac.govt.nz/medicine-funding-and-supply/medicine-notices
- Data licence: Pharmac CC BY 4.0 with exceptions.
- Declared outbound hosts: www.pharmac.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27
The medicineIndexApp element supplies the Root used in /api/medicineindex/data/{Root}
and the overall and per-tag counts. Check these against the default one-page
JSON response before local filtering. Keep every tag on a notice. Counts overlap.
Check all readable tag lists, including those on notices with invalid details.
An unreadable list can account for at most one missing count per tag.
Unexplained discrepancies fail. Withhold both sides of duplicate IDs or links.
Skipped rows cover the whole index before filtering.
The three-row fixture retains selected fields, with counts adjusted to the sample.

LastUpdatedDate matches the notice's Updated line. Neither PublishDate nor
OpenedDate reliably matches First Published. Do not treat any of these as
a date stock ran out or is due back. No index refresh schedule is specified.

The empty API fixture came from `/api/medicineindex/data/7967?mType=13&updatedWithin=7days`
on 2026-12-26 UTC. It had one page and zero items. The unfiltered index
had 98 notices. Never use a filtered reply to stand in for the full index.
