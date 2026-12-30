# Source notes

- Primary owner: Te Matatiki Toi Ora The Arts Centre
- Primary source: https://www.artscentre.org.nz/whats-on
- Data licence: Unknown; verify the source's reuse terms
- Declared outbound hosts: www.artscentre.org.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One public GET reads the events component on the What's on page. The
events array is the whole calendar supplied to the page. The initial
display count is separate. A featured event must already be in the list.
The site states no update cadence. Event dates are the source dates.
No booking or external event links are followed. Fixtures trim the
public calendar to schedule fields and omit descriptions and images.

The checked calendar included past events, an unbounded recurrence,
a record without usable dates or venue, and a 2027 series with reversed
2025 dates. Keep date descriptions and warn about unknown dates.
An event span includes its endpoints. No price amounts are inferred
from the unlabelled prices array.

Exit 2 means invalid input or no match. Exit 3 means missing time zone
data, 4 blocked or rate limited, 5 fetch failure and 6 changed data or no
verifiable match where some entries could not be checked. JSON failures
have empty results. The partial flag covers past entries, unknown values,
skipped records and unresolved month matches.
If an excerpt is damaged, a text match in another field still counts.
Otherwise the search reports that entry as skipped.
