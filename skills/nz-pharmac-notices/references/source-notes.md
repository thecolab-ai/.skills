# Source notes

- Primary owner: Pharmac
- Primary source: https://www.pharmac.govt.nz/news-and-resources/consultations-and-decisions
- Data licence: CC BY 4.0 unless otherwise stated
- Declared outbound hosts: www.pharmac.govt.nz
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-23

The public index embeds root 7924. Its web app calls
https://www.pharmac.govt.nz/api/consultationdecisionindex/data/7924
with keyword, type, subject and one-based page parameters. The index lists
subject IDs 1 (Hospital devices), 2 (Medicines) and 4 (COVID-19). Multiple
subjects can apply to one notice. Check filtered rows against the label. Validate page length
from Data.Total and Data.Pages and check type and unique links and IDs. Skipped items count towards the source total.
The endpoint does not echo the page number or search term. It can change
between calls. No fixed refresh schedule or publication cutoff is known.

Search includes notice bodies. A tender notification can describe results.
An RFP can be a request for information. LastUpdatedDate can predate
PublishDate. The December 2026 tender notification lists 21 December but
includes a correction dated 22 December. Preserve both index dates.

Two consultations extracted from pharmac.govt.nz, owned by Pharmac.
Total and Pages adjusted to the fixture. Pharmac does not endorse this
use. See [copyright](https://www.pharmac.govt.nz/about-this-site/copyright).

A verified zero on page one succeeds even with a keyword. It leaves other updates unknown.
