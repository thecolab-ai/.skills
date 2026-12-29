# Source notes

- Primary owner: The PumpHouse Theatre
- Primary source: https://pumphouse.co.nz/whats-on/
- Data licence: No general reuse licence found
- Declared outbound hosts: pumphouse.co.nz
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

One unpaged show grid. Read the article titles, URLs and inclusive season
ranges. Only open a show URL from this grid. Match the title and structured
page URL before reading Dates and times, Venue and Prices. Keep paragraphs,
line breaks, price rows and additional fees together.
Check abbreviated weekday, month and day entries against the listed season.
Free-form schedule prose is returned as printed.
No ticket platform access. Read labelled runtime and age recommendations
from Show Information, explicit adult workshop notes, and check for
indoor exceptions to outdoor venues and conflicting child age cutoffs.
Skip isolated invalid compact dates or price rows with readable peers.
The listing count excludes detail rows. Entirely unreadable schedules
or price tables fail verification.
Preview months outside the printed endpoint months also
trigger a warning. These checks cannot find all inconsistencies.

The WebPage JSON-LD dateModified (otherwise datePublished) is recorded
in latest_data for the listing and page_date for details. date_field
identifies which. No feed timestamp or refresh schedule was found.
Retrieval times are UTC. The [robots file](https://pumphouse.co.nz/robots.txt)
asks for a 10-second crawl delay and excludes WordPress API paths.
See [policies](https://pumphouse.co.nz/terms/). Fixtures use reduced
markup with substitute wording, dates and prices.

Error codes are 2 for invalid input, 4 for blocked requests, 5 for network
failures and 6 for unverifiable data. An invalid or duplicate listing is
skipped and named when other readable listings remain.

A blank show grid exits 6. It cannot confirm whether any shows are scheduled.
