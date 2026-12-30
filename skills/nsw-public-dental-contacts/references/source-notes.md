# NSW Health contact directory

Authentication: none
Last verified: 2026-12-27

The [contact centre page](https://www.health.nsw.gov.au/oralhealth/Pages/call-centre-search.aspx)
dates the page, while the [CSV](https://www.health.nsw.gov.au/oralhealth/Documents/contact-centre.csv)
has only postcode, suburb, local health district and phone. No effective date,
expiry or total is supplied. Its range extends to border towns with postcodes
outside the 2xxx range. A missing final newline or loss of either end of
the statewide range is treated as possible truncation. An omission inside
the range may be undetectable. The phone field sometimes contains two
numbers and age labels, so preserve the whole field. Check both age labels
against the district field. Skip individual lines with unreadable UTF-8
or malformed CSV and identify them by line and available locality.

The fixtures are trimmed NSW Health extracts with line endings normalised.
[Copyright and reuse conditions](https://www.health.nsw.gov.au/pages/copyright.aspx)
apply. © State of New South Wales NSW Ministry of Health. For current information go to www.health.nsw.gov.au.

NSW Health’s robots.txt excludes layout resources and an unrelated program page, leaving this directory path open.

A header-only contact file fails verification with exit 6. Coverage remains unknown.
