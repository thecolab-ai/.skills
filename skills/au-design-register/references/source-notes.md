# Source notes

- Primary owner: IP Australia
- Primary source: https://search.ipaustralia.gov.au/designs/search
- Data licence: Australian Design Search disclaimer and third-party rights, no open licence verified
- Declared outbound hosts: search.ipaustralia.gov.au
- Access mode: public-api
- Authentication: none
- Last verified: 2026-12-27

The public detail page uses a GET to /designs/search/internal/view/ followed by the application number. The JSON result has a summary and a separate details block. Read only single Australian records where the two Boolean inspection flags agree. IP Australia can publish a Filed summary with both flags false. In that case the design is closed to public inspection even though the summary is visible. Null classifications appear as an empty list. Check the ID, registration number, status label, grace indicator and three dates across the blocks. Read registration and certification dates from details.

Read StatusIndicators independently of processingStatus. Match LocarnoClassificationBag descriptions to the summary by full code, including any suffix. If either optional field is malformed, keep the verified record and report the omission in meta.skipped. Malformed list entries are identified by their one-based position.

The system publishes a status event date and can show future renewal dates. There is no verified update cadence. Long intervals between events can be valid. Unexpected response shapes, conflicting inspection flags and mismatched dates are errors. Fixtures retain only selected fields, excluding images and party data.

The robots file allows the /designs prefix. The [Australian Design Search disclaimer](https://search.ipaustralia.gov.au/designs/disclaimer) explains third-party data limitations. The linked agency copyright page was unavailable during verification.

No successful zero-result reply was verified. Requests for 202399999 and
999999999 returned HTTP 500 on 26 December 2026. A zero total with null
record blocks cannot establish the status of an application.
