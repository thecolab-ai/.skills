# Source notes

- Primary owner: IP Australia
- Primary source: https://search.ipaustralia.gov.au/trademarks/search
- Data licence: IP Australia disclaimer and third-party rights, no open licence verified
- Declared outbound hosts: search.ipaustralia.gov.au
- Access mode: html-readonly
- Authentication: none
- Last verified: 2026-12-27

Use the public HTML route /trademarks/search/view/ followed by the Australian number. No search submission, account, images, address components or linked documents are required. The robots file permits the /trademarks prefix. The [system disclaimer](https://search.ipaustralia.gov.au/trademarks/disclaimer) links the agency copyright notice, which could not be verified during testing. The fixture trims a lapsed page and replaces the mark text and goods description.

Require one matching number, status, kind and class list. Historical entries may omit priority and filing, have an empty dates list or leave a goods description blank. Treat missing values as unknown. Reject unparsed text in the dates list. Pair each gs_class anchor with its matching Australian class heading and compare against the summary. A convention claim can repeat a class with different goods in a separate list. Only anchored Australian descriptions are returned. Isolate unreadable panels only after verifying the anchors against the full class list. The optional Image description comes from the summary. No images are fetched.

The dates list is a set of labelled events, including possible future dates. There is no common as-of date or guaranteed update schedule. The CLI reports the filing date as such and leaves the page update time unknown. The source link retains context omitted from this summary.
